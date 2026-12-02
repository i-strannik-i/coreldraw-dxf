"""Stage-local geometry regression guard. Never modifies the input contours."""
from collections import defaultdict
from copy import deepcopy
import math
from corel_alpha.cutting import excluded_from_check, curve_bounds
from corel_alpha.diagnostics import audit_alpha

CRITICAL={'intersection','overlap','zero','gap','spike','duplicate','open'}
TITLES={'duplicate':'новый дубль','open':'новый открытый контур','intersection':'новое пересечение / петля','overlap':'новое наложение','zero':'новый нулевой участок','gap':'новый разрыв','spike':'новый возврат','missing':'исчезнувший контур','closed':'разомкнутый замкнутый контур','collapsed':'исчезнувшее отверстие / вырожденный контур','nesting':'изменившаяся вложенность'}

def identify(contours):
    return [dict(c,_guard_keys=[i]) for i,c in enumerate(contours)]

def keys(c):
    return tuple(c['_guard_keys'])

def polygon(c,tolerance=.001):
    from vector_audit import flatten
    result=[]
    for kind,p in c['segments']:
        points=[p[0],p[-1]] if kind=='L' else flatten(p,tolerance)
        result.extend(points[:-1])
    if c['segments']:result.append(c['segments'][-1][1][-1])
    return result

def area(c):
    # Exact signed integral of x dy - y dx for line/cubic segments.
    result=0.
    origin=c['segments'][0][1][0]
    for kind,ps in c['segments']:
        p=[(x-origin[0],y-origin[1]) for x,y in ps]
        if kind=='L':result+=p[0][0]*p[-1][1]-p[-1][0]*p[0][1];continue
        coeff=[[p[0][k],3*(p[1][k]-p[0][k]),3*(p[2][k]-2*p[1][k]+p[0][k]),p[3][k]-3*p[2][k]+3*p[1][k]-p[0][k]] for k in (0,1)]
        x,y=coeff
        result+=sum((x[i]*j*y[j]-y[i]*j*x[j])/(i+j) for i in range(4) for j in range(1,4))
    return result/2

def point_in(point,poly):
    x,y=point;inside=False
    for a,b in zip(poly,poly[1:]+poly[:1]):
        ax,ay=a;bx,by=b
        cross=(bx-ax)*(y-ay)-(by-ay)*(x-ax)
        if abs(cross)<=1e-10*max(1,math.dist(a,b)) and min(ax,bx)-1e-10<=x<=max(ax,bx)+1e-10 and min(ay,by)-1e-10<=y<=max(ay,by)+1e-10:return 0
        if (ay>y)!=(by>y) and x<(bx-ax)*(y-ay)/(by-ay)+ax:inside=not inside
    return 1 if inside else -1

def nesting(contours,cancelled=None):
    closed=[c for c in contours if c['closed'] and not excluded_from_check(c) and c['segments']]
    boxes={keys(c):curve_bounds(c['segments']) for c in closed};polys={};relations=set()
    # Bounds sweep avoids testing every pair on ordinary separated layouts.
    active=[]
    for c in sorted(closed,key=lambda c:boxes[keys(c)][0]):
        if cancelled and cancelled():raise InterruptedError('Проверка вложенности отменена')
        k=keys(c);box=boxes[k];active=[d for d in active if boxes[keys(d)][2]>=box[0]]
        for d in active:
            q=keys(d);other=boxes[q]
            for inner,outer,ib,ob in ((c,d,box,other),(d,c,other,box)):
                if not (ob[0]<=ib[0] and ob[1]<=ib[1] and ob[2]>=ib[2] and ob[3]>=ib[3]):continue
                ik,ok=keys(inner),keys(outer)
                if ok not in polys:polys[ok]=polygon(outer)
                # Probe actual points on every segment, not a bbox centre (concave shapes).
                probes=[p[0] for _,p in inner['segments']]
                # On disjoint closed paths one boundary point determines containment.
                # Crossing/touching changes are checked separately by the full audit.
                state=next((v for p in probes for v in [point_in(p,polys[ok])] if v),0)
                if state==1:relations.add((ik,ok))
        active.append(c)
    return relations

