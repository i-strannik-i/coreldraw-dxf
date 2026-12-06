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
            if c['layer']!=d['layer']:continue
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

def covered_overlap(span,previous,radius):
    """Prove the entire new interval lies in the old intervals' capsules.

    A continuous old overlap can yield many spans after DXF subdivision. Point
    counts are not multiplicity; ownership is checked by the caller instead.
    """
    a,b=span;v=[b[k]-a[k] for k in (0,1)];vv=sum(x*x for x in v)
    if vv<1e-24:return False
    intervals=[]
    for c,d in previous:
        w=[d[k]-c[k] for k in (0,1)];ww=sum(x*x for x in w)
        if ww<1e-24:continue
        q=[a[k]-c[k] for k in (0,1)]
        # Intersection with the rectangle between the two endpoint circles.
        low,high=0.,1.
        for value,slope,minimum,maximum in (
            (sum(q[k]*w[k] for k in (0,1)),sum(v[k]*w[k] for k in (0,1)),0.,ww),
            (q[0]*w[1]-q[1]*w[0],v[0]*w[1]-v[1]*w[0],-radius*math.sqrt(ww),radius*math.sqrt(ww))):
            if abs(slope)<1e-24:
                if not minimum-1e-12<=value<=maximum+1e-12:high=-1.;break
            else:
                x,y=sorted(((minimum-value)/slope,(maximum-value)/slope));low=max(low,x);high=min(high,y)
        if low<=high:intervals.append((low,high))
        for p in (c,d):
            q=[a[k]-p[k] for k in (0,1)];dot=sum(q[k]*v[k] for k in (0,1));cc=sum(x*x for x in q)-radius*radius
            disc=dot*dot-vv*cc
            if disc>=0:
                root=math.sqrt(disc);low=max(0.,(-dot-root)/vv);high=min(1.,(-dot+root)/vv)
                if low<=high:intervals.append((low,high))
    end=0.
    for low,high in sorted(intervals):
        if low>end+1e-10:return False
        end=max(end,high)
        if end>=1.-1e-10:return True
    return False


def rounded_overlap_continuations(a,b,anchors):
    """Recognise a rounded cubic subarc adjoining an existing exact overlap.

    Corel Boolean results may contain the same cubic twice, with a trimmed
    continuation rounded to 0.0001 mm. Its crossing sample count is unstable.
    This is deliberately independent of the machining/join tolerance: both
    the full control hull and an adjoining *existing* overlap must match.
    """
    import numpy as np
    from vector_audit import flatten
    precision=.0001;result=[]
    def nearest(ps,p):
        z=np.asarray(ps,dtype=float)-p
        c=np.array([z[0],3*(z[1]-z[0]),3*(z[2]-2*z[1]+z[0]),z[3]-3*z[2]+3*z[1]-z[0]])
        terms=[np.polynomial.polynomial.polymul(c[:,k],[c[1,k],2*c[2,k],3*c[3,k]]) for k in (0,1)]
        roots=np.polynomial.polynomial.polyroots(np.polynomial.polynomial.polyadd(*terms))
        ts=[0.,1.]+[float(v.real) for v in roots if abs(v.imag)<1e-8 and 0<v.real<1]
        return min(ts,key=lambda t:np.linalg.norm(sum(c[i]*t**i for i in range(4))))
    def split(ps,t):
        rows=[np.asarray(ps)]
        for _ in range(3):rows.append((1-t)*rows[-1][:-1]+t*rows[-1][1:])
        return [r[0] for r in rows],[r[-1] for r in reversed(rows)]
    for ka,pa in a['segments']:
        if ka!='B':continue
        for kb,pb in b['segments']:
            if kb!='B':continue
            for full,part in ((pa,pb),(pb,pa)):
                # Only a continuation connected to an already diagnosed overlap.
                if not any(covered_overlap([p,[p[0]+1e-8,p[1]]],anchors,precision) for p in (part[0],part[-1])):continue
                t0,t1=nearest(full,part[0]),nearest(full,part[-1])
                if abs(t1-t0)<1e-10:continue
                lo,hi=sorted((t0,t1));left,_=split(full,hi);_,trimmed=split(left,lo/hi)
                if t1<t0:trimmed.reverse()
                if max(math.dist(p,q) for p,q in zip(trimmed,part))>precision:continue
                pts=flatten(part,.001);result.extend(zip(pts,pts[1:]));break
    return result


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
    previous=defaultdict(list);overlaps=defaultdict(list);continuations={}
    def owner(i):return (i['layer'],tuple(sorted(i['ids'])),tuple(sorted(map(tuple,i.get('owners',[])))))
    def point_key(i):return (i['kind'],i['layer'],() if i.get('owners') or (allow_closing and i['kind']=='open') else tuple(sorted(i['ids'])))
    def same_sources(a,b):
        x,y=a.get('owners'),b.get('owners')
        if not x or not y:return not x and not y
        # A joined path owns the union of its input paths. An inherited defect
        # must still belong to those inputs, not merely a nearby object ID.
        return any(all(set(p)<=set(q) for p,q in zip(x,pair)) for pair in (y,list(reversed(y))))
    for i in old_issues:
        if i['kind'] in CRITICAL:previous[point_key(i)].append(i)
        if i['kind']=='overlap' and i.get('owners') and i.get('overlap_span'):overlaps[owner(i)].append(i['overlap_span'])
    for i in new_issues:
        if i['kind'] not in CRITICAL:continue
        if i['kind']=='overlap' and i.get('overlap_span') and covered_overlap(i['overlap_span'],overlaps[owner(i)],allowance):continue
        # Crossing candidates within a previously coincident interval are the
        # same inherited defect, not a new loop caused by changed subdivision.
        if i['kind']=='intersection' and overlaps[owner(i)]:
            p=i['point'];probe=[p,[p[0]+1e-8,p[1]]]
            if covered_overlap(probe,overlaps[owner(i)],allowance):continue
            o=owner(i)
            if o not in continuations:
                pair=o[2]
                continuations[o]=rounded_overlap_continuations(old[pair[0]],old[pair[1]],overlaps[o]) if len(pair)==2 and pair[0]!=pair[1] and all(k in old for k in pair) else []
            if covered_overlap(probe,continuations[o],min(allowance,.005)+.0001):continue
        bucket=previous[point_key(i)];n=min((j for j in range(len(bucket)) if same_sources(bucket[j],i)),key=lambda j:math.dist(bucket[j]['point'],i['point']),default=None)
        interval_checked=i['kind']=='overlap' and i.get('overlap_span') and overlaps[owner(i)]
        if not interval_checked and n is not None and math.dist(bucket[n]['point'],i['point'])<=allowance:bucket.pop(n);continue
        ownership={tuple(k) for k in i.get('owners',[])}
        affected=[k for k,c in new.items() if c['layer']==i['layer'] and (k in ownership if ownership else (set(c.get('source_ids',[c['id']]))&set(i['ids'])))]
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
