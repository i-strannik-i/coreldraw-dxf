using System;
using System.Diagnostics;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Threading;
using CorelDXFAlpha;

public class EmptyExportDocuments {public int Count {get{return 0;}}}
public class EmptyExportApplication {public EmptyExportDocuments Documents=new EmptyExportDocuments();}
public class ExportLaunchNativeTest {
    [DllImport("user32.dll")]static extern bool IsWindowEnabled(IntPtr window);
    static readonly BindingFlags Flags=BindingFlags.Instance|BindingFlags.NonPublic;
    static object Field(object obj,string name){return obj.GetType().GetField(name,Flags).GetValue(obj);}
    static void Check(bool value,string message){if(!value)throw new Exception(message);}
    [STAThread]public static int Main(string[] args){
        try{
            var host=new Window {Title="CorelDXF launch test",Left=-10000,Top=-10000,Width=200,Height=100,ShowActivated=false};
            var panel=new AlphaPanel(new EmptyExportApplication());host.Content=panel;host.Show();
            IntPtr owner=Process.GetCurrentProcess().MainWindowHandle;
            Check(owner!=IntPtr.Zero,"Native owner absent");
            for(int attempt=0;attempt<2;attempt++){
                bool returned=false,nested=false;int ticks=0;
                var frame=new DispatcherFrame();
                var timer=new DispatcherTimer(DispatcherPriority.Send) {Interval=TimeSpan.FromMilliseconds(20)};
                timer.Tick+=(s,e)=>{
                    var active=Field(panel,"exportWindow") as ExportProgressWindow;
                    if(!returned){nested=true;if(active!=null){active.Finish(false,true,"watchdog","",null,null);active.Close();}frame.Continue=false;return;}
                    if(active!=null&&(bool)Field(active,"completed"))frame.Continue=false;
                    if(++ticks>250){frame.Continue=false;}
                };
                timer.Start();
                typeof(AlphaPanel).GetMethod("Run",Flags).Invoke(panel,new object[]{args[0].StartsWith("check-")?"check":"export"});
                returned=true;
                Check(!nested,"Export nested a modal dispatcher before returning to the native host");
                var window=(ExportProgressWindow)Field(panel,"exportWindow");
                Check(window!=null&&window.IsVisible,"Progress window not shown");
                Check(!IsWindowEnabled(owner),"Document editing was not blocked");
                if(args[0].EndsWith("cancel"))window.RequestCancel();
                Dispatcher.PushFrame(frame);timer.Stop();
                Check((bool)Field(window,"completed"),"Export launch never ran or cancellation did not finish");
                if(args[0].EndsWith("cancel"))Check(Field(panel,"job")==null,"Cancelled launch still created a job");
                window.Close();
                Check(Field(panel,"exportWindow")==null,"Closed progress window retained");
                Check(IsWindowEnabled(owner),"Document editing stayed blocked");
            }
            host.Close();Console.WriteLine("PASS "+args[0]);return 0;
        }catch(Exception e){Console.WriteLine(e);return 1;}
    }
}