def regressions(before,after,old_issues,new_issues,allowance=1e-5,allow_closing=False,cancelled=None):
    old={keys(c):c for c in before if not excluded_from_check(c)}
    new={keys(c):c for c in after if not excluded_from_check(c)}
    findings=[]
    def add(kind,ks,point=None):
        cs=[old.get(k,new.get(k)) for k in ks]
        findings.append(dict(kind=kind,reason=TITLES[kind],keys=[list(k) for k in ks],ids=sorted({c['id'] for c in cs if c}),layer=cs[0]['layer'],point=point or cs[0]['segments'][0][1][0]))
    covered={i for k in new for i in k}
    for k,c in old.items():
        if not set(k)<=covered:add('missing',[k]);continue
        if k not in new:
            if c['closed']:add('closed',[k])
            continue
        d=new[k]
        if c['closed']!=d['closed'] and (c['closed'] or not allow_closing):add('closed',[k])
        if c['closed'] and abs(area(c))>1e-12 and (not d['segments'] or abs(area(d))<=1e-12):add('collapsed',[k])
    # Compare one-to-one, with ownership: an old defect nearby cannot mask two new ones.
    previous=defaultdict(list)
    for i in old_issues:
        if i['kind'] in CRITICAL:previous[(i['kind'],i['layer'],tuple(sorted(i['ids'])) if not (allow_closing and i['kind']=='open') else ())].append(i['point'])
    for i in new_issues:
        if i['kind'] not in CRITICAL:continue
        bucket=previous[(i['kind'],i['layer'],tuple(sorted(i['ids'])) if not (allow_closing and i['kind']=='open') else ())];n=min(range(len(bucket)),key=lambda j:math.dist(bucket[j],i['point']),default=None)
        if n is not None and math.dist(bucket[n],i['point'])<=allowance:bucket.pop(n);continue
        affected=[k for k,c in new.items() if c['layer']==i['layer'] and (set(c.get('source_ids',[c['id']]))&set(i['ids']))]
        if affected:add(i['kind'],affected,i['point'])
    old_rel=nesting(before,cancelled);new_rel=nesting(after,cancelled)
    # Only existing closed paths: closing an open chain is intentional in the join stage.
    common=set(old)&set(new)
    for a,b in old_rel^new_rel:
        if a in common and b in common:add('nesting',[a,b])
    return findings

def guarded(before,candidate,stage,tolerance=.005,allowance=1e-5,allow_closing=False,cancelled=None,baseline_issues=None):
    if before==candidate:return candidate,[]
    current=deepcopy(candidate);reports=[]
    def audit(cs):
        r=audit_alpha([c for c in cs if not excluded_from_check(c)],tolerance=tolerance,cancelled=cancelled)
        if not r['complete']:raise InterruptedError('Защитная проверка не завершена')
        return r['issues']
    baseline=audit(before) if baseline_issues is None else baseline_issues
    original={i:c for c in before for i in keys(c)}
    for attempt in range(len(before)+1):
        defects=regressions(before,current,baseline,audit(current),allowance,allow_closing,cancelled)
        if not defects:return current,reports
        affected={i for d in defects for k in d['keys'] for i in k}
        changed={i for c in current for i in keys(c) if c!=original.get(i)}
        # Missing paths also need restoring, even when there is no candidate left.
        changed.update(i for i in original if not any(i in keys(c) for c in current))
        reject=affected&changed
        if not reject:raise ValueError('Не удалось локализовать ухудшение геометрии; результат не принят')
        # Reverting one merged chain restores all of its source paths.
        for c in current:
            if reject.intersection(keys(c)):reject.update(keys(c))
        kept=[c for c in current if not reject.intersection(keys(c))]
        restored={id(original[i]):original[i] for i in reject if i in original}
        current=kept+list(restored.values())
        reports.extend(dict(d,stage=stage,action='restored_previous_geometry') for d in defects if reject.intersection(i for k in d['keys'] for i in k))
    raise ValueError('Защитная проверка не сошлась; результат не принят')
