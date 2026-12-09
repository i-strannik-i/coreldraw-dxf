using System;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using CorelDXFAlpha;

public class ProgressNativeTest {
    static object Field(object obj,string name){return obj.GetType().GetField(name,BindingFlags.NonPublic|BindingFlags.Public|BindingFlags.Instance).GetValue(obj);}
    static object Row(object w,string key){foreach(var row in (System.Collections.IEnumerable)Field(w,"stages"))if((string)Field(row,"Key")==key)return row;throw new Exception("Missing stage "+key);}
    static bool Done(object w,string key){return ((CheckBox)Field(Row(w,key),"Mark")).IsChecked==true;}
    static ProgressBar Meter(object w,string key){return (ProgressBar)Field(Row(w,key),"Meter");}
    static void Check(bool value,string message){if(!value)throw new Exception(message);}
    [STAThread]public static int Main(string[] args){
        try{
            if(args[0].StartsWith("check-")||args[0]=="optimize"){
                bool optimize=args[0]=="optimize";
                var check=new ExportProgressWindow(true,true,true,true,true,optimize?"optimize":"check");
                Check(check.Title.Contains(optimize?"оптимизация":"тест"),"Check title missing");
                bool dxf=false;foreach(var row in (System.Collections.IEnumerable)Field(check,"stages"))if((string)Field(row,"Key")=="dxf"||(string)Field(row,"Key")=="save")dxf=true;
                Check(!dxf,"Test offered DXF/save stages");
                check.SetFindings("Найдено замечаний: 7\nНаложение: 2; Пересечение: 5");
                check.SetJournal("Чтение завершено\nПроверяется OUT");
                Check(((TextBox)Field(check,"details")).Text.Contains("OUT"),"Live check journal absent");
                Check(((TextBlock)Field(check,"findings")).Text.Contains("7"),"Finding count absent");
                check.Report("Метки",1,2,"OUT",optimize?"result":"marks");
                bool cancelled=args[0]=="check-cancel",success=args[0]=="check-success"||optimize;
                if(cancelled)check.RequestCancel();
                check.Finish(success,cancelled,"Итог проверки","Журнал проверки",null,args[1]);
                Check(((TextBlock)Field(check,"heading")).Text==((optimize?"Оптимизация":"Проверка")+(success?" завершена":cancelled?" отменена":" не завершена")),"Check outcome mislabeled");
                Check(Done(check,optimize?"result":"marks")==success,"Marks stage completion wrong");
                Check(((Button)Field(check,"folder")).Visibility==Visibility.Collapsed,"Test offered a DXF folder");
                Check(((TextBox)Field(check,"details")).Text.Contains("Журнал"),"Final journal missing");
                var panel=new AlphaPanel(null);
                Check(System.Windows.Media.VisualTreeHelper.GetParent((TextBox)Field(panel,"log"))==null,"Journal still occupies the docker");
                Check(System.Windows.Media.VisualTreeHelper.GetParent((Button)Field(panel,"mail"))==null,"Journal toolbar still occupies the docker");
                check.Close();Console.WriteLine("PASS "+args[0]);return 0;
            }
            var w=new ExportProgressWindow();int cancels=0;w.CancelRequested+=()=>cancels++;
            w.Report("Поиск дублей",3,10,"CUT_OUT","duplicates");
            var meter=Meter(w,"duplicates");
            Check(Done(w,"read")&&!Done(w,"duplicates"),"Checkbox must indicate completion, not percentage");
            Check(!((CheckBox)Field(Row(w,"read"),"Mark")).IsHitTestVisible,"Completion indicator must not change options");
            Check(!meter.IsIndeterminate&&meter.Value==30,"Stage progress wrong");
            Check(((TextBlock)Field(w,"stage")).Text.Contains("CUT_OUT"),"Layer absent");
            w.Report("Чтение",-1,0,null);Check(Meter(w,"read").IsIndeterminate,"Unknown work must be indeterminate");
            Check(!Done(w,"duplicates")&&Meter(w,"duplicates").Value==0,"Recapture must reset later progress");
            w.Report("Обратная проверка",7,10,"CUT_OUT","dxf");
            Check(Done(w,"route")&&!Done(w,"dxf"),"Phase transition must complete only earlier stages");
            Task<bool> decision=w.ConfirmAsync("Итоговый DXF проверен. Есть замечания.\n\nИсходные наложения: 2. Сохранить?","Промежуточная запись отклонена: новое пересечение / петля.");
            Check(!((TextBox)Field(w,"details")).Text.Contains("новое пересечение"),"Discarded attempts obscured final result");
            Check(((Button)Field(w,"more")).Visibility==Visibility.Visible,"Diagnostics are inaccessible");
            typeof(ExportProgressWindow).GetMethod("ToggleDetails",BindingFlags.NonPublic|BindingFlags.Instance).Invoke(w,null);
            Check(((TextBox)Field(w,"details")).Text.Contains("новое пересечение"),"Diagnostics did not open");
            typeof(ExportProgressWindow).GetMethod("ToggleDetails",BindingFlags.NonPublic|BindingFlags.Instance).Invoke(w,null);
            Check(!((TextBox)Field(w,"details")).Text.Contains("новое пересечение"),"Diagnostics did not collapse");
            Check(!decision.IsCompleted,"Review accepted automatically");
            Check(Done(w,"dxf")&&!Done(w,"save"),"Review must not claim file saved");
            if(args[0]=="success"){
                typeof(ExportProgressWindow).GetMethod("Decide",BindingFlags.NonPublic|BindingFlags.Instance).Invoke(w,new object[]{true});
                Check(decision.Result,"Decision lost");
                w.Finish(true,false,"DXF сохранён","Файл: result.dxf","result.dxf",args[1]);
                Check(Done(w,"save")&&Meter(w,"save").Value==100&&!Meter(w,"save").IsIndeterminate,"Success progress wrong");
                Check(((Button)Field(w,"folder")).Visibility==Visibility.Visible,"Saved folder missing");
                Check(((Button)Field(w,"more")).Visibility==Visibility.Collapsed,"Stale diagnostics survived replacement");
            }else if(args[0]=="cancel"){
                w.RequestCancel();w.RequestCancel();Check(cancels==1&&!decision.Result,"Cancel duplicated or decision lost");
                w.Finish(false,true,"Экспорт отменён","DXF не изменён",null,args[1]);
                Check(Done(w,"dxf")&&!Done(w,"save"),"Cancel lost completed stages or claimed save");
            }else{
                typeof(ExportProgressWindow).GetMethod("Decide",BindingFlags.NonPublic|BindingFlags.Instance).Invoke(w,new object[]{false});
                w.Finish(false,false,"Нет доступа к папке","Выберите доступную папку и повторите экспорт",null,args[1]);
                Check(((Button)Field(w,"folder")).Visibility==Visibility.Collapsed,"Failure offered nonexistent DXF");
                Check(Done(w,"dxf")&&!Done(w,"save"),"Failure must preserve earlier completed stages");
                Check(((TextBox)Field(w,"details")).Text.Contains("повторите"),"No human solution");
            }
            Check(((Button)Field(w,"secondary")).Content.ToString()=="Закрыть","No completion button");
            w.Close();
            var skipped=new ExportProgressWindow(false,false,false,false,false);
            skipped.Report("Проверка",1,2,"OUT","geometry");
            skipped.Finish(true,false,"Готово","",null,args[1]);
            foreach(string key in new[]{"near","trash","simplify","route"}){
                Check(!Done(skipped,key),"Disabled stage checked: "+key);
                Check(((TextBlock)Field(Row(skipped,key),"State")).Text=="Отключено","Disabled stage status lost");
            }
            skipped.Close();Console.WriteLine("PASS "+args[0]);return 0;
        }catch(Exception e){Console.WriteLine(e);return 1;}
    }
}
