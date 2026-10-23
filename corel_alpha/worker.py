"""Alpha geometry worker. Receives coordinates only; never connects to Corel."""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import sys
import time
import traceback

if not getattr(sys, 'frozen', False):
    sys.path[:0] = [str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[1]/'engine'), str(Path(__file__).resolve().parents[1]/'corel_export')]

VERSION = '0.13.1'


def atomic_json(path, value):
    path=Path(path);pending=path.with_suffix('.writing')
    pending.write_text(json.dumps(value,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    os.replace(pending,path)


def validate(packet):
    if packet.get('schema') != 1 or packet.get('product') != 'CorelDXFAlpha' or packet.get('units') != 'mm':
        raise ValueError('Unsupported Alpha geometry packet')
    if packet.get('mode') not in ('check','export','optimize'):
        raise ValueError('Unsupported Alpha operation')
    contours=packet.get('contours')
    if not isinstance(contours,list) or not contours or len(contours)>200000:
        raise ValueError('Нет контуров для обработки или превышен лимит альфы.')
    count=0
    for contour in contours:
        name=contour['layer']
        if not isinstance(name,str) or not name or any(c in name for c in '<>/\\":;?*|=\t\r\n'):
            raise ValueError('Недопустимое имя слоя DXF: '+str(name))
        if not isinstance(contour['closed'],bool):raise ValueError('Invalid closed flag')
        for key in ('rgb','layer_rgb'):
            color=contour.get(key,[0,0,0])
            if not isinstance(color,list) or len(color)!=3 or any(type(v) is not int or not 0<=v<=255 for v in color):
                raise ValueError('Invalid RGB color: '+key)
        if not contour['segments']:raise ValueError('Empty contour')
        for kind,points in contour['segments']:
            count+=1
            if count>2000000 or kind not in ('L','B') or len(points)!=4:raise ValueError('Invalid segment')
            for point in points:
                if len(point)!=2 or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in point):
                    raise ValueError('Invalid or non-finite coordinates')
    return contours


def process(job):
    import ezdxf
    from corel_alpha.diagnostics import audit_alpha,group_markers,quarantine_plan
    from optimize_curves import optimize
    from contour_dxf import polyline_vertices
    from save_outputs import publish_file
    job=Path(job).resolve();packet=json.loads((job/'geometry.json').read_text(encoding='utf-8-sig'))
    contours=validate(packet)
    if packet['mode']=='export':
        target=Path(packet['target'])
        if packet.get('channel')=='beta':
            source=Path(packet.get('source',''))
            if source.suffix.lower()!='.cdr' or target.resolve()!=source.with_suffix('.dxf').resolve():
                raise ValueError('Имя DXF должно соответствовать исходному CDR')
        elif not target.stem.endswith('_alpha') or target.suffix.lower()!='.dxf':
            raise ValueError('Альфа сохраняет только *_alpha.dxf')
        if target.resolve()==(job/'drawing.dxf').resolve():raise ValueError('DXF совпадает с временным файлом обработки')
    last_progress=[0.]
    def progress(label, **details):
        if (job/'cancel').exists():raise InterruptedError('Операция отменена. DXF не изменён.')
        now=time.monotonic()
        if now-last_progress[0]<.1:return
        last_progress[0]=now
        atomic_json(job/'status.json',dict(state='working',message=label,details=details))
    progress('Проверка исходной геометрии')
    checked=[c for c in contours if c['layer'].strip().upper()!='INFO']
    result=audit_alpha(checked,tolerance=.1,progress=lambda layer,index,total,stage,done,count:progress(stage,layer=layer,done=done,total=count),cancelled=lambda:(job/'cancel').exists())
    issues=result['issues'];counts=dict(Counter(i['kind'] for i in issues))
    if not result['complete']:raise InterruptedError('Проверка отменена')
    optimized=[];before=after=0
    for c in contours:
        progress('Оптимизация DXF',layer=c['layer'])
        segments=c['segments'];before+=len(segments)
        reduced=optimize(segments,.05,lambda done,total:progress('Оптимизация DXF',done=done,total=total)) if packet.get('optimize',True) else segments
        after+=len(reduced);optimized.append((c,reduced))
    response=dict(ok=True,version=VERSION,mode=packet['mode'],contours=len(contours),
                  segments_before=before,segments_after=after,issues=issues,issue_counts=counts,
                  source=packet.get('source'),scope=packet.get('scope'),corel_version=packet.get('corel_version'),
                  host_pid=packet.get('host_pid'),worker_pid=os.getpid(),text_objects_outlined=packet.get('text_objects_outlined',0))
    response['marker_groups']=group_markers(issues,.1)
    response['marker_tolerance_mm']=.1
    response['quarantine_plan']=quarantine_plan(checked)
    if packet['mode']=='export':
        if counts.get('zero') or counts.get('gap'):raise ValueError('Нулевые участки и внутренние разрывы блокируют экспорт. Исправьте их по результатам проверки.')
        if any(counts.get(k) for k in ('intersection','overlap','duplicate','spike','open','cross_layer_duplicate','short')) and not packet.get('warnings_accepted'):
            response.update(needs_confirmation=True,message='Обнаружены места для визуальной проверки. Подтвердите экспорт с предупреждениями.')
        else:
            drawing=ezdxf.new('R2010');drawing.header['$INSUNITS']=4;drawing.header['$MEASUREMENT']=1
            model=drawing.modelspace()
            layer_colors={}
            for c in contours:
                entry=layer_colors.setdefault(c['layer'],dict(rgb=c.get('layer_rgb',c.get('rgb',[0,0,0])),override=c.get('layer_override_color',False),strokes=set()))
                entry['strokes'].add(tuple(c.get('rgb',[0,0,0])))
            for name,entry in layer_colors.items():
                layer=drawing.layers.get(name) if name in drawing.layers else drawing.layers.new(name)
                # Match the established exporter: Aspire displays one colour per layer.
                layer.rgb=next(iter(entry['strokes'])) if not entry['override'] and len(entry['strokes'])==1 else tuple(entry['rgb'])
            for c,segments in optimized:
                progress('Запись контуров',layer=c['layer'])
                name=c['layer']
                color=c.get('rgb',[0,0,0])
                true_color=(color[0]<<16)|(color[1]<<8)|color[2]
                model.add_lwpolyline(polyline_vertices(segments,c['closed'],.05),format='xyb',close=c['closed'],dxfattribs={'layer':name,'true_color':true_color})
            output=job/'drawing.dxf';drawing.saveas(output)
            reread=ezdxf.readfile(output)
            if len(reread.modelspace())!=len(contours) or reread.audit().has_errors:raise ValueError('Проверка записанного DXF не пройдена')
            progress('Сохранение DXF')
            response.update(saved_dxf=str(target),backup=publish_file(output,target),entities=len(reread.modelspace()))
    response['worker_corel_connected']=False
    response['com_modules_loaded']=any(n.startswith(('win32com','pythoncom')) for n in sys.modules)
    atomic_json(job/'result.json',response)
    atomic_json(job/'status.json',dict(state='done',message='Готово'))
    return response


def main():
    parser=argparse.ArgumentParser();parser.add_argument('job',type=Path);parser.add_argument('--send-report',action='store_true');parser.add_argument('--check-update',action='store_true');parser.add_argument('--stage-update',action='store_true');parser.add_argument('--major',type=int,default=27);args=parser.parse_args()
    job=args.job.resolve()
    if args.check_update or args.stage_update:
        from corel_alpha.updates import check,stage
        try:
            if args.check_update:atomic_json(job/'update.json',check(VERSION,args.major))
            else:
                info=json.loads((job/'update.json').read_text(encoding='utf-8-sig'))
                atomic_json(job/'staged.json',{'path':str(stage(info,VERSION,args.major,job/'download'))})
        except Exception as error:
            atomic_json(job/'update-error.json',{'message':str(error)});raise SystemExit(2)
        return
    if args.send_report:
        from setup_report import SetupReport,send_report
        report=SetupReport(VERSION,job/'mail-report',component='beta')
        for filename in ('error.txt','result.json','panel-error.txt','panel-journal.txt'):
            path=job/filename
            if path.exists():report.add(filename,path.read_text(encoding='utf-8-sig'))
        if (job/'geometry.json').exists():
            packet=json.loads((job/'geometry.json').read_text(encoding='utf-8-sig'))
            report.add('context',{k:packet.get(k) for k in ('source','corel_version','scope','mode','host_pid')})
        atomic_json(job/'mail-result.json',send_report(report));return
    try:process(job)
    except Exception as error:
        (job/'error.txt').write_text(traceback.format_exc(),encoding='utf-8')
        atomic_json(job/'status.json',dict(state='cancelled' if isinstance(error,InterruptedError) else 'error',message=str(error)))
        raise SystemExit(2)


if __name__=='__main__':main()
