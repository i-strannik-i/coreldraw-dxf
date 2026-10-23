using System;
using System.IO;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;

namespace CorelDXFAlpha {
    public class AlphaPanel : UserControl {
        const string Version="0.13.1";
        dynamic app;
        TextBlock status,summary;
        TextBox log;
        CheckBox selected,optimized;
        Button export,check,preview,cancel,mail,clearMarks;
        Button updates;
        TextBlock updateStatus;
        bool checkingUpdates,startedUpdateCheck;
        string updateJob;
        Dictionary<string,object> updateInfo;
        DispatcherTimer updateTimer;
        ListBox issueList;
        dynamic checkedDocument;
        int checkedPage;
        double checkedScale;
        List<object> issueMarkers=new List<object>();
        bool busy,cancelled;
        string job;
        int serial,textCount,readShapes,skippedBitmaps;
        List<object> contours;
        dynamic scratch;
        JavaScriptSerializer json=new JavaScriptSerializer {MaxJsonLength=int.MaxValue,RecursionLimit=200};
        string Home {get{return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"CorelDXFAlpha");}}
        string Worker {get{return Path.Combine(Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location),"worker","CorelDXFAlpha.Worker.exe");}}
        public AlphaPanel():this(null){}
        public AlphaPanel(object application) {
            app=application;
            Background=new SolidColorBrush(Color.FromRgb(35,43,50));Foreground=Brushes.White;MinWidth=280;
            var root=new Grid {Margin=new Thickness(14)};
            root.RowDefinitions.Add(new RowDefinition {Height=GridLength.Auto});root.RowDefinitions.Add(new RowDefinition());
            var top=new StackPanel();root.Children.Add(top);
            top.Children.Add(new TextBlock {Text="CorelDXF Beta",FontSize=23,FontWeight=FontWeights.Bold});
            top.Children.Add(new TextBlock {Text=Version,Margin=new Thickness(0,5,0,14)});
            top.Children.Add(new TextBlock {Text="Экспорт текущего листа в миллиметрах. Результат: *.dxf",TextWrapping=TextWrapping.Wrap});
            selected=new CheckBox {Content="Только выделенные объекты",Foreground=Brushes.White,Margin=new Thickness(0,12,0,8)};top.Children.Add(selected);
            optimized=new CheckBox {Content="Оптимизировать DXF · допуск 0,1 мм",IsChecked=true,Foreground=Brushes.White,Margin=new Thickness(0,0,0,10)};top.Children.Add(optimized);
            var row=ThreeColumns();top.Children.Add(row);
            export=CellButton(row,0,"Экспорт",()=>Run("export"));
            check=CellButton(row,1,"Тест",()=>Run("check"));preview=CellButton(row,2,"Оптимизация",()=>Run("optimize"));
            cancel=Button(top,"Отменить",()=>{cancelled=true;if(job!=null)File.WriteAllText(Path.Combine(job,"cancel"),"");});cancel.IsEnabled=false;
            clearMarks=Button(top,"Убрать метки",ClearMarks);
            status=new TextBlock {Text="Готово. Откройте чертёж в CorelDRAW.",TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,10,0,8)};top.Children.Add(status);
            summary=new TextBlock {Text="",TextWrapping=TextWrapping.Wrap};top.Children.Add(summary);
            issueList=new ListBox {MaxHeight=145,Margin=new Thickness(0,6,0,0),Visibility=Visibility.Collapsed};top.Children.Add(issueList);
            issueList.SelectionChanged+=(s,e)=>{try{FocusIssue();}catch(Exception ex){AddLog("Не удалось показать место: "+ex.Message);}};
            log=new TextBox {IsReadOnly=true,TextWrapping=TextWrapping.Wrap,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Background=new SolidColorBrush(Color.FromRgb(27,34,40)),Foreground=Brushes.White,Margin=new Thickness(0,12,0,0)};
            Grid.SetRow(log,1);root.Children.Add(log);
            var bottom=new StackPanel();root.RowDefinitions.Add(new RowDefinition {Height=GridLength.Auto});Grid.SetRow(bottom,2);root.Children.Add(bottom);
            var journal=ThreeColumns();bottom.Children.Add(journal);
            CellButton(journal,0,"Открыть",()=>{Directory.CreateDirectory(job??Home);Process.Start("explorer.exe",job??Home);}).ToolTip="Открыть папку журнала";
            CellButton(journal,1,"Копировать",CopyLog).ToolTip="Копировать журнал";
            mail=CellButton(journal,2,"Отправить",SendReport);mail.ToolTip="Отправить отчёт на почту";mail.IsEnabled=false;
            updates=Button(bottom,"Установить обновление",UpdateAction);updates.Visibility=Visibility.Collapsed;
            updateStatus=new TextBlock {Text="Канал обновлений: бета",TextWrapping=TextWrapping.Wrap,FontSize=11};bottom.Children.Add(updateStatus);
            Content=root;
            Directory.CreateDirectory(Home);
            File.AppendAllText(Path.Combine(Home,"panel.log"),DateTime.UtcNow.ToString("o")+" PID="+Process.GetCurrentProcess().Id+" direct_host="+(application!=null)+Environment.NewLine);
            updateTimer=new DispatcherTimer {Interval=TimeSpan.FromHours(6)};updateTimer.Tick+=(s,e)=>CheckUpdates(false);
            Loaded+=async(s,e)=>{updateTimer.Start();if(startedUpdateCheck)return;startedUpdateCheck=true;await Task.Delay(2500);if(IsLoaded)CheckUpdates(false);};
            Unloaded+=(s,e)=>updateTimer.Stop();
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
                updateInfo=json.Deserialize<Dictionary<string,object>>(File.ReadAllText(Path.Combine(updateJob,"update.json")));
                bool available=Convert.ToBoolean(updateInfo["available"]);
                updates.Visibility=available?Visibility.Visible:Visibility.Collapsed;
                updateStatus.Text=available?"Доступна бета "+updateInfo["version"]+". Установка начнётся после закрытия Corel.":"Установлена актуальная бета "+Version;
            }catch(Exception error){updateInfo=null;updates.Visibility=Visibility.Collapsed;updateStatus.Text=manual?error.Message:"Проверка обновлений временно недоступна";}
            finally{checkingUpdates=false;updates.IsEnabled=true;}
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
        void CopyLog() {
            string text="CorelDXF Beta "+Version+Environment.NewLine+status.Text+Environment.NewLine+summary.Text+Environment.NewLine+Environment.NewLine+log.Text;
            if(job!=null)foreach(string filename in new string[]{"error.txt","panel-error.txt"}) {
                string file=Path.Combine(job,filename);
                if(File.Exists(file)){string details=File.ReadAllText(file);if(!text.Contains(details))text+=Environment.NewLine+details;}
            }
            Clipboard.SetText(text);AddLog("Журнал скопирован в буфер обмена.");
        }
        void Busy(bool value){busy=value;export.IsEnabled=check.IsEnabled=preview.IsEnabled=selected.IsEnabled=optimized.IsEnabled=clearMarks.IsEnabled=!value;issueList.IsEnabled=!value;cancel.IsEnabled=value;}
        void Failure(Exception error) {
            Busy(false);status.Text="Операция не завершена: "+error.Message;AddLog(error.ToString());mail.IsEnabled=true;
            if(job==null){job=Path.Combine(Home,"jobs",Guid.NewGuid().ToString("N"));Directory.CreateDirectory(job);}
            File.WriteAllText(Path.Combine(job,"panel-error.txt"),error.ToString());
        }
        bool IsTechnical(string layer){string n=layer.Trim().ToUpperInvariant();return n.StartsWith("_DXF_CHECK_")||n.StartsWith("_DXF_DUPLICATES");}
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
            if(cancelled)throw new OperationCanceledException("Чтение отменено.");
            if(!(bool)shape.Visible)return;
            int type=(int)shape.Type;
            if(type==9)return;
            if(type==7){foreach(dynamic child in shape.Shapes)await ReadShape(child,layer,rgb,scale,overrideColor,textColor);return;}
            if(type==5) {
                skippedBitmaps++;return;
            }
            if(type!=1&&type!=2&&type!=3&&type!=6)throw new InvalidDataException("Неподдерживаемый тип "+type+". Слой: "+layer);
            if(shape.PowerClip!=null)throw new InvalidDataException("Объекты PowerClip пока не поддерживаются. Слой: "+layer);
            if(type==6){
                // The entire working document is already an in-memory duplicate.
                int[] glyphColor=(int)shape.Fill.Type==1?Rgb(shape.Fill.UniformColor):rgb;
                shape.ConvertToCurves();textCount++;await ReadShape(shape,layer,rgb,scale,overrideColor,glyphColor);return;
            }
            int[] stroke=textColor??((int)shape.Outline.Type!=0?Rgb(shape.Outline.Color):rgb);
            int id=(int)shape.StaticID;
            foreach(dynamic part in shape.DisplayCurve.SubPaths){
                int count=(int)part.Segments.Count;if(count==0)continue;
                bool closed=(bool)part.Closed;
                var segments=Decode(part,scale);
                contours.Add(new Dictionary<string,object>{{"id",id},{"layer",layer},{"rgb",stroke},{"layer_rgb",rgb},{"layer_override_color",overrideColor},{"closed",closed},{"segments",segments}});
            }
            readShapes++;
            if(readShapes%30==0){status.Text="Чтение объектов: "+readShapes;await Dispatcher.Yield(DispatcherPriority.Background);if(cancelled)throw new OperationCanceledException("Чтение отменено.");}
        }
        void SelectedShapes(dynamic shape,HashSet<int> ids,List<object> output) {
            if(ids.Contains((int)shape.StaticID)){output.Add(shape);return;}
            if((int)shape.Type==7)foreach(dynamic child in shape.Shapes)SelectedShapes(child,ids,output);
        }
        async Task<Dictionary<string,object>> Capture(string mode) {
            if(app==null)throw new InvalidOperationException("Нет подключения к окну CorelDRAW.");
            if((int)app.Documents.Count==0)throw new InvalidOperationException("Откройте чертёж CorelDRAW.");
            dynamic doc=app.ActiveDocument;int page=(int)doc.ActivePage.Index;
            string source=(string)doc.FullFileName;
            if(mode=="export"&&String.IsNullOrWhiteSpace(source))throw new InvalidOperationException("Сначала сохраните CDR, чтобы выбрать папку DXF.");
            foreach(dynamic master in doc.MasterPage.Layers)foreach(dynamic shape in master.Shapes)if((int)shape.Type!=9)throw new InvalidDataException("Объекты мастер-страницы пока не поддерживаются.");
            double scale=Number(app.ConvertUnits(1,doc.Unit,3));serial=textCount=readShapes=skippedBitmaps=0;contours=new List<object>();scratch=null;
            checkedDocument=doc;checkedPage=page;checkedScale=scale;
            var selectedIds=new HashSet<int>();
            if(selected.IsChecked==true)foreach(dynamic shape in app.ActiveSelectionRange)selectedIds.Add((int)shape.StaticID);
            if(selected.IsChecked==true&&selectedIds.Count==0)throw new InvalidOperationException("Сначала выделите объекты в CorelDRAW.");
            try {
                scratch=doc.Duplicate();scratch.Pages[page].Activate();
                // Corel Duplicate() can reset units to inches. Read coordinates
                // using the duplicate's actual unit; markers use the source unit.
                double captureScale=Number(app.ConvertUnits(1,scratch.Unit,3));
                var sources=new List<object>();
                foreach(dynamic shape in scratch.ActivePage.Shapes) {
                    if(selected.IsChecked==true)SelectedShapes(shape,selectedIds,sources);else sources.Add(shape);
                }
                foreach(dynamic shape in sources){
                    dynamic layer=shape.Layer;string name=(string)layer.Name;
                    if(!(bool)layer.Visible||IsTechnical(name))continue;
                    int[] rgb=Rgb(layer.Color);
                    await ReadShape(shape,name,rgb,captureScale,(bool)layer.OverrideColor);
                }
            } finally {if(scratch!=null){scratch.Dirty=false;scratch.Close();scratch=null;doc.Activate();}}
            if((int)doc.ActivePage.Index!=page)throw new InvalidOperationException("Страница изменилась во время чтения. Повторите операцию.");
            if(skippedBitmaps>0)AddLog("Пропущено растровых изображений: "+skippedBitmaps+". Картинки не включаются в DXF; векторы и текст обрабатываются.");
            if(contours.Count==0)throw new InvalidOperationException("Нет видимых векторных контуров для обработки. Картинки не экспортируются в DXF.");
            return new Dictionary<string,object>{{"schema",1},{"product","CorelDXFAlpha"},{"channel","beta"},{"version",Version},{"units","mm"},{"mode",mode},{"source",source},{"page",page},{"scope",selected.IsChecked==true?"selection":"page"},{"optimize",optimized.IsChecked==true},{"host_pid",Process.GetCurrentProcess().Id},{"corel_version",(string)app.Version},{"text_objects_outlined",textCount},{"target",String.IsNullOrEmpty(source)?"":Path.Combine(Path.GetDirectoryName(source),Path.GetFileNameWithoutExtension(source)+".dxf")},{"contours",contours}};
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
            issueList.Items.Clear();issueMarkers.Clear();issueList.Visibility=Visibility.Collapsed;
            status.Text="Метки убраны. Дубли на технических слоях сохранены.";AddLog("Удалены только служебные метки текущей страницы. Ctrl+Z возвращает метки.");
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
        int Quarantine(Dictionary<string,object> result,Dictionary<string,object> packet) {
            var plan=(Dictionary<string,object>)result["quarantine_plan"];int count=Convert.ToInt32(plan["count"]);if(count==0)return 0;
            dynamic doc=checkedDocument;
            if(!Object.ReferenceEquals((object)app.ActiveDocument,(object)doc)||(int)doc.ActivePage.Index!=checkedPage)throw new InvalidOperationException("Документ изменился. Повторите тест.");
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
            doc.BeginCommandGroup("Автоперенос дублей CorelDXF Beta");
            try {
                var layers=new Dictionary<string,object>();
                foreach(var pair in prepared) {
                    dynamic shape=pair.Value[0];string name=(string)shape.Layer.Name;
                    if(!layers.ContainsKey(name)){dynamic target=doc.ActivePage.CreateLayer("_DXF_DUPLICATES__"+name+"__"+Guid.NewGuid().ToString("N").Substring(0,8));changed=true;target.Printable=false;target.Color.CopyAssign(shape.Layer.Color);layers[name]=target;}
                    if(pair.Value[1]==null)shape.MoveToLayer(layers[name]);
                    else {dynamic isolated=shape.Duplicate(0,0);isolated.Curve.CopyAssign(pair.Value[2]);isolated.MoveToLayer(layers[name]);shape.Curve.CopyAssign(pair.Value[1]);}
                }
                dynamic restored=app.CreateShapeRange();foreach(object shape in selection)restored.Add(shape);if(selection.Count>0)restored.CreateSelection();else doc.ClearSelection();
                doc.EndCommandGroup();
            }catch{doc.EndCommandGroup();if(changed)doc.Undo();throw;}
            finally{app.EventsEnabled=previousEvents;}
            AddLog("Автоматически перенесено дублей: "+count+". Каждый слой обработан отдельно. Технические слои _DXF_DUPLICATES__ исключены из DXF. Ctrl+Z отменяет перенос.");
            return count;
        }
        string IssueName(string kind) {
            switch(kind){case "duplicate":return "Дубль";case "cross_layer_duplicate":return "Дубль между слоями (проверить)";case "short":return "Сегмент короче 0,01 мм (проверить)";case "zero":return "Нулевой участок";case "overlap":return "Наложение";case "intersection":return "Пересечение / касание";case "open":return "Разрыв / открытый контур";case "gap":return "Внутренний разрыв";case "spike":return "Узкий возврат / шип (проверить)";default:return kind;}
        }
        void FocusIssue() {
            int index=issueList.SelectedIndex;if(index<0||index>=issueMarkers.Count)return;
            if((string)app.ActiveDocument.FullFileName!=(string)checkedDocument.FullFileName||(int)app.ActivePage.Index!=checkedPage)throw new InvalidOperationException("Вернитесь к проверенной странице.");
            dynamic marker=issueMarkers[index];app.ActiveWindow.ActiveView.SetViewPoint(marker.CenterX,marker.CenterY,800);
        }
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
        void ShowIssues(Dictionary<string,object> result) {
            issueList.Items.Clear();issueMarkers.Clear();issueList.Visibility=Visibility.Collapsed;
            dynamic doc=checkedDocument;
            if(!Object.ReferenceEquals((object)app.ActiveDocument,(object)doc)||(int)doc.ActivePage.Index!=checkedPage)throw new InvalidOperationException("Документ или страница изменились. Повторите тест.");
            var issues=(IList)result["issues"];var groups=(IEnumerable)result["marker_groups"];
            var old=OwnedMarks(doc.ActivePage);
            dynamic created=null;bool changed=false;doc.BeginCommandGroup("Метки проверки CorelDXF Beta");
            try {
                var occupied=new List<double[]>();
                foreach(Dictionary<string,object> group in groups){var p=(IList)group["point"];double px=Number(p[0]),py=Number(p[1]);occupied.Add(new double[]{px-2,py-2,px+2,py+2});}
                for(int i=0;i<issues.Count;i++)issueMarkers.Add(null);
                foreach(Dictionary<string,object> group in groups) {
                    if(created==null){created=doc.ActivePage.CreateLayer("_DXF_CHECK_ALPHA_"+Guid.NewGuid().ToString("N").Substring(0,8));created.Printable=false;changed=true;}
                    var point=(IList)group["point"];double px=Number(point[0]),py=Number(point[1]),x=px/checkedScale,y=py/checkedScale,r=2/checkedScale;
                    dynamic circle=created.CreateEllipse2(x,y,r,r);circle.Name="DXF_ALPHA_MARKER_V1";circle.Fill.ApplyNoFill();circle.Outline.Width=.3/checkedScale;circle.Outline.Color.RGBAssign(255,0,180);
                    var captions=new List<string>();foreach(object n in (IEnumerable)group["numbers"]){int index=Convert.ToInt32(n)-1;issueMarkers[index]=circle;captions.Add((index+1).ToString());}
                    dynamic label=created.CreateArtisticText(x+r,y+r,String.Join(",",captions.ToArray()));label.Name="DXF_ALPHA_MARKER_V1";label.Text.Story.Size=9;label.Fill.UniformColor.RGBAssign(255,0,180);
                    var box=LabelBox(px,py,Number(label.SizeWidth)*checkedScale,Number(label.SizeHeight)*checkedScale,occupied);occupied.Add(box);
                    label.Move(box[0]/checkedScale-Number(label.LeftX),box[1]/checkedScale-Number(label.BottomY));
                    double ex=Math.Max(box[0],Math.Min(px,box[2])),ey=Math.Max(box[1],Math.Min(py,box[3]));
                    dynamic leader=created.CreateLineSegment(x,y,ex/checkedScale,ey/checkedScale);leader.Name="DXF_ALPHA_MARKER_V1";leader.Outline.Width=.1/checkedScale;leader.Outline.Color.RGBAssign(255,0,180);
                }
                int number=0;
                foreach(Dictionary<string,object> issue in issues) {
                    number++;var point=(IList)issue["point"];
                    string description=number+". "+IssueName((string)issue["kind"])+" · "+issue["layer"]+" · X="+Number(point[0]).ToString("0.###")+" Y="+Number(point[1]).ToString("0.###")+" мм";
                    issueList.Items.Add(description);AddLog(description);
                }
                foreach(dynamic layer in old){layer.Editable=true;layer.Delete();changed=true;}
                if(created!=null)created.Editable=false;
                doc.EndCommandGroup();
            }catch{doc.EndCommandGroup();if(changed)doc.Undo();throw;}
            if(issueMarkers.Count>0){issueList.Visibility=Visibility.Visible;AddLog("Щёлкните строку ошибки для приближения. Розовые метки — отдельный непечатаемый слой; Ctrl+Z отменяет метки.");}
        }
        async Task<Dictionary<string,object>> Work(Dictionary<string,object> packet) {
            File.WriteAllText(Path.Combine(job,"geometry.json"),json.Serialize(packet));
            string result=Path.Combine(job,"result.json");if(File.Exists(result))File.Delete(result);
            var timer=new DispatcherTimer {Interval=TimeSpan.FromMilliseconds(250)};
            timer.Tick+=(s,e)=>{try {var data=json.Deserialize<Dictionary<string,object>>(File.ReadAllText(Path.Combine(job,"status.json")));status.Text=(string)data["message"];}catch{}};
            timer.Start();
            try {
                using(var process=StartWorker(false)){
                    await Task.Run(()=>{if(!process.WaitForExit(600000)){process.Kill();throw new TimeoutException("Обработчик не завершился за 10 минут. Corel не остановлен.");}});
                    if(cancelled)throw new OperationCanceledException("Операция отменена.");
                    if(process.ExitCode!=0){var state=json.Deserialize<Dictionary<string,object>>(File.ReadAllText(Path.Combine(job,"status.json")));throw new InvalidOperationException((string)state["message"]);}
                }
                return json.Deserialize<Dictionary<string,object>>(File.ReadAllText(result));
            }finally{timer.Stop();}
        }
        async void Run(string mode) {
            if(busy)return;
            Busy(true);cancelled=false;job=Path.Combine(Home,"jobs",Guid.NewGuid().ToString("N"));Directory.CreateDirectory(job);log.Clear();summary.Text="";mail.IsEnabled=false;
            try {
                status.Text="Чтение геометрии из CorelDRAW…";await Dispatcher.Yield(DispatcherPriority.Background);
                var packet=await Capture(mode);AddLog("Контуров: "+contours.Count+". Текст преобразован в копии: "+textCount+".");
                var result=await Work(packet);
                int moved=0;
                if(mode=="check") {
                    moved=Quarantine(result,packet);
                    if(moved>0) {
                        File.Copy(Path.Combine(job,"geometry.json"),Path.Combine(job,"geometry-before-quarantine.json"));
                        File.Copy(Path.Combine(job,"result.json"),Path.Combine(job,"result-before-quarantine.json"));
                        packet=await Capture(mode);result=await Work(packet);
                        result["duplicates_moved"]=moved;File.WriteAllText(Path.Combine(job,"result.json"),json.Serialize(result));
                    }
                }
                if(result.ContainsKey("needs_confirmation")){
                    if(MessageBox.Show("Найдены места для визуальной проверки:\n"+json.Serialize(result["issue_counts"])+"\nЭкспортировать с предупреждениями?","CorelDXF Beta",MessageBoxButton.YesNo,MessageBoxImage.Question)!=MessageBoxResult.Yes){status.Text="Экспорт не подтверждён. DXF не изменён.";return;}
                    packet["warnings_accepted"]=true;result=await Work(packet);
                }
                summary.Text="Контуры: "+result["contours"]+" · сегменты: "+result["segments_before"]+" → "+result["segments_after"];
                AddLog("Результаты проверки: "+json.Serialize(result["issue_counts"]));
                if(mode=="check")ShowIssues(result);
                if(result.ContainsKey("saved_dxf")){status.Text="DXF сохранён";AddLog((string)result["saved_dxf"]);if(result["backup"]!=null)AddLog("Прежний файл: "+result["backup"]);}
                else {status.Text=mode=="check"?(issueMarkers.Count>0?"Найдены места: "+issueMarkers.Count+". Выберите строку.":"Проверка завершена: замечаний нет."):"Оптимизация рассчитана для DXF";AddLog(mode=="check"?(moved>0?"Уникальная геометрия сохранена; лишние дубли находятся на технических слоях.":"Геометрия исходных объектов не изменена."):"Исходный CDR не изменён. Оптимизация применяется при экспорте DXF.");}
                AddLog("Журнал сохранён.");
            }catch(OperationCanceledException ex){status.Text=ex.Message;AddLog(ex.Message);}
            catch(Exception ex){Failure(ex);}
            finally{Busy(false);mail.IsEnabled=job!=null;}
        }
        async void SendReport() {
            if(busy||job==null)return;mail.IsEnabled=false;
            try {using(var process=StartWorker(true)){await Task.Run(()=>process.WaitForExit());if(process.ExitCode!=0)throw new IOException("Сервис не подтвердил приём отчёта.");}AddLog("Сервис принял отчёт для strannik.rvs@yandex.ru.");}
            catch(Exception ex){AddLog("Отчёт сохранён локально. "+ex.Message);mail.IsEnabled=true;}
        }
    }
}
