"""Whole open subpaths proved redundant against one retained closed outline.

Every line endpoint or complete trimmed cubic control hull must match at drawing
rounding precision. Machining and join tolerances are deliberately not used.
"""
import math
import numpy as np
from collections import defaultdict
from corel_alpha.cutting import curve_bounds
from corel_alpha.loop_repair import trim

PRECISION=.0001


def nearest(ps,p):
    z=np.asarray(ps,dtype=float)-p
    c=np.array([z[0],3*(z[1]-z[0]),3*(z[2]-2*z[1]+z[0]),z[3]-3*z[2]+3*z[1]-z[0]])
    terms=[np.polynomial.polynomial.polymul(c[:,k],[c[1,k],2*c[2,k],3*c[3,k]]) for k in (0,1)]
    roots=np.polynomial.polynomial.polyroots(np.polynomial.polynomial.polyadd(*terms))
    ts=[0.,1.]+[float(v.real) for v in roots if abs(v.imag)<1e-8 and 0<v.real<1]
    return min(ts,key=lambda t:np.linalg.norm(sum(c[i]*t**i for i in range(4))))


def contains(outer,inner):
    return all(outer[i]-PRECISION<=inner[i] for i in (0,1)) and all(inner[i]<=outer[i]+PRECISION for i in (2,3))


def covered(part,full):
    kp,p=part;kf,f=full
    if kp!=kf:return False
    if kp=='L':
        from contour_dxf import distance_to_chord
        return all(distance_to_chord(v,f[0],f[-1])<=PRECISION for v in (p[0],p[-1]))
    lo,hi=nearest(f,p[0]),nearest(f,p[-1])
    if abs(lo-hi)<1e-10:return False
    q=trim(f,min(lo,hi),max(lo,hi))
    if hi<lo:q.reverse()
    return max(math.dist(a,b) for a,b in zip(p,q))<=PRECISION


def groups(contours,cancelled=None):
    keepers=defaultdict(list);ordinals=defaultdict(int);members=[]
    for ci,c in enumerate(contours):
        key=(c['layer'],c['id']);subpath=c.get('subpath',ordinals[key]);ordinals[key]+=1
        if not c['segments']:continue
        bbox=curve_bounds(c['segments']);member=(ci,c,subpath,bbox)
        members.append(member)
        if c['closed']:
            keepers[c['layer']].append((*member,[(s,curve_bounds([s])) for s in c['segments']]))
    result=[]
    for ci,c,subpath,bbox in members:
        if c['closed']:continue
        if cancelled and cancelled():raise InterruptedError('Поиск повторных подконтуров отменён')
        parts=[(s,curve_bounds([s])) for s in c['segments']]
        for _,k,ki,kbox,spans in keepers[c['layer']]:
            if c.get('rgb')!=k.get('rgb') or not contains(kbox,bbox):continue
            if all(any(contains(fb,pb) and covered(p,f) for f,fb in spans) for p,pb in parts):
                result.append(dict(kind='duplicate',mode='subpaths',layer=c['layer'],ids=sorted({c['id'],k['id']}),
                    keep=k['id'],copies=[c['id']],members=[dict(id=k['id'],subpath=ki),dict(id=c['id'],subpath=subpath)],
                    point=c['segments'][0][1][0],approx=False,proof='contained_open_subpath',precision_mm=PRECISION))
                break
    return result
