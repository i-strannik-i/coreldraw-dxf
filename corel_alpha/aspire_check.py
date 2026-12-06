"""Verify native Aspire round trips without equating path count with geometry."""
from collections import defaultdict
import hashlib,json,math
import ezdxf

def entities(path):return list(ezdxf.readfile(path).modelspace())

def native_layer_name(name):
    # Aspire's DXF writer replaces both decimal separators in layer names.
    return name.upper().replace(',','_').replace('.','_')
def layer_inventory(path):
    result={}
    for e in entities(path):
        if e.dxf.layer.strip().upper() in ('INFO','#'):continue
        closed=bool(e.closed) if e.dxftype()=='LWPOLYLINE' else bool(e.is_closed) if e.dxftype()=='POLYLINE' else None
        if closed is None:raise ValueError('Unsupported native export entity')
        row=result.setdefault(e.dxf.layer,dict(closed=0,open=0));row['closed' if closed else 'open']+=1
    return result
def model_digest(path):
    doc=ezdxf.readfile(path);rows=[]
    for e in doc.modelspace():
        if e.dxftype()!='LWPOLYLINE':raise ValueError('Expected exported LWPOLYLINE')
        rows.append((e.dxf.layer,bool(e.closed),e.dxf.get('true_color',None),[tuple(map(float,p)) for p in e.get_points('xyb')]))
    return hashlib.sha256(json.dumps([doc.header.get('$INSUNITS'),rows],separators=(',',':')).encode()).hexdigest()
def read_spans(path):
    groups=defaultdict(list);closed=opened=0;names={};coincident_seams=defaultdict(int);closed_by_layer=defaultdict(int)
    for e in entities(path):
        if e.dxf.layer.strip().upper() in ('INFO','#'):continue
        layer=native_layer_name(e.dxf.layer)
        previous=names.setdefault(layer,e.dxf.layer)
        if previous!=e.dxf.layer:raise ValueError('Layer normalization collision')
        if e.dxftype()=='LWPOLYLINE':pts=[tuple(map(float,p)) for p in e.get_points('xyb')];isclosed=e.closed
        elif e.dxftype()=='POLYLINE' and e.is_2d_polyline:pts=[(float(v.dxf.location.x),float(v.dxf.location.y),float(v.dxf.bulge)) for v in e.vertices];isclosed=e.is_closed
        else:raise ValueError('Unsupported native export entity')
        closed+=int(isclosed);opened+=int(not isclosed)
        closed_by_layer[layer]+=int(isclosed)
        # An open path can already contain its complete closing span. Aspire
        # removes the repeated endpoint and sets its closed flag on import.
        # Only exact coincident coordinates qualify, never a tolerance gap.
        if not isclosed and len(pts)>2 and pts[0][:2]==pts[-1][:2]:coincident_seams[layer]+=1
        for a,b in zip(pts,pts[1:]+([pts[0]] if isclosed else [])):groups[layer].append((a[:2],b[:2],a[2]))
    return groups,closed,opened,coincident_seams,closed_by_layer

def compare_roundtrip(source,back,tolerance=.0001):
    x,xc,xo,xs,xcl=read_spans(source);y,yc,yo,ys,ycl=read_spans(back)
    if set(x)!=set(y) or any(xcl[k]+xs[k]!=ycl[k]+ys[k] for k in x):raise ValueError('Layer or closed-contour count changed')
    matched=0;maxerror=0.;step=max(.001,2*tolerance)
    for layer,spans in x.items():
        vals=y[layer]
        if len(vals)!=len(spans):raise ValueError('Cutting-span count changed: '+layer)
        available=set(range(len(vals)));bins=defaultdict(set)
        for i,(a,b,_) in enumerate(vals):bins[(math.floor((a[0]+b[0])/2/step),math.floor((a[1]+b[1])/2/step))].add(i)
        for a,b,z in spans:
            bx,by=math.floor((a[0]+b[0])/2/step),math.floor((a[1]+b[1])/2/step);matches=[]
            for dx in (-1,0,1):
                for dy in (-1,0,1):
                    for i in bins.get((bx+dx,by+dy),set())&available:
                        c,d,w=vals[i]
                        for p,q,v in ((c,d,w),(d,c,-w)):
                            error=max(math.dist(a,p),math.dist(b,q))
                            if error<=tolerance and abs(z-v)<=1e-7:matches.append((error,i))
            if not matches:raise ValueError('Cutting span changed or disappeared: '+layer)
            error,i=min(matches);available.remove(i);matched+=1;maxerror=max(maxerror,error)
        if available:raise ValueError('Extra cutting spans')
    return dict(passed=True,matched_spans=matched,max_endpoint_deviation_mm=maxerror,span_tolerance_mm=tolerance,original_closed=xc,original_open=xo,imported_closed=yc,imported_open=yo,coincident_seam_flag_changes={k:ycl[k]-xcl[k] for k in x if ycl[k]!=xcl[k]})
