using System;
using System.IO;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;

namespace CorelDXFAlpha {
    // Presentation only: lengths come from the per-layer routing result in mm.
    public static class RouteReportPresentation {
        static readonly CultureInfo Russian=CultureInfo.GetCultureInfo("ru-RU");
        static string Metres(object value){return (Convert.ToDouble(value,CultureInfo.InvariantCulture)/1000.0).ToString("0.00",Russian);}
        public static List<string[]> Rows(Dictionary<string,object> report) {
            var rows=new List<string[]>();
            if(report==null||!report.ContainsKey("enabled")||!Convert.ToBoolean(report["enabled"])||!report.ContainsKey("layers"))return rows;
            var layers=report["layers"] as IEnumerable;if(layers==null)return rows;
            double before=0,after=0;
            foreach(Dictionary<string,object> layer in layers){
                double a=Convert.ToDouble(layer["travel_before_mm"],CultureInfo.InvariantCulture),b=Convert.ToDouble(layer["travel_after_mm"],CultureInfo.InvariantCulture);
                rows.Add(new[]{Convert.ToString(layer["layer"]),Metres(a),Metres(b)});before+=a;after+=b;
            }
            if(rows.Count>0)rows.Add(new[]{"Всего",Metres(before),Metres(after)});
            return rows;
        }
        public static string Text(Dictionary<string,object> report) {
            var rows=Rows(report);
            if(rows.Count==0)return "Порядок пути отключён или расчёт по слоям не выполнен.";
            int width=4;foreach(var row in rows)width=Math.Max(width,row[0].Length);
            var text=new System.Text.StringBuilder("Холостой путь по слоям\n");
            text.AppendLine("Слой".PadRight(width)+"  "+"До, м".PadLeft(12)+"  "+"После, м".PadLeft(12));
            foreach(var row in rows)text.AppendLine(row[0].PadRight(width)+"  "+row[1].PadLeft(12)+"  "+row[2].PadLeft(12));
            text.Append("Только переходы внутри каждого рабочего слоя; без переходов между слоями и от начала координат станка. CAM может изменить порядок.");
            return text.ToString();
        }
    }
    // Corel owns the thread's native message loop. Some of its loops consume
    // registered WPF queue messages without dispatching them: the panel still
    // receives mouse input, but ContentRendered, timers and async continuations
    // remain queued forever. Deliver only WPF's queue/timer messages on this
    // same thread before the host can discard them. No foreign-thread COM,
    // nested message loop, global hook or synthetic user input is involved.
    internal sealed class NativeDispatcherBridge {
        [StructLayout(LayoutKind.Sequential)]struct Message {
            public IntPtr hwnd;public uint message;public UIntPtr wParam;public IntPtr lParam;
            public uint time;public int x,y;public uint lPrivate;
        }
        delegate IntPtr Hook(int code,IntPtr remove,IntPtr message);
        [DllImport("user32.dll",SetLastError=true)]static extern IntPtr SetWindowsHookEx(int type,Hook callback,IntPtr module,uint thread);
        [DllImport("user32.dll")]static extern bool UnhookWindowsHookEx(IntPtr hook);
        [DllImport("user32.dll")]static extern IntPtr CallNextHookEx(IntPtr hook,int code,IntPtr remove,IntPtr message);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern uint RegisterWindowMessage(string name);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern int GetClassName(IntPtr hwnd,System.Text.StringBuilder name,int length);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern IntPtr DispatchMessage(ref Message message);
        [DllImport("user32.dll")]static extern bool PeekMessage(out Message message,IntPtr hwnd,uint min,uint max,uint remove);
        [DllImport("user32.dll")]static extern UIntPtr SetTimer(IntPtr hwnd,UIntPtr id,uint interval,IntPtr callback);
        [DllImport("user32.dll")]static extern bool KillTimer(IntPtr hwnd,UIntPtr id);
        [DllImport("kernel32.dll")]static extern uint GetCurrentThreadId();
        [ThreadStatic]static NativeDispatcherBridge current;
        readonly Hook callback;
        readonly uint queueMessage;
        readonly HashSet<IntPtr> dispatcherWindows=new HashSet<IntPtr>();
        readonly Dictionary<IntPtr,UIntPtr> pulses=new Dictionary<IntPtr,UIntPtr>();
        bool pulsing;
        IntPtr handle;
        internal int Delivered {get;private set;}
        internal static NativeDispatcherBridge Ensure(Dispatcher dispatcher) {
            dispatcher.VerifyAccess();
            if(current==null)current=new NativeDispatcherBridge(dispatcher);
            return current;
        }
        NativeDispatcherBridge(Dispatcher dispatcher) {
            queueMessage=RegisterWindowMessage("DispatcherProcessQueue");
            if(queueMessage==0)throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
            callback=Receive;
            handle=SetWindowsHookEx(3,callback,IntPtr.Zero,GetCurrentThreadId());
            if(handle==IntPtr.Zero)throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
            dispatcher.ShutdownStarted+=(s,e)=>Stop();
            AppDomain.CurrentDomain.ProcessExit+=(s,e)=>Stop();
            AppDomain.CurrentDomain.DomainUnload+=(s,e)=>Stop();
        }
        void Stop(){IntPtr previous=Interlocked.Exchange(ref handle,IntPtr.Zero);if(previous!=IntPtr.Zero)UnhookWindowsHookEx(previous);}
        internal void Watch(Window window) {
            IntPtr hwnd=new System.Windows.Interop.WindowInteropHelper(window).Handle;
            UIntPtr id=SetTimer(hwnd,new UIntPtr(0xCD0F),50,IntPtr.Zero);
            if(id==UIntPtr.Zero)throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
            pulses.Add(hwnd,id);
            window.Closed+=(s,e)=>{KillTimer(hwnd,id);pulses.Remove(hwnd);};
        }
        void Pulse() {
            if(pulsing)return;pulsing=true;
            try {
                // A loop filtered to visible windows never retrieves messages
                // addressed to WPF's message-only window. A native timer on
                // our visible window gives those exact messages a bounded turn.
                // Peek only WPF's queue message and its own known timer hwnds;
                // do not pump arbitrary Corel commands or input.
                Message message;
                for(int i=0;i<128&&PeekMessage(out message,IntPtr.Zero,queueMessage,queueMessage,1);i++)
                    if(message.message!=0){dispatcherWindows.Add(message.hwnd);Delivered++;DispatchMessage(ref message);}
                foreach(IntPtr hwnd in new List<IntPtr>(dispatcherWindows))
                    for(int i=0;i<16&&PeekMessage(out message,hwnd,0x113,0x113,1);i++)
                        if(message.message!=0)DispatchMessage(ref message);
            }finally{pulsing=false;}
        }
        IntPtr Receive(int code,IntPtr remove,IntPtr address) {
            if(code>=0&&remove==new IntPtr(1)) {
                try {
                    var message=(Message)Marshal.PtrToStructure(address,typeof(Message));
                    // A filtered host can leave WM_PAINT pending until WPF
                    // renders, preventing a low-priority WM_TIMER from being
                    // generated. Service the pending WPF queue on any removed
                    // native message while our progress window is open too.
                    // The host's original input/paint message stays untouched.
                    if(!pulsing&&pulses.Count>0&&message.message!=queueMessage)Pulse();
                    UIntPtr pulseId;
                    bool pulse=message.message==0x113&&pulses.TryGetValue(message.hwnd,out pulseId)&&pulseId==message.wParam;
                    bool queue=message.message==queueMessage&&message.hwnd!=IntPtr.Zero;
                    if(queue)dispatcherWindows.Add(message.hwnd);
                    bool timer=message.message==0x113&&dispatcherWindows.Contains(message.hwnd);
                    if(timer){var name=new System.Text.StringBuilder(256);GetClassName(message.hwnd,name,name.Capacity);timer=name.ToString().StartsWith("HwndWrapper[");if(!timer)dispatcherWindows.Remove(message.hwnd);}
                    if(queue||timer||pulse) {
                        // Null the removed message before invoking WPF so a
                        // reentrant host cannot dispatch the same work twice.
                        var ignored=message;ignored.message=0;ignored.wParam=UIntPtr.Zero;ignored.lParam=IntPtr.Zero;
                        Marshal.StructureToPtr(ignored,address,false);
                        if(pulse)Pulse();else{Delivered++;DispatchMessage(ref message);}
                    }
                }catch(Exception error) {
                    // Exceptions must never unwind through the native hook.
                    try{string folder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"CorelDXFAlpha");Directory.CreateDirectory(folder);File.AppendAllText(Path.Combine(folder,"dispatcher-bridge-error.txt"),DateTime.UtcNow.ToString("o")+" "+error+Environment.NewLine);}catch{}
                }
            }
            return CallNextHookEx(handle,code,remove,address);
        }
    }
    // One window owns progress, the optional final decision and the outcome.
    // The host keeps pumping messages; AlphaPanel disables its owner while
    // this window is visible instead of nesting a WPF ShowDialog loop.
    public sealed class ExportProgressWindow : Window {
        sealed class StageRow {
            public string Key; public CheckBox Mark; public ProgressBar Meter; public TextBlock State;
            public bool Enabled;
        }
        TextBlock heading,stage,timing,findings;
        public bool IsAnalysis {get;private set;}
        string operation;
        TextBox details;
        ScrollViewer journalScroll;
        StackPanel routeTable;
        List<StageRow> stages=new List<StageRow>();
        int activeStage=-1;
        Button primary,secondary,folder,journal,more;
        string mainInformation,diagnosticInformation;
        bool diagnosticsVisible;
        DispatcherTimer clock;
        Stopwatch elapsed=Stopwatch.StartNew();
        TaskCompletionSource<bool> decision;
        bool completed,cancelRequested;
        string outputPath,jobPath;
        public event Action CancelRequested;
        public ExportProgressWindow(bool near=true,bool trash=true,bool simplify=true,bool route=true,bool join=true,string mode="export") {
            IsAnalysis=mode!="export";operation=mode=="optimize"?"Оптимизация":"Проверка";
            Title=IsAnalysis?(mode=="check"?"CorelDXF — тест чертежа":"CorelDXF — оптимизация"):"CorelDXF — экспорт DXF";Width=760;Height=Math.Min(740,SystemParameters.WorkArea.Height-32);MinWidth=650;MinHeight=500;
            WindowStartupLocation=WindowStartupLocation.CenterOwner;ShowInTaskbar=false;
            Background=new SolidColorBrush(Color.FromRgb(35,43,50));Foreground=Brushes.White;
            var root=new Grid {Margin=new Thickness(22)};Content=root;
            for(int i=0;i<5;i++)root.RowDefinitions.Add(new RowDefinition {Height=i==3?new GridLength(1,GridUnitType.Star):GridLength.Auto});
            heading=new TextBlock {Text=IsAnalysis?operation+" чертежа":"Подготовка экспорта",FontSize=22,FontWeight=FontWeights.Bold,Margin=new Thickness(0,0,0,10)};root.Children.Add(heading);
            stage=new TextBlock {Text="Чтение чертежа…",TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,8),MinHeight=34};Grid.SetRow(stage,1);root.Children.Add(stage);
            var meters=new StackPanel();Grid.SetRow(meters,2);root.Children.Add(meters);
            AddStage(meters,"read","Чтение и подготовка кривых",true);
            AddStage(meters,"duplicates","Поиск и перенос дублей",true);
            AddStage(meters,"near","Почти дубли",near);
            AddStage(meters,"trash","Сепарация мусора < 1,0 мм",trash);
            AddStage(meters,"geometry",join?"Проверка геометрии и соединение концов":"Проверка геометрии",true);
            AddStage(meters,"simplify","Упрощение кривых",simplify);
            AddStage(meters,"route","Порядок пути по слоям",route);
            if(IsAnalysis){
                AddStage(meters,mode=="check"?"marks":"result",mode=="check"?"Результаты и метки на чертеже":"Результаты оптимизации",true);
                findings=new TextBlock {Text="Найдено замечаний: подсчёт…",TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,8,0,4),Foreground=Brushes.LightSkyBlue};meters.Children.Add(findings);
            }else{
                AddStage(meters,"dxf","Запись и обратная проверка DXF",true);
                AddStage(meters,"save","Сохранение файла",true);
            }
            timing=new TextBlock {Text="Время: 0:00 · галочка — этап завершён",Margin=new Thickness(0,8,0,10),Foreground=Brushes.LightGray};meters.Children.Add(timing);
            var journalContent=new StackPanel();
            details=new TextBox {IsReadOnly=true,TextWrapping=TextWrapping.Wrap,Padding=new Thickness(10),Background=new SolidColorBrush(Color.FromRgb(28,35,41)),Foreground=Brushes.White,Text="Каждый рабочий слой обрабатывается отдельно. INFO и # не участвуют в проверках и оптимизации. Галочки показывают результат выполнения; настройки задаются в основной панели."};journalContent.Children.Add(details);
            routeTable=new StackPanel {Margin=new Thickness(10),Visibility=Visibility.Collapsed};journalContent.Children.Add(routeTable);
            journalScroll=new ScrollViewer {Content=journalContent,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=ScrollBarVisibility.Disabled,Background=new SolidColorBrush(Color.FromRgb(28,35,41))};Grid.SetRow(journalScroll,3);root.Children.Add(journalScroll);
            var buttons=new StackPanel {Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right,Margin=new Thickness(0,14,0,0)};Grid.SetRow(buttons,4);root.Children.Add(buttons);
            folder=MakeButton("Папка DXF");folder.Visibility=Visibility.Collapsed;folder.Click+=(s,e)=>{if(!String.IsNullOrEmpty(outputPath))Process.Start("explorer.exe","/select,\""+outputPath+"\"");};buttons.Children.Add(folder);
            journal=MakeButton("Журнал");journal.Visibility=Visibility.Collapsed;journal.Click+=(s,e)=>{if(Directory.Exists(jobPath))Process.Start("explorer.exe",jobPath);};buttons.Children.Add(journal);
            more=MakeButton("Подробности");more.Visibility=Visibility.Collapsed;more.Click+=(s,e)=>ToggleDetails();buttons.Children.Add(more);
            primary=MakeButton("Сохранить DXF");primary.Visibility=Visibility.Collapsed;primary.Click+=(s,e)=>Decide(true);buttons.Children.Add(primary);
            secondary=MakeButton("Отменить");secondary.Click+=(s,e)=>{if(completed)Close();else RequestCancel();};buttons.Children.Add(secondary);
            Closing+=(s,e)=>{if(!completed){e.Cancel=true;RequestCancel();}};
            clock=new DispatcherTimer(DispatcherPriority.Normal) {Interval=TimeSpan.FromMilliseconds(250)};clock.Tick+=(s,e)=>timing.Text="Время: "+elapsed.Elapsed.ToString(@"m\:ss")+" · галочка — этап завершён";clock.Start();
            Closed+=(s,e)=>clock.Stop();
            ActivateStage("read");
        }
        public void SetFindings(string text){if(IsAnalysis)findings.Text=text;}
        public void SetJournal(string text){if(IsAnalysis&&details.Text!=text){details.Text=text;journalScroll.ScrollToEnd();}}
        public void SetRouteReport(Dictionary<string,object> report) {
            routeTable.Children.Clear();routeTable.Visibility=Visibility.Collapsed;
            var rows=RouteReportPresentation.Rows(report);if(rows.Count==0)return;
            routeTable.Visibility=Visibility.Visible;
            routeTable.Children.Add(new TextBlock {Text="Холостой путь по слоям",FontWeight=FontWeights.Bold,Margin=new Thickness(0,0,0,10)});
            var table=new Grid();
            table.ColumnDefinitions.Add(new ColumnDefinition {Width=new GridLength(1,GridUnitType.Star)});
            table.ColumnDefinitions.Add(new ColumnDefinition {Width=new GridLength(1,GridUnitType.Star)});
            table.ColumnDefinitions.Add(new ColumnDefinition {Width=new GridLength(1,GridUnitType.Star)});
            rows.Insert(0,new[]{"Слой","До, м","После, м"});
            for(int i=0;i<rows.Count;i++){
                table.RowDefinitions.Add(new RowDefinition {Height=GridLength.Auto});
                var line=new Border {BorderBrush=Brushes.DimGray,BorderThickness=new Thickness(0,0,0,1)};Grid.SetRow(line,i);Grid.SetColumnSpan(line,3);table.Children.Add(line);
                for(int j=0;j<3;j++){
                    var cell=new TextBlock {Text=rows[i][j],Margin=new Thickness(0,4,0,4),TextWrapping=TextWrapping.Wrap,HorizontalAlignment=j==0?HorizontalAlignment.Left:HorizontalAlignment.Right,FontWeight=i==0||i==rows.Count-1?FontWeights.Bold:FontWeights.Normal};
                    Grid.SetRow(cell,i);Grid.SetColumn(cell,j);table.Children.Add(cell);
                }
            }
            routeTable.Children.Add(table);
            routeTable.Children.Add(new TextBlock {Text="Переходы только внутри каждого рабочего слоя. Без межслойных переходов и движения от начала координат станка. CAM может изменить порядок.",TextWrapping=TextWrapping.Wrap,Foreground=Brushes.LightGray,Margin=new Thickness(0,10,0,0)});
        }
        void AddStage(Panel parent,string key,string title,bool enabled) {
            var row=new Grid {Margin=new Thickness(0,2,0,2),MinHeight=22};
            row.ColumnDefinitions.Add(new ColumnDefinition {Width=new GridLength(1,GridUnitType.Star)});
            row.ColumnDefinitions.Add(new ColumnDefinition {Width=new GridLength(130)});
            row.ColumnDefinitions.Add(new ColumnDefinition {Width=new GridLength(88)});
            var mark=new CheckBox {Content=title,IsHitTestVisible=false,Focusable=false,VerticalAlignment=VerticalAlignment.Center,Foreground=enabled?Brushes.White:Brushes.Gray,ToolTip="Индикатор выполнения этапа"};row.Children.Add(mark);
            var meter=new ProgressBar {Height=12,Maximum=100,VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(12,0,8,0),Foreground=Brushes.DeepSkyBlue};Grid.SetColumn(meter,1);row.Children.Add(meter);
            var state=new TextBlock {Text=enabled?"Ожидание":"Отключено",VerticalAlignment=VerticalAlignment.Center,Foreground=Brushes.LightGray,FontSize=12};Grid.SetColumn(state,2);row.Children.Add(state);
            stages.Add(new StageRow {Key=key,Mark=mark,Meter=meter,State=state,Enabled=enabled});parent.Children.Add(row);
        }
        static Button MakeButton(string text){return new Button {Content=text,Padding=new Thickness(12,7,12,7),Margin=new Thickness(6,0,0,0),MinWidth=90};}
        void CompleteStage(StageRow row) {
            if(!row.Enabled)return;
            row.Mark.IsChecked=true;row.Meter.IsIndeterminate=false;row.Meter.Value=100;row.Meter.Foreground=Brushes.MediumSeaGreen;row.State.Text="Готово";row.State.Foreground=Brushes.LightGreen;
        }
        void ActivateStage(string key) {
            int index=stages.FindIndex(row=>row.Key==key);if(index<0||!stages[index].Enabled)return;
            if(index==activeStage)return;
            // A new capture / worker pass invalidates later stage indicators.
            for(int i=index;i<stages.Count;i++){
                var r=stages[i];r.Mark.IsChecked=false;r.Meter.IsIndeterminate=false;r.Meter.Value=0;r.Meter.Foreground=Brushes.DeepSkyBlue;
                r.State.Text=r.Enabled?"Ожидание":"Отключено";r.State.Foreground=Brushes.LightGray;
            }
            for(int i=0;i<index;i++)CompleteStage(stages[i]);
            activeStage=index;var current=stages[index];current.Meter.IsIndeterminate=true;current.State.Text="Выполняется";current.State.Foreground=Brushes.LightSkyBlue;
        }
        public void Report(string message,int done,int total,string layer,string phase=null) {
            if(completed||decision!=null||cancelRequested)return;
            if(phase==null&&message.StartsWith("Чтение"))phase="read";
            if(phase!=null)ActivateStage(phase);
            stage.Text=message+(String.IsNullOrEmpty(layer)?"":"\nСлой: "+layer);
            if(activeStage<0)return;
            var row=stages[activeStage];bool known=total>0&&done>=0&&done<=total;
            row.Meter.IsIndeterminate=!known;
            if(known){row.Meter.Value=100.0*done/total;row.State.Text=Math.Floor(row.Meter.Value)+" %";stage.Text+=" · "+done+" / "+total;}
            else row.State.Text="Выполняется";
        }
        void SetInformation(string information,string diagnostics) {
            mainInformation=information??"";diagnosticInformation=diagnostics;diagnosticsVisible=false;
            details.Text=mainInformation;more.Content="Подробности";more.Visibility=String.IsNullOrEmpty(diagnostics)?Visibility.Collapsed:Visibility.Visible;
        }
        void ToggleDetails() {
            diagnosticsVisible=!diagnosticsVisible;more.Content=diagnosticsVisible?"Скрыть подробности":"Подробности";
            details.Text=mainInformation+(diagnosticsVisible?"\n\nПодробности обработки\n\n"+diagnosticInformation:"");
            journalScroll.ScrollToHome();
        }
        public Task<bool> ConfirmAsync(string message,string diagnostics=null) {
            if(cancelRequested)return Task.FromResult(false);
            int firstLine=message.IndexOf('\n');
            heading.Text="Проверка перед сохранением";stage.Text=(firstLine<0?message:message.Substring(0,firstLine)).Trim();
            for(int i=0;i<stages.Count-1;i++)CompleteStage(stages[i]);activeStage=-1;
            SetInformation(firstLine<0?"":message.Substring(firstLine+1).TrimStart(),diagnostics);primary.Visibility=Visibility.Visible;primary.IsDefault=false;secondary.Content="Не сохранять";
            decision=new TaskCompletionSource<bool>();return decision.Task;
        }
        void Decide(bool accepted){var pending=decision;if(pending==null)return;decision=null;primary.Visibility=Visibility.Collapsed;secondary.Content="Отменить";if(accepted){heading.Text="Сохранение DXF";ActivateStage("save");}pending.TrySetResult(accepted);}
        public void RequestCancel() {
            if(completed||cancelRequested)return;cancelRequested=true;Decide(false);
            stage.Text="Отмена: ожидаем безопасного завершения текущего этапа…";secondary.IsEnabled=false;
            if(CancelRequested!=null)CancelRequested();
        }
        public void Finish(bool success,bool wasCancelled,string message,string information,string path,string job,string diagnostics=null) {
            completed=true;clock.Stop();elapsed.Stop();
            heading.Text=IsAnalysis?(operation+(success?" завершена":wasCancelled?" отменена":" не завершена")):(success?"Экспорт завершён":wasCancelled?"Экспорт отменён":"Экспорт не завершён");stage.Text=message;
            if(success)foreach(var row in stages)CompleteStage(row);
            else {int index=activeStage<0?stages.Count-1:activeStage;var row=stages[index];row.Meter.IsIndeterminate=false;row.Mark.IsChecked=false;row.State.Text=wasCancelled?"Отменено":"Ошибка";row.State.Foreground=wasCancelled?Brushes.Khaki:Brushes.Salmon;row.Meter.Foreground=row.State.Foreground;}
            timing.Text="Время: "+elapsed.Elapsed.ToString(@"m\:ss");SetInformation(information,diagnostics);
            outputPath=path;jobPath=job;folder.Visibility=success&&!IsAnalysis?Visibility.Visible:Visibility.Collapsed;journal.Visibility=Directory.Exists(job)?Visibility.Visible:Visibility.Collapsed;
            primary.Visibility=Visibility.Collapsed;secondary.Content="Закрыть";secondary.IsEnabled=true;secondary.IsDefault=true;
        }
    }
    public class UserActionRequiredException : InvalidOperationException {
        public UserActionRequiredException(string message):base(message){}
    }
    public class AlphaPanel : UserControl {
        const string Version="0.15.24";
        NativeDispatcherBridge nativeDispatcher;
        dynamic app;
        TextBlock status,summary;
        TextBox log;
        CheckBox selected,optimized;
        Button export,check,preview,cancel,mail,clearMarks;
        Button updates,repair,repairAll,technicalLayers,undoRepair;
        object repairedDocument;
        int repairedPage;
        List<object[]> zeroRestore=new List<object[]>();
        List<object[]> zeroArchives=new List<object[]>();
        Window helpWindow;
        ExportProgressWindow exportWindow;
        DispatcherTimer exportProgressTimer;
        Dictionary<string,object> exportOutcome;
        TextBlock updateStatus;
        bool checkingUpdates,startedUpdateCheck;
        string updateJob;
        Dictionary<string,object> updateInfo;
        DispatcherTimer updateTimer;
        ListBox issueList;
        RowDefinition issueRow;
        GridSplitter issueSplitter;
        double issueAreaHeight=180;
        dynamic checkedDocument;
        int checkedPage;
        double checkedScale;
        List<object> issueMarkers=new List<object>();
        List<Dictionary<string,object>> shownIssues=new List<Dictionary<string,object>>();
        bool busy,cancelled;
        string job;
        int serial,textCount,readShapes,skippedBitmaps;
        ComboBox cuttingProfile;
        CheckBox separateTrash,separateNear,joinEnabled,routeEnabled;
        TextBox joinTolerance;
        List<object> excludedObjects=new List<object>();
        int convertedShapes;
        List<object> contours;
        dynamic scratch;
        bool captureFromDisk;
        bool infoOmitted,acceptInfoOmission;
        JavaScriptSerializer json=new JavaScriptSerializer {MaxJsonLength=int.MaxValue,RecursionLimit=200};
        string Home {get{return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"CorelDXFAlpha");}}
        string Worker {get{return Path.Combine(Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location),"worker","CorelDXFAlpha.Worker.exe");}}
        public AlphaPanel():this(null){}
        public AlphaPanel(object application) {
            nativeDispatcher=NativeDispatcherBridge.Ensure(Dispatcher);
            app=application;
            Background=new SolidColorBrush(Color.FromRgb(35,43,50));Foreground=Brushes.White;MinWidth=280;
            var root=new Grid {Margin=new Thickness(14)};
            root.RowDefinitions.Add(new RowDefinition {Height=GridLength.Auto});root.RowDefinitions.Add(new RowDefinition());
            var top=new StackPanel();root.Children.Add(top);
            var heading=new DockPanel();top.Children.Add(heading);
            var help=new Button {Content="Справка",Padding=new Thickness(8,4,8,4),Margin=new Thickness(8,0,0,0),VerticalAlignment=VerticalAlignment.Center,ToolTip="Назначение слоёв и правила экспорта"};
            help.Click+=(s,e)=>ShowHelp();DockPanel.SetDock(help,Dock.Right);heading.Children.Add(help);
            heading.Children.Add(new TextBlock {Text="CorelDXF Beta",FontSize=23,FontWeight=FontWeights.Bold});
            top.Children.Add(new TextBlock {Text=Version,Margin=new Thickness(0,5,0,14)});
            top.Children.Add(new TextBlock {Text="Экспорт текущего листа в миллиметрах. Результат: *.dxf",TextWrapping=TextWrapping.Wrap});
            selected=new CheckBox {Content="Только выделенные объекты",Foreground=Brushes.White,Margin=new Thickness(0,12,0,8)};top.Children.Add(selected);
            cuttingProfile=new ComboBox {Margin=new Thickness(0,0,0,8)};
            cuttingProfile.Items.Add("Плоттер · 0,02 мм");cuttingProfile.Items.Add("Лазер · 0,05 мм");cuttingProfile.Items.Add("Фрезеровка · 0,10 мм");cuttingProfile.SelectedIndex=2;cuttingProfile.ToolTip="Плоттер: только прямые отрезки. Лазер и фрезеровка: отрезки и дуги. Допуск — суммарный для упрощения и записи DXF.";top.Children.Add(cuttingProfile);
            separateNear=new CheckBox {Content="Почти дубли · смещение до 0,2 мм",IsChecked=true,Foreground=Brushes.White,Margin=new Thickness(0,0,0,8),ToolTip="Только замкнутые контуры одной формы и размера внутри одного слоя; смещение до 0,2 мм и до 5% меньшего габарита. Один остаётся, остальные переносятся на непечатный слой с ΔX/ΔY."};top.Children.Add(separateNear);
            separateTrash=new CheckBox {Content="Сепарация мусора < 1,0 мм",IsChecked=true,Foreground=Brushes.White,Margin=new Thickness(0,0,0,8),ToolTip="Целые подконтуры с шириной и высотой менее 1 мм переносятся на непечатный слой. Для мелких деталей отключите. INFO и # не затрагиваются."};top.Children.Add(separateTrash);
            optimized=new CheckBox {Content=new TextBlock {Text="Оптимизировать DXF",TextWrapping=TextWrapping.Wrap},IsChecked=true,Foreground=Brushes.White,Margin=new Thickness(0,0,0,10)};top.Children.Add(optimized);
            joinEnabled=new CheckBox {Content="Соединять концы в допуске, мм",IsChecked=true,Foreground=Brushes.White,Margin=new Thickness(0,0,0,4)};top.Children.Add(joinEnabled);
            joinTolerance=new TextBox {Text="0,02",Margin=new Thickness(0,0,0,8),ToolTip="Отдельный допуск соединения: 0,001–1 мм. Только однозначные концы одного слоя и оформления; каждый конец смещается не более половины допуска; микросегменты не добавляются."};top.Children.Add(joinTolerance);
            routeEnabled=new CheckBox {Content="Порядок резки и холостые переходы",IsChecked=true,Foreground=Brushes.White,Margin=new Thickness(0,0,0,8),ToolTip="Внутренние контуры перед внешними, сокращение переходов внутри слоя. CAM может изменить порядок DXF."};top.Children.Add(routeEnabled);
            try {
                string settingsPath=Path.Combine(Home,"cutting-settings.json");
                if(File.Exists(settingsPath)){
                    var settings=json.Deserialize<Dictionary<string,object>>(File.ReadAllText(settingsPath));
                    int saved=Convert.ToInt32(settings["profile"]);if(saved>=0&&saved<3)cuttingProfile.SelectedIndex=saved;
                    separateTrash.IsChecked=Convert.ToBoolean(settings["separate_trash"]);
                    if(settings.ContainsKey("separate_near"))separateNear.IsChecked=Convert.ToBoolean(settings["separate_near"]);
                    optimized.IsChecked=Convert.ToBoolean(settings["optimize"]);
                    if(settings.ContainsKey("join_enabled"))joinEnabled.IsChecked=Convert.ToBoolean(settings["join_enabled"]);
                    if(settings.ContainsKey("join_tolerance"))joinTolerance.Text=Convert.ToString(settings["join_tolerance"],CultureInfo.InvariantCulture);
                    if(settings.ContainsKey("route_enabled"))routeEnabled.IsChecked=Convert.ToBoolean(settings["route_enabled"]);
                }
            }catch{}
            var row=ThreeColumns();top.Children.Add(row);
            export=CellButton(row,0,"Экспорт",()=>Run("export"));
            check=CellButton(row,1,"Тест",()=>Run("check"));preview=CellButton(row,2,"Оптимизация",()=>Run("optimize"));
            cancel=Button(top,"Отменить",()=>{cancelled=true;if(job!=null)File.WriteAllText(Path.Combine(job,"cancel"),"");});cancel.IsEnabled=false;
            clearMarks=Button(top,"Убрать метки",ClearMarks);
            var repairRow=new Grid();repairRow.ColumnDefinitions.Add(new ColumnDefinition());repairRow.ColumnDefinitions.Add(new ColumnDefinition());top.Children.Add(repairRow);
            repair=CellButton(repairRow,0,"Исправить выбранное…",()=>StartOnCorelThread(()=>RepairShort(true)));
            repairAll=CellButton(repairRow,1,"Исправить все…",()=>StartOnCorelThread(()=>RepairShort(false)));
            repair.ToolTip=repairAll.ToolTip="Предварительный расчёт исправления сегментов короче 0,01 мм с подтверждением.";
            var actions=new Grid();actions.ColumnDefinitions.Add(new ColumnDefinition());actions.ColumnDefinitions.Add(new ColumnDefinition());top.Children.Add(actions);
            technicalLayers=CellButton(actions,0,"Технические слои…",()=>StartOnCorelThread(ShowTechnicalLayers));
            technicalLayers.ToolTip="Список технических слоёв текущей страницы: показать объект или метку и перейти на слой.";
            undoRepair=CellButton(actions,1,"Вернуть нулевые",()=>StartOnCorelThread(RestoreZeroRepair));undoRepair.IsEnabled=false;
            undoRepair.ToolTip="Восстановить последнее отделение нулевых участков. Другие изменения не отменяются; DXF нужно экспортировать заново.";
            status=new TextBlock {Text="Готово. Откройте чертёж в CorelDRAW.",TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,10,0,8)};top.Children.Add(status);
            summary=new TextBlock {Text="",TextWrapping=TextWrapping.Wrap};top.Children.Add(summary);
            var results=new Grid();Grid.SetRow(results,1);root.Children.Add(results);
            issueRow=new RowDefinition {Height=new GridLength(0)};results.RowDefinitions.Add(issueRow);

            issueList=new ListBox {Margin=new Thickness(0,6,0,0),Visibility=Visibility.Collapsed,Background=new SolidColorBrush(Color.FromRgb(27,34,40)),Foreground=Brushes.White,BorderBrush=Brushes.SlateGray,FontSize=13};results.Children.Add(issueList);
            ScrollViewer.SetHorizontalScrollBarVisibility(issueList,ScrollBarVisibility.Disabled);
            ScrollViewer.SetVerticalScrollBarVisibility(issueList,ScrollBarVisibility.Auto);
            var issueStyle=new Style(typeof(ListBoxItem));
            issueStyle.Setters.Add(new Setter(Control.HorizontalContentAlignmentProperty,HorizontalAlignment.Stretch));
            issueStyle.Setters.Add(new Setter(Control.PaddingProperty,new Thickness(8)));
            issueStyle.Setters.Add(new Setter(Control.MarginProperty,new Thickness(0,0,0,4)));
            issueList.ItemContainerStyle=issueStyle;
            results.SizeChanged+=(s,e)=>{
                issueRow.MinHeight=issueList.Visibility==Visibility.Visible?Math.Min(80,results.ActualHeight):0;
                issueRow.MaxHeight=Math.Max(issueRow.MinHeight,results.ActualHeight);
            };
            issueList.SelectionChanged+=(s,e)=>{if(System.Windows.Input.Mouse.LeftButton!=System.Windows.Input.MouseButtonState.Pressed)TryFocusIssue();};
            issueList.PreviewMouseLeftButtonUp+=(s,e)=>{
                // A second click on the selected row does not raise SelectionChanged.
                var item=ItemsControl.ContainerFromElement(issueList,e.OriginalSource as DependencyObject) as ListBoxItem;
                if(item!=null&&item.IsSelected)TryFocusIssue();
            };
            issueSplitter=new GridSplitter {Height=8,HorizontalAlignment=HorizontalAlignment.Stretch,VerticalAlignment=VerticalAlignment.Center,ResizeDirection=GridResizeDirection.Rows,ResizeBehavior=GridResizeBehavior.PreviousAndNext,Background=Brushes.SlateGray,Visibility=Visibility.Collapsed,ToolTip="Потяните вверх или вниз, чтобы изменить высоту списка ошибок"};
            issueSplitter.DragCompleted+=(s,e)=>{if(issueRow.ActualHeight>0)issueAreaHeight=issueRow.ActualHeight;};
            log=new TextBox {IsReadOnly=true,TextWrapping=TextWrapping.Wrap,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Background=new SolidColorBrush(Color.FromRgb(27,34,40)),Foreground=Brushes.White,Margin=new Thickness(0,6,0,0)};
            // Internal journal buffer; displayed in the operation window, not the docker.
            var bottom=new StackPanel();root.RowDefinitions.Add(new RowDefinition {Height=GridLength.Auto});Grid.SetRow(bottom,2);root.Children.Add(bottom);
            mail=new Button {IsEnabled=false}; // Internal report state; no journal toolbar in the docker.
            updates=Button(bottom,"Обновить плагин",UpdateAction);updates.Visibility=Visibility.Collapsed;
            updates.Background=new SolidColorBrush(Color.FromRgb(0,140,200));updates.Foreground=Brushes.White;updates.BorderBrush=Brushes.LightSkyBlue;updates.FontWeight=FontWeights.Bold;updates.Padding=new Thickness(10,10,10,10);updates.HorizontalAlignment=HorizontalAlignment.Stretch;
            updateStatus=new TextBlock {Text="Канал обновлений: бета",TextWrapping=TextWrapping.Wrap,FontSize=11};bottom.Children.Add(updateStatus);
            Content=root;
            Directory.CreateDirectory(Home);
            File.AppendAllText(Path.Combine(Home,"panel.log"),DateTime.UtcNow.ToString("o")+" PID="+Process.GetCurrentProcess().Id+" direct_host="+(application!=null)+Environment.NewLine);
            updateTimer=new DispatcherTimer(DispatcherPriority.Normal) {Interval=TimeSpan.FromHours(6)};updateTimer.Tick+=(s,e)=>CheckUpdates(false);
            Loaded+=async(s,e)=>{updateTimer.Start();if(startedUpdateCheck)return;startedUpdateCheck=true;await Task.Delay(2500);if(IsLoaded)CheckUpdates(false);};
            Unloaded+=(s,e)=>updateTimer.Stop();
        }
        Window BuildHelpWindow() {
            var window=new Window {Title="CorelDXF — справка по слоям",Width=800,Height=730,MinWidth=480,MinHeight=360,Topmost=true,
                Background=new SolidColorBrush(Color.FromRgb(35,43,50)),Foreground=Brushes.White};
            var layout=new DockPanel {Margin=new Thickness(20)};window.Content=layout;
            var close=new Button {Content="Закрыть",Padding=new Thickness(20,6,20,6),HorizontalAlignment=HorizontalAlignment.Right,Margin=new Thickness(0,12,0,0)};
            close.Click+=(s,e)=>window.Close();DockPanel.SetDock(close,Dock.Bottom);layout.Children.Add(close);
            var body=new StackPanel();layout.Children.Add(new ScrollViewer {Content=body,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=ScrollBarVisibility.Disabled});
            body.Children.Add(new TextBlock {Text="Памятка для дизайнера",FontSize=23,FontWeight=FontWeights.Bold,Margin=new Thickness(0,0,0,12)});
            body.Children.Add(new TextBlock {Text="Непечатные и скрытые слои не попадают в DXF — даже если их объекты выделены.",TextWrapping=TextWrapping.Wrap,FontWeight=FontWeights.Bold,Foreground=Brushes.LightSkyBlue,Margin=new Thickness(0,0,0,14)});
            var table=new Grid();table.ColumnDefinitions.Add(new ColumnDefinition {Width=new GridLength(140)});table.ColumnDefinitions.Add(new ColumnDefinition());body.Children.Add(table);
            string[,] rows={
                {"Слой","Назначение"},
                {"INFO","Информационный текст и пояснения, без резки и гравировки."},
                {"#","Артикулы, номера, разметка — всё, что гравируется на глубину 0,1 мм."},
                {"CUT_OUT","Сквозной рез снаружи контура."},
                {"CUT_IN","Сквозной рез внутри контура."},
                {"CUT_ON","Рез по линии контура."},
                {"D / D4","Отверстия. D4: диаметр отверстия 4 мм."},
                {"B","Круглая фреза: паз под сгиб материала. Укажите нужный угол для расчёта диаметра фрезы по толщине материала."},
                {"P / P_2.5","Выборка. P_2.5: глубина 2,5 мм."},
                {"V / V_3","Гравировка. V_3: ширина 3 мм, не глубина."},
                {"BACK_…","Обратная сторона. Например, BACK_CUT_OUT."}
            };
            for(int r=0;r<rows.GetLength(0);r++) {
                table.RowDefinitions.Add(new RowDefinition {Height=GridLength.Auto});
                for(int c=0;c<2;c++) {
                    var cell=new Border {Padding=new Thickness(8),BorderBrush=Brushes.SlateGray,BorderThickness=new Thickness(0,0,0,1)};
                    cell.Child=new TextBlock {Text=rows[r,c],TextWrapping=TextWrapping.Wrap,FontWeight=r==0?FontWeights.Bold:FontWeights.Normal};
                    Grid.SetRow(cell,r);Grid.SetColumn(cell,c);table.Children.Add(cell);
                }
            }
            body.Children.Add(new TextBlock {Text="Цветовые слои для резки плёнки в DXF",FontSize=18,FontWeight=FontWeights.Bold,Margin=new Thickness(0,18,0,8)});
            body.Children.Add(new TextBlock {Text=
                "Правило для дизайнера: если в рисунке есть несколько цветов или используется цвет плёнки, контуры резки нужно распределить по слоям CUT_OUT_<индекс плёнки>. В имени указывается артикул выбранной плёнки.\n\n"+
                "Пример KOF 011:\nCUT_OUT_8500-009\nCUT_OUT_8500-323\nCUT_OUT_8500-528\nCUT_OUT_8500-020\n\n"+
                "Это пример из предоставленного чертежа. Для другой плёнки укажите её фактический артикул по каталогу.\n\n"+
                "Каждой плёнке соответствует отдельный слой.",TextWrapping=TextWrapping.Wrap,LineHeight=22});
            body.Children.Add(new TextBlock {Text="Имена слоёв — без пробелов, с разделителем «_»: CUT_OUT_8500-009. На картинке показаны исходные имена с пробелами.",TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,12,0,6)});
            using(var exampleStream=typeof(AlphaPanel).Assembly.GetManifestResourceStream("FilmLayersExample")) {
                if(exampleStream!=null) {
                    var bitmap=new System.Windows.Media.Imaging.BitmapImage();
                    bitmap.BeginInit();bitmap.CacheOption=System.Windows.Media.Imaging.BitmapCacheOption.OnLoad;
                    bitmap.StreamSource=exampleStream;bitmap.EndInit();bitmap.Freeze();
                    body.Children.Add(new Image {Source=bitmap,Stretch=Stretch.Uniform,Margin=new Thickness(0,12,0,6),ToolTip="Пример KOF-011: четыре плёнки и отдельные слои INFO и D4"});
                }
            }
            body.Children.Add(new TextBlock {Text="Правила экспорта",FontSize=18,FontWeight=FontWeights.Bold,Margin=new Thickness(0,18,0,8)});
            body.Children.Add(new TextBlock {Text=
                "• Текущая страница или выделенные объекты. Только видимые объекты на видимых печатных слоях. Тест и оптимизация используют тот же фильтр.\n"+
                "• Служебные слои _DXF_CHECK_*, _DXF_DUPLICATES*, _DXF_NEAR_DUP__* и _DXF_TRASH__*, _DXF_ZERO__*, _DXF_UNSUPPORTED__* исключаются всегда.\n"+
                "• Памятка описывает назначение слоёв. Инструменты и траектории автоматически не создаются.",TextWrapping=TextWrapping.Wrap,LineHeight=22});
            return window;
        }
        void ShowHelp() {
            if(helpWindow!=null){helpWindow.Activate();return;}
            helpWindow=BuildHelpWindow();var owner=Window.GetWindow(this);
            if(owner!=null)helpWindow.Owner=owner;
            else {
                // Corel hosts this WPF control in a native window. A WPF Owner
                // alone is insufficient: bind the modal dialog to Corel's HWND.
                IntPtr handle=Process.GetCurrentProcess().MainWindowHandle;
                if(handle!=IntPtr.Zero)new System.Windows.Interop.WindowInteropHelper(helpWindow).Owner=handle;
            }
            bool hasOwner=new System.Windows.Interop.WindowInteropHelper(helpWindow).Owner!=IntPtr.Zero;
            helpWindow.ShowInTaskbar=!hasOwner;
            helpWindow.WindowStartupLocation=hasOwner?WindowStartupLocation.CenterOwner:WindowStartupLocation.CenterScreen;
            try{helpWindow.ShowDialog();}finally{helpWindow=null;}
        }
        async Task RunUpdateWorker(string folder,bool stage) {
            int major=(int)app.VersionMajor;
            var start=new ProcessStartInfo(Worker,"\""+folder+"\" "+(stage?"--stage-update":"--check-update")+" --major "+major){UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=Path.GetDirectoryName(Worker)};
            using(var process=Process.Start(start)) {
                await Task.Run(()=>{if(!process.WaitForExit(90000)){process.Kill();throw new TimeoutException("Сервис обновлений не ответил вовремя.");}});
                if(process.ExitCode!=0){string file=Path.Combine(folder,"update-error.json");throw new IOException(File.Exists(file)?(string)json.Deserialize<Dictionary<string,object>>(File.ReadAllText(file))["message"]:"Проверка обновлений не завершена.");}
            }
        }
        async void CheckUpdates(bool manual) {
            if(checkingUpdates)return;checkingUpdates=true;updates.IsEnabled=false;
            try {
                updateStatus.Text="Проверка GitHub и папки beta…";
                updateJob=Path.Combine(Home,"updates",Guid.NewGuid().ToString("N"));Directory.CreateDirectory(updateJob);
                await RunUpdateWorker(updateJob,false);
                ShowUpdateInfo(json.Deserialize<Dictionary<string,object>>(File.ReadAllText(Path.Combine(updateJob,"update.json"))));
            }catch(Exception error){updateInfo=null;updates.Visibility=Visibility.Collapsed;updateStatus.Text=manual?error.Message:"Проверка обновлений временно недоступна";}
            finally{checkingUpdates=false;updates.IsEnabled=true;}
        }
        void ShowUpdateInfo(Dictionary<string,object> info) {
            updateInfo=info;bool available=Convert.ToBoolean(info["available"]);
            updates.Content="Обновить плагин · "+info["version"];updates.Visibility=available?Visibility.Visible:Visibility.Collapsed;
            updateStatus.Text=available?"Доступна бета "+info["version"]+". Установка начнётся после закрытия Corel.":"Установлена актуальная бета "+Version;
        }
        async void UpdateAction() {
            if(checkingUpdates)return;
            if(updateInfo==null||!Convert.ToBoolean(updateInfo["available"]))return;
            if(busy){updateStatus.Text="Дождитесь завершения текущей операции.";return;}
            checkingUpdates=true;updates.IsEnabled=false;
            try {
                updateStatus.Text="Скачивание и проверка установщика…";await RunUpdateWorker(updateJob,true);
                var staged=json.Deserialize<Dictionary<string,object>>(File.ReadAllText(Path.Combine(updateJob,"staged.json")));
                string path=Path.GetFullPath((string)staged["path"]);
                if(!path.StartsWith(Path.GetFullPath(updateJob)+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new IOException("Неверный путь установщика.");
                Process.Start(new ProcessStartInfo(path){UseShellExecute=true});
                updates.Visibility=Visibility.Collapsed;
                updateStatus.Text="Установщик запущен. Сохраните документы и закройте Corel; установка продолжится автоматически.";
            }catch(Exception error){updateStatus.Text="Обновление не установлено: "+error.Message;}
            finally{checkingUpdates=false;updates.IsEnabled=true;}
        }
        Grid ThreeColumns() {
            var row=new Grid();for(int i=0;i<3;i++)row.ColumnDefinitions.Add(new ColumnDefinition {Width=new GridLength(1,GridUnitType.Star)});return row;
        }
        Button CellButton(Grid row,int column,string caption,Action action) {
            var b=Button(row,caption,action);b.Padding=new Thickness(2,7,2,7);b.Margin=new Thickness(column==0?0:3,3,column==2?0:3,3);b.HorizontalAlignment=HorizontalAlignment.Stretch;Grid.SetColumn(b,column);return b;
        }
        Button Button(Panel parent,string caption,Action action) {
            var button=new Button {Content=caption,Padding=new Thickness(9,7,9,7),Margin=new Thickness(0,3,6,3)};
            button.Click+=(s,e)=>{try{action();}catch(Exception ex){Failure(ex);}};parent.Children.Add(button);return button;
        }
        void AddLog(string message){log.AppendText(message+Environment.NewLine);log.ScrollToEnd();if(job!=null)File.WriteAllText(Path.Combine(job,"panel-journal.txt"),log.Text);}
        void TracePhase(string phase){
            if(job==null)return;
            File.AppendAllText(Path.Combine(job,"panel-trace.jsonl"),json.Serialize(new Dictionary<string,object>{{"utc",DateTime.UtcNow.ToString("o")},{"phase",phase},{"thread",Thread.CurrentThread.ManagedThreadId},{"ui",Dispatcher.CheckAccess()},{"context",SynchronizationContext.Current==null?"null":SynchronizationContext.Current.GetType().FullName}})+Environment.NewLine);
        }
        void VerifyCorelThread(string phase){TracePhase(phase);Dispatcher.VerifyAccess();}
        static string ReadSharedText(string path){
            using(var stream=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
            using(var reader=new StreamReader(stream))return reader.ReadToEnd();
        }
        void StartOnCorelThread(Action action){
            if(!Dispatcher.CheckAccess()){Dispatcher.BeginInvoke(new Action(()=>StartOnCorelThread(action)));return;}
            // A native dock callback need not install WPF's synchronization
            // context. Every continuation that accesses Corel must return here.
            var previous=SynchronizationContext.Current;
            SynchronizationContext.SetSynchronizationContext(new DispatcherSynchronizationContext(Dispatcher));
            try{action();}finally{SynchronizationContext.SetSynchronizationContext(previous);}
        }
        void CopyLog() {
            string text="CorelDXF Beta "+Version+Environment.NewLine+status.Text+Environment.NewLine+summary.Text+Environment.NewLine+Environment.NewLine+log.Text;
            if(job!=null)foreach(string filename in new string[]{"error.txt","panel-error.txt"}) {
                string file=Path.Combine(job,filename);
                if(File.Exists(file)){string details=File.ReadAllText(file);if(!text.Contains(details))text+=Environment.NewLine+details;}
            }
            Clipboard.SetText(text);AddLog("Журнал скопирован в буфер обмена.");
        }
        void Busy(bool value){busy=value;export.IsEnabled=check.IsEnabled=preview.IsEnabled=selected.IsEnabled=optimized.IsEnabled=clearMarks.IsEnabled=cuttingProfile.IsEnabled=separateTrash.IsEnabled=separateNear.IsEnabled=repair.IsEnabled=repairAll.IsEnabled=joinEnabled.IsEnabled=routeEnabled.IsEnabled=joinTolerance.IsEnabled=!value;issueList.IsEnabled=!value;cancel.IsEnabled=value;technicalLayers.IsEnabled=!value;undoRepair.IsEnabled=!value&&zeroRestore.Count>0;}
        void Failure(Exception error) {
            if(error is UserActionRequiredException) {
                Busy(false);status.Text=error.Message;mail.IsEnabled=false;
                if(job!=null)File.WriteAllText(Path.Combine(job,"panel-note.txt"),error.Message);
                return;
            }
            Busy(false);status.Text="Операция не завершена: "+error.Message;
            if(error is IOException)status.Text+="\nПроверьте доступ к папке и закройте файл DXF в другой программе, затем повторите операцию.";
            else if(error is COMException)status.Text+="\nСохраните нужные документы и перезапустите CorelDRAW. Подробности сохранены для диагностики.";
            else status.Text+="\nЗапустите «Тест», чтобы проверить проблемные участки. Если операция снова не завершается, подробности можно отправить кнопкой «Отправить».";
            mail.IsEnabled=true;
            if(job==null){job=Path.Combine(Home,"jobs",Guid.NewGuid().ToString("N"));Directory.CreateDirectory(job);}
            File.WriteAllText(Path.Combine(job,"panel-error.txt"),error.ToString());
        }
        bool IsTechnical(string layer){string n=layer.Trim().ToUpperInvariant();return n.StartsWith("_DXF_ZERO__")||n.StartsWith("_DXF_CHECK_")||n.StartsWith("_DXF_DUPLICATES")||n.StartsWith("_DXF_TRASH__")||n.StartsWith("_DXF_NEAR_DUP__")||n.StartsWith("_DXF_UNSUPPORTED__");}
        void SetIssueVisibility(bool visible) {
            if(!visible&&issueRow.ActualHeight>0)issueAreaHeight=issueRow.ActualHeight;
            issueRow.MinHeight=visible?Math.Min(80,issueRow.MaxHeight):0;
            issueRow.Height=visible?new GridLength(1,GridUnitType.Star):new GridLength(0);
            issueList.Visibility=visible?Visibility.Visible:Visibility.Collapsed;
        }
        void AddIssueItem(int number,string kind,string layer,double x,double y) {
            var card=new StackPanel();
            card.Children.Add(new TextBlock {Text=number+". "+IssueName(kind),FontWeight=FontWeights.Bold,TextWrapping=TextWrapping.Wrap});
            card.Children.Add(new TextBlock {Text="Слой: "+layer,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,4,0,2)});
            card.Children.Add(new TextBlock {Text="X="+x.ToString("0.###")+" мм   Y="+y.ToString("0.###")+" мм",TextWrapping=TextWrapping.Wrap});
            card.ToolTip="Нажмите, чтобы приблизить место ошибки в CorelDRAW";issueList.Items.Add(card);
        }
        bool IncludeLayer(dynamic layer){return (bool)layer.Visible&&(bool)layer.Printable&&!IsTechnical((string)layer.Name);}
        void DescribeFilteredShape(dynamic shape,SortedDictionary<string,string> layers,ref int hidden,ref int technical) {
            dynamic layer=shape.Layer;string name=(string)layer.Name;
            if(IsTechnical(name)){technical++;return;}
            if(!(bool)layer.Visible){layers[name]="слой скрыт";return;}
            if(!(bool)layer.Printable){layers[name]="выключена печать";return;}
            if(!(bool)shape.Visible){hidden++;return;}
            if((int)shape.Type==7)foreach(dynamic child in shape.Shapes)DescribeFilteredShape(child,layers,ref hidden,ref technical);
        }
        string EmptyCaptureMessage(List<object> roots) {
            if(roots.Count==0)return "На текущей странице нет объектов для обработки. Откройте нужную страницу и повторите операцию.";
            var layers=new SortedDictionary<string,string>();int hidden=0,technical=0;
            foreach(dynamic shape in roots)DescribeFilteredShape(shape,layers,ref hidden,ref technical);
            var lines=new List<string>{"Нет доступных контуров для обработки."};
            bool printing=false,visibility=false;int shown=0;
            foreach(var item in layers) {
                if(shown++<6)lines.Add("Слой «"+item.Key+"»: "+item.Value+".");
                printing|=item.Value=="выключена печать";visibility|=item.Value=="слой скрыт";
            }
            if(layers.Count>6)lines.Add("Также пропущено слоёв: "+(layers.Count-6)+".");
            if(printing)lines.Add("В панели «Объекты» включите значок принтера у нужного режущего слоя и повторите операцию. INFO можно оставить непечатным.");
            if(visibility)lines.Add("В панели «Объекты» покажите нужный слой и повторите операцию.");
            if(hidden>0)lines.Add("Скрытых объектов: "+hidden+". Покажите нужные объекты и повторите операцию.");
            if(technical>0)lines.Add("Служебные слои _DXF_* пропускаются. Выберите исходные объекты на рабочих слоях.");
            if(excludedObjects.Count>0) {
                var reasons=new SortedSet<string>();foreach(Dictionary<string,object> item in excludedObjects)reasons.Add((string)item["reason"]);
                foreach(string reason in reasons)lines.Add("Пропущено: "+reason+".");
                lines.Add("Для DXF нужны векторные контуры или текст. Если нужны контуры картинки, сначала подготовьте их вручную.");
            }
            if(layers.Count==0&&hidden==0&&technical==0&&excludedObjects.Count==0)lines.Add("В доступных объектах нет векторной геометрии. Проверьте выбранные объекты и их содержимое.");
            return String.Join(Environment.NewLine,lines.ToArray());
        }
        double Number(dynamic value){double d=Convert.ToDouble(value,CultureInfo.InvariantCulture);if(double.IsNaN(d)||double.IsInfinity(d))throw new InvalidDataException("Некорректные координаты контура.");return d;}
        List<object> Decode(dynamic part,double scale) {
            var result=new List<object>();
            foreach(dynamic segment in part.Segments) {
                dynamic first=segment.StartNode,last=segment.EndNode;
                var a=new double[]{Number(first.PositionX)*scale,Number(first.PositionY)*scale};
                var b=new double[]{Number(last.PositionX)*scale,Number(last.PositionY)*scale};
                int type=(int)segment.Type;
                if(type==0)result.Add(new object[]{"L",new double[][]{a,a,b,b}});
                else if(type==1){
                    double x1,y1,x2,y2;
                    segment.GetStartingControlPointPosition(out x1,out y1);
                    segment.GetEndingControlPointPosition(out x2,out y2);
                    result.Add(new object[]{"B",new double[][]{a,new double[]{x1*scale,y1*scale},new double[]{x2*scale,y2*scale},b}});
                }else throw new InvalidDataException("Неизвестный тип сегмента Corel: "+type);
            }
            return result;
        }
        int[] Rgb(dynamic color) {
            dynamic copy=color.GetCopy();copy.ConvertToRGB();return new int[]{(int)copy.RGBRed,(int)copy.RGBGreen,(int)copy.RGBBlue};
        }
        async Task ReadShape(dynamic shape,string layer,int[] rgb,double scale,bool overrideColor,int[] textColor=null) {
            int start=contours.Count;
            try{
                if(!(bool)shape.Visible||!IncludeLayer(shape.Layer))return;
                string reason=ExclusionReason(shape);if(reason!=null){if((int)shape.Type==5)skippedBitmaps++;RecordExclusion(shape,reason);return;}
                await ReadSupportedShape(shape,layer,rgb,scale,overrideColor,textColor);
            }catch(OperationCanceledException){throw;}
            catch(Exception error){
                if(!(error is COMException)&&!(error is InvalidDataException)&&!(error is ArgumentException))throw;
                contours.RemoveRange(start,contours.Count-start);RecordExclusion(shape,"Не удалось получить полную геометрию: "+error.Message);
            }
        }
        async Task ReadSupportedShape(dynamic shape,string layer,int[] rgb,double scale,bool overrideColor,int[] textColor=null) {
            if(cancelled)throw new OperationCanceledException("Чтение отменено.");
            if(!(bool)shape.Visible)return;
            int type=(int)shape.Type;
            if(type==9)return;
            if(type==7){foreach(dynamic child in shape.Shapes)await ReadShape(child,(string)child.Layer.Name,Rgb(child.Layer.Color),scale,(bool)child.Layer.OverrideColor,textColor);return;}
            if(type==5) {
                skippedBitmaps++;return;
            }
            if(type==23){
                if(scratch==null)throw new InvalidDataException("Нет рабочей копии символа.");
                dynamic parts=shape.Symbol.RevertToShapes();convertedShapes++;
                foreach(dynamic child in parts)await ReadShape(child,layer,rgb,scale,overrideColor,textColor);return;
            }
            if(type==10||type==11||type==13||type==14||type==15||type==16||type==18||type==22){
                if(scratch==null)throw new InvalidDataException("Нет рабочей копии эффекта.");
                shape.ConvertToCurves();if((int)shape.Type==type)shape.Separate();
                if((int)shape.Type==type)throw new InvalidDataException("Эффект не преобразован в поддерживаемые кривые.");
                convertedShapes++;await ReadShape(shape,layer,rgb,scale,overrideColor,textColor);return;
            }
            if(type==6){
                int[] glyphColor=(int)shape.Fill.Type==1?Rgb(shape.Fill.UniformColor):rgb;
                if(scratch==null)throw new InvalidDataException("Для точных контуров текста сохраните CDR и повторите операцию. Слой: "+layer);
                shape.ConvertToCurves();textCount++;await ReadShape(shape,layer,rgb,scale,overrideColor,glyphColor);return;
            }
            // A curve may retain a nonzero outline width with an unassigned
            // (No Color) color. Its cutting geometry is still valid. As with
            // no outline, use the layer color without reading RGB components.
            int[] stroke=textColor??((int)shape.Outline.Type!=0&&(int)shape.Outline.Color.Type!=0?Rgb(shape.Outline.Color):rgb);
            int id=(int)shape.StaticID;
            dynamic curve=null;
            try{curve=shape.DisplayCurve;}catch(COMException){if(scratch==null)throw;}
            if(curve==null||(int)curve.SubPaths.Count==0){
                if(scratch==null)throw new InvalidDataException("Пустая геометрия объекта.");
                shape.ConvertToCurves();curve=shape.DisplayCurve;
                if(curve==null||(int)curve.SubPaths.Count==0)throw new InvalidDataException("Преобразование не вернуло контуров.");
                convertedShapes++;
            }
            if(type==6&&(curve==null||(int)curve.SubPaths.Count==0))throw new InvalidDataException("CorelDRAW не вернул контуры текста. Слой: "+layer);
            foreach(dynamic part in curve.SubPaths){
                int count=(int)part.Segments.Count;if(count==0)continue;
                bool closed=(bool)part.Closed;
                var segments=Decode(part,scale);
                contours.Add(new Dictionary<string,object>{{"id",id},{"layer",layer},{"rgb",stroke},{"layer_rgb",rgb},{"layer_override_color",overrideColor},{"closed",closed},{"join_style",stroke[0]+","+stroke[1]+","+stroke[2]+"/"+Convert.ToString(shape.Outline.Width,CultureInfo.InvariantCulture)},{"repairable",type==3&&!(bool)shape.Locked&&(bool)shape.Layer.Editable},{"segments",segments}});
            }
            readShapes++;
            if(!captureFromDisk&&readShapes%30==0){status.Text="Чтение объектов: "+readShapes;await Dispatcher.Yield(DispatcherPriority.Normal);if(cancelled)throw new OperationCanceledException("Чтение отменено.");}
        }
        void SelectedShapes(dynamic shape,HashSet<int> ids,List<object> output) {
            if(ids.Contains((int)shape.StaticID)){output.Add(shape);return;}
            if((int)shape.Type==7)foreach(dynamic child in shape.Shapes)SelectedShapes(child,ids,output);
        }
        bool UnsupportedType(int type){return type!=1&&type!=2&&type!=3&&type!=5&&type!=6&&type!=7&&type!=9;}
        void FindUnsupported(dynamic shape,List<object> found){
            if(!(bool)shape.Visible)return;
            dynamic layer=shape.Layer;string name=((string)layer.Name).Trim();
            if(!IncludeLayer(layer)||String.Equals(name,"INFO",StringComparison.OrdinalIgnoreCase)||name=="#")return;
            if((int)shape.Type==7){foreach(dynamic child in shape.Shapes)FindUnsupported(child,found);return;}
            if(UnsupportedType((int)shape.Type))found.Add(shape);
        }
        void DrawUnsupportedMarker(dynamic target,Dictionary<string,object> record,int number,double scale){
            // Layer override highlights the original object without changing its own style.
            target.Color.RGBAssign(255,0,180);target.OverrideColor=true;
            double x=Number(record["left"]),y=Number(record["bottom"]),w=Number(record["width"]),h=Number(record["height"]);
            double cx=x+w/2,cy=y+h/2,r=2/scale,lx=cx+7/scale,ly=cy+7/scale;
            dynamic circle=target.CreateEllipse2(cx,cy,r,r);
            circle.Name="DXF_UNSUPPORTED_MARKER_V2";circle.Fill.ApplyNoFill();circle.Outline.Width=.2/scale;circle.Outline.Color.RGBAssign(255,0,180);
            dynamic leader=target.CreateLineSegment(lx,ly,cx,cy);
            leader.Name="DXF_UNSUPPORTED_MARKER_V2";leader.Outline.Width=.2/scale;leader.Outline.Color.RGBAssign(255,0,180);
            dynamic arrow1=target.CreateLineSegment(cx,cy,cx+1.5/scale,cy+.4/scale);
            arrow1.Name="DXF_UNSUPPORTED_MARKER_V2";arrow1.Outline.Width=.2/scale;arrow1.Outline.Color.RGBAssign(255,0,180);
            dynamic arrow2=target.CreateLineSegment(cx,cy,cx+.4/scale,cy+1.5/scale);
            arrow2.Name="DXF_UNSUPPORTED_MARKER_V2";arrow2.Outline.Width=.2/scale;arrow2.Outline.Color.RGBAssign(255,0,180);
            try{
                dynamic label=target.CreateArtisticText(lx,ly,number.ToString(),0,0,"Arial",9.0f);
                label.Name="DXF_UNSUPPORTED_MARKER_V2";TracePhase("marks.label.fill");label.Fill.ApplyUniformFill(app.CreateRGBColor(255,0,180));
            }catch(COMException error){AddLog("Номер указателя недоступен: "+error.Message+". Указатель сохранён.");}
        }
        void RefreshUnsupportedMarkers(dynamic doc,double scale){
            var targets=new List<object>();
            foreach(dynamic layer in doc.ActivePage.Layers)if(((string)layer.Name).StartsWith("_DXF_UNSUPPORTED__")){
                foreach(dynamic shape in layer.Shapes)if((string)shape.Name=="DXF_UNSUPPORTED_MARKER_V1"){targets.Add(layer);break;}
            }
            if(targets.Count==0)return;
            bool events=(bool)app.EventsEnabled,changed=false,begun=false;app.EventsEnabled=false;
            try{
                doc.BeginCommandGroup("Обновить указатели неподдерживаемых объектов CorelDXF");begun=true;int number=0;
                foreach(dynamic layer in targets){
                    var markers=new List<object>();var records=new List<Dictionary<string,object>>();
                    foreach(dynamic shape in layer.Shapes){
                        if((string)shape.Name=="DXF_UNSUPPORTED_MARKER_V1")markers.Add(shape);
                        else if(UnsupportedType((int)shape.Type))records.Add(new Dictionary<string,object>{{"id",(int)shape.StaticID},{"type",(int)shape.Type},{"left",Number(shape.LeftX)},{"bottom",Number(shape.BottomY)},{"width",Number(shape.SizeWidth)},{"height",Number(shape.SizeHeight)}});
                    }
                    if(records.Count==0)continue;
                    foreach(dynamic marker in markers){marker.Delete();changed=true;}
                    foreach(var record in records){changed=true;DrawUnsupportedMarker(layer,record,++number,scale);}
                }
                doc.EndCommandGroup();begun=false;
            }catch{if(begun)doc.EndCommandGroup();if(changed)doc.Undo();throw;}
            finally{app.EventsEnabled=events;}
        }
        List<Dictionary<string,object>> MoveUnsupported(dynamic doc,List<object> shapes,double scale){
            var records=new List<Dictionary<string,object>>();
            if(shapes.Count==0)return records;
            foreach(dynamic shape in shapes){
                if((bool)shape.Locked||!(bool)shape.Layer.Editable)throw new InvalidOperationException("Неподдерживаемый объект или его слой заблокирован. Разблокируйте его для переноса на технический слой.");
                records.Add(new Dictionary<string,object>{{"id",(int)shape.StaticID},{"type",(int)shape.Type},{"layer",(string)shape.Layer.Name},{"left",Number(shape.LeftX)},{"bottom",Number(shape.BottomY)},{"width",Number(shape.SizeWidth)},{"height",Number(shape.SizeHeight)}});
            }
            bool events=(bool)app.EventsEnabled,changed=false,ended=false,begun=false;
            app.EventsEnabled=false;
            try{
                doc.BeginCommandGroup("Изолировать неподдерживаемые объекты CorelDXF");begun=true;
                for(int i=0;i<shapes.Count;i++){
                    dynamic shape=shapes[i];var record=records[i];
                    string name="_DXF_UNSUPPORTED__"+record["layer"]+"__ID"+record["id"]+"__"+Guid.NewGuid().ToString("N").Substring(0,8);
                    dynamic target=doc.ActivePage.CreateLayer(name);changed=true;target.Printable=false;
                    shape.MoveToLayer(target);
                    if(Math.Abs(Number(shape.LeftX)-Number(record["left"]))*scale>0.000001||Math.Abs(Number(shape.BottomY)-Number(record["bottom"]))*scale>0.000001||Math.Abs(Number(shape.SizeWidth)-Number(record["width"]))*scale>0.000001||Math.Abs(Number(shape.SizeHeight)-Number(record["height"]))*scale>0.000001)
                        throw new InvalidDataException("При переносе изменилось положение объекта. Перенос отменён.");
                    DrawUnsupportedMarker(target,record,i+1,scale);
                    record["technical_layer"]=name;record["point"]=new double[]{(Number(record["left"])+Number(record["width"])/2)*scale,(Number(record["bottom"])+Number(record["height"])/2)*scale};
                }
                doc.EndCommandGroup();ended=true;
            }catch{
                if(begun&&!ended)doc.EndCommandGroup();
                if(changed)doc.Undo();throw;
            }finally{app.EventsEnabled=events;}
            return records;
        }
        void RestoreSourceSelection(dynamic doc,HashSet<int> ids){
            var refs=new Dictionary<int,object>();FindShapes(doc.ActivePage.Shapes,refs);
            dynamic range=app.CreateShapeRange();int count=0;
            foreach(int id in ids)if(refs.ContainsKey(id)){
                dynamic shape=refs[id];
                if(IncludeLayer(shape.Layer)){range.Add(shape);count++;}
            }
            doc.ClearSelection();if(count>0)range.CreateSelection();
        }
        bool KnownCustom(dynamic shape){
            try {dynamic spline=shape.BSpline;if(spline!=null&&(int)spline.ControlPoints.Count>0)return true;}catch{}
            try {string id=((string)shape.Custom.TypeID).Replace("-","").Replace(" ","").ToLowerInvariant();return id.Contains("bspline");}catch{return false;}
        }
        string ExclusionReason(dynamic shape){
            int type=(int)shape.Type;
            if(type==5)return "Растровое изображение";
            if(type==9)return "Направляющая";
            if(type==12)return "OLE-объект";
            if(shape.PowerClip!=null)return "PowerClip целиком, включая содержимое";
            if(type==21&&!KnownCustom(shape))return "Неизвестный пользовательский объект";
            if(type==0||type==8||type==17||type==20||type==24||type==25||type==27)return "Тип без поддерживаемой режущей геометрии: "+type;
            return null;
        }
        void RecordExclusion(dynamic shape,string reason){
            int id=0,type=0;string layer="?";try{id=(int)shape.StaticID;type=(int)shape.Type;layer=(string)shape.Layer.Name;}catch{}
            string custom="";if(type==21)try{custom=(string)shape.Custom.TypeID;}catch(Exception error){custom=error.GetType().Name+": "+error.Message;}
            excludedObjects.Add(new Dictionary<string,object>{{"id",id},{"type",type},{"layer",layer},{"reason",reason},{"custom_type",custom}});
        }
        bool NeedsTextCopy(dynamic shape){
            try{
                if(!(bool)shape.Visible||!IncludeLayer(shape.Layer)||ExclusionReason(shape)!=null)return false;
                int type=(int)shape.Type;
                if(type==7){foreach(dynamic child in shape.Shapes)if(NeedsTextCopy(child))return true;return false;}
                if(type==1||type==2||type==3)return false;
                if(type==6||type==23||type==10||type==11||type==13||type==14||type==15||type==16||type==18||type==22)return true;
                // Read the exact display curve first; conversion is a fallback.
                try{dynamic curve=shape.DisplayCurve;return curve==null||(int)curve.SubPaths.Count==0;}catch(COMException){return true;}
            }catch(COMException){return false;}
        }
        double JoinTolerance(){
            double value;if(!Double.TryParse(joinTolerance.Text.Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out value)||Double.IsNaN(value)||Double.IsInfinity(value)||value<.001||value>1)
                throw new InvalidDataException("Допуск соединения: от 0,001 до 1 мм.");
            return value;
        }
        void OpenCaptureCopy(dynamic doc,int page,string source) {
            if(!(bool)doc.Dirty&&!String.IsNullOrWhiteSpace(source)&&File.Exists(source)) {
                // Reopen an independent disk copy of a clean saved drawing.
                // Never enter Corel's in-memory Duplicate/Close path here.
                string diskCopy=Path.Combine(job??Home,"capture-"+Guid.NewGuid().ToString("N")+".cdr");
                File.Copy(source,diskCopy);TracePhase("capture.disk.open");
                scratch=app.OpenDocument(diskCopy,0);captureFromDisk=true;
                scratch.Pages[page].Activate();
                ValidateCopyIds(doc.Pages[page].Shapes,scratch.Pages[page].Shapes);
                TracePhase("capture.disk.ready");
            }else{
                // Unsaved edits must come from the live document, never from
                // an older disk version. Original objects remain untouched.
                TracePhase("capture.duplicate.begin");scratch=doc.Duplicate();
                TracePhase("capture.duplicate.activate");scratch.Pages[page].Activate();
                TracePhase("capture.duplicate.ready");
            }
        }
        async Task<Dictionary<string,object>> Capture(string mode) {
            VerifyCorelThread("capture.begin");
            if(app==null)throw new InvalidOperationException("Нет подключения к окну CorelDRAW.");
            if((int)app.Documents.Count==0)throw new InvalidOperationException("Откройте чертёж CorelDRAW.");
            double joinBudget=JoinTolerance();
            Directory.CreateDirectory(Home);
            File.WriteAllText(Path.Combine(Home,"cutting-settings.json"),json.Serialize(new Dictionary<string,object>{{"profile",cuttingProfile.SelectedIndex},{"join_enabled",joinEnabled.IsChecked==true},{"join_tolerance",joinBudget},{"route_enabled",routeEnabled.IsChecked==true},{"film_layers",false},{"separate_trash",separateTrash.IsChecked==true},{"separate_near",separateNear.IsChecked==true},{"optimize",optimized.IsChecked==true}}));
            dynamic doc=app.ActiveDocument;int page=(int)doc.ActivePage.Index;
            string source=(string)doc.FullFileName;
            if(mode=="export"&&String.IsNullOrWhiteSpace(source))throw new UserActionRequiredException("Сначала сохраните CDR с нужным именем, затем повторите экспорт. DXF будет создан рядом с ним.");
            foreach(dynamic master in doc.MasterPage.Layers){if(!IncludeLayer(master))continue;foreach(dynamic shape in master.Shapes)if((bool)shape.Visible&&(int)shape.Type!=9)throw new InvalidDataException("Объекты мастер-страницы пока не поддерживаются.");}
            double scale=Number(app.ConvertUnits(1,doc.Unit,3));serial=textCount=readShapes=skippedBitmaps=convertedShapes=0;excludedObjects=new List<object>();contours=new List<object>();scratch=null;captureFromDisk=false;
            checkedDocument=doc;checkedPage=page;checkedScale=scale;
            TraceCaptureState(doc,page,"begin");
            var selectedIds=new HashSet<int>();
            if(selected.IsChecked==true)foreach(dynamic shape in app.ActiveSelectionRange)selectedIds.Add((int)shape.StaticID);
            if(selected.IsChecked==true&&selectedIds.Count==0)throw new UserActionRequiredException("Ничего не выделено.\nВыделите нужные объекты или снимите флажок «Только выделенные объекты», чтобы обработать всю страницу.");
            bool needsCopy=false;
            var sourceRoots=new List<object>();
            foreach(dynamic shape in doc.ActivePage.Shapes){
                if(selected.IsChecked==true)SelectedShapes(shape,selectedIds,sourceRoots);else sourceRoots.Add(shape);
            }
            foreach(dynamic shape in sourceRoots)if(NeedsTextCopy(shape)){needsCopy=true;break;}
            TracePhase(needsCopy?"capture.plan.text_copy":"capture.plan.readonly");
            bool previousEvents=(bool)app.EventsEnabled;bool copiedCapture=false;Exception captureError=null;app.EventsEnabled=false;
            try {
                if(needsCopy){
                try{
                    OpenCaptureCopy(doc,page,source);
                } catch(Exception error){
                    if(!(error is COMException)&&!(error is IOException)&&!(error is InvalidDataException)&&!(error is ArgumentException))throw;
                    TracePhase("capture.copy.failed");
                    CloseCaptureCopy(doc);
                    captureFromDisk=false;
                    AddLog("Не удалось подготовить безопасную копию: "+error.Message);
                }
                }
                if(needsCopy&&scratch==null)throw new InvalidDataException("CorelDRAW не создал рабочую копию для преобразования объектов. Сохраните CDR и повторите операцию. Неполный результат не экспортируется.");
                if(scratch!=null)await RestoreCaptureSource(scratch,page);
                dynamic captureDocument=scratch??doc;
                if(scratch==null){
                    TracePhase("capture.source.readonly");
                    if(!SameDocument((object)app.ActiveDocument,(object)doc)||(int)doc.ActivePage.Index!=page)
                        throw new InvalidOperationException("Активная страница изменилась при создании копии. Вернитесь на исходную страницу и повторите операцию.");
                }
                double captureScale=Number(app.ConvertUnits(1,captureDocument.Unit,3));
                infoOmitted=false;
                var sources=new List<object>();
                foreach(dynamic shape in captureDocument.ActivePage.Shapes) {
                    if(selected.IsChecked==true)SelectedShapes(shape,selectedIds,sources);else sources.Add(shape);
                }
                foreach(dynamic shape in sources){
                    dynamic layer=shape.Layer;string name=(string)layer.Name;
                    if(!IncludeLayer(layer))continue;
                    int[] rgb=Rgb(layer.Color);
                    if(infoOmitted&&String.Equals(name.Trim(),"INFO",StringComparison.OrdinalIgnoreCase))continue;
                    try{await ReadShape(shape,name,rgb,captureScale,(bool)layer.OverrideColor);}
                    catch(Exception readError){
                        if(scratch!=null||!String.Equals(name.Trim(),"INFO",StringComparison.OrdinalIgnoreCase)||(!(readError is COMException)&&!(readError is InvalidDataException)&&!(readError is ArgumentException)))throw;
                        TracePhase("capture.info.read.failed");
                        infoOmitted=true;
                        contours.RemoveAll(c=>String.Equals(((string)((Dictionary<string,object>)c)["layer"]).Trim(),"INFO",StringComparison.OrdinalIgnoreCase));
                        AddLog("CorelDRAW не прочитал INFO: "+readError.Message);
                    }
                }
            } catch(Exception error){captureError=error;}
            finally {
                copiedCapture=scratch!=null;
                try{CloseCaptureCopy(doc);}
                finally{app.EventsEnabled=previousEvents;}
            }
            if(copiedCapture)await RestoreCaptureSource(doc,page);
            if(captureError!=null)System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(captureError).Throw();
            TraceCaptureState(doc,page,"after_read");
            if(!SameDocument((object)app.ActiveDocument,(object)doc)||(int)doc.ActivePage.Index!=page)throw new InvalidOperationException("Документ или страница изменились во время чтения. Повторите операцию.");
            if(infoOmitted){
                AddLog("Слой INFO пропущен: CorelDRAW не смог подготовить временную копию. Режущие слои прочитаны полностью.");
                if(mode=="export"){
                    // This omission belongs to the single final review, after
                    // the complete cutting geometry has been validated.
                    excludedObjects.Add(new Dictionary<string,object>{{"id",0},{"layer","INFO"},{"reason","INFO исключён: CorelDRAW не смог подготовить временную копию этого слоя"}});
                    acceptInfoOmission=true;
                }
            }
            File.WriteAllText(Path.Combine(job,"excluded-objects.json"),json.Serialize(excludedObjects));
            foreach(Dictionary<string,object> item in excludedObjects)AddLog("Исключён ID "+item["id"]+" · "+item["layer"]+": "+item["reason"]);
            if(skippedBitmaps>0)AddLog("Пропущено растровых изображений: "+skippedBitmaps+". Картинки не включаются в DXF; векторы и текст обрабатываются.");
            if(contours.Count==0)throw new UserActionRequiredException(EmptyCaptureMessage(sourceRoots));
            return new Dictionary<string,object>{{"schema",1},{"product","CorelDXFAlpha"},{"channel","beta"},{"version",Version},{"units","mm"},{"mode",mode},{"source",source},{"page",page},{"scope",selected.IsChecked==true?"selection":"page"},{"cutting_profile",new string[]{"plotter","laser","milling"}[cuttingProfile.SelectedIndex]},{"film_layers",false},{"separate_trash",separateTrash.IsChecked==true},{"separate_near_duplicates",separateNear.IsChecked==true},{"prepare_cutting",true},{"require_export_review",true},{"join_enabled",joinEnabled.IsChecked==true},{"join_tolerance_mm",joinBudget},{"route_enabled",routeEnabled.IsChecked==true},{"excluded_objects",excludedObjects},{"converted_objects",convertedShapes},{"optimize",optimized.IsChecked==true},{"host_pid",Process.GetCurrentProcess().Id},{"corel_version",(string)app.Version},{"text_objects_outlined",textCount},{"target",String.IsNullOrEmpty(source)?"":Path.Combine(Path.GetDirectoryName(source),Path.GetFileNameWithoutExtension(source)+".dxf")},{"contours",contours}};
        }
        void ValidateCopyIds(dynamic original,dynamic copy){
            if((int)original.Count!=(int)copy.Count)throw new InvalidDataException("В копии изменилось число объектов.");
            for(int i=1;i<=(int)original.Count;i++){
                dynamic a=original[i],b=copy[i];
                if((int)a.StaticID!=(int)b.StaticID||(int)a.Type!=(int)b.Type)throw new InvalidDataException("В копии изменились идентификаторы объектов.");
                if((int)a.Type==7)ValidateCopyIds(a.Shapes,b.Shapes);
            }
        }
        static bool SameDocument(object left,object right) {
            if(Object.ReferenceEquals(left,right))return true;
            if(left==null||right==null||!Marshal.IsComObject(left)||!Marshal.IsComObject(right))return false;
            IntPtr a=IntPtr.Zero,b=IntPtr.Zero;
            try{a=Marshal.GetIUnknownForObject(left);b=Marshal.GetIUnknownForObject(right);return a==b;}
            finally{if(a!=IntPtr.Zero)Marshal.Release(a);if(b!=IntPtr.Zero)Marshal.Release(b);}
        }
        void TraceCaptureState(dynamic doc,int page,string stage) {
            if(job==null)return;
            var state=new Dictionary<string,object>{{"stage",stage},{"expected_page",page}};
            try{
                dynamic active=app.ActiveDocument;
                state["source"]=(string)doc.FullFileName;state["source_page"]=(int)doc.ActivePage.Index;
                state["active_source"]=(string)active.FullFileName;state["active_page"]=(int)active.ActivePage.Index;
                state["same_document"]=SameDocument((object)active,(object)doc);
            }catch(Exception error){state["error"]=error.Message;}
            File.AppendAllText(Path.Combine(job,"capture-state.jsonl"),json.Serialize(state)+Environment.NewLine);
        }
        async Task RestoreCaptureSource(dynamic doc,int page) {
            for(int attempt=0;attempt<3;attempt++) {
                doc.Activate();doc.Pages[page].Activate();
                // Corel completes native window activation after the COM call.
                // Yield before validating; never substitute another document.
                await Dispatcher.Yield(DispatcherPriority.Normal);
                if(SameDocument((object)app.ActiveDocument,(object)doc)&&(int)doc.ActivePage.Index==page) {
                    TraceCaptureState(doc,page,"restored");return;
                }
                await Task.Delay(30);
            }
            TraceCaptureState(doc,page,"restore_failed");
            throw new InvalidOperationException("CorelDRAW не вернул исходный документ и страницу после закрытия рабочей копии. DXF не изменён; подробности в capture-state.jsonl.");
        }
        void CloseCaptureCopy(dynamic doc) {
            if(scratch==null)return;
            VerifyCorelThread("capture.duplicate.close");
            scratch.Dirty=false;
            if(captureFromDisk)doc.Activate();
            scratch.Close();scratch=null;
            if(!captureFromDisk)doc.Activate();TracePhase("capture.duplicate.closed");
        }
        Process StartWorker(bool send) {
            if(!File.Exists(Worker))throw new FileNotFoundException("Не найден обработчик Alpha. Повторите установку.",Worker);
            var process=new Process {StartInfo=new ProcessStartInfo(Worker,"\""+job+"\""+(send?" --send-report":"")){UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=Path.GetDirectoryName(Worker)}};
            process.Start();return process;
        }
        List<object> OwnedMarks(dynamic page) {
            var result=new List<object>();
            foreach(dynamic layer in page.Layers) {
                if(!((string)layer.Name).StartsWith("_DXF_CHECK_ALPHA_")||(bool)layer.Printable)continue;
                bool owned=true;foreach(dynamic shape in layer.Shapes)if((string)shape.Name!="DXF_ALPHA_MARKER_V1")owned=false;
                if(owned)result.Add(layer);
            }
            return result;
        }
        void ClearMarks() {
            if(busy)return;if((int)app.Documents.Count==0)return;
            dynamic doc=app.ActiveDocument;var layers=OwnedMarks(doc.ActivePage);
            if(layers.Count==0){AddLog("На текущей странице меток Alpha нет.");return;}
            bool changed=false;doc.BeginCommandGroup("Убрать метки CorelDXF Beta");
            try{foreach(dynamic layer in layers){layer.Editable=true;layer.Delete();changed=true;}doc.EndCommandGroup();}
            catch{doc.EndCommandGroup();if(changed)doc.Undo();throw;}
            issueList.Items.Clear();issueMarkers.Clear();shownIssues.Clear();SetIssueVisibility(false);
            status.Text="Метки убраны. Дубли и мелкие подконтуры на технических слоях сохранены.";AddLog("Удалены только служебные метки текущей страницы. Ctrl+Z возвращает метки.");
        }
        void FindShapes(dynamic shapes,Dictionary<int,object> refs) {
            foreach(dynamic shape in shapes){refs[(int)shape.StaticID]=shape;if((int)shape.Type==7)FindShapes(shape.Shapes,refs);}
        }
        bool SameSegments(IList a,IList b) {
            if(a.Count!=b.Count)return false;
            for(int i=0;i<a.Count;i++) {
                var sa=(IList)a[i];var sb=(IList)b[i];if((string)sa[0]!=(string)sb[0])return false;
                var pa=(IList)sa[1];var pb=(IList)sb[1];
                for(int j=0;j<4;j++){var x=(IList)pa[j];var y=(IList)pb[j];for(int k=0;k<2;k++)if(Math.Abs(Number(x[k])-Number(y[k]))>1e-7)return false;}
            }
            return true;
        }
        int Quarantine(Dictionary<string,object> result,Dictionary<string,object> packet,string planKey="quarantine_plan",string prefix="_DXF_DUPLICATES__") {
            VerifyCorelThread("prepare."+planKey);
            var plan=(Dictionary<string,object>)result[planKey];int count=Convert.ToInt32(plan["count"]);if(count==0)return 0;
            dynamic doc=checkedDocument;
            if(!SameDocument((object)app.ActiveDocument,(object)doc)||(int)doc.ActivePage.Index!=checkedPage)throw new InvalidOperationException("Документ изменился. Повторите тест.");
            var refs=new Dictionary<int,object>();FindShapes(doc.ActivePage.Shapes,refs);
            var expected=new Dictionary<int,List<Dictionary<string,object>>>();
            foreach(Dictionary<string,object> c in (IEnumerable)packet["contours"]){int id=Convert.ToInt32(c["id"]);if(!expected.ContainsKey(id))expected[id]=new List<Dictionary<string,object>>();expected[id].Add(c);}
            foreach(object value in (IEnumerable)plan["check_ids"]) {
                int id=Convert.ToInt32(value);
                if(!refs.ContainsKey(id)||!expected.ContainsKey(id))throw new InvalidOperationException("Объекты дублей изменились. Повторите тест.");
                dynamic shape=refs[id];var parts=expected[id];int index=0;
                if((string)shape.Layer.Name!=(string)parts[0]["layer"])throw new InvalidOperationException("Слой объекта изменился. Повторите тест.");
                foreach(dynamic part in shape.DisplayCurve.SubPaths) {
                    if((int)part.Segments.Count==0)continue;
                    if(index>=parts.Count||(bool)part.Closed!=(bool)parts[index]["closed"])throw new InvalidOperationException("Контур изменился. Повторите тест.");
                    var before=(IList)json.DeserializeObject(json.Serialize(parts[index]["segments"]));
                    var now=(IList)json.DeserializeObject(json.Serialize(Decode(part,checkedScale)));
                    if(!SameSegments(before,now))throw new InvalidOperationException("Геометрия дублей изменилась. Повторите тест.");index++;
                }
                if(index!=parts.Count)throw new InvalidOperationException("Число подконтуров изменилось. Повторите тест.");
            }
            var whole=new HashSet<int>();foreach(object id in (IEnumerable)plan["whole_ids"])whole.Add(Convert.ToInt32(id));
            var partial=(Dictionary<string,object>)plan["partial"];var prepared=new Dictionary<int,object[]>();
            foreach(int id in whole)prepared[id]=new object[]{refs[id],null,null};
            foreach(var pair in partial) {
                int id=int.Parse(pair.Key);dynamic shape=refs[id];if((int)shape.Type!=3)throw new InvalidOperationException("Повторный подконтур находится не в кривой. Сначала преобразуйте объект в кривые.");
                var indexes=new HashSet<int>();foreach(object index in (IEnumerable)pair.Value)indexes.Add(Convert.ToInt32(index));
                dynamic keep=app.CreateCurve(doc),extra=app.CreateCurve(doc);int number=0;
                foreach(dynamic path in shape.Curve.SubPaths){if(indexes.Contains(number++))extra.AppendCurve(path.GetCopy());else keep.AppendCurve(path.GetCopy());}
                prepared[id]=new object[]{shape,keep,extra};
            }
            foreach(var pair in prepared){dynamic shape=pair.Value[0];if((bool)shape.Locked||!(bool)shape.Layer.Editable)throw new InvalidOperationException("Слой или дубль заблокирован. Разблокируйте его и повторите тест; дубли не перенесены.");}
            var selection=new List<object>();foreach(dynamic shape in app.ActiveSelectionRange)if(!whole.Contains((int)shape.StaticID))selection.Add(shape);
            bool changed=false;bool previousEvents=(bool)app.EventsEnabled;app.EventsEnabled=false;
            doc.BeginCommandGroup(planKey=="trash_plan"?"Сепарация мусора CorelDXF":"Автоперенос дублей CorelDXF Beta");
            try {
                var layers=new Dictionary<string,object>();
                foreach(var pair in prepared) {
                    dynamic shape=pair.Value[0];string name=(string)shape.Layer.Name;
                    if(planKey=="near_duplicate_plan") {
                        var tags=new SortedSet<string>();
                        foreach(Dictionary<string,object> detail in (IEnumerable)plan["details"])if(Convert.ToInt32(detail["id"])==pair.Key){
                            string tag="dx="+Number(detail["dx_mm"]).ToString("0.0000",CultureInfo.InvariantCulture)+"_dy="+Number(detail["dy_mm"]).ToString("0.0000",CultureInfo.InvariantCulture)+"_mm";
                            tags.Add(tag);
                        }
                        name+="__"+String.Join("__",new List<string>(tags).ToArray());
                    }
                    if(!layers.ContainsKey(name)){dynamic target=doc.ActivePage.CreateLayer(prefix+name+"__"+Guid.NewGuid().ToString("N").Substring(0,8));changed=true;target.Printable=false;target.Color.CopyAssign(shape.Layer.Color);layers[name]=target;}
                    if(pair.Value[1]==null)shape.MoveToLayer(layers[name]);
                    else {dynamic isolated=shape.Duplicate(0,0);isolated.Curve.CopyAssign(pair.Value[2]);isolated.MoveToLayer(layers[name]);shape.Curve.CopyAssign(pair.Value[1]);}
                }
                dynamic restored=app.CreateShapeRange();foreach(object shape in selection)restored.Add(shape);if(selection.Count>0)restored.CreateSelection();else doc.ClearSelection();
                doc.EndCommandGroup();
            }catch{doc.EndCommandGroup();if(changed)doc.Undo();throw;}
            finally{app.EventsEnabled=previousEvents;}
            if(planKey=="near_duplicate_plan") {
                AddLog("Почти дубли перенесены на _DXF_NEAR_DUP__: "+count+". Координаты сохранены; Ctrl+Z отменяет перенос.");
                foreach(Dictionary<string,object> detail in (IEnumerable)plan["details"])AddLog(String.Format(CultureInfo.InvariantCulture,"Слой {0}: объект {1}, подконтур {2} → оставлен {3}; ΔX={4:F6} мм, ΔY={5:F6} мм; смещение={6:F6} мм.",detail["layer"],detail["id"],detail["subpath"],detail["keep_id"],Number(detail["dx_mm"]),Number(detail["dy_mm"]),Number(detail["distance_mm"])));
            }
            else if(planKey=="trash_plan")AddLog("Перенесено мелких подконтуров < 1 мм: "+count+". Слой _DXF_TRASH__ исключён из DXF. Ctrl+Z отменяет перенос.");
            else AddLog("Автоматически перенесено дублей: "+count+". Каждый слой обработан отдельно. Технические слои _DXF_DUPLICATES__ исключены из DXF. Ctrl+Z отменяет перенос.");
            return count;
        }
        int ApplyShortRepair(Dictionary<string,object> result,Dictionary<string,object> packet) {
            VerifyCorelThread("repair.apply");
            var plan=(Dictionary<string,object>)result["repair_plan"];
            int count=Convert.ToInt32(plan["count"]);if(count==0)return 0;
            dynamic doc=checkedDocument;
            if(!SameDocument((object)app.ActiveDocument,(object)doc)||(int)doc.ActivePage.Index!=checkedPage)throw new InvalidOperationException("Документ изменился. Повторите расчёт исправления.");
            checkedScale=Number(app.ConvertUnits(1,doc.Unit,3));
            var refs=new Dictionary<int,object>();FindShapes(doc.ActivePage.Shapes,refs);
            var expected=new Dictionary<int,List<Dictionary<string,object>>>();
            foreach(Dictionary<string,object> c in (IEnumerable)packet["contours"]){int id=Convert.ToInt32(c["id"]);if(!expected.ContainsKey(id))expected[id]=new List<Dictionary<string,object>>();expected[id].Add(c);}
            var edits=new Dictionary<int,Dictionary<int,Dictionary<string,object>>>();
            foreach(Dictionary<string,object> edit in (IEnumerable)plan["edits"]){
                int id=Convert.ToInt32(edit["id"]);if(!edits.ContainsKey(id))edits[id]=new Dictionary<int,Dictionary<string,object>>();
                edits[id].Add(Convert.ToInt32(edit["subpath"]),edit);
            }
            var prepared=new Dictionary<int,object>();
            foreach(var entry in edits){
                int id=entry.Key;
                if(!refs.ContainsKey(id)||!expected.ContainsKey(id))throw new InvalidOperationException("Объект изменился. Повторите расчёт.");
                dynamic shape=refs[id];var paths=expected[id];
                if((int)shape.Type!=3||(bool)shape.Locked||!(bool)shape.Layer.Editable||(string)shape.Layer.Name!=(string)paths[0]["layer"])
                    throw new InvalidOperationException("Объект должен быть доступной для редактирования кривой на прежнем слое.");
                dynamic curve=app.CreateCurve(doc);int pi=0;
                foreach(dynamic path in shape.Curve.SubPaths){
                    if((int)path.Segments.Count==0)throw new InvalidOperationException("Пустой подконтур: требуется ручная проверка.");
                    if(pi>=paths.Count||(bool)path.Closed!=(bool)paths[pi]["closed"]||!SameSegments((IList)json.DeserializeObject(json.Serialize(paths[pi]["segments"])),(IList)json.DeserializeObject(json.Serialize(Decode(path,checkedScale)))))
                        throw new InvalidOperationException("Геометрия изменилась после расчёта. Исправление не применено.");
                    if(!entry.Value.ContainsKey(pi))curve.AppendCurve(path.GetCopy());
                    else {
                        var segments=(IList)entry.Value[pi]["segments"];
                        var start=(IList)((IList)((IList)segments[0])[1])[0];
                        dynamic rebuilt=curve.CreateSubPath(Number(start[0])/checkedScale,Number(start[1])/checkedScale);
                        foreach(IList segment in segments){var points=(IList)segment[1];var end=(IList)points[3];
                            if((string)segment[0]=="L")rebuilt.AppendLineSegment(Number(end[0])/checkedScale,Number(end[1])/checkedScale);
                            else {var c1=(IList)points[1];var c2=(IList)points[2];rebuilt.AppendCurveSegment2(Number(end[0])/checkedScale,Number(end[1])/checkedScale,Number(c1[0])/checkedScale,Number(c1[1])/checkedScale,Number(c2[0])/checkedScale,Number(c2[1])/checkedScale);}
                        }
                        rebuilt.Closed=(bool)paths[pi]["closed"];
                    }
                    pi++;
                }
                if(pi!=paths.Count)throw new InvalidOperationException("Число подконтуров изменилось.");
                prepared[id]=curve;
            }
            bool changed=false,events=(bool)app.EventsEnabled;app.EventsEnabled=false;
            doc.BeginCommandGroup("Исправить короткие сегменты CorelDXF");
            try {
                foreach(var entry in prepared){changed=true;dynamic shape=refs[entry.Key];shape.Curve.CopyAssign(entry.Value);}
                // Validate the actual Corel representation, not just the proposal.
                foreach(var entry in edits){dynamic shape=refs[entry.Key];int pi=0;
                    foreach(dynamic path in shape.Curve.SubPaths){
                        var segments=entry.Value.ContainsKey(pi)?entry.Value[pi]["segments"]:expected[entry.Key][pi]["segments"];
                        if((bool)path.Closed!=(bool)expected[entry.Key][pi]["closed"]||!SameSegments((IList)json.DeserializeObject(json.Serialize(segments)),(IList)json.DeserializeObject(json.Serialize(Decode(path,checkedScale)))))throw new InvalidOperationException("Corel изменил форму при записи. Исправление отменено.");
                        pi++;
                    }
                    if(pi!=expected[entry.Key].Count)throw new InvalidOperationException("Corel изменил число подконтуров. Исправление отменено.");
                }
                ShowIssues(result,false);
                doc.EndCommandGroup();
            }catch{doc.EndCommandGroup();if(changed)doc.Undo();throw;}
            finally{app.EventsEnabled=events;}
            return count;
        }
        string CurveStamp(dynamic shape) {
            var paths=new List<object>();
            foreach(dynamic path in shape.Curve.SubPaths)paths.Add(new object[]{(bool)path.Closed,Decode(path,1.0)});
            return json.Serialize(paths);
        }
        string LayerStamp(dynamic layer) {
            var values=new List<string>();foreach(dynamic s in layer.Shapes)values.Add(s.StaticID+"|"+s.Name+"|"+Number(s.LeftX).ToString("R",CultureInfo.InvariantCulture)+"|"+Number(s.BottomY).ToString("R",CultureInfo.InvariantCulture)+"|"+Number(s.SizeWidth).ToString("R",CultureInfo.InvariantCulture)+"|"+Number(s.SizeHeight).ToString("R",CultureInfo.InvariantCulture));
            values.Sort(StringComparer.Ordinal);return String.Join("\n",values);
        }
        void RestoreZeroRepair() {
            if(busy||zeroRestore.Count==0)return;
            dynamic doc=repairedDocument;
            if(!SameDocument((object)app.ActiveDocument,(object)doc)||(int)doc.ActivePage.Index!=repairedPage)
                throw new UserActionRequiredException("Вернитесь в документ и на страницу, где были отделены нулевые участки.");
            foreach(var item in zeroRestore){dynamic shape=item[0];
                if(!((dynamic)item[2]).Editable)throw new UserActionRequiredException("Разблокируйте исходный слой перед возвратом.");
                if(CurveStamp(shape)!=(string)item[3]||(string)shape.Layer.Name!=(string)item[4]||(bool)shape.Locked)
                    throw new UserActionRequiredException("Исправленный объект уже изменён или заблокирован. Автоматический возврат остановлен, чтобы сохранить ваши правки. Используйте историю отмен CorelDRAW.");
            }
            foreach(var item in zeroArchives)if(LayerStamp(item[0])!=(string)item[1])
                throw new UserActionRequiredException("Содержимое технического слоя изменено. Автоматический возврат остановлен; используйте историю отмен CorelDRAW.");
            bool changed=false;doc.BeginCommandGroup("Восстановить нулевые участки CorelDXF");
            try {
                foreach(var item in zeroArchives){changed=true;((dynamic)item[0]).Editable=true;}
                foreach(var item in zeroRestore){dynamic shape=item[0];dynamic original=item[2];
                    if(!(bool)original.Editable)throw new UserActionRequiredException("Разблокируйте исходный слой перед возвратом.");
                    shape.MoveToLayer(original);changed=true;shape.Curve.CopyAssign(item[1]);
                    if(CurveStamp(shape)!=(string)item[5])throw new InvalidOperationException("Corel не подтвердил восстановление кривой. Возврат отменён.");
                }
                foreach(var item in zeroArchives)((dynamic)item[0]).Delete();
                doc.EndCommandGroup();
            }catch{doc.EndCommandGroup();if(changed)doc.Undo();throw;}
            zeroRestore.Clear();zeroArchives.Clear();undoRepair.IsEnabled=false;
            status.Text="Нулевые участки восстановлены. Другие правки сохранены. Существующий DXF не изменён — повторите экспорт.";
        }
        void ShowTechnicalLayers() {
            if(busy)return;
            if(app==null)app=Marshal.GetActiveObject("CorelDRAW.Application");
            dynamic doc=app.ActiveDocument;int page=(int)doc.ActivePage.Index;
            var layers=new List<object>();
            var window=new Window {Title="CorelDXF — технические слои",Width=600,Height=380,MinWidth=440,Topmost=true};
            var body=new DockPanel {Margin=new Thickness(12)};window.Content=body;
            var caption=new TextBlock {Text=(string)doc.Name+" · страница "+page+". Выберите слой. Непечатные слои исключены из DXF.",TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,10)};
            DockPanel.SetDock(caption,Dock.Top);body.Children.Add(caption);
            var buttons=new StackPanel {Orientation=Orientation.Horizontal};DockPanel.SetDock(buttons,Dock.Bottom);body.Children.Add(buttons);
            var list=new ListBox();body.Children.Add(list);
            foreach(dynamic layer in doc.ActivePage.Layers)if(IsTechnical((string)layer.Name)){
                layers.Add(layer);list.Items.Add((string)layer.Name+" · объектов: "+layer.Shapes.Count);
            }
            if(layers.Count==0){status.Text="В "+doc.Name+" на странице "+page+" технических слоёв нет. Они создаются в том документе, где применено исправление.";return;}
            list.SelectedIndex=0;
            Action<bool> show=activate=>{
                try{
                    if(!SameDocument((object)app.ActiveDocument,(object)doc)||(int)doc.ActivePage.Index!=page)throw new UserActionRequiredException("Вернитесь к странице, для которой открыт список слоёв.");
                    if(list.SelectedIndex<0)return;dynamic layer=layers[list.SelectedIndex];
                    if(activate)layer.Activate();
                    if((int)layer.Shapes.Count>0){dynamic shape=layer.Shapes[1];foreach(dynamic candidate in layer.Shapes)if((int)candidate.Type==2&&((string)candidate.Name??"").StartsWith("DXF_ZERO_V1|")){shape=candidate;break;}double x=Number(shape.LeftX)+Number(shape.SizeWidth)/2,y=Number(shape.BottomY)+Number(shape.SizeHeight)/2;
                        string name=(string)shape.Name;
                        if(name!=null&&name.StartsWith("DXF_ZERO_V1|")){
                            var parts=new Dictionary<string,string>();foreach(string part in name.Split('|')){int eq=part.IndexOf('=');if(eq>0)parts[part.Substring(0,eq)]=part.Substring(eq+1);}
                            double scale=Number(app.ConvertUnits(1,doc.Unit,3));if(parts.ContainsKey("x")&&parts.ContainsKey("y")){x=Double.Parse(parts["x"],CultureInfo.InvariantCulture)/scale;y=Double.Parse(parts["y"],CultureInfo.InvariantCulture)/scale;}
                            int id=parts.ContainsKey("id")?Int32.Parse(parts["id"]):0;var refs=new Dictionary<int,object>();FindShapes(doc.ActivePage.Shapes,refs);
                            if(refs.ContainsKey(id)&&!activate){dynamic range=app.CreateShapeRange();range.Add(refs[id]);range.CreateSelection();}
                        }
                        double size=Math.Max(20/Number(app.ConvertUnits(1,doc.Unit,3)),Math.Max(Number(shape.SizeWidth),Number(shape.SizeHeight))*1.3);
                        doc.ActiveWindow.ActiveView.SetViewArea(x-size/2,y-size/2,size,size);
                    }
                    status.Text="Показан слой "+layer.Name+" в "+doc.Name+". Печать и блокировка слоя не менялись.";window.Close();
                }catch(Exception ex){caption.Text="Не удалось показать объект или слой. Он мог быть удалён или изменён. Закройте список и откройте его заново.";if(job!=null)File.WriteAllText(Path.Combine(job,"navigation-error.txt"),ex.ToString());}
            };
            Button(buttons,"Показать объект / метку",()=>show(false));Button(buttons,"Перейти на слой",()=>show(true));Button(buttons,"Закрыть",()=>window.Close());
            window.ShowDialog();
        }
        bool OfferZeroRepair(int count) {
            return MessageBox.Show("Найдено нулевых сегментов: "+count+".\n\nМожно отделить их на непечатный технический слой _DXF_ZERO__ и поставить метки. Остальные сегменты и замкнутость контуров сохранятся. Исправление отменяется Ctrl+Z.\n\nИсправить и продолжить?","CorelDXF — найдено безопасное исправление",MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)==MessageBoxResult.Yes;
        }
        int SeparateZeros(Dictionary<string,object> result,Dictionary<string,object> packet) {
            var plan=(Dictionary<string,object>)result["zero_plan"];int count=Convert.ToInt32(plan["count"]);if(count==0)return 0;
            VerifyCorelThread("prepare.zeros");dynamic doc=checkedDocument;
            if(!SameDocument((object)app.ActiveDocument,(object)doc)||(int)doc.ActivePage.Index!=checkedPage)throw new InvalidOperationException("Документ изменился. Повторите операцию.");
            checkedScale=Number(app.ConvertUnits(1,doc.Unit,3));
            var refs=new Dictionary<int,object>();FindShapes(doc.ActivePage.Shapes,refs);
            var expected=new Dictionary<int,List<Dictionary<string,object>>>();
            foreach(Dictionary<string,object> c in (IEnumerable)packet["contours"]){int id=Convert.ToInt32(c["id"]);if(!expected.ContainsKey(id))expected[id]=new List<Dictionary<string,object>>();expected[id].Add(c);}
            var edits=new Dictionary<int,Dictionary<int,Dictionary<string,object>>>();
            foreach(Dictionary<string,object> e in (IEnumerable)plan["edits"]){int id=Convert.ToInt32(e["id"]);if(!edits.ContainsKey(id))edits[id]=new Dictionary<int,Dictionary<string,object>>();edits[id][Convert.ToInt32(e["subpath"])]=e;}
            var curves=new Dictionary<int,object>();var desired=new Dictionary<int,List<object[]>>();
            foreach(var entry in edits) {
                int id=entry.Key;if(!refs.ContainsKey(id)||!expected.ContainsKey(id))throw new InvalidOperationException("Объект изменился. Нулевые участки не отделены.");
                dynamic shape=refs[id];
                if((int)shape.Type!=3||(bool)shape.Locked||!(bool)shape.Layer.Editable||(string)shape.Layer.Name!=(string)expected[id][0]["layer"])
                    throw new UserActionRequiredException("Нулевые участки находятся в недоступной кривой. Разблокируйте объект и слой, затем повторите операцию.");
                dynamic curve=app.CreateCurve(doc);var want=new List<object[]>();int pi=0;
                foreach(dynamic path in shape.Curve.SubPaths) {
                    if((int)path.Segments.Count==0||pi>=expected[id].Count)throw new InvalidOperationException("Число подконтуров изменилось. Нулевые участки не отделены.");
                    var original=expected[id][pi];var before=(IList)json.DeserializeObject(json.Serialize(original["segments"]));
                    if((bool)path.Closed!=(bool)original["closed"]||!SameSegments(before,(IList)json.DeserializeObject(json.Serialize(Decode(path,checkedScale)))))throw new InvalidOperationException("Геометрия изменилась. Нулевые участки не отделены.");
                    object segments=entry.Value.ContainsKey(pi)?entry.Value[pi]["segments"]:original["segments"];
                    var values=(IList)json.DeserializeObject(json.Serialize(segments));
                    if(values.Count>0) {
                        if(!entry.Value.ContainsKey(pi))curve.AppendCurve(path.GetCopy());
                        else {
                            var start=(IList)((IList)((IList)values[0])[1])[0];
                            dynamic rebuilt=curve.CreateSubPath(Number(start[0])/checkedScale,Number(start[1])/checkedScale);
                            foreach(IList segment in values){var points=(IList)segment[1];var end=(IList)points[3];
                                if((string)segment[0]=="L")rebuilt.AppendLineSegment(Number(end[0])/checkedScale,Number(end[1])/checkedScale);
                                else {var c1=(IList)points[1];var c2=(IList)points[2];rebuilt.AppendCurveSegment2(Number(end[0])/checkedScale,Number(end[1])/checkedScale,Number(c1[0])/checkedScale,Number(c1[1])/checkedScale,Number(c2[0])/checkedScale,Number(c2[1])/checkedScale);}
                            }
                            rebuilt.Closed=(bool)original["closed"];
                        }
                        want.Add(new object[]{original["closed"],values});
                    }
                    pi++;
                }
                if(pi!=expected[id].Count)throw new InvalidOperationException("Число подконтуров изменилось.");
                curves[id]=curve;desired[id]=want;
            }
            object activeLayer=null;try{activeLayer=doc.ActiveLayer;}catch{}
            var selection=new HashSet<int>();foreach(dynamic shape in app.ActiveSelectionRange)selection.Add((int)shape.StaticID);
            var restore=new List<object[]>();
            foreach(var entry in curves){dynamic shape=refs[entry.Key];dynamic original=app.CreateCurve(doc);foreach(dynamic path in shape.Curve.SubPaths)original.AppendCurve(path.GetCopy());restore.Add(new object[]{shape,original,shape.Layer,null,null,CurveStamp(shape)});}
            var layers=new Dictionary<string,object>();
            bool changed=false,events=(bool)app.EventsEnabled;app.EventsEnabled=false;doc.BeginCommandGroup("Отделить нулевые участки CorelDXF");
            try {
                foreach(var entry in curves) {
                    dynamic shape=refs[entry.Key];string name=(string)shape.Layer.Name;
                    if(!layers.ContainsKey(name)){dynamic target=doc.ActivePage.CreateLayer("_DXF_ZERO__"+name+"__"+Guid.NewGuid().ToString("N").Substring(0,8));changed=true;target.Printable=false;layers[name]=target;}
                    changed=true;
                    if(desired[entry.Key].Count==0)shape.MoveToLayer(layers[name]);
                    else shape.Curve.CopyAssign(entry.Value);
                }
                foreach(var entry in desired) {
                    if(entry.Value.Count==0)continue;dynamic shape=refs[entry.Key];int pi=0;
                    foreach(dynamic path in shape.Curve.SubPaths){
                        if(pi>=entry.Value.Count||(bool)path.Closed!=Convert.ToBoolean(entry.Value[pi][0])||!SameSegments((IList)entry.Value[pi][1],(IList)json.DeserializeObject(json.Serialize(Decode(path,checkedScale)))))throw new InvalidOperationException("Corel изменил форму при отделении нулевого участка. Изменения отменены.");
                        pi++;
                    }
                    if(pi!=entry.Value.Count)throw new InvalidOperationException("Corel изменил число подконтуров. Изменения отменены.");
                }
                int number=0;
                foreach(Dictionary<string,object> detail in (IEnumerable)plan["details"]) {
                    dynamic layer=layers[(string)detail["layer"]];var point=(IList)detail["point"];
                    var record=new Dictionary<string,object>{{"left",Number(point[0])/checkedScale},{"bottom",Number(point[1])/checkedScale},{"width",0.0},{"height",0.0}};
                    DrawUnsupportedMarker(layer,record,++number,checkedScale);
                    string tag=String.Format(CultureInfo.InvariantCulture,"DXF_ZERO_V1|id={0}|p={1}|s={2}|{3}|c={4}",detail["id"],detail["subpath"],detail["segment"],detail["kind"],Convert.ToBoolean(detail["closed"])?1:0);
                    foreach(dynamic marker in layer.Shapes)if((string)marker.Name=="DXF_UNSUPPORTED_MARKER_V2")marker.Name=tag;
                }
                foreach(dynamic layer in layers.Values)layer.Editable=false;
                File.WriteAllText(Path.Combine(job,"zero-separation.json"),json.Serialize(new Dictionary<string,object>{{"source",packet["source"]},{"details",plan["details"]}}));
                doc.EndCommandGroup();
            }catch{doc.EndCommandGroup();if(changed)doc.Undo();throw;}
            finally{app.EventsEnabled=events;RestoreSourceSelection(doc,selection);if(activeLayer!=null)try{((dynamic)activeLayer).Activate();}catch{}}
            foreach(var item in restore){item[3]=CurveStamp(item[0]);item[4]=(string)((dynamic)item[0]).Layer.Name;}
            zeroRestore=restore;zeroArchives=new List<object[]>();
            foreach(dynamic layer in layers.Values)zeroArchives.Add(new object[]{layer,LayerStamp(layer)});
            repairedDocument=doc;repairedPage=(int)doc.ActivePage.Index;undoRepair.IsEnabled=!busy;
            AddLog("Нулевых участков отделено: "+count+". Координаты и указатели сохранены на непечатных слоях _DXF_ZERO__. Остальная геометрия сохранена; Ctrl+Z отменяет перенос.");
            return count;
        }
        async void RepairShort(bool onlySelected) {
            if(busy)return;
            Dictionary<string,object> target=null;
            if(onlySelected){int index=issueList.SelectedIndex;if(index<0||index>=shownIssues.Count||(string)shownIssues[index]["kind"]!="short"){status.Text="Сначала выберите короткий сегмент в списке замечаний.";return;}
                if(!SameDocument((object)app.ActiveDocument,(object)checkedDocument)||(int)app.ActiveDocument.ActivePage.Index!=checkedPage){status.Text="Вернитесь к проверенной странице или повторите Тест.";return;}target=shownIssues[index];}
            Busy(true);cancelled=false;job=Path.Combine(Home,"jobs",Guid.NewGuid().ToString("N"));Directory.CreateDirectory(job);log.Clear();
            try {
                status.Text="Расчёт исправления коротких сегментов…";
                var packet=await Capture("check");TracePhase("repair.capture.return");packet["prepare_cutting"]=false;
                packet["repair_short"]=new Dictionary<string,object>{{"selected",target}};
                var result=await Work(packet);var plan=(Dictionary<string,object>)result["repair_plan"];
                int count=Convert.ToInt32(plan["count"]);
                string guardNotes="";if(plan.ContainsKey("geometry_guard"))foreach(Dictionary<string,object> detail in (IEnumerable)plan["geometry_guard"])guardNotes+="\nСлой "+detail["layer"]+", объекты "+json.Serialize(detail["ids"])+": "+detail["reason"]+" — исходная форма сохранена.";
                string text=String.Format(CultureInfo.InvariantCulture,"Можно исправить: {0}\nТребуют ручной проверки: {1}\nМаксимальное отклонение не более: {2:0.######} мм\nДопуск исправления: {3:0.###} мм\n\nЗамкнутость, сохранность отверстий и вложенность проверены. Новых пересечений и разрывов не найдено.\nИзменения и метки отменяются одним Ctrl+Z.",count,plan["skipped"],Number(plan["max_deviation_mm"]),Number(plan["budget_mm"]))+guardNotes;
                if(count==0){status.Text="Допустимых исправлений нет.";AddLog(text);if(Convert.ToBoolean(plan["rejected"]))AddLog("Предложение отклонено: проверка выявила новые замечания или не завершилась.");return;}
                if(MessageBox.Show(text+"\n\nПрименить исправление?","CorelDXF — исправление коротких сегментов",MessageBoxButton.YesNo,MessageBoxImage.Question)!=MessageBoxResult.Yes){status.Text="Исправление не применено.";return;}
                int applied=ApplyShortRepair(result,packet);
                status.Text="Исправлено участков: "+applied+". Ctrl+Z отменяет исправление.";
                summary.Text="Осталось замечаний: "+((IList)result["issues"]).Count;
                AddLog(text);AddLog(status.Text);TracePhase("repair.done");
            }catch(OperationCanceledException ex){status.Text=ex.Message;}
            catch(Exception ex){Failure(ex);}
            finally{Busy(false);}
        }
        string IssueName(string kind) {
            switch(kind){case "join_backtracking":return "Стык не соединён: возврат по линии";case "join_different_color":return "Стык не соединён: разные цвета";case "join_different_style":return "Стык не соединён: разное оформление";case "join_ambiguous":return "Стык не соединён: несколько соседей";case "join_validation_rejected":return "Стык не соединён: не прошёл проверку";case "join_unresolved":return "ОШИБКА: остался соединяемый стык";case "unsupported":return "Неподдерживаемый объект — обработать вручную";case "duplicate":return "Дубль";case "cross_layer_duplicate":return "Дубль между слоями (проверить)";case "short":return "Сегмент короче 0,01 мм (проверить)";case "zero":return "Нулевой участок";case "overlap":return "Наложение";case "intersection":return "Пересечение / касание";case "open":return "Разрыв / открытый контур";case "gap":return "Внутренний разрыв";case "spike":return "Узкий возврат / шип (проверить)";default:return kind;}
        }
        void FocusIssue() {
            int index=issueList.SelectedIndex;if(index<0||index>=shownIssues.Count)return;
            dynamic doc=checkedDocument;
            if(!SameDocument((object)app.ActiveDocument,(object)doc)||(int)doc.ActivePage.Index!=checkedPage)throw new InvalidOperationException("Вернитесь к проверенной странице.");
            // The exact diagnostic position is independent of marker grouping,
            // deleted/moved marks, the current zoom, and a later unit change.
            var point=(IList)shownIssues[index]["point"];
            double scale=Number(app.ConvertUnits(1,doc.Unit,3));
            double x=Number(point[0])/scale,y=Number(point[1])/scale,width=16/scale;
            doc.ActiveWindow.ActiveView.SetViewArea(x-width/2,y-width/2,width,width);
        }
        void TryFocusIssue(){if(busy)return;try{FocusIssue();}catch(Exception ex){AddLog("Не удалось показать место: "+ex.Message);}}
        bool BoxHits(double[] a,double[] b) {return a[0]<b[2]+.8&&a[2]+.8>b[0]&&a[1]<b[3]+.8&&a[3]+.8>b[1];}
        double[] LabelBox(double x,double y,double w,double h,List<double[]> occupied) {
            for(int ring=0;ring<2000;ring++)for(int side=0;side<8;side++) {
                double angle=side*Math.PI/4,radius=5+ring*5;
                double left=x+radius*Math.Cos(angle),bottom=y+radius*Math.Sin(angle);
                if(Math.Cos(angle)<-.1)left-=w;if(Math.Sin(angle)<-.1)bottom-=h;
                var box=new double[]{left,bottom,left+w,bottom+h};bool free=true;
                foreach(var other in occupied)if(BoxHits(box,other)){free=false;break;}
                if(free)return box;
            }
            throw new InvalidOperationException("Не удалось разместить номера без наложения.");
        }
        void ShowIssues(Dictionary<string,object> result,bool ownGroup=true) {
            VerifyCorelThread("marks.begin");
            issueList.Items.Clear();issueMarkers.Clear();shownIssues.Clear();SetIssueVisibility(false);
            dynamic doc=checkedDocument;
            if(!SameDocument((object)app.ActiveDocument,(object)doc)||(int)doc.ActivePage.Index!=checkedPage)throw new InvalidOperationException("Документ или страница изменились. Повторите тест.");
            var selectionBefore=new HashSet<int>();foreach(dynamic shape in app.ActiveSelectionRange)selectionBefore.Add((int)shape.StaticID);
            var issues=(IList)result["issues"];var groups=(IEnumerable)result["marker_groups"];
            var old=OwnedMarks(doc.ActivePage);
            dynamic created=null;bool changed=false;if(ownGroup)doc.BeginCommandGroup("Метки проверки CorelDXF Beta");
            try {
                var occupied=new List<double[]>();
                foreach(Dictionary<string,object> group in groups){var p=(IList)group["point"];double px=Number(p[0]),py=Number(p[1]);occupied.Add(new double[]{px-2,py-2,px+2,py+2});}
                for(int i=0;i<issues.Count;i++){issueMarkers.Add(null);shownIssues.Add((Dictionary<string,object>)issues[i]);}
                foreach(Dictionary<string,object> group in groups) {
                    if(created==null){created=doc.ActivePage.CreateLayer("_DXF_CHECK_ALPHA_"+Guid.NewGuid().ToString("N").Substring(0,8));changed=true;created.Printable=false;}
                    var point=(IList)group["point"];double px=Number(point[0]),py=Number(point[1]),x=px/checkedScale,y=py/checkedScale,r=2/checkedScale;
                    dynamic circle=created.CreateEllipse2(x,y,r,r);circle.Name="DXF_ALPHA_MARKER_V1";circle.Fill.ApplyNoFill();circle.Outline.Width=.3/checkedScale;circle.Outline.Color.RGBAssign(255,0,180);
                    var captions=new List<string>();foreach(object n in (IEnumerable)group["numbers"]){int index=Convert.ToInt32(n)-1;issueMarkers[index]=index;captions.Add((index+1).ToString());}
                    dynamic label=created.CreateArtisticText(x+r,y+r,String.Join(",",captions.ToArray()),0,0,"Arial",9.0f);label.Name="DXF_ALPHA_MARKER_V1";TracePhase("marks.label.size");TracePhase("marks.label.fill");label.Fill.ApplyUniformFill(app.CreateRGBColor(255,0,180));TracePhase("marks.label.layout");
                    var box=LabelBox(px,py,Number(label.SizeWidth)*checkedScale,Number(label.SizeHeight)*checkedScale,occupied);occupied.Add(box);
                    label.Move(box[0]/checkedScale-Number(label.LeftX),box[1]/checkedScale-Number(label.BottomY));
                    double ex=Math.Max(box[0],Math.Min(px,box[2])),ey=Math.Max(box[1],Math.Min(py,box[3]));
                    dynamic leader=created.CreateLineSegment(x,y,ex/checkedScale,ey/checkedScale);leader.Name="DXF_ALPHA_MARKER_V1";leader.Outline.Width=.1/checkedScale;leader.Outline.Color.RGBAssign(255,0,180);
                }
                int number=0;
                foreach(Dictionary<string,object> issue in issues) {
                    number++;var point=(IList)issue["point"];
                    string description=number+". "+IssueName((string)issue["kind"])+" · "+issue["layer"]+" · X="+Number(point[0]).ToString("0.###")+" Y="+Number(point[1]).ToString("0.###")+" мм";
                    AddIssueItem(number,(string)issue["kind"],(string)issue["layer"],Number(point[0]),Number(point[1]));AddLog(description);
                }
                foreach(dynamic layer in old){TracePhase("marks.replace.old");layer.Editable=true;layer.Delete();changed=true;}
                if(created!=null)created.Editable=false;
                if(ownGroup)doc.EndCommandGroup();
            }catch{if(ownGroup)doc.EndCommandGroup();if(ownGroup&&changed)doc.Undo();throw;}
            finally{RestoreSourceSelection(doc,selectionBefore);}
            if(issueMarkers.Count>0){SetIssueVisibility(true);AddLog("Щёлкните ошибку для приближения. Розовые метки — отдельный непечатаемый слой; Ctrl+Z отменяет метки.");}
            TracePhase("marks.done");
        }
        void UpdateCheckFindings(Dictionary<string,object> result) {
            if(exportWindow==null||!exportWindow.IsAnalysis||result.ContainsKey("needs_preparation"))return;
            if(!result.ContainsKey("issue_counts"))return;
            var counts=(Dictionary<string,object>)result["issue_counts"];int total=0;var parts=new List<string>();
            foreach(var item in counts){int n=Convert.ToInt32(item.Value);total+=n;if(n>0)parts.Add(IssueName(item.Key)+": "+n);}
            exportWindow.SetFindings("Найдено замечаний: "+total+(parts.Count>0?"\n"+String.Join("; ",parts.ToArray()):""));
        }
        async Task<Dictionary<string,object>> Work(Dictionary<string,object> packet) {
            VerifyCorelThread("worker.begin");
            File.WriteAllText(Path.Combine(job,"geometry.json"),json.Serialize(packet));
            string result=Path.Combine(job,"result.json");if(File.Exists(result))File.Delete(result);
            var timer=new DispatcherTimer(DispatcherPriority.Normal) {Interval=TimeSpan.FromMilliseconds(250)};
            string lastCheckProgress=null;
            timer.Tick+=(s,e)=>{try {var data=json.Deserialize<Dictionary<string,object>>(ReadSharedText(Path.Combine(job,"status.json")));status.Text=(string)data["message"];if(exportWindow!=null){var d=data.ContainsKey("details")?data["details"] as Dictionary<string,object>:null;if(exportWindow.IsAnalysis){string key=status.Text+"|"+(d!=null&&d.ContainsKey("layer")?Convert.ToString(d["layer"]):"");if(key!=lastCheckProgress){lastCheckProgress=key;AddLog("Этап: "+key.Replace("|"," · слой "));}}exportWindow.Report(status.Text,d!=null&&d.ContainsKey("done")?Convert.ToInt32(d["done"]):-1,d!=null&&d.ContainsKey("total")?Convert.ToInt32(d["total"]):0,d!=null&&d.ContainsKey("layer")?Convert.ToString(d["layer"]):null,d!=null&&d.ContainsKey("phase")?Convert.ToString(d["phase"]):null);}}catch{}};
            timer.Start();
            try {
                using(var process=StartWorker(false)){
                    await Task.Run(()=>{if(!process.WaitForExit(600000)){process.Kill();throw new TimeoutException("Обработчик не завершился за 10 минут. Corel не остановлен.");}});
                    VerifyCorelThread("worker.return");
                    if(process.ExitCode!=0){var state=json.Deserialize<Dictionary<string,object>>(ReadSharedText(Path.Combine(job,"status.json")));if(cancelled||Convert.ToString(state["state"])=="cancelled")throw new OperationCanceledException((string)state["message"]);throw new InvalidOperationException((string)state["message"]);}
                }
                var response=json.Deserialize<Dictionary<string,object>>(ReadSharedText(result));
                UpdateCheckFindings(response);
                // A late cancellation cannot undo an already published file.
                if(cancelled&&!response.ContainsKey("saved_dxf"))throw new OperationCanceledException("Операция отменена. DXF не изменён.");
                return response;
            }finally{timer.Stop();}
        }
        Task<bool> ConfirmExport(string message,string diagnostics=null) {
            if(exportWindow!=null)return exportWindow.ConfirmAsync(message,diagnostics);
            return Task.FromResult(MessageBox.Show(message,"CorelDXF — проверка перед экспортом",MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)==MessageBoxResult.Yes);
        }
        [DllImport("user32.dll")]static extern bool EnableWindow(IntPtr window,bool enabled);
        [DllImport("user32.dll")]static extern bool IsWindowEnabled(IntPtr window);
        void Run(string mode){StartOnCorelThread(()=>{
            if(busy||exportWindow!=null)return;
            exportWindow=new ExportProgressWindow(separateNear.IsChecked==true,separateTrash.IsChecked==true,optimized.IsChecked==true,routeEnabled.IsChecked==true,joinEnabled.IsChecked==true,mode);exportOutcome=null;cancelled=false;job=null;
            IntPtr owner=Process.GetCurrentProcess().MainWindowHandle;
            if(owner!=IntPtr.Zero)new System.Windows.Interop.WindowInteropHelper(exportWindow).Owner=owner;
            bool restoreOwner=owner!=IntPtr.Zero&&IsWindowEnabled(owner);
            var window=exportWindow;
            exportWindow.CancelRequested+=()=>{cancelled=true;if(job!=null)File.WriteAllText(Path.Combine(job,"cancel"),"cancel");};
            exportProgressTimer=new DispatcherTimer(DispatcherPriority.Normal) {Interval=TimeSpan.FromMilliseconds(250)};
            string last=null;exportProgressTimer.Tick+=(s,e)=>{if(status.Text!=last){last=status.Text;exportWindow.Report(last,-1,0,null);}if(exportWindow.IsAnalysis)exportWindow.SetJournal(log.Text);};exportProgressTimer.Start();
            Action cleanup=()=>{
                if(exportProgressTimer!=null){exportProgressTimer.Stop();exportProgressTimer=null;}
                if(Object.ReferenceEquals(exportWindow,window))exportWindow=null;
                if(restoreOwner)EnableWindow(owner,true);
            };
            window.Closed+=(s,e)=>cleanup();
            // Return from Corel's native input callback before the operation
            // starts. ShowDialog can starve WPF's queue on a cold host, leaving
            // ContentRendered, timers and even Cancel unprocessed forever.
            try{
                window.Show();nativeDispatcher.Watch(window);if(restoreOwner)EnableWindow(owner,false);
                // ContentRendered and idle/background work can be starved by
                // pending native messages outside Corel's active window. Queue
                // the start at Normal after Show returns, not via that event.
                Dispatcher.BeginInvoke(DispatcherPriority.Normal,new Action(()=>{if(cancelled)window.Finish(false,true,mode!="export"?"Расчёт отменён до начала обработки.":"Экспорт отменён до начала обработки.","Документ не обработан.",null,null);else StartOnCorelThread(()=>RunOnUi(mode));}));
            }
            catch{cleanup();window.Finish(false,false,"Не удалось запустить окно экспорта.","DXF не изменён.",null,null);window.Close();throw;}
        });}
        async void RunOnUi(string mode) {
            if(busy)return;
            bool operationCompleted=false;
            Busy(true);cancelled=false;acceptInfoOmission=false;job=Path.Combine(Home,"jobs",Guid.NewGuid().ToString("N"));Directory.CreateDirectory(job);log.Clear();summary.Text="";mail.IsEnabled=false;
            try {
                VerifyCorelThread("run.begin");
                // Old selection events and COM references to generated circles
                // must not outlive another document duplication/close cycle.
                issueList.Items.Clear();issueMarkers.Clear();shownIssues.Clear();SetIssueVisibility(false);
                status.Text="Чтение геометрии из CorelDRAW…";await Dispatcher.Yield(DispatcherPriority.Normal);
                var packet=await Capture(mode);AddLog("Контуров: "+contours.Count+". Текстовых объектов прочитано: "+textCount+".");
                int moved=0,nearMoved=0,trash=0,zeroMoved=0;bool zeroDeclined=false,previewZeros=false;
                Dictionary<string,object> result;
                if(mode=="optimize") {
                    packet["prepare_cutting"]=false;
                    result=await Work(packet);
                    int zeroCount=Convert.ToInt32(((Dictionary<string,object>)result["zero_plan"])["count"]);
                    if(zeroCount>0&&OfferZeroRepair(zeroCount)) {
                        zeroMoved=SeparateZeros(result,packet);packet=await Capture(mode);packet["prepare_cutting"]=false;result=await Work(packet);
                    }
                    AddLog("Предпросмотр: очистка рабочей геометрии рассчитана; исправления исходного CDR применяются только после согласия.");
                }else {
                // Both export and Test use the same ordered preparation.
                packet["mode"]="check";
                result=await Work(packet);
                moved=Quarantine(result,packet);
                if(moved>0) {
                    File.Copy(Path.Combine(job,"geometry.json"),Path.Combine(job,"geometry-before-quarantine.json"));
                    File.Copy(Path.Combine(job,"result.json"),Path.Combine(job,"result-before-quarantine.json"));
                    packet=await Capture(mode);packet["mode"]="check";result=await Work(packet);
                }
                nearMoved=Quarantine(result,packet,"near_duplicate_plan","_DXF_NEAR_DUP__");
                if(nearMoved>0) {
                    File.Copy(Path.Combine(job,"geometry.json"),Path.Combine(job,"geometry-before-near-duplicates.json"));
                    File.Copy(Path.Combine(job,"result.json"),Path.Combine(job,"result-before-near-duplicates.json"));
                    packet=await Capture(mode);packet["mode"]="check";result=await Work(packet);
                }
                trash=Quarantine(result,packet,"trash_plan","_DXF_TRASH__");
                if(trash>0) {
                    File.Copy(Path.Combine(job,"geometry.json"),Path.Combine(job,"geometry-before-trash.json"));
                    File.Copy(Path.Combine(job,"result.json"),Path.Combine(job,"result-before-trash.json"));
                    packet=await Capture(mode);packet["mode"]="check";result=await Work(packet);
                }
                int zeroCount=Convert.ToInt32(((Dictionary<string,object>)result["zero_plan"])["count"]);
                previewZeros=mode=="export"&&zeroCount>0;
                if(zeroCount>0&&!previewZeros) {
                    if(OfferZeroRepair(zeroCount))zeroMoved=SeparateZeros(result,packet);
                    else zeroDeclined=true;
                }
                if(zeroMoved>0) {
                    File.Copy(Path.Combine(job,"geometry.json"),Path.Combine(job,"geometry-before-zeros.json"));
                    File.Copy(Path.Combine(job,"result.json"),Path.Combine(job,"result-before-zeros.json"));
                }
                if(moved>0||nearMoved>0||trash>0||zeroMoved>0||zeroDeclined||mode!="check") {
                    packet=await Capture(mode);
                    if(previewZeros)packet["preview_zero_repair"]=true;
                    if(zeroDeclined)packet["prepare_cutting"]=false;
                    result=await Work(packet);
                }
                }
                if(result.ContainsKey("needs_preparation"))throw new InvalidOperationException("Геометрия изменилась во время подготовки. Повторите операцию; DXF не сохранён.");
                result["duplicates_moved"]=moved;result["near_duplicates_moved"]=nearMoved;result["trash_moved"]=trash;result["zeros_moved"]=zeroMoved;
                File.WriteAllText(Path.Combine(job,"result.json"),json.Serialize(result));
                AddLog("Режим: "+cuttingProfile.Text+". Дубли: "+moved+"; почти дубли: "+nearMoved+"; мелкие подконтуры: "+trash+".");
                if(result.ContainsKey("join_report")){
                    var jr=(Dictionary<string,object>)result["join_report"];
                    AddLog("Соединений цепочек: "+jr["joined"]+"; замыканий: "+jr["closed"]+"; неоднозначных концов: "+jr["ambiguous_tips"]+".");
                    if(jr.ContainsKey("max_endpoint_shift_mm"))AddLog("Максимальный сдвиг соединяемого конца: "+Number(jr["max_endpoint_shift_mm"]).ToString("0.######")+" мм.");
                    if(jr.ContainsKey("rejected_components")&&Convert.ToInt32(jr["rejected_components"])>0)AddLog("Цепочек оставлено без соединения после проверки: "+jr["rejected_components"]+".");
                }
                if(result.ContainsKey("remaining_join_pairs"))foreach(Dictionary<string,object> pair in (IEnumerable)result["remaining_join_pairs"]){
                    var point=(IList)pair["point"];AddLog(IssueName("join_"+(string)pair["reason"])+" · "+pair["layer"]+" · X="+Number(point[0]).ToString("0.###")+" Y="+Number(point[1]).ToString("0.###")+" мм.");
                }
                if(result.ContainsKey("route_report")){
                    var rr=(Dictionary<string,object>)result["route_report"];
                    AddLog(RouteReportPresentation.Text(rr));
                }
                if(result.ContainsKey("blocked_export")) {
                    exportOutcome=result;ShowIssues(result);status.Text=(string)result["message"];return;
                }
                if(result.ContainsKey("needs_confirmation")){
                    if(!await ConfirmExport((string)result["message"],result.ContainsKey("verification_details")?(string)result["verification_details"]:null)){cancelled=true;status.Text="Экспорт не подтверждён. DXF не изменён.";return;}
                    string stage=(string)result["confirmation_stage"];string acceptance=stage=="DXF"?"post_warnings_accepted":stage=="review"?"review_accepted":"warnings_accepted";
                    if(packet.ContainsKey(acceptance))throw new InvalidOperationException("Повторное подтверждение не принято. DXF не сохранён.");
                    if(previewZeros) {
                        zeroMoved=SeparateZeros(result,packet);
                        File.Copy(Path.Combine(job,"geometry.json"),Path.Combine(job,"geometry-before-zeros.json"));
                        File.Copy(Path.Combine(job,"result.json"),Path.Combine(job,"result-before-zeros.json"));
                    }
                    packet[acceptance]=true;result=await Work(packet);
                    if(result.ContainsKey("needs_confirmation"))throw new InvalidOperationException("Повторный запрос остановлен. DXF не опубликован; повторите экспорт.");
                }
                result["duplicates_moved"]=moved;result["near_duplicates_moved"]=nearMoved;result["trash_moved"]=trash;result["zeros_moved"]=zeroMoved;File.WriteAllText(Path.Combine(job,"result.json"),json.Serialize(result));
                exportOutcome=result;
                summary.Text="Контуры: "+result["contours"]+" · сегменты: "+result["segments_before"]+" → "+result["segments_after"];
                if(result.ContainsKey("dxf_geometry")){var dg=(Dictionary<string,object>)result["dxf_geometry"];summary.Text="Контуры: "+result["contours"]+" · вершины DXF: "+dg["vertices"]+" · дуговые участки: "+dg["arcs"];
                    if(result.ContainsKey("arc_fallback")){var af=(Dictionary<string,object>)result["arc_fallback"];if(Convert.ToInt32(af["objects"])>0)AddLog("Повторная запись "+af["objects"]+" объектов: "+((string)af["method"]=="refined_arcs"?"дуги с более строгим допуском":"резервные отрезки")+"; допуск "+af["tolerance_mm"]+" мм.");}}
                AddLog("Результаты проверки: "+json.Serialize(result["issue_counts"]));
                if(result.ContainsKey("loop_repair")){var lr=(Dictionary<string,object>)result["loop_repair"];if(Convert.ToInt32(lr["applied"])>0)AddLog("Возвратные петли: исправлено "+lr["applied"]+" в DXF. Внешние участки кривых, замкнутость и слои сохранены; исходный CDR не менялся.");}
                if(result.ContainsKey("geometry_guard"))foreach(Dictionary<string,object> detail in (IEnumerable)result["geometry_guard"])AddLog("Защита геометрии · "+detail["stage"]+" · слой "+detail["layer"]+" · объекты "+json.Serialize(detail["ids"])+": "+detail["reason"]+". Небезопасное изменение отклонено.");
                if(result.ContainsKey("suggestions"))foreach(string suggestion in (IEnumerable)result["suggestions"])AddLog("Решение: "+suggestion);
                if(mode=="check"){
                    if(exportWindow!=null)exportWindow.Report("Результаты и метки на чертеже",-1,0,null,"marks");
                    try{ShowIssues(result);}
                    catch(COMException error){
                        TracePhase("marks.failed");
                        AddLog("CorelDRAW не смог нарисовать метки (0x"+error.ErrorCode.ToString("X8")+"). Результаты проверки доступны в списке.");
                        issueList.Items.Clear();issueMarkers.Clear();shownIssues.Clear();
                        foreach(Dictionary<string,object> issue in (IList)result["issues"]){
                            shownIssues.Add(issue);issueMarkers.Add(null);var point=(IList)issue["point"];
                            AddIssueItem(shownIssues.Count,(string)issue["kind"],(string)issue["layer"],Number(point[0]),Number(point[1]));
                        }
                        SetIssueVisibility(shownIssues.Count>0);
                    }
                }
                if(result.ContainsKey("saved_dxf")){
                    if(result.ContainsKey("film_layers"))foreach(Dictionary<string,object> detail in (IEnumerable)result["film_layers"])AddLog("Плёнка: "+detail["source"]+" → "+detail["layer"]+" · контуров: "+detail["entities"]);
                    status.Text="DXF сохранён. "+(result.ContainsKey("verification_summary")?(string)result["verification_summary"]:"");AddLog((string)result["saved_dxf"]);if(result["backup"]!=null)AddLog("Прежний файл: "+result["backup"]);}
                else {status.Text=mode=="check"?(issueMarkers.Count>0?"Найдены места: "+issueMarkers.Count+". Выберите строку.":"Проверка завершена: замечаний нет."):"Оптимизация рассчитана для DXF";AddLog(mode=="check"?(moved+nearMoved+trash+zeroMoved>0?"Уникальная геометрия сохранена; дубли и мелкие подконтуры находятся на технических слоях.":"Геометрия исходных объектов не изменена."):(moved+nearMoved+trash+zeroMoved>0?"Дубли и мелкие подконтуры сохранены на технических слоях. Ctrl+Z отменяет переносы.":"Геометрия исходного CDR не изменена. Оптимизация применяется при экспорте DXF."));}
                AddLog("Журнал сохранён.");
                TracePhase("run.done");operationCompleted=true;
            }catch(OperationCanceledException ex){cancelled=true;status.Text=ex.Message;AddLog(ex.Message);}
            catch(Exception ex){Failure(ex);}
            finally{
                Busy(false);mail.IsEnabled=job!=null;
                if(mode!="export"&&exportWindow!=null){
                    if(operationCompleted&&mode=="optimize")exportWindow.Report("Результаты оптимизации",1,1,null,"result");
                    if(exportOutcome!=null)UpdateCheckFindings(exportOutcome);
                    exportWindow.Finish(operationCompleted&&!cancelled,cancelled,status.Text,log.Text,null,job);
                }
                if(mode=="export"&&exportWindow!=null){
                    bool saved=exportOutcome!=null&&exportOutcome.ContainsKey("saved_dxf");
                    string path=saved?(string)exportOutcome["saved_dxf"]:null;
                    var lines=new List<string>();
                    if(saved){lines.Add("Файл: "+path);if(exportOutcome.ContainsKey("backup")&&exportOutcome["backup"]!=null)lines.Add("Резервная копия: "+exportOutcome["backup"]);lines.Add(summary.Text);}
                    if(exportOutcome!=null){
                        if(exportOutcome.ContainsKey("issue_counts")){var counts=(Dictionary<string,object>)exportOutcome["issue_counts"];var notes=new List<string>();foreach(var item in counts)notes.Add(IssueName(item.Key)+": "+item.Value);lines.Add("Замечания геометрии и DXF: "+(notes.Count>0?String.Join("; ",notes.ToArray()):"нет"));}
                        if(exportOutcome.ContainsKey("loop_repair")){var lr=(Dictionary<string,object>)exportOutcome["loop_repair"];if(Convert.ToInt32(lr["applied"])>0)lines.Add("Возвратные петли: исправлено "+lr["applied"]+". Исходный CDR не менялся.");}
                        if(exportOutcome.ContainsKey("route_report")){
                            var rr=exportOutcome["route_report"] as Dictionary<string,object>;
                            exportWindow.SetRouteReport(rr);
                            if(RouteReportPresentation.Rows(rr).Count==0)lines.Add(RouteReportPresentation.Text(rr));
                        }
                    }
                    if(job!=null)lines.Add("Журнал: "+job);
                    exportWindow.Finish(saved,cancelled,status.Text,String.Join("\n\n",lines.ToArray()),path,job,exportOutcome!=null&&exportOutcome.ContainsKey("verification_details")?(string)exportOutcome["verification_details"]:null);
                }
            }
        }
        async void SendReport() {
            if(busy||job==null)return;mail.IsEnabled=false;
            try {using(var process=StartWorker(true)){await Task.Run(()=>process.WaitForExit());if(process.ExitCode!=0)throw new IOException("Сервис не подтвердил приём отчёта.");}AddLog("Сервис принял отчёт для strannik.rvs@yandex.ru.");}
            catch(Exception ex){AddLog("Отчёт сохранён локально. "+ex.Message);mail.IsEnabled=true;}
        }
    }
}
