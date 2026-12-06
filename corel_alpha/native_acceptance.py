"""Independent analytic diagnostic of every line/circle span in a written DXF."""
import math

import ezdxf
from shapely import box,STRtree
from corel_alpha.dxf_topology import arc,on_arc

EPS=1e-7
def cross(a,b):return a[0]*b[1]-a[1]*b[0]
def sub(a,b):return (a[0]-b[0],a[1]-b[1])
def line_parameter(p,a,b):
    v=sub(b,a);vv=sum(x*x for x in v)
    return sum((p[k]-a[k])*v[k] for k in (0,1))/vv if vv else 0.
def in_span(p,s):
    if s['arc']:return on_arc(p,s['arc'])
    return -1e-10<=line_parameter(p,s['a'],s['b'])<=1+1e-10
def circle_hits(aa,bb,shared):
    ca,ra=aa[:2];cb,rb=bb[:2];v=sub(cb,ca);d=math.hypot(*v)
    if d<EPS and abs(ra-rb)<EPS:return None
    if d==0:return []
    if shared:
        p=shared[0];u=(-v[1]/d,v[0]/d);t=-2*math.fsum((p[k]-ca[k])*u[k] for k in (0,1))
        return [p,tuple(p[k]+t*u[k] for k in (0,1))]
    h2=((ra+rb-d)*(ra+rb+d)*(d-abs(ra-rb))*(d+abs(ra-rb)))/(4*d*d)
    if h2<-1e-10:return []
    h=math.sqrt(max(0,h2));along=(d*d+(ra-rb)*(ra+rb))/(2*d)
    p=tuple(ca[k]+v[k]*along/d for k in (0,1));u=(-v[1]/d,v[0]/d)
    return [tuple(p[k]+sign*h*u[k] for k in (0,1)) for sign in (-1,1)]
def hits(s,t):
    a,b,c,d=s['a'],s['b'],t['a'],t['b'];aa,bb=s['arc'],t['arc']
    shared=[p for p in (a,b) if any(math.dist(p,q)<EPS for q in (c,d))]
    if aa and bb:
        points=circle_hits(aa,bb,shared)
        if points is None:
            # A common nonzero angular interval on the same circle.
            angles=[0.,abs(aa[3])]
            for p in (c,d):
                z=((math.atan2(p[1]-aa[0][1],p[0]-aa[0][0])-aa[2])*(1 if aa[3]>0 else -1))%(2*math.pi)
                if 0<z<abs(aa[3]):angles.append(z)
            angles.sort()
            for lo,hi in zip(angles,angles[1:]):
                z=aa[2]+(lo+hi)/2*(1 if aa[3]>0 else -1);p=(aa[0][0]+aa[1]*math.cos(z),aa[0][1]+aa[1]*math.sin(z))
                if (hi-lo)*aa[1]>EPS and on_arc(p,bb):return [('overlap',p)]
            return []
    elif aa or bb:
        if bb:return hits(t,s)
        center,r=aa[:2];v=sub(d,c);q=sub(c,center);vv=sum(x*x for x in v)
        if vv<EPS*EPS:return []
        if shared:
            p=shared[0];u=tuple(x/math.sqrt(vv) for x in v)
            length=-2*math.fsum((p[i]-center[i])*u[i] for i in (0,1))
            points=[p,tuple(p[i]+length*u[i] for i in (0,1))]
        else:
            k=sum(q[i]*v[i] for i in (0,1))/vv
            foot=tuple(c[i]-k*v[i] for i in (0,1));h2=r*r-math.dist(center,foot)**2
            if h2<-1e-9:return []
            h=math.sqrt(max(0,h2)/vv)
            points=[tuple(foot[i]+sign*h*v[i] for i in (0,1)) for sign in (-1,1)]
    else:
        v,w=sub(b,a),sub(d,c);q=sub(c,a);den=cross(v,w)
        if abs(den)<1e-12:
            if abs(cross(q,v))>EPS*math.hypot(*v):return []
            lo,hi=max(0,min(line_parameter(p,a,b) for p in (c,d))),min(1,max(line_parameter(p,a,b) for p in (c,d)))
            if (hi-lo)*math.hypot(*v)>EPS:return [('overlap',tuple(a[k]+(lo+hi)/2*v[k] for k in (0,1)))]
            return []
        x,y=cross(q,w)/den,cross(q,v)/den
        points=[tuple(a[k]+x*v[k] for k in (0,1))] if -1e-10<=x<=1+1e-10 and -1e-10<=y<=1+1e-10 else []
    found=[]
    for p in points:
        if in_span(p,s) and in_span(p,t) and not any(math.dist(p,q[1])<EPS for q in found):found.append(('intersection',p))
    return found
