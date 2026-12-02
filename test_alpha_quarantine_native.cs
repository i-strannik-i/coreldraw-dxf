// Exercise the real WPF panel's relocation method against a small Corel API double.
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Web.Script.Serialization;
using CorelDXFAlpha;

public class FakeColor { public void CopyAssign(object color){} public void RGBAssign(int r,int g,int b){} }
public class FakeFill {public FakeColor UniformColor=new FakeColor();public void ApplyNoFill(){}public void ApplyUniformFill(object color){} }
public class FakeStory {public double Size;}
public class FakeText {public FakeStory Story=new FakeStory();}
public class FakeOutline {public double Width;public FakeColor Color=new FakeColor();}
public class FakeLayer {
    public bool Deleted=false;public void Delete(){Deleted=true;}public void Activate(){}
    public string Name;public bool Editable=true,Printable=true,Visible=true,OverrideColor=false;
    public List<FakeShape> Shapes=new List<FakeShape>();
    public FakeShape CreateRectangle2(double x,double y,double w,double h){var shape=new FakeShape {Layer=this,LeftX=x,BottomY=y,SizeWidth=w,SizeHeight=h};Shapes.Add(shape);return shape;}
    public FakeShape CreateEllipse2(double x,double y,double rx,double ry){return CreateRectangle2(x-rx,y-ry,rx*2,ry*2);}
    public FakeShape CreateLineSegment(double x,double y,double x2,double y2){return CreateRectangle2(x,y,x2-x,y2-y);}
    public FakeShape CreateArtisticText(double x,double y,string text,int language=0,int charset=0,string font="Arial",float size=9.0f){return CreateRectangle2(x,y,1,1);}
    public FakeColor Color=new FakeColor();
}
public class FakeNode { public double PositionX,PositionY; }
public class FakeSegment {
    public int Type=0;public FakeNode StartNode,EndNode;
    public double[] C1,C2;
    public void GetStartingControlPointPosition(out double x,out double y){x=C1[0];y=C1[1];}
    public void GetEndingControlPointPosition(out double x,out double y){x=C2[0];y=C2[1];}
}
public class FakePath {
    public bool Closed;public List<FakeSegment> Segments=new List<FakeSegment>();
    public double X,Y;
    public void AppendLineSegment(double x,double y){Segments.Add(new FakeSegment {StartNode=new FakeNode {PositionX=X,PositionY=Y},EndNode=new FakeNode {PositionX=x,PositionY=y}});X=x;Y=y;}
    public void AppendCurveSegment2(double x,double y,double x1,double y1,double x2,double y2){AppendLineSegment(x,y);var s=Segments.Last();s.Type=1;s.C1=new double[]{x1,y1};s.C2=new double[]{x2,y2};}
    public FakeCurve GetCopy(){var c=new FakeCurve();c.SubPaths.Add(this);return c;}
}
public class FakeCurve {
    public List<FakePath> SubPaths=new List<FakePath>();
    public FakePath CreateSubPath(double x,double y){var p=new FakePath {X=x,Y=y};SubPaths.Add(p);return p;}
    public void AppendCurve(FakeCurve c){SubPaths.AddRange(c.SubPaths);}
    public void CopyAssign(object c){SubPaths=new List<FakePath>(((FakeCurve)c).SubPaths);}
}
public class FakeCustom {public string TypeID="Unknown";}
public class FakeShape {
    public int StaticID,Type=3;public bool Locked=false,Visible=true;public FakeLayer Layer;
    public FakeCustom Custom=new FakeCustom();public object PowerClip=null;public string Name;public double LeftX=10,BottomY=20,SizeWidth=30,SizeHeight=40;
    public FakeText Text=new FakeText();public FakeFill Fill=new FakeFill();public FakeOutline Outline=new FakeOutline();
    public FakeCurve Curve=new FakeCurve();public FakePage Page;
    public FakeCurve DisplayCurve {get{return Curve;}}
    public List<FakeShape> Shapes=new List<FakeShape>();
    public void MoveToLayer(object layer){Layer=(FakeLayer)layer;}
    public FakeShape Duplicate(double x,double y){
        var s=new FakeShape {StaticID=100+Page.Shapes.Count,Layer=Layer,Page=Page};
        s.Curve.CopyAssign(Curve);Page.Shapes.Add(s);return s;
    }
}
public class FakePage {
    public int Index=1;public List<FakeShape> Shapes=new List<FakeShape>();
    public List<FakeLayer> Layers=new List<FakeLayer>();
    public List<FakeLayer> Created=new List<FakeLayer>();
    public FakeLayer CreateLayer(string name){var l=new FakeLayer {Name=name};Created.Add(l);return l;}
}
public class FakeDocument {
    public FakeApplication App;
    public FakePage ActivePage=new FakePage();
    public int Unit=3;public FakeWindow ActiveWindow=new FakeWindow();
    public void BeginCommandGroup(string name){}
    public void EndCommandGroup(){}
    public void Undo(){}
    public void ClearSelection(){if(App!=null)App.ActiveSelectionRange.Clear();}
}
public class FakeWindow { public FakeView ActiveView=new FakeView(); }
public class FakeView {
    public double[] Last;public int Calls=0;
    public void SetViewArea(double x,double y,double w,double h){Last=new double[]{x,y,w,h};Calls++;}
}
public class FakeRange {
    public FakeApplication App;public List<FakeShape> Items=new List<FakeShape>();
    public void Add(object shape){Items.Add((FakeShape)shape);}
    public void CreateSelection(){if(App!=null){App.ActiveSelectionRange.Clear();App.ActiveSelectionRange.AddRange(Items);}}
}
public class FakeApplication {
    public FakeDocument ActiveDocument=new FakeDocument();public bool EventsEnabled=true;
    public List<FakeShape> ActiveSelectionRange=new List<FakeShape>();
    public FakeCurve CreateCurve(object doc){return new FakeCurve();}
    public FakeApplication(){ActiveDocument.App=this;}
    public FakeColor CreateRGBColor(int r,int g,int b){return new FakeColor();}
    public FakeRange CreateShapeRange(){return new FakeRange {App=this};}
    public double ConvertUnits(double value,int from,int to){return value*(from==0?25.4:1);}
}
public class NativeRelocationTest {
    static void Require(bool ok,string message){if(!ok)throw new Exception(message);}
    static void Set(object panel,string name,object value){typeof(AlphaPanel).GetField(name,BindingFlags.Instance|BindingFlags.NonPublic).SetValue(panel,value);}
    static double N(object value){return Convert.ToDouble(value);}
    [STAThread] public static int Main(string[] args){
        try {
            var json=new JavaScriptSerializer {MaxJsonLength=int.MaxValue};
            var input=json.Deserialize<Dictionary<string,object>>(File.ReadAllText(args[0]));
            var packet=(Dictionary<string,object>)input["packet"];
            var result=(Dictionary<string,object>)input["result"];
            var app=new FakeApplication();var page=app.ActiveDocument.ActivePage;
            var shapes=new Dictionary<int,FakeShape>();
            foreach(Dictionary<string,object> c in (IEnumerable)packet["contours"]){
                int id=Convert.ToInt32(c["id"]);FakeShape shape;
                if(!shapes.TryGetValue(id,out shape)){
                    shape=new FakeShape {StaticID=id,Layer=new FakeLayer {Name=(string)c["layer"]},Page=page};
                    shapes[id]=shape;page.Shapes.Add(shape);
                }
                var path=new FakePath {Closed=(bool)c["closed"]};
                foreach(IList segment in (IEnumerable)c["segments"]){
                    var pts=(IList)segment[1];var a=(IList)pts[0];var b=(IList)pts[3];
                    path.Segments.Add(new FakeSegment {StartNode=new FakeNode {PositionX=N(a[0]),PositionY=N(a[1])},EndNode=new FakeNode {PositionX=N(b[0]),PositionY=N(b[1])}});
                }
                shape.Curve.SubPaths.Add(path);
            }
            string scenario=args[1];
            if(scenario=="locked"||scenario=="repairlocked")shapes[1].Locked=true;
            if(scenario=="stale"||scenario=="repairstale")shapes[1].Curve.SubPaths[0].Segments[0].StartNode.PositionX+=1;
            var panel=new AlphaPanel(app);Set(panel,"checkedDocument",app.ActiveDocument);Set(panel,"checkedPage",1);Set(panel,"checkedScale",1.0);
            if(scenario.StartsWith("zeros")){
                string job=Path.Combine(Path.GetDirectoryName(args[0]),"zero-job");Directory.CreateDirectory(job);Set(panel,"job",job);
                var method=typeof(AlphaPanel).GetMethod("SeparateZeros",BindingFlags.Instance|BindingFlags.NonPublic);
                int separated=(int)method.Invoke(panel,new object[]{result,packet});
                Require(separated==2,"Wrong zero count");
                Require(shapes[1].Curve.SubPaths.Count==2,"Unchanged compound path was lost");
                Require(shapes[1].Curve.SubPaths[0].Segments.Count==4,"Zero was not removed from large contour");
                Require(shapes[1].Layer.Name=="CUT_OUT","Working shape moved");
                Require(shapes[2].Layer.Name.StartsWith("_DXF_ZERO__"),"Whole zero object was not relocated");
                Require(page.Created.All(l=>!l.Printable),"Zero layer can export");
                Require(page.Created.SelectMany(l=>l.Shapes).Any(m=>m.Name!=null&&m.Name.StartsWith("DXF_ZERO_V1|")),"Zero marker metadata missing");
                Require(File.Exists(Path.Combine(job,"zero-separation.json")),"Zero archive missing");
                var undo=typeof(AlphaPanel).GetMethod("RestoreZeroRepair",BindingFlags.Instance|BindingFlags.NonPublic);
                if(scenario=="zerosstale"){
                    shapes[1].Curve.SubPaths[0].Segments[0].StartNode.PositionX+=.5;
                    bool denied=false;try{undo.Invoke(panel,null);}catch(TargetInvocationException ex){denied=ex.InnerException is UserActionRequiredException;}
                    Require(denied&&!page.Created.Any(l=>l.Deleted),"Changed source was overwritten");
                }else if(scenario=="zeroswrongdoc"){
                    app.ActiveDocument=new FakeDocument();bool denied=false;try{undo.Invoke(panel,null);}catch(TargetInvocationException ex){denied=ex.InnerException is UserActionRequiredException;}
                    Require(denied&&!page.Created.Any(l=>l.Deleted),"Wrong document was changed");
                }else{
                    // A change elsewhere must survive this targeted restoration.
                    var unrelated=new FakeShape {Name="User edit"};page.Shapes.Add(unrelated);
                    undo.Invoke(panel,null);
                    Require(shapes[1].Curve.SubPaths[0].Segments.Count==5,"Zero segment not restored");
                    Require(shapes[2].Layer.Name=="CUT_OUT","Whole zero object not restored");
                    Require(page.Created.All(l=>l.Deleted),"Technical archive not removed after restoration");
                    Require(page.Shapes.Contains(unrelated),"Unrelated user edit was undone");
                }
                Console.WriteLine("PASS zeros");return 0;
            }
            if(scenario=="emptymessage"){
                var method=typeof(AlphaPanel).GetMethod("EmptyCaptureMessage",BindingFlags.Instance|BindingFlags.NonPublic);
                var cut=new FakeLayer {Name="CUT_OUT",Printable=false};var info=new FakeLayer {Name="INFO",Printable=false};
                var roots=new List<object>{new FakeShape {Layer=cut},new FakeShape {Layer=info}};
                string message=(string)method.Invoke(panel,new object[]{roots});
                Require(message.Contains("CUT_OUT")&&message.Contains("выключена печать")&&message.Contains("значок принтера"),"Nonprinting layer guidance missing");
                Require(!cut.Printable&&!info.Printable,"Message changed layer settings");
                cut.Printable=true;cut.Visible=false;
                Require(((string)method.Invoke(panel,new object[]{roots})).Contains("слой скрыт"),"Hidden layer guidance missing");
                string technical=(string)method.Invoke(panel,new object[]{new List<object>{new FakeShape {Layer=new FakeLayer {Name="_DXF_TRASH__TEST"}}}});
                Require(technical.Contains("Служебные слои")&&!technical.Contains("включите значок принтера"),"Technical layers incorrectly offered for export");
                Set(panel,"excludedObjects",new List<object>{new Dictionary<string,object>{{"reason","Растровое изображение"}}});
                string unsupported=(string)method.Invoke(panel,new object[]{new List<object>{new FakeShape {Type=5,Layer=new FakeLayer {Name="CUT_OUT"}}}});
                Require(unsupported.Contains("Растровое изображение")&&unsupported.Contains("векторные контуры"),"Bitmap guidance missing");
                string job=Path.Combine(Path.GetDirectoryName(args[0]),"empty-message-job");Directory.CreateDirectory(job);Set(panel,"job",job);
                typeof(AlphaPanel).GetMethod("Failure",BindingFlags.Instance|BindingFlags.NonPublic).Invoke(panel,new object[]{new UserActionRequiredException(message)});
                Require(!File.Exists(Path.Combine(job,"panel-error.txt")),"Expected filter state was reported as a technical exception");
                var status=(System.Windows.Controls.TextBlock)typeof(AlphaPanel).GetField("status",BindingFlags.Instance|BindingFlags.NonPublic).GetValue(panel);
                var log=(System.Windows.Controls.TextBox)typeof(AlphaPanel).GetField("log",BindingFlags.Instance|BindingFlags.NonPublic).GetValue(panel);
                Require(status.Text==message&&log.Text=="","Guidance must appear only in status");
                Require(File.ReadAllText(Path.Combine(job,"panel-note.txt"))==message,"Diagnostic note missing");
                Console.WriteLine("PASS emptymessage");return 0;
            }
            if(scenario=="restoreselection"){
                var method=typeof(AlphaPanel).GetMethod("RestoreSourceSelection",BindingFlags.Instance|BindingFlags.NonPublic);
                shapes[1].Layer=new FakeLayer {Name="_DXF_UNSUPPORTED__TEST",Printable=false};
                method.Invoke(panel,new object[]{app.ActiveDocument,new HashSet<int>{1,2}});
                Require(app.ActiveSelectionRange.Count==1&&app.ActiveSelectionRange[0].StaticID==2,"Technical marker replaced original selection");
                shapes[1].Layer=new FakeLayer {Name="CUT_OUT"};method.Invoke(panel,new object[]{app.ActiveDocument,new HashSet<int>{1}});
                Require(app.ActiveSelectionRange.Count==1&&app.ActiveSelectionRange[0].StaticID==1,"Undo selection not restored");
                method.Invoke(panel,new object[]{app.ActiveDocument,new HashSet<int>()});Require(app.ActiveSelectionRange.Count==0,"Empty selection not restored");
                Console.WriteLine("PASS restoreselection");return 0;
            }
            if(scenario=="exclusions"){
                var reason=typeof(AlphaPanel).GetMethod("ExclusionReason",BindingFlags.Instance|BindingFlags.NonPublic);
                foreach(int type in new int[]{5,9,12,17,20,21,24,25,27}){
                    var item=new FakeShape {Type=type,Layer=new FakeLayer {Name="CUT_OUT"}};
                    Require(reason.Invoke(panel,new object[]{item})!=null,"Exclusion missing for "+type);
                }
                var bs=new FakeShape {Type=21,Layer=new FakeLayer {Name="CUT_OUT"}};bs.Custom.TypeID="B-Spline Curve";
                Require(reason.Invoke(panel,new object[]{bs})==null,"Recognized B-spline excluded");
                bs.PowerClip=new object();Require(reason.Invoke(panel,new object[]{bs})!=null,"PowerClip content included");
                Require(page.Created.Count==0,"Exclusion changed document");Console.WriteLine("PASS exclusions");return 0;
            }
            if(scenario=="captureplan"){
                var method=typeof(AlphaPanel).GetMethod("NeedsTextCopy",BindingFlags.Instance|BindingFlags.NonPublic);
                var layer=new FakeLayer {Name="CUT_OUT"};var vector=new FakeShape {Type=3,Layer=layer};
                Require(!(bool)method.Invoke(panel,new object[]{vector}),"Vector capture would duplicate document");
                var text=new FakeShape {Type=6,Layer=layer};Require((bool)method.Invoke(panel,new object[]{text}),"Live text lost conversion");
                var group=new FakeShape {Type=7,Layer=layer};group.Shapes.Add(text);Require((bool)method.Invoke(panel,new object[]{group}),"Grouped text missed");
                text.Visible=false;Require(!(bool)method.Invoke(panel,new object[]{group}),"Hidden text would duplicate document");text.Visible=true;
                text.Layer=new FakeLayer {Name="_DXF_UNSUPPORTED__TEST"};Require(!(bool)method.Invoke(panel,new object[]{group}),"Technical marker text would duplicate document");
                text.Layer=new FakeLayer {Name="INFO",Printable=false};Require(!(bool)method.Invoke(panel,new object[]{text}),"Nonprintable text would duplicate document");
                text.Layer=new FakeLayer {Name="INFO"};Require((bool)method.Invoke(panel,new object[]{text}),"Printable INFO text omitted");
                Console.WriteLine("PASS captureplan");return 0;
            }
            if(scenario=="unsupported"||scenario=="unsupportedlocked"){
                var custom=new FakeShape {StaticID=77,Type=21,Layer=new FakeLayer {Name="CUT_OUT"},Locked=scenario=="unsupportedlocked"};
                bool denied=false;object records=null;
                try{records=typeof(AlphaPanel).GetMethod("MoveUnsupported",BindingFlags.Instance|BindingFlags.NonPublic).Invoke(panel,new object[]{app.ActiveDocument,new List<object>{custom},1.0});}
                catch(TargetInvocationException){denied=true;}
                Require(denied==(scenario=="unsupportedlocked"),"Wrong unsupported lock validation");
                Require(app.EventsEnabled,"Unsupported relocation did not restore events");
                if(!denied){
                    Require(((IList)records).Count==1,"Missing unsupported record");
                    Require(custom.Layer.Name.StartsWith("_DXF_UNSUPPORTED__CUT_OUT__ID77__"),"Wrong technical layer name");
                    Require(!custom.Layer.Printable,"Unsupported object would export");
                    Require(custom.Type==21&&custom.LeftX==10&&custom.BottomY==20&&custom.SizeWidth==30&&custom.SizeHeight==40,"Unsupported object changed");
                    Require(custom.Layer.Shapes.Count==5&&custom.Layer.OverrideColor&&custom.Layer.Shapes[0].Name=="DXF_UNSUPPORTED_MARKER_V2","Missing marker");
                    var found=new List<object>();typeof(AlphaPanel).GetMethod("FindUnsupported",BindingFlags.Instance|BindingFlags.NonPublic).Invoke(panel,new object[]{custom,found});
                    Require(found.Count==0,"Technical object would be quarantined twice");
                }else Require(page.Created.Count==0,"Locked object created technical layer");
                Console.WriteLine("PASS "+scenario);return 0;
            }
            if(scenario.StartsWith("repair")){
                int before=shapes[1].Curve.SubPaths[0].Segments.Count;bool denied=false;
                try{typeof(AlphaPanel).GetMethod("ApplyShortRepair",BindingFlags.Instance|BindingFlags.NonPublic).Invoke(panel,new object[]{result,packet});}
                catch(TargetInvocationException ex){denied=true;if(scenario=="repair")Console.Error.WriteLine(ex.InnerException);}
                Require(denied==(scenario!="repair"),"Repair validation outcome wrong");
                Require(shapes[1].Curve.SubPaths[0].Segments.Count==before-(denied?0:1),"Wrong repaired segment count");
                Require(shapes[1].Curve.SubPaths.Count==2,"Compound path lost");
                Require(app.EventsEnabled,"Repair did not restore events");
                Console.WriteLine("PASS "+scenario);return 0;
            }
            if(scenario=="context"){
                int owner=System.Threading.Thread.CurrentThread.ManagedThreadId,resumed=0;
                var frame=new System.Windows.Threading.DispatcherFrame();
                System.Threading.SynchronizationContext.SetSynchronizationContext(null);
                Action probe=async()=>{await System.Threading.Tasks.Task.Run(()=>System.Threading.Thread.Sleep(10));resumed=System.Threading.Thread.CurrentThread.ManagedThreadId;frame.Continue=false;};
                typeof(AlphaPanel).GetMethod("StartOnCorelThread",BindingFlags.Instance|BindingFlags.NonPublic).Invoke(panel,new object[]{probe});
                Require(System.Threading.SynchronizationContext.Current==null,"Native caller context not restored");
                System.Windows.Threading.Dispatcher.PushFrame(frame);
                Require(resumed==owner,"Worker continuation escaped the Corel UI thread");
                Console.WriteLine("PASS context");return 0;
            }
            if(scenario=="focus"){
                double x=8736.2441,y=-2160.4839;
                Set(panel,"shownIssues",new List<Dictionary<string,object>>{new Dictionary<string,object>{{"point",new object[]{x,y}}}});
                var list=(System.Windows.Controls.ListBox)typeof(AlphaPanel).GetField("issueList",BindingFlags.Instance|BindingFlags.NonPublic).GetValue(panel);
                list.Items.Add("53");list.SelectedIndex=0;
                var focus=typeof(AlphaPanel).GetMethod("FocusIssue",BindingFlags.Instance|BindingFlags.NonPublic);
                var view=app.ActiveDocument.ActiveWindow.ActiveView;
                Set(panel,"busy",true);
                int before=view.Calls;
                typeof(AlphaPanel).GetMethod("TryFocusIssue",BindingFlags.Instance|BindingFlags.NonPublic).Invoke(panel,null);
                Require(before==view.Calls,"Busy navigation ran");Set(panel,"busy",false);
                focus.Invoke(panel,null);int calls=view.Calls;focus.Invoke(panel,null);
                Require(view.Calls==calls+1,"Repeated navigation did not run");
                Require(Math.Abs(view.Last[0]+view.Last[2]/2-x)<1e-8,"Wrong X navigation");
                Require(Math.Abs(view.Last[1]+view.Last[3]/2-y)<1e-8,"Wrong negative Y navigation");
                app.ActiveDocument.Unit=0;focus.Invoke(panel,null);
                Require(Math.Abs((view.Last[0]+view.Last[2]/2)*25.4-x)<1e-8,"Unit change shifts navigation");
                app.ActiveDocument=new FakeDocument();bool blocked=false;
                try{focus.Invoke(panel,null);}catch(TargetInvocationException){blocked=true;}
                Require(blocked,"Wrong document was not blocked");
                Console.WriteLine("PASS focus");return 0;
            }
            bool rejected=false;
            string planKey=args.Length>2?args[2]:"trash_plan";
            string prefix=planKey=="near_duplicate_plan"?"_DXF_NEAR_DUP__":"_DXF_TRASH__";
            try{typeof(AlphaPanel).GetMethod("Quarantine",BindingFlags.Instance|BindingFlags.NonPublic).Invoke(panel,new object[]{result,packet,planKey,prefix});}
            catch(TargetInvocationException ex){rejected=true;if(scenario=="move")Console.Error.WriteLine(ex.InnerException);}
            if(scenario=="locked"||scenario=="stale"){
                Require(rejected,"Unsafe relocation was not rejected");
                Require(page.Created.Count==0,"Layer created before validation completed");
                Require(shapes[1].Curve.SubPaths.Count==2,"Original compound contour changed");
            }else{
                Require(!rejected,"Valid relocation failed");
                Require(shapes[1].Curve.SubPaths.Count==1,"Large subpath was not retained");
                Require(shapes[1].Layer.Name=="CUT_OUT","Large part moved");
                Require(shapes[2].Layer.Name.StartsWith(prefix),"Whole shape not moved");
                if(planKey=="near_duplicate_plan")Require(shapes[2].Layer.Name.Contains("dx=0.1500_dy=0.0000_mm"),"Displacement missing from technical layer name");
                Require(page.Shapes.Count==3,"Small compound subpath was not isolated");
                Require(page.Shapes.Last().Curve.SubPaths.Count==1,"Wrong isolated subpath count");
                Require(page.Created.All(l=>!l.Printable),"Technical layer is printable");
            }
            Require(app.EventsEnabled,"Application events not restored");
            Console.WriteLine("PASS "+scenario);return 0;
        }catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
    }
}
