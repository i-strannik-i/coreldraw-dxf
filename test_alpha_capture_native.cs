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
public class NoColorValue {
    public int Type {get{return 0;}}
    public object GetCopy(){throw new Exception("Unassigned outline color must not be converted to RGB");}
}
public class NoColorOutline {public int Type=1;public NoColorValue Color=new NoColorValue();public double Width=.2;}
public class NoColorLayer {public string Name="OUT";public bool Visible=true,Printable=true,Editable=true;}
public class NoColorNode {public double PositionX,PositionY;}
public class NoColorSegment {
    public int Type=0;public NoColorNode StartNode,EndNode;
    public NoColorSegment(double x,double y,double u,double v){StartNode=new NoColorNode {PositionX=x,PositionY=y};EndNode=new NoColorNode {PositionX=u,PositionY=v};}
}
public class NoColorPart {
    public bool Closed=true;
    public List<NoColorSegment> Segments=new List<NoColorSegment> {new NoColorSegment(0,0,10,0),new NoColorSegment(10,0,10,10),new NoColorSegment(10,10,0,0)};
}
public class NoColorCurve {public List<NoColorPart> SubPaths=new List<NoColorPart> {new NoColorPart()};}
public class NoColorShape {
    public bool Visible=true,Locked=false;public int Type=3,StaticID=77;public object PowerClip=null;
    public NoColorLayer Layer=new NoColorLayer();public NoColorOutline Outline=new NoColorOutline();public NoColorCurve DisplayCurve=new NoColorCurve();
}
public class CaptureNativeTest {
    [STAThread]public static int Main(string[] args){
        try{
            var dispatcher=Dispatcher.CurrentDispatcher;
            SynchronizationContext.SetSynchronizationContext(new DispatcherSynchronizationContext(dispatcher));
            var app=new CaptureApp();var source=new CaptureDoc(app);var other=new CaptureDoc(app);app.ActiveDocument=other;
            var panel=new AlphaPanel(app);var flags=BindingFlags.Instance|BindingFlags.NonPublic;
            typeof(AlphaPanel).GetField("job",flags).SetValue(panel,args[0]);Directory.CreateDirectory(args[0]);
            if(args[1]=="no-color"){
                typeof(AlphaPanel).GetField("contours",flags).SetValue(panel,new List<object>());
                var read=(Task)typeof(AlphaPanel).GetMethod("ReadShape",flags).Invoke(panel,new object[]{new NoColorShape(),"OUT",new int[]{12,34,56},1.0,false,null});
                read.GetAwaiter().GetResult();
                var paths=(List<object>)typeof(AlphaPanel).GetField("contours",flags).GetValue(panel);
                var excluded=(List<object>)typeof(AlphaPanel).GetField("excludedObjects",flags).GetValue(panel);
                if(paths.Count!=1||excluded.Count!=0)throw new Exception("A valid curve without an assigned outline color was excluded");
                var row=(Dictionary<string,object>)paths[0];var rgb=(int[])row["rgb"];
                if(rgb[0]!=12||rgb[1]!=34||rgb[2]!=56||(int)row["id"]!=77||!(bool)row["closed"])throw new Exception("Geometry or layer color changed");
                Console.WriteLine("PASS no-color");return 0;
            }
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
