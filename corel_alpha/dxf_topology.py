"""Analytic check of a second crossing between consecutive circular spans.

A short return loop at a cusp can be narrower than the flattening budget.
Checking the actual circles prevents the normal shared endpoint from hiding it.
"""
import math
from corel_alpha.cutting import excluded_from_check


def arc(a,b,bulge):
    if abs(bulge)<1e-14:return None
    x,y=b[0]-a[0],b[1]-a[1];f=(1-bulge*bulge)/(4*bulge)
    c=((a[0]+b[0])/2-y*f,(a[1]+b[1])/2+x*f)
    return c,math.hypot(x,y)*(1+bulge*bulge)/(4*abs(bulge)),math.atan2(a[1]-c[1],a[0]-c[0]),4*math.atan(bulge)


def on_arc(p,value):
    c,r,start,sweep=value;angle=math.atan2(p[1]-c[1],p[0]-c[0])
    delta=((angle-start) if sweep>0 else (start-angle))%(2*math.pi)
    return delta<=abs(sweep)+1e-9 or delta>2*math.pi-1e-9


def circle_points(a,b):
    c,r,*_=a;d,s,*_=b;dx,dy=d[0]-c[0],d[1]-c[1];length=math.hypot(dx,dy)
    if length<1e-10 or length>r+s+1e-9 or length<abs(r-s)-1e-9:return []
    along=(r*r-s*s+length*length)/(2*length);height2=r*r-along*along
    # Circle reconstruction roundoff at an exact internal/external tangency.
    if math.isclose(length,abs(r-s),rel_tol=1e-12,abs_tol=1e-9) or math.isclose(length,r+s,rel_tol=1e-12,abs_tol=1e-9):height2=0.
    if height2<0:return []
    h=math.sqrt(height2);base=(c[0]+dx/length*along,c[1]+dy/length*along)
    return [(base[0]-dy/length*h,base[1]+dx/length*h),(base[0]+dy/length*h,base[1]-dx/length*h)]


def adjacent_arc_crossings(entities,contours):
    result=[]
    for e,c in zip(entities,contours):
        if excluded_from_check(c):continue
        points=list(e.get_points('xyb'));spans=list(zip(points,points[1:]+([points[0]] if e.closed else [])))
        pairs=list(zip(spans,spans[1:]))
        if e.closed and len(spans)>1:pairs.append((spans[-1],spans[0]))
        for si,((a,b),(q,d)) in enumerate(pairs):
            aa,bb=arc(a,b,a[2]),arc(q,d,q[2])
            if aa is None or bb is None:continue
            # The common endpoint is an exact known root. Factor it out on
            # the radical axis instead of subtracting nearly equal r² values.
            # The generic circle formula is unstable at smooth tangencies.
            ca,cb=aa[0],bb[0];dx,dy=cb[0]-ca[0],cb[1]-ca[1];length=math.hypot(dx,dy)
            if length<1e-10:continue
            direction=(-dy/length,dx/length)
            distance=-2*math.fsum((b[k]-ca[k])*direction[k] for k in (0,1))
            p=tuple(b[k]+distance*direction[k] for k in (0,1))
            for p in [p]:
                if math.dist(p,b[:2])<=1e-6 or not on_arc(p,aa) or not on_arc(p,bb):continue
                if e.closed and len(spans)==2 and math.dist(p,a[:2])<=1e-6:continue
                if any(i['ids']==[c['id']] and math.dist(i['point'],p)<1e-6 for i in result):continue
                issue=dict(kind='intersection',layer=c['layer'],ids=[c['id']],point=list(p),approx=False,diagnostic='adjacent_arc_return_loop',span_indices=[si,(si+1)%len(spans)],shared_endpoint=list(b[:2]),loop_chord_mm=math.dist(p,b[:2]))
                if '_guard_keys' in c:issue['owners']=[c['_guard_keys'],c['_guard_keys']]
                result.append(issue)
    return result


def tangent_return_contacts(entities):
    """Point contacts only, with distinct circles and opposite exact tangents.

Aspire also labels these zero-angle tips as Overlaps. They have no shared
positive-length span; keep this evidence separate from a real overlap/loop.
"""
    result=[]
    for ei,e in enumerate(entities):
        if e.dxf.layer.strip().upper() in ('INFO','#'):continue
        points=list(e.get_points('xyb'));spans=list(zip(points,points[1:]+([points[0]] if e.closed else [])))
        pairs=list(zip(spans,spans[1:]))
        if e.closed and len(spans)>1:pairs.append((spans[-1],spans[0]))
        for si,((a,b),(q,d)) in enumerate(pairs):
            aa,bb=arc(a,b,a[2]),arc(q,d,q[2])
            if aa is None or bb is None:continue
            ca,cb=aa[0],bb[0];dx,dy=cb[0]-ca[0],cb[1]-ca[1];length=math.hypot(dx,dy)
            if length<1e-8:continue
            direction=(-dy/length,dx/length)
            second=-2*math.fsum((b[k]-ca[k])*direction[k] for k in (0,1))
            u=[(b[k]-ca[k])/aa[1] for k in (0,1)];v=[(b[k]-cb[k])/bb[1] for k in (0,1)]
            cosine=sum(x*y for x,y in zip(u,v))*(1 if aa[3]*bb[3]>0 else -1)
            other=tuple(b[k]+second*direction[k] for k in (0,1))
            no_second=abs(second)<=1e-6 or not (on_arc(other,aa) and on_arc(other,bb))
            if no_second and cosine<-(1-1e-10):
                result.append(dict(layer=e.dxf.layer,entity=ei,span_indices=[si,(si+1)%len(spans)],point=list(b[:2]),kind='tangent_return_point'))
    return result
