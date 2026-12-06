using System;
using System.Diagnostics;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows;
using System.Windows.Threading;
using CorelDXFAlpha;

public class PumpEmptyDocuments {public int Count {get{return 0;}}}
public class PumpEmptyApplication {public PumpEmptyDocuments Documents=new PumpEmptyDocuments();}
public class NativeMessagePumpTest {
    [StructLayout(LayoutKind.Sequential)]struct Message {
        public IntPtr hwnd;public uint message;public UIntPtr wParam;public IntPtr lParam;
        public uint time;public int x,y;public uint lPrivate;
    }
    [DllImport("user32.dll")]static extern bool PeekMessage(out Message msg,IntPtr hwnd,uint min,uint max,uint remove);
    [DllImport("user32.dll")]static extern bool TranslateMessage(ref Message msg);
    [DllImport("user32.dll")]static extern IntPtr DispatchMessage(ref Message msg);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern uint RegisterWindowMessage(string name);
    [DllImport("user32.dll")]static extern bool IsWindowEnabled(IntPtr hwnd);
    [DllImport("user32.dll")]static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern int GetClassName(IntPtr hwnd,System.Text.StringBuilder text,int capacity);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern IntPtr CreateWindowEx(uint ex,string name,string title,uint style,int x,int y,int width,int height,IntPtr parent,IntPtr menu,IntPtr instance,IntPtr data);
    [DllImport("user32.dll")]static extern bool DestroyWindow(IntPtr hwnd);
    [DllImport("user32.dll")]static extern bool PostMessage(IntPtr hwnd,uint message,IntPtr w,IntPtr l);
    static readonly BindingFlags Flags=BindingFlags.Instance|BindingFlags.NonPublic;
    static object Field(object obj,string name){return obj.GetType().GetField(name,Flags).GetValue(obj);}
    static void Check(bool value,string message){if(!value)throw new Exception(message);}
    [STAThread]public static int Main(string[] args){
        try{
            var host=new Window {Title="CorelDXF filtered native pump test",Left=-10000,Top=-10000,Width=200,Height=100,ShowActivated=false};
            var panel=new AlphaPanel(new PumpEmptyApplication());host.Content=panel;host.Show();
            IntPtr owner=Process.GetCurrentProcess().MainWindowHandle;
            uint dispatcherMessage=RegisterWindowMessage("DispatcherProcessQueue");
            IntPtr unrelated=args[0]=="window-filter"?CreateWindowEx(0,"STATIC","",0,0,0,0,0,new IntPtr(-3),IntPtr.Zero,IntPtr.Zero,IntPtr.Zero):IntPtr.Zero;
            if(args[0]=="window-filter")Check(unrelated!=IntPtr.Zero,"Unrelated native window absent");
            for(int attempt=0;attempt<3;attempt++){
                int delivered=0,ticks=0,uiThread=Thread.CurrentThread.ManagedThreadId;
                panel.Dispatcher.BeginInvoke(new Action(()=>{Check(Thread.CurrentThread.ManagedThreadId==uiThread,"Continuation left the UI thread");delivered++;}));
                var clock=new DispatcherTimer(DispatcherPriority.Normal) {Interval=TimeSpan.FromMilliseconds(20)};
                clock.Tick+=(s,e)=>ticks++;clock.Start();
                Message peek;PeekMessage(out peek,IntPtr.Zero,0,0,0);
                Check(delivered==0,"PM_NOREMOVE executed queued work");
                typeof(AlphaPanel).GetMethod("Run",Flags).Invoke(panel,new object[]{"export"});
                var window=(ExportProgressWindow)Field(panel,"exportWindow");
                IntPtr progress=new System.Windows.Interop.WindowInteropHelper(window).Handle;
                Check(window!=null&&window.IsVisible,"Progress window not shown");
                if(args[0]=="cancel")window.RequestCancel();
                // Keep a foreign native posted message pending. WPF Input /
                // Background priorities intentionally wait for it; export
                // startup, continuations and clocks must not depend on idle.
                if(unrelated!=IntPtr.Zero)PostMessage(unrelated,0x8011,IntPtr.Zero,IntPtr.Zero);
                var watch=Stopwatch.StartNew();int removed=0;
                int received=0;
                bool progressFirst=false;
                while((!(bool)Field(window,"completed")||ticks==0)&&watch.ElapsedMilliseconds<4000){
                    Message msg;
                    progressFirst=!progressFirst;
                    bool available=args[0]=="window-filter"
                        ?(progressFirst?PeekMessage(out msg,progress,0,0,1)||PeekMessage(out msg,owner,0,0,1):PeekMessage(out msg,owner,0,0,1)||PeekMessage(out msg,progress,0,0,1))
                        :PeekMessage(out msg,IntPtr.Zero,0,0,1);
                    if(available){
                        received++;
                        // A native host may consume a private registered WPF
                        // message without dispatching it. WPF's queue must
                        // still advance: no Dispatcher.Run/PushFrame here.
                        if(msg.message==dispatcherMessage||(msg.message==0x113&&!IsWindowVisible(msg.hwnd))){removed++;continue;}
                        TranslateMessage(ref msg);DispatchMessage(ref msg);
                    }else Thread.Sleep(1);
                }
                clock.Stop();
                var bridge=Field(panel,"nativeDispatcher");
                if(!(bool)Field(window,"completed")) {
                    Message pending;PeekMessage(out pending,IntPtr.Zero,0,0,0);
                    var name=new System.Text.StringBuilder(256);GetClassName(pending.hwnd,name,256);
                    Console.WriteLine("PENDING hwnd="+pending.hwnd+" class="+name+" msg="+pending.message.ToString("X")+" wParam="+pending.wParam);
                    foreach(string field in new[]{"_postedProcessingType","_disableProcessingCount","_hasShutdownStarted","_isWin32TimerSet"})Console.WriteLine(field+"="+typeof(Dispatcher).GetField(field,Flags).GetValue(panel.Dispatcher));
                    var queue=typeof(Dispatcher).GetField("_queue",Flags).GetValue(panel.Dispatcher);
                    Console.WriteLine("QUEUE="+queue.GetType().GetProperty("MaxPriority",BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic).GetValue(queue,null));
                }
                Check((bool)Field(window,"completed"),"Native host consumed DispatcherProcessQueue; export never started (removed="+removed+", received="+received+", delivered="+Field(bridge,"<Delivered>k__BackingField")+", callbacks="+delivered+", ticks="+ticks+", job="+Field(panel,"job")+")");
                Check(delivered==1,"Queued work was lost or dispatched twice");
                Check(ticks>0,"WPF timer stalled in native host");
                window.Close();
                Check(Field(panel,"exportWindow")==null,"Progress reference retained");
                Check(((System.Collections.IDictionary)Field(bridge,"pulses")).Count==0,"Native progress timer retained after close");
                Check(IsWindowEnabled(owner),"Owner stayed disabled");
            }
            if(unrelated!=IntPtr.Zero)DestroyWindow(unrelated);
            host.Close();Console.WriteLine("PASS filtered native pump "+args[0]);return 0;
        }catch(Exception e){Console.WriteLine(e);return 1;}
    }
}
