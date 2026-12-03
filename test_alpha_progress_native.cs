using System;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using CorelDXFAlpha;

public class ProgressNativeTest {
    static object Field(object obj,string name){return obj.GetType().GetField(name,BindingFlags.NonPublic|BindingFlags.Instance).GetValue(obj);}
    static void Check(bool value,string message){if(!value)throw new Exception(message);}
    [STAThread]public static int Main(string[] args){
        try{
            var w=new ExportProgressWindow();int cancels=0;w.CancelRequested+=()=>cancels++;
            w.Report("Поиск дублей",3,10,"CUT_OUT");
            var meter=(ProgressBar)Field(w,"progress");
            Check(!meter.IsIndeterminate&&meter.Value==30,"Stage progress wrong");
            Check(((TextBlock)Field(w,"stage")).Text.Contains("CUT_OUT"),"Layer absent");
            w.Report("Чтение",-1,0,null);Check(meter.IsIndeterminate,"Unknown work must be indeterminate");
            Task<bool> decision=w.ConfirmAsync("Исходные наложения: 2. Сохранить?");
            Check(!decision.IsCompleted,"Review accepted automatically");
            if(args[0]=="success"){
                typeof(ExportProgressWindow).GetMethod("Decide",BindingFlags.NonPublic|BindingFlags.Instance).Invoke(w,new object[]{true});
                Check(decision.Result,"Decision lost");
                w.Finish(true,false,"DXF сохранён","Файл: result.dxf","result.dxf",args[1]);
                Check(meter.Value==100&&!meter.IsIndeterminate,"Success progress wrong");
                Check(((Button)Field(w,"folder")).Visibility==Visibility.Visible,"Saved folder missing");
            }else if(args[0]=="cancel"){
                w.RequestCancel();w.RequestCancel();Check(cancels==1&&!decision.Result,"Cancel duplicated or decision lost");
                w.Finish(false,true,"Экспорт отменён","DXF не изменён",null,args[1]);
            }else{
                typeof(ExportProgressWindow).GetMethod("Decide",BindingFlags.NonPublic|BindingFlags.Instance).Invoke(w,new object[]{false});
                w.Finish(false,false,"Нет доступа к папке","Выберите доступную папку и повторите экспорт",null,args[1]);
                Check(((Button)Field(w,"folder")).Visibility==Visibility.Collapsed,"Failure offered nonexistent DXF");
                Check(((TextBox)Field(w,"details")).Text.Contains("повторите"),"No human solution");
            }
            Check(((Button)Field(w,"secondary")).Content.ToString()=="Закрыть","No completion button");
            w.Close();Console.WriteLine("PASS "+args[0]);return 0;
        }catch(Exception e){Console.WriteLine(e);return 1;}
    }
}