def check(path):
    es=list(ezdxf.readfile(path).modelspace());spans=[]
    for ei,e in enumerate(es):
        if e.dxf.layer.upper() in ('INFO','#'):continue
        ps=[tuple(map(float,p)) for p in e.get_points('xyb')];pairs=list(zip(ps,ps[1:]+([ps[0]] if e.closed else [])))
        for si,(a,b) in enumerate(pairs):
            aa=arc(a,b,a[2]);xs=[a[0],b[0]];ys=[a[1],b[1]]
            if aa:
                for angle in (0,math.pi/2,math.pi,3*math.pi/2):
                    p=(aa[0][0]+aa[1]*math.cos(angle),aa[0][1]+aa[1]*math.sin(angle))
                    if on_arc(p,aa):xs.append(p[0]);ys.append(p[1])
            spans.append(dict(a=a[:2],b=b[:2],arc=aa,entity=ei,si=si,n=len(pairs),closed=bool(e.closed) or math.dist(ps[0][:2],ps[-1][:2])<EPS,layer=e.dxf.layer,bbox=(min(xs)-EPS,min(ys)-EPS,max(xs)+EPS,max(ys)+EPS)))
    tree=STRtree([box(*s['bbox']) for s in spans]);issues=[];compared=0
    for i,s in enumerate(spans):
        for j in tree.query(box(*s['bbox'])):
            if j<=i:continue
            t=spans[j]
            if s['layer']!=t['layer']:continue
            compared+=1
            same=s['entity']==t['entity'];adjacent=same and (abs(s['si']-t['si'])==1 or (s['closed'] and {s['si'],t['si']}=={0,s['n']-1}))
            for kind,p in hits(s,t):
                shared=any(math.dist(p,a)<EPS and math.dist(p,b)<EPS for a in (s['a'],s['b']) for b in (t['a'],t['b']))
                if kind=='intersection' and adjacent and shared:continue
                if kind=='intersection' and not same and shared:continue
                issues.append(dict(kind=kind,point=p,layer=s['layer'],entities=[s['entity'],t['entity']],spans=[s['si'],t['si']],same_contour=same))
    return dict(file=str(path),spans=len(spans),comparisons=compared,issues=issues,self_intersections=sum(x['same_contour'] and x['kind']=='intersection' for x in issues),overlaps=sum(x['kind']=='overlap' for x in issues))


