"""Explicitly invoked live Corel test corpus; creates a new, separate CDR."""
import json
from pathlib import Path
import win32com.client


def main():
    app=win32com.client.gencache.EnsureDispatch('CorelDRAW.Application.27')
    doc=app.CreateDocument();doc.Unit=3;doc.ActivePage.SetSize(450,330)
    layers={}
    palette=[(0,120,220),(220,30,30),(0,160,90),(150,50,200),(220,120,0)]
    def layer(name):
        if name not in layers:
            l=doc.ActivePage.CreateLayer(name);l.Color.RGBAssign(*palette[len(layers)%len(palette)]);layers[name]=l
        return layers[name]
    info=layer('INFO');info.Printable=False
    cases=[]
    def case(code,title,x,y):
        info.CreateArtisticText(x,y-8,code+' '+title,Font='Arial',Size=10)
        entry=dict(code=code,title=title,ids=[]);cases.append(entry);return entry
    def draw(entry,name,points,closed=True):
        curve=app.CreateCurve(doc);p=curve.CreateSubPath(*points[0])
        for point in points[1:]:p.AppendLineSegment(*point)
        p.Closed=closed
        return emit(entry,name,curve)
    def emit(entry,name,curve):
        l=layer(name);s=l.CreateCurve(curve);s.Name='TEST_'+entry['code'];s.Fill.ApplyNoFill();s.Outline.Width=.15;s.Outline.Color.CopyAssign(l.Color);entry['ids'].append(s.StaticID);return s
    def rect(x,y,w=40,h=30):return [(x,y),(x+w,y),(x+w,y+h),(x,y+h),(x,y)]
    a=case('01','Разрыв 0,5 мм',15,25);draw(a,'OUT',[(15,25),(55,25),(55,55),(15,55),(15,25.5)],False)
    a=case('02','Разрыв 0,05 мм',120,25);draw(a,'D4',[(120,25),(160,25),(160,55),(120,55),(120,25.05)],False)
    a=case('03','Самопересечение',225,25);draw(a,'D9',[(225,25),(265,55),(225,55),(265,25),(225,25)])
    a=case('04','Полный дубль',330,25);s=draw(a,'BACK_OUT',rect(330,25));a['ids'].append(s.Duplicate().StaticID)
    a=case('05','Нулевой сегмент',15,95);draw(a,'BACK_D4',[(15,95),(15,95),*rect(15,95)[1:]])
    a=case('06','Частичное наложение',120,95);draw(a,'V90',[(120,95),(165,95)],False);draw(a,'V90',[(140,95),(180,95)],False)
    a=case('07','Узкий шип',225,95);draw(a,'OUT',[(225,95),(280,95),(226,95.01),(225,125),(225,95)])
    a=case('08','Дубль подконтура',330,95);curve=app.CreateCurve(doc)
    for _ in range(2):
        points=rect(330,95);p=curve.CreateSubPath(*points[0])
        for point in points[1:]:p.AppendLineSegment(*point)
        p.Closed=True
    emit(a,'D9',curve)
    a=case('09','Петля Безье',15,180);curve=app.CreateCurve(doc);p=curve.CreateSubPath(35,170);p.AppendCurveSegment2(55,170,135,250,-65,250);p.AppendLineSegment(35,170);p.Closed=True;emit(a,'OUT',curve)
    a=case('10','Возврат по отрезку',120,180);draw(a,'BACK_OUT',[(120,180),(170,180),(145,180),(145,210),(120,210),(120,180)])
    a=case('11','Сегмент 0,005 мм',225,180);draw(a,'D4',[(225,180),(225.005,180),(265,180),(265,210),(225,210),(225,180)])
    a=case('12','Вырожденный контур',330,180);draw(a,'OUT',[(330,180),(375,180),(330,180)])
    a=case('13','Разные слои: совпадение допустимо',15,255);draw(a,'OUT',rect(15,255));draw(a,'D4',rect(15,255))
    a=case('14','Касание контуров',120,255);draw(a,'OUT',rect(120,255,20,20));draw(a,'OUT',rect(140,275,20,20))
    a=case('15','Исправный прямоугольник',225,255);draw(a,'OUT',rect(225,255))
    a=case('16','Открытая гравировка: норма',330,255);draw(a,'V90',[(330,255),(370,275),(390,255)],False)
    a=case('17','Изолированный нулевой',395,95);draw(a,'D4',[(395,95),(395,95)],False)
    a=case('18','Пересечение разных слоёв',330,315);draw(a,'V90',[(330,315),(370,295)],False);draw(a,'V60',[(330,295),(370,315)],False)
    target=Path.home()/'Desktop'/'CorelDXF — тест ошибок контуров.cdr'
    if target.exists():raise FileExistsError('Test file already exists: '+str(target))
    doc.SaveAs(str(target),app.CreateStructSaveAsOptions());app.ActiveWindow.ActiveView.ToFitAllObjects()
    meta=dict(path=str(target),cases=cases)
    (Path(__file__).parent/'build'/'desktop-test-cases.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
    print(target)


if __name__=='__main__':main()
