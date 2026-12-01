using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Threading;
using CorelDXFAlpha;

public class CaptureApp { public CaptureDoc ActiveDocument; }
public class CapturePages {
    public CaptureDoc Doc;
    public CapturePage this[int index] {get{return new CapturePage {Doc=Doc,Index=index};}}
}
public class CapturePage {
    public CaptureDoc Doc;public int Index;
    public void Activate(){Dispatcher.CurrentDispatcher.BeginInvoke(new Action(()=>Doc.ActivePage=this));}
}
public class CaptureDoc {
    public CaptureApp App;public string FullFileName="same-name.cdr";public CapturePage ActivePage;
    public CapturePages Pages;public bool RefuseActivation;
    public CaptureDoc(CaptureApp app){App=app;Pages=new CapturePages {Doc=this};ActivePage=Pages[1];}
    public void Activate(){if(!RefuseActivation)Dispatcher.CurrentDispatcher.BeginInvoke(new Action(()=>{App.ActiveDocument=this;ActivePage=Pages[1];}));}
}
public class CaptureNativeTest {
    [STAThread]public static int Main(string[] args){
        try{
            var dispatcher=Dispatcher.CurrentDispatcher;
            SynchronizationContext.SetSynchronizationContext(new DispatcherSynchronizationContext(dispatcher));
            var app=new CaptureApp();var source=new CaptureDoc(app);var other=new CaptureDoc(app);app.ActiveDocument=other;
            var panel=new AlphaPanel(app);var flags=BindingFlags.Instance|BindingFlags.NonPublic;
            typeof(AlphaPanel).GetField("job",flags).SetValue(panel,args[0]);Directory.CreateDirectory(args[0]);
            var same=typeof(AlphaPanel).GetMethod("SameDocument",BindingFlags.Static|BindingFlags.NonPublic);
            if((bool)same.Invoke(null,new object[]{source,other}))throw new Exception("Equal filenames are not document identity");
            if(!(bool)same.Invoke(null,new object[]{source,source}))throw new Exception("Same instance rejected");
            if(args[1]=="refuse")source.RefuseActivation=true;
            var task=(Task)typeof(AlphaPanel).GetMethod("RestoreCaptureSource",flags).Invoke(panel,new object[]{source,2});
            var frame=new DispatcherFrame();var timer=new DispatcherTimer {Interval=TimeSpan.FromMilliseconds(10)};
            timer.Tick+=(s,e)=>{if(task.IsCompleted)frame.Continue=false;};timer.Start();Dispatcher.PushFrame(frame);timer.Stop();
            if(args[1]=="refuse"){
                if(!task.IsFaulted||!Object.ReferenceEquals(app.ActiveDocument,other))throw new Exception("Wrong document accepted");
            }else{
                if(task.IsFaulted)throw task.Exception;
                if(!Object.ReferenceEquals(app.ActiveDocument,source)||source.ActivePage.Index!=2)throw new Exception("Page 2 not restored after queued activation");
            }
            Console.WriteLine("PASS "+args[1]);return 0;
        }catch(Exception e){Console.WriteLine(e);return 1;}
    }
}
