"""Alpha geometry worker. Receives coordinates only; never connects to Corel."""
import argparse
import hashlib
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

VERSION = '0.15.16'


def atomic_json(path, value):
    path=Path(path);pending=path.with_suffix('.writing')
    pending.write_text(json.dumps(value,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    # Windows readers/scanners can briefly deny atomic replacement. Retain
    # the previous complete JSON and retry rather than failing the whole job.
    for attempt in range(10):
        try:
            os.replace(pending,path)
            return
        except PermissionError:
            if attempt==9:raise
            time.sleep(min(.005*2**attempt,.1))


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
    from corel_alpha.cutting import profile_settings,excluded_from_check,trash_plan
    from corel_alpha.near_duplicates import near_duplicate_plan
    job=Path(job).resolve();packet=json.loads((job/'geometry.json').read_text(encoding='utf-8-sig'))
    contours=validate(packet)
    profile=profile_settings(packet)
    check_tolerance=min(.005,profile['tolerance']/8)
    approval_keys={'review_accepted','warnings_accepted','post_warnings_accepted'}
    packet_hash=hashlib.sha256(json.dumps({k:v for k,v in packet.items() if k not in approval_keys},sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')).hexdigest()
    pending_path=job/'pending-review.json'
    if packet['mode']=='export' and packet.get('review_accepted'):
        if not pending_path.exists():raise ValueError('Нет проверенного результата для подтверждения. Повторите экспорт.')
        pending=json.loads(pending_path.read_text(encoding='utf-8'));draft=job/'drawing.dxf'
        if pending['packet_hash']!=packet_hash or not draft.exists() or hashlib.sha256(draft.read_bytes()).hexdigest()!=pending['dxf_hash']:
            raise ValueError('Результат изменился после проверки. DXF не опубликован; повторите экспорт.')
        if (job/'cancel').exists():raise InterruptedError('Экспорт отменён. DXF не изменён.')
        response=pending['response'];target=Path(packet['target'])
        response.update(saved_dxf=str(target),backup=publish_file(draft,target),entities=response['contours'])
        for key in ('needs_confirmation','confirmation_stage','message'):response.pop(key,None)
        response.update(worker_corel_connected=False,com_modules_loaded=any(n.startswith(('win32com','pythoncom')) for n in sys.modules))
        atomic_json(job/'result.json',response);atomic_json(job/'status.json',dict(state='done',message='Готово'))
        return response

    if 'repair_short' in packet:
        from corel_alpha.short_repair import propose
        atomic_json(job/'status.json',dict(state='working',message='Проверка исправления коротких сегментов…'))
        plan=propose(contours,profile['tolerance'],packet['repair_short'].get('selected'),
                     cancelled=lambda:(job/'cancel').exists())
        response=dict(ok=True,version=VERSION,mode='repair',repair_plan=plan,
                      issues=plan['issues'],issue_counts=plan['issue_counts'],marker_groups=plan['marker_groups'])
        atomic_json(job/'result.json',response)
        atomic_json(job/'status.json',dict(state='done',message='Исправление рассчитано'))
        return response
    # Split the total deviation budget between fitting and DXF approximation.
    fit_tolerance=profile['tolerance']/2
    export_tolerance=profile['tolerance']/2
    if packet['mode']=='export':
        target=Path(packet['target'])
        if packet.get('channel')=='beta':
            source=Path(packet.get('source',''))
            if source.suffix.lower()!='.cdr' or target.resolve()!=source.with_suffix('.dxf').resolve():
                raise ValueError('Имя DXF должно соответствовать исходному CDR')
        elif not target.stem.endswith('_alpha') or target.suffix.lower()!='.dxf':
            raise ValueError('Альфа сохраняет только *_alpha.dxf')
        if target.resolve()==(job/'drawing.dxf').resolve():raise ValueError('DXF совпадает с временным файлом обработки')
    last_progress=[0.,None]
    current_phase=['duplicates']
    def progress(label, **details):
        if (job/'cancel').exists():raise InterruptedError('Операция отменена. DXF не изменён.')
        now=time.monotonic()
        phase=details.pop('phase',current_phase[0]);current_phase[0]=phase
        if now-last_progress[0]<.1 and phase==last_progress[1]:return
        last_progress[:]=[now,phase]
        details['phase']=phase
        atomic_json(job/'status.json',dict(state='working',message=label,details=details))
    progress('Поиск точных дублей',phase='duplicates')
    checked=[c for c in contours if not excluded_from_check(c)]
    duplicates=quarantine_plan(checked)
    progress('Поиск почти дублей',phase='near')
    near=near_duplicate_plan(contours,packet.get('separate_near_duplicates',False))
    progress('Сепарация мусора < 1,0 мм',phase='trash')
    debris=trash_plan(contours,packet.get('separate_trash',False))
    from corel_alpha.zero_separation import plan_zeros,without_zeros
    zeros=plan_zeros(contours)
    zero_preview=bool(packet.get('preview_zero_repair')) and packet['mode']=='export'
    if packet.get('prepare_cutting') and (duplicates['count'] or near['count'] or debris['count'] or (zeros['count'] and not zero_preview)):
        # Preparation precedes diagnostics, so thousands of tiny remnants
        # cannot exhaust the intersection budget before they are relocated.
        response=dict(ok=True,version=VERSION,mode=packet['mode'],contours=len(contours),
                      segments_before=sum(len(c['segments']) for c in contours),
                      segments_after=sum(len(c['segments']) for c in contours),
                      issues=[],issue_counts={},marker_groups=[],marker_tolerance_mm=.1,
                      quarantine_plan=duplicates,near_duplicate_plan=near,trash_plan=debris,zero_plan=zeros,needs_preparation=True,
                      cutting_profile=profile,worker_corel_connected=False)
        atomic_json(job/'result.json',response)
        atomic_json(job/'status.json',dict(state='done',message='Требуется подготовка'))
        return response
    from corel_alpha.path_prepare import checked_join,new_critical,order_paths,without_plan,remaining_join_pairs
    cleanup_preview={}
    if zero_preview:
        contours=without_zeros(contours,zeros)
        checked=[c for c in contours if not excluded_from_check(c)]
    if packet['mode']=='optimize':
        for name,make in (('duplicates',lambda cs:quarantine_plan([c for c in cs if not excluded_from_check(c)])),
                          ('near_duplicates',lambda cs:near_duplicate_plan(cs,packet.get('separate_near_duplicates',False))),
                          ('trash',lambda cs:trash_plan(cs,packet.get('separate_trash',False)))):
            plan=make(contours);cleanup_preview[name]=plan['count'];contours=without_plan(contours,plan)
        zero_cleanup=plan_zeros(contours)
        if zero_cleanup['count']:cleanup_preview['zeros']=zero_cleanup['count']
        contours=without_zeros(contours,zero_cleanup)
        checked=[c for c in contours if not excluded_from_check(c)]
    from corel_alpha.geometry_guard import identify,guarded,regressions
    contours=identify(contours);checked=[c for c in contours if not excluded_from_check(c)]
    guard_report=[]
    source_count=len(contours)
    progress('Проверка исходной геометрии',phase='geometry')
    result=audit_alpha(checked,tolerance=check_tolerance,progress=lambda layer,index,total,stage,done,count:progress(stage,layer=layer,done=done,total=count),cancelled=lambda:(job/'cancel').exists())
    issues=result['issues'];counts=dict(Counter(i['kind'] for i in issues))
    if not result['complete']:raise InterruptedError('Проверка отменена')
    from corel_alpha.loop_repair import propose as propose_loops
    progress('Проверка возвратных петель',phase='geometry')
    loop_candidate,loop_edits=propose_loops(contours,issues=issues,cancelled=lambda:(job/'cancel').exists())
    loop_applied=[]
    if packet['mode']=='export' and packet.get('optimize',True) and loop_edits:
        candidate,restored=guarded(contours,loop_candidate,'Удаление возвратных петель',check_tolerance,1e-6,
                                   cancelled=lambda:(job/'cancel').exists(),baseline_issues=issues)
        guard_report.extend(restored)
        accepted={tuple(c['_guard_keys']):c for c in candidate}
        loop_applied=[e for e in loop_edits if accepted[tuple(contours[e['contour_index']]['_guard_keys'])]['segments']==loop_candidate[e['contour_index']]['segments']]
        contours=candidate
        if loop_applied:
            checked=[c for c in contours if not excluded_from_check(c)]
            result=audit_alpha(checked,tolerance=check_tolerance,cancelled=lambda:(job/'cancel').exists())
            if not result['complete']:raise InterruptedError('Проверка исправления петель не завершена')
            issues=result['issues']
    join_report=dict(enabled=False,joined=0,closed=0,connectors=0,ambiguous_tips=0)
    if packet.get('join_enabled',False):
        def audit_join(values):
            progress('Проверка соединённых цепочек')
            result=audit_alpha([c for c in values if not excluded_from_check(c)],tolerance=check_tolerance,cancelled=lambda:(job/'cancel').exists())
            if not result['complete']:raise InterruptedError('Проверка соединения отменена')
            return result
        before_join=contours
        contours,join_report=checked_join(contours,float(packet.get('join_tolerance_mm',.02)),issues,audit_join,progress)
        contours,restored=guarded(before_join,contours,'Соединение концов',check_tolerance,allow_closing=True,cancelled=lambda:(job/'cancel').exists(),baseline_issues=issues)
        guard_report.extend(restored)
        if restored:
            accepted=[c['_join'] for c in contours if '_join' in c]
            for k in ('joined','closed','connectors'):join_report[k]=sum(c[k] for c in accepted)
            join_report['rejected_components']=join_report.get('rejected_components',0)+len(restored)
            restored_keys={i for d in restored for k in d['keys'] for i in k}
            for c in contours:
                if restored_keys.intersection(c['_guard_keys']) and '_join' not in c:c['_join_rejected']=True
        if join_report['joined'] or join_report['closed'] or restored:issues=audit_join(contours)['issues']
    progress('Упрощение геометрии',phase='simplify')
    optimized=[];before=after=0
    for c in contours:
        if not excluded_from_check(c):progress('Упрощение геометрии',layer=c['layer'])
        segments=c['segments'];before+=len(segments)
        reduced=optimize(segments,fit_tolerance,lambda done,total:progress('Упрощение геометрии',done=done,total=total)) if packet.get('optimize',True) and not excluded_from_check(c) else segments
        after+=len(reduced);optimized.append(dict(c,segments=reduced))
    optimized,restored=guarded(contours,optimized,'Упрощение кривых',check_tolerance,2*fit_tolerance+1e-6,cancelled=lambda:(job/'cancel').exists(),baseline_issues=issues)
    guard_report.extend(restored);optimization_rejected=bool(restored)
    after=sum(len(c['segments']) for c in optimized)
    if optimized!=contours:
        fitted_audit=audit_alpha([c for c in optimized if not excluded_from_check(c)],tolerance=check_tolerance,cancelled=lambda:(job/'cancel').exists())
        if not fitted_audit['complete']:raise InterruptedError('Проверка упрощения отменена')
        issues=fitted_audit['issues']
    progress('Порядок пути по слоям',phase='route')
    route_report=dict(enabled=False)
    if packet.get('route_enabled',False):optimized,route_report=order_paths(optimized,progress)
    contours=optimized
    remaining=[]
    if packet.get('join_enabled',False):
        remaining=remaining_join_pairs(contours,float(packet.get('join_tolerance_mm',.02)))
        for pair in remaining:
            issues.append(dict(kind='join_'+pair['reason'],ids=pair['ids'],layer=pair['layer'],point=pair['point'],approx=False))
        if packet['mode']=='export' and any(pair['reason']=='unresolved' for pair in remaining):
            raise ValueError('Остались однозначные несоединённые концы в допуске. Соединение не завершено; DXF не опубликован.')
    counts=dict(Counter(i['kind'] for i in issues))
    response=dict(ok=True,version=VERSION,mode=packet['mode'],contours=len(contours),
                  segments_before=before,segments_after=after,issues=issues,issue_counts=counts,
                  source=packet.get('source'),scope=packet.get('scope'),corel_version=packet.get('corel_version'),
                  host_pid=packet.get('host_pid'),worker_pid=os.getpid(),text_objects_outlined=packet.get('text_objects_outlined',0))
    response['source_contours']=source_count
    response['join_report']=join_report
    response['remaining_join_pairs']=remaining
    response['route_report']=route_report
    response['cleanup_preview']=cleanup_preview
    response['excluded_objects']=packet.get('excluded_objects',[])
    response['converted_objects']=packet.get('converted_objects',0)
    response['optimization_rejected']=optimization_rejected
    response['geometry_guard']=guard_report
    response['loop_repair']=dict(found=len(loop_edits),applied=len(loop_applied),edits=loop_applied,
                                 max_diameter_mm=max((e['diameter_mm'] for e in loop_applied),default=0.))
    response['marker_groups']=group_markers(issues,.1)
    response['marker_tolerance_mm']=.1
    response['quarantine_plan']=duplicates
    response['near_duplicate_plan']=near
    response['trash_plan']=debris
    response['zero_plan']=zeros
    suggestions=[]
    if loop_edits and not loop_applied:
        suggestions.append(f'Найдено возвратных петель: {len(loop_edits)}. При экспорте с включённой оптимизацией будет предложено точечное удаление петель. Отдельные замкнутые контуры не удаляются.')
    if counts.get('short'):
        suggestions.append('Короткие сегменты: Тест → Исправить выбранное… или Исправить все…. Сначала будет рассчитано безопасное исправление.')
    if counts.get('intersection') or counts.get('overlap'):
        suggestions.append('Пересечения и наложения: Тест → выберите замечание для приближения. Форму в этих местах нужно проверить перед изменением.')
    if counts.get('join_ambiguous') or counts.get('join_validation_rejected') or counts.get('join_backtracking'):
        suggestions.append('Несоединённые стыки: выберите замечание в Тесте. Плагин укажет причину; соединение с несколькими соседями или возвратом автоматически не выбирается.')
    response['suggestions']=suggestions
    response['cutting_profile']=profile
    response['optimization_tolerance_mm']=profile['tolerance']
    if packet['mode']=='export':
        # Only the Corel host can relocate original objects. Never publish an
        # export while host-side preparation is still pending.
        if packet.get('prepare_cutting') and (duplicates['count'] or near['count'] or debris['count'] or (zeros['count'] and not zero_preview)):
            response.update(needs_preparation=True,message='Сначала перенесите дубли и мелкие подконтуры, затем повторите экспорт.')
            atomic_json(job/'result.json',response)
            atomic_json(job/'status.json',dict(state='done',message='Требуется подготовка'))
            return response
        if counts.get('zero') or counts.get('gap') or not contours:
            response.update(blocked_export=True,message=(
                f"Экспорт не начат. Нулевых участков: {counts.get('zero',0)}; внутренних разрывов: {counts.get('gap',0)}.\n"
                "Эти участки не удалось безопасно исправить автоматически. Выберите замечание в списке, чтобы приблизить его. Для нулевых участков преобразуйте объект в редактируемую кривую; разрывы проверьте в режиме редактирования узлов."))
            atomic_json(job/'result.json',response);atomic_json(job/'status.json',dict(state='done',message='Нужна проверка отмеченных участков'))
            return response
        progress('Запись и обратная проверка DXF',phase='dxf')
        drawing=ezdxf.new('R2010');drawing.header['$INSUNITS']=4;drawing.header['$MEASUREMENT']=1
        model=drawing.modelspace()
        from corel_alpha.film_layers import layout,assign_layer_colors,nearest_aci
        specs,routes,film_report=layout(contours,packet.get('film_layers',False))
        assign_layer_colors(drawing,specs)
        response['film_layers']=film_report
        from ezdxf.path import make_path
        from vector_audit import audit
        output=job/'drawing.dxf'
        fallback_keys=set()
        baseline_dxf=[c for c in contours if not excluded_from_check(c)]
        retry_steps=[(export_tolerance,profile['arcs']),(export_tolerance/5,profile['arcs']),(min(export_tolerance/10,check_tolerance),profile['arcs']),(min(export_tolerance/50,check_tolerance/5),False)]
        for attempt, (retry_tolerance,retry_arcs) in enumerate(retry_steps):
            if attempt:
                model.delete_all_entities()
            for c,name in zip(contours,routes):
                progress('Запись контуров' if not attempt else 'Уточнение проблемных дуг' if retry_arcs else 'Резервная запись проблемных контуров отрезками',layer=c['layer'])
                color=c.get('rgb',[0,0,0])
                true_color=(color[0]<<16)|(color[1]<<8)|color[2]
                arcs=retry_arcs if tuple(c['_guard_keys']) in fallback_keys else profile['arcs']
                tolerance=retry_tolerance if tuple(c['_guard_keys']) in fallback_keys else export_tolerance
                model.add_lwpolyline(polyline_vertices(c['segments'],c['closed'],tolerance,arcs),format='xyb',close=c['closed'],dxfattribs={'layer':name,'true_color':true_color,'color':nearest_aci(tuple(color))})
            drawing.saveas(output)
            reread=ezdxf.readfile(output)
            if len(reread.modelspace())!=len(contours) or reread.audit().has_errors:
                raise ValueError('Проверка записанного DXF не пройдена')
            final=[]
            for c,e in zip(contours,reread.modelspace()):
                if excluded_from_check(c):continue
                tolerance=retry_tolerance if tuple(c['_guard_keys']) in fallback_keys else export_tolerance
                points=[tuple(p)[:2] for p in make_path(e).flattening(distance=tolerance/4)]
                # Compare by the original layer even when its DXF name is normalized.
                final.append(dict(c,closed=bool(e.closed),segments=[('L',[a,a,b,b]) for a,b in zip(points,points[1:])]))
            post=audit(final,tolerance=check_tolerance,cancelled=lambda:(job/'cancel').exists(),progress=lambda layer,index,total,stage,done,count:progress('Повторная проверка DXF: '+stage,layer=layer,done=done,total=count))
            from corel_alpha.dxf_topology import adjacent_arc_crossings
            post['issues'].extend(adjacent_arc_crossings(reread.modelspace(),contours))
            if not post['complete']:raise ValueError('Повторная проверка DXF не завершена. Файл не сохранён.')
            defects=regressions(baseline_dxf,final,issues,post['issues'],2*profile['tolerance']+1e-6,cancelled=lambda:(job/'cancel').exists())
            if any(i['kind']=='zero' for i in post['issues']):
                raise ValueError('После оптимизации найден нулевой участок. DXF не сохранён.')
            if not defects:break
            guard_report.extend(dict(d,stage='Запись и чтение DXF',action='retry_previous_contour_with_tighter_arcs' if attempt+1<len(retry_steps) and retry_steps[attempt+1][1] else 'retry_previous_contour_with_tighter_lines') for d in defects)
            affected={tuple(k) for i in defects for k in i['keys']}
            adjustable={tuple(c['_guard_keys']) for c in contours
                        if tuple(c['_guard_keys']) in affected and any(segment[0]=='B' for segment in c['segments'])}
            if attempt<len(retry_steps)-1 and adjustable:
                fallback_keys.update(adjustable)
                continue
            atomic_json(job/'postcheck-failure.json',dict(new_defects=defects,issues=post['issues']))
            response.update(blocked_export=True,geometry_guard=guard_report,message='Проверка обнаружила ухудшение после записи DXF. Повторная запись затронутых контуров не устранила проблему. Прежний DXF сохранён; новые дефекты доступны в журнале postcheck-failure.json.')
            atomic_json(job/'result.json',response);atomic_json(job/'status.json',dict(state='done',message=response['message']))
            return response
        fallback_objects={(c['layer'],c['id']) for c in contours if tuple(c['_guard_keys']) in fallback_keys}
        response['arc_fallback']=dict(objects=len(fallback_objects),contours=len(fallback_keys),method=('refined_arcs' if retry_arcs else 'bounded_lines') if fallback_keys else None,tolerance_mm=retry_tolerance if fallback_keys else export_tolerance,attempts=attempt+1)
        entity_stats=[dict(id=c['id'],layer=c['layer'],source_segments=len(c['segments']),vertices=len(e),arcs=sum(1 for p in e if abs(p[4])>1e-14),refined=tuple(c['_guard_keys']) in fallback_keys) for c,e in zip(contours,reread.modelspace())]
        response['dxf_geometry']=dict(vertices=sum(e['vertices'] for e in entity_stats),arcs=sum(e['arcs'] for e in entity_stats),entities=entity_stats)
        response['postcheck']=dict(complete=True,issues=post['issues'],contours=len(final))
        existing={(i['kind'],i['layer'],tuple(i['ids']),tuple(round(x,2) for x in i['point'])) for i in issues}
        extra=[dict(i,stage='DXF',approx=True) for i in post['issues'] if (i['kind'],i['layer'],tuple(i['ids']),tuple(round(x,2) for x in i['point'])) not in existing]
        if extra:
            issues.extend(extra);response['issue_counts']=dict(Counter(i['kind'] for i in issues))
            response['marker_groups']=group_markers(issues,.1)
        needs_review=bool(loop_applied or issues or packet.get('excluded_objects') or remaining or guard_report or optimization_rejected or (zero_preview and zeros['count']))
        legacy_accepted=(not loop_applied and not packet.get('require_export_review') and packet.get('warnings_accepted') and (not extra or packet.get('post_warnings_accepted')))
        if needs_review and not legacy_accepted:
            titles={'intersection':'Пересечения','overlap':'Наложения','duplicate':'Дубли','short':'Короткие сегменты','open':'Открытые контуры','spike':'Возвраты','join_backtracking':'Стык с возвратом','join_different_color':'Стыки разных цветов','join_different_style':'Разное оформление','join_ambiguous':'Неоднозначные стыки','join_validation_rejected':'Стыки не прошли проверку'}
            totals=Counter(i['kind'] for i in issues)
            notes='; '.join(f'{titles.get(k,k)}: {n}' for k,n in totals.items()) or 'нет'
            response.update(needs_confirmation=True,confirmation_stage='review',message=(
                f"Проверка завершена. Контуров: {len(contours)}; исключено объектов: {len(packet.get('excluded_objects',[]))}.\n"
                +('Исключения: '+'; '.join(sorted({str(i.get('layer',''))+': '+str(i.get('reason','')) for i in packet.get('excluded_objects',[])}))+'\n' if packet.get('excluded_objects') else '')+
                f"Соединений: {join_report.get('joined',0)}; замыканий: {join_report.get('closed',0)}; оставшихся близких стыков: {len(remaining)}.\n"
                f"Сегменты исходных кривых: {before} → {after}; вершин DXF: {response['dxf_geometry']['vertices']}, дуговых участков: {response['dxf_geometry']['arcs']}. Холостой путь внутри слоёв: {route_report.get('travel_before_mm',0):.1f} → {route_report.get('travel_after_mm',0):.1f} мм.\n\n"+
                (f"Предлагается удалить возвратные петли: {len(loop_applied)}; наибольшая — {response['loop_repair']['max_diameter_mm']:.3f} мм по диагонали. В DXF сохраняются оба внешних участка кривой, её замкнутость и слой. Исходный CDR не меняется.\n\n" if loop_applied else '')+
                (f"Найдено нулевых сегментов: {zeros['count']}. Предлагается отделить их на непечатный слой _DXF_ZERO__ с метками, без изменения остальной геометрии. Ctrl+Z отменяет перенос.\n\n" if zero_preview and zeros['count'] else "")+
                f"Остальные замечания исходной геометрии и DXF: {notes}.\n\n"+
                (f'Защита геометрии: отклонено изменений / повторных записей: {len(guard_report)}. Причины: '+ '; '.join(sorted({d['reason'] for d in guard_report}))+'.\n\n' if guard_report else '')+
                (f"Запись уточнена для {len(fallback_keys)} подконтуров: {'дуги' if retry_arcs else 'отрезки'}, допуск {retry_tolerance:g} мм.\n\n" if fallback_keys else '')+
                ('Что можно сделать:\n'+'\n'.join(suggestions)+'\n\n' if suggestions else '')+
                ("Применить перечисленные исправления и сохранить DXF с указанными замечаниями?" if loop_applied else "Исправить нулевые сегменты и сохранить DXF с указанными замечаниями?" if zero_preview and zeros['count'] else "Сохранить DXF с этими замечаниями?")))
            atomic_json(pending_path,dict(packet_hash=packet_hash,dxf_hash=hashlib.sha256(output.read_bytes()).hexdigest(),response=response))
            atomic_json(job/'result.json',response);atomic_json(job/'status.json',dict(state='done',message='Требуется одно подтверждение'))
            return response
        progress('Сохранение DXF',phase='save')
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