def reviewed_overlaps(layer, validator, written, actual, source):
    """Verify extra native marks without treating positive-length overlaps as tips.

    This is release verification only. It never rewrites export geometry.
    A shared cutting edge requires explicit user confirmation and two matching
    original closed paths. A mixed arc/line branch contact must be a measured
    intersection within 0.01 mm of a retained open end, not a shared interval.
    """
    from engine.contour_dxf import distance_to_chord
    def span(ei,si):
        e=written[ei];ps=list(e.get_points('xyb'))
        if e.dxf.layer!=layer or not 0<=si<len(ps)-(not e.closed):raise ValueError('Invalid native overlap owner')
        return ps[si],ps[(si+1)%len(ps)]
    accepted=set();marks=0
    defects=[i for i in actual['issues'] if i['layer']==layer]
    for v in validator.get('intentional_shared_boundaries',[]):
        if v.get('user_confirmed') is not True or not v.get('confirmation'):
            raise ValueError('Shared boundary requires explicit user confirmation')
        ei,ej=v['entities'];si,sj=v['spans']
        if ei==ej or not written[ei].closed or not written[ej].closed:raise ValueError('A shared boundary must belong to separate closed parts')
        a,b=span(ei,si);c,d=span(ej,sj)
        found=next((k for k,i in enumerate(defects) if i['kind']=='overlap' and i['entities']==[ei,ej] and i['spans']==[si,sj]),None)
        if found is None or abs(a[2])+abs(c[2])>1e-14:raise ValueError('Shared straight boundary does not match the written DXF')
        lo=max(0,min(line_parameter(p,a,b) for p in (c,d)));hi=min(1,max(line_parameter(p,a,b) for p in (c,d)))
        ends=[tuple(a[k]+t*(b[k]-a[k]) for k in (0,1)) for t in (lo,hi)]
        owners=[cs for cs in source if cs['layer']==layer and cs['closed'] and any(kind=='L' and all(distance_to_chord(p,ps[0],ps[-1])<=EPS for p in ends) for kind,ps in cs['segments'])]
        if len(owners)<2:raise ValueError('Shared boundary was not present in two original closed parts')
        if found in accepted:raise ValueError('Repeated shared-boundary evidence')
        accepted.add(found);marks+=2
    # Every actual positive-length interval must have its own confirmed proof.
    if any(i['kind']=='overlap' and k not in accepted for k,i in enumerate(defects)):
        raise ValueError('Unreviewed positive-length overlap remains')
    for v in validator.get('overlap_branch_contacts',[]):
        ei,ej=v['entities'];si,sj=v['spans'];a,b=span(ei,si);c,d=span(ej,sj)
        found=next((k for k,i in enumerate(defects) if i['kind']=='intersection' and not i['same_contour'] and i['entities']==[ei,ej] and i['spans']==[si,sj] and math.dist(v['point'],i['point'])<=EPS),None)
        if found is None or found in accepted or bool(abs(a[2])>1e-14)==bool(abs(c[2])>1e-14):raise ValueError('Unproved mixed arc/line branch contact')
        point=defects[found]['point'];tips=[]
        for ei in (ei,ej):
            e=written[ei]
            if not e.closed:
                ps=list(e.get_points('xy'));tips.extend((ps[0],ps[-1]))
        if not tips or min(math.dist(point,t) for t in tips)>.01:raise ValueError('Native overlap is not confined to an open branch tip')
        accepted.add(found);marks+=1
    endpoints=set()
    for v in validator.get('overlap_endpoint_contacts',[]):
        ei,ej=v['entities'];si,sj=v['spans'];key=(ei,ej,si,sj)
        if key in endpoints or (ei==ej and si==sj):raise ValueError('Repeated endpoint-contact evidence')
        a,b=span(ei,si);c,d=span(ej,sj);point=v['point']
        shared=[p for p in (a,b) if any(math.dist(p[:2],q[:2])<=EPS for q in (c,d)) and math.dist(p[:2],point)<=EPS]
        if not shared:raise ValueError('Native endpoint mark has no shared endpoint')
        aa,bb=arc(a,b,a[2]),arc(c,d,c[2])
        if aa is None and bb is None:raise ValueError('Endpoint-contact proof requires a circular span')
        ss=[dict(a=p[:2],b=q[:2],arc=r) for p,q,r in ((a,b,aa),(c,d,bb))]
        found=hits(*ss)
        if not found or any(kind!='intersection' or math.dist(p,point)>EPS for kind,p in found):
            raise ValueError('Endpoint contact has a second intersection or shared cutting interval')
        def tangent(p,q,r):
            if r is None:return sub(q,p)
            u=sub(point,r[0]);return (-u[1],u[0])
        u,w=tangent(a,b,aa),tangent(c,d,bb)
        cosine=abs(sum(u[k]*w[k] for k in (0,1))/(math.hypot(*u)*math.hypot(*w)))
        if cosine<1-1e-6:raise ValueError('Native mark is not a near-tangent endpoint')
        endpoints.add(key);marks+=1
    return marks
