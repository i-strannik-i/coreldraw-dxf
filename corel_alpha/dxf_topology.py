"""Analytic check of a second crossing between consecutive circular spans.

A short return loop at a cusp can be narrower than the flattening budget.
Checking the actual circles prevents the normal shared endpoint from hiding it.
"""
import math
from corel_alpha.cutting import excluded_from_check


def mixed_source_crossings(contour):
    """Analytic cubic/line self contacts, including loops below flattening error."""
    import numpy as np
    segments=contour['segments'];lines=[(i,p) for i,(k,p) in enumerate(segments) if k=='L']
    curves=[(i,p) for i,(k,p) in enumerate(segments) if k=='B'];result=[]
    if not lines or not curves:return result
    cyclic=contour['closed'] or math.dist(segments[0][1][0],segments[-1][1][-1])<1e-7
    for si,pa in curves:
        lo=[min(p[k] for p in pa) for k in (0,1)];hi=[max(p[k] for p in pa) for k in (0,1)]
        for sj,pb in lines:
            a,b=pb[0],pb[-1];v=np.asarray(b)-a;vv=float(np.dot(v,v))
            if vv<1e-18 or any(max(a[k],b[k])<lo[k]-1e-8 or min(a[k],b[k])>hi[k]+1e-8 for k in (0,1)):continue
            z=np.asarray(pa,dtype=float)-a
            c=np.array([z[0],3*(z[1]-z[0]),3*(z[2]-2*z[1]+z[0]),z[3]-3*z[2]+3*z[1]-z[0]])
            polynomial=[q[0]*v[1]-q[1]*v[0] for q in c]
            if max(map(abs,polynomial))<1e-14:continue # coincident intervals use the overlap checker
            for root in np.polynomial.polynomial.polyroots(polynomial):
                if abs(root.imag)>1e-9 or not -1e-10<=root.real<=1+1e-10:continue
                t=min(1.,max(0.,float(root.real)));q=sum(c[i]*t**i for i in range(4));u=float(np.dot(q,v)/vv)
                if not -1e-10<=u<=1+1e-10:continue
                p=(np.asarray(a)+q).tolist()
                neighbors=abs(si-sj)==1 or (cyclic and {si,sj}=={0,len(segments)-1})
                shared=any(math.dist(p,x)<1e-7 and math.dist(p,y)<1e-7 for x in (pa[0],pa[-1]) for y in (a,b))
                if neighbors and shared:continue
                if any(math.dist(p,i['point'])<1e-7 for i in result):continue
                issue=dict(kind='intersection',layer=contour['layer'],ids=[contour['id']],point=p,approx=False,
                           diagnostic='analytic_cubic_line_self_crossing',source_segments=[si,sj])
                if '_guard_keys' in contour:issue['owners']=[contour['_guard_keys'],contour['_guard_keys']]
                result.append(issue)
    return result


def written_self_crossings(path,contours,source_reference=None,exact_issues=None,entities=None):
    """Check every actual line/circle span pair, not only adjacent arc pairs."""
    from corel_alpha.native_acceptance import check
    import ezdxf
    result=[];entities=list(ezdxf.readfile(path).modelspace()) if entities is None else list(entities);junctions=set()
    originals={tuple(c['_guard_keys']):c for c in (source_reference or []) if '_guard_keys' in c}
    for issue in check(path)['issues'] if exact_issues is None else exact_issues:
        if not issue['same_contour']:continue
        c=contours[issue['entities'][0]]
        if excluded_from_check(c):continue
        # A single-line engraving glyph can revisit an original junction
        # (e.g. the stem and ring of "6"). Several span pairs describe that
        # one existing vertex; do not turn subdivision into extra defects.
        # The exact source node and its incidence must both be retained.
        if issue['kind']=='intersection' and c['layer'].upper().removeprefix('BACK_').startswith('V'):
            original=originals.get(tuple(c.get('_guard_keys',[])))
            if original:
                e=entities[issue['entities'][0]];ps=list(e.get_points('xyb'));pairs=list(zip(ps,ps[1:]+([ps[0]] if e.closed else [])))
                p=issue['point'];selected=[pairs[n] for n in issue['spans']]
                shared=all(any(math.dist(p,q[:2])<1e-7 for q in span) for span in selected)
                old_degree=sum(math.dist(p,q)<1e-7 for _,v in original['segments'] for q in (v[0],v[-1]))
                degree=sum(math.dist(p,q[:2])<1e-7 for span in pairs for q in span)
                if shared and old_degree>=3 and degree<=old_degree:
                    key=(tuple(c['_guard_keys']),tuple(round(x,7) for x in p))
                    if key in junctions:continue
                    junctions.add(key)
        item=dict(kind=issue['kind'],layer=c['layer'],ids=[c['id']],point=list(issue['point']),approx=False,
                  diagnostic='analytic_written_self_crossing',span_indices=issue['spans'])
        if '_guard_keys' in c:item['owners']=[c['_guard_keys'],c['_guard_keys']]
        result.append(item)
    return result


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
