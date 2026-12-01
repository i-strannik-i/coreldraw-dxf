"""Cutting profiles and non-destructive preparation plans, in millimetres."""
import math
from collections import defaultdict

PROFILES = {
    'plotter': dict(title='Плоттер', tolerance=.02, arcs=False),
    'laser': dict(title='Лазер', tolerance=.05, arcs=True),
    'milling': dict(title='Фрезеровка', tolerance=.10, arcs=True),
}

def excluded_from_check(contour):
    return contour['layer'].strip().upper() in ('INFO', '#')

def profile_settings(packet):
    name = packet.get('cutting_profile', 'milling')
    if name not in PROFILES:
        raise ValueError('Неизвестный режим резки: '+str(name))
    return dict(PROFILES[name], name=name)

def curve_bounds(segments):
    """Exact cubic extrema, rather than the larger control-polygon bounds."""
    points=[]
    for kind,p in segments:
        points.extend((p[0],p[-1]))
        if kind=='L':continue
        for axis in (0,1):
            a=-p[0][axis]+3*p[1][axis]-3*p[2][axis]+p[3][axis]
            b=2*(p[0][axis]-2*p[1][axis]+p[2][axis])
            c=p[1][axis]-p[0][axis]
            if abs(a)<1e-15:
                roots=[-c/b] if abs(b)>1e-15 else []
            else:
                d=b*b-4*a*c
                roots=[(-b-math.sqrt(d))/(2*a),(-b+math.sqrt(d))/(2*a)] if d>=0 else []
            for t in roots:
                if 0<t<1:
                    points.append(tuple((1-t)**3*p[0][k]+3*(1-t)**2*t*p[1][k]+3*(1-t)*t*t*p[2][k]+t**3*p[3][k] for k in (0,1)))
    return [min(p[k] for p in points) for k in (0,1)]+[max(p[k] for p in points) for k in (0,1)]

def trash_plan(contours, enabled=False, threshold=1.):
    if not math.isfinite(threshold) or threshold<=0:
        raise ValueError('Порог сепарации должен быть положительным.')
    totals=defaultdict(int);indexes=defaultdict(list);details=[]
    for c in contours:
        sid=c['id'];index=totals[sid];totals[sid]+=1
        if not enabled or excluded_from_check(c):continue
        x0,y0,x1,y1=curve_bounds(c['segments'])
        # Equality (including floating-point roundoff at translated coordinates)
        # belongs to the retained side of the strict "less than" threshold.
        size=max(x1-x0,y1-y0)
        if size<threshold and not math.isclose(size,threshold,rel_tol=1e-12,abs_tol=1e-12):
            indexes[sid].append(index)
            details.append(dict(id=sid,subpath=index,width=x1-x0,height=y1-y0,layer=c['layer']))
    whole=sorted(sid for sid,ids in indexes.items() if len(ids)==totals[sid])
    return dict(whole_ids=whole,partial={str(sid):ids for sid,ids in indexes.items() if sid not in whole},
                check_ids=sorted(indexes),count=len(details),details=details,threshold_mm=threshold)
