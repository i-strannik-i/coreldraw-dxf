"""Local return-loop proposals. De Casteljau trimming retains both outer tails.

This does not weld outlines, remove separate closed paths, or resolve branches.
Only transverse self-crossings inside one cubic or two adjacent cubics qualify.
The caller must present the removed loop in the single export review.
"""
from copy import deepcopy
import math
import numpy as np
from corel_alpha.cutting import excluded_from_check, curve_bounds
from vector_audit import intersection


def split(ps, t):
    rows=[np.asarray(ps,dtype=float)]
    for _ in range(3):rows.append((1-t)*rows[-1][:-1]+t*rows[-1][1:])
    return [r[0].tolist() for r in rows],[r[-1].tolist() for r in reversed(rows)]


def trim(ps, lo, hi):
    left,_=split(ps,hi)
    return split(left,lo/hi)[1] if lo else left


def coefficients(ps):
    p=np.asarray(ps,dtype=float);p=p-p[0]
    return np.array([3*(p[1]-p[0]),3*(p[2]-2*p[1]+p[0]),p[3]-3*p[2]+3*p[1]-p[0]])


def self_crossing(ps):
    c,b,a=coefficients(ps)
    cross=lambda p,q:p[0]*q[1]-p[1]*q[0]
    den=cross(a,b)
    if abs(den)<1e-12*max(1.,np.linalg.norm(a)*np.linalg.norm(b)):return None
    s=-cross(a,c)/den;k=int(np.argmax(abs(a)))
    product=s*s+(b[k]*s+c[k])/a[k];disc=s*s-4*product
    if disc<=1e-14:return None
    t,u=(s-math.sqrt(disc))/2,(s+math.sqrt(disc))/2
    if 1e-7<t<u-1e-7<1-2e-7:return t,u


def samples(ps, tolerance=.001):
    from contour_dxf import distance_to_chord
    out=[(0.,ps[0])]
    def visit(p,a,b,depth=0):
        if max(distance_to_chord(v,p[0],p[-1]) for v in p[1:3])<=tolerance:
            out.append((b,p[-1]));return
        if depth>=24:raise ValueError('Не удалось проверить возвратную петлю')
        l,r=split(p,.5);mid=(a+b)/2
        visit(l,a,mid,depth+1);visit(r,mid,b,depth+1)
    visit(ps,0.,1.);return out


def adjacent_crossing(pa,pb):
    # A crossing of the bounded chords seeds Newton; only a verified transverse
    # root on the actual cubics is accepted. Shared join (1,0) is excluded.
    va,vb=samples(pa),samples(pb);aa=np.asarray(pa);bb=np.asarray(pb)
    def value(p,t):return (1-t)**3*p[0]+3*(1-t)**2*t*p[1]+3*(1-t)*t*t*p[2]+t**3*p[3]
    def tangent(p,t):return 3*((1-t)**2*(p[1]-p[0])+2*(1-t)*t*(p[2]-p[1])+t*t*(p[3]-p[2]))
    roots=[]
    for (ta,a),(tb,b) in zip(va,va[1:]):
        for (ua,c),(ub,d) in zip(vb,vb[1:]):
            if max(a[0],b[0])<min(c[0],d[0]) or max(c[0],d[0])<min(a[0],b[0]) or max(a[1],b[1])<min(c[1],d[1]) or max(c[1],d[1])<min(a[1],b[1]):continue
            hit=intersection(a,b,c,d)
            if not hit or hit[0]!='intersection':continue
            t,u=(ta+tb)/2,(ua+ub)/2
            for _ in range(20):
                jac=np.column_stack((tangent(aa,t),-tangent(bb,u)))
                if abs(np.linalg.det(jac))<1e-12:break
                delta=np.linalg.solve(jac,value(aa,t)-value(bb,u));t-=delta[0];u-=delta[1]
                if not (-.01<t<1.01 and -.01<u<1.01):break
                if np.linalg.norm(delta)<1e-12:break
            if 1e-7<t<1-1e-7 and 1e-7<u<1-1e-7 and np.linalg.norm(value(aa,t)-value(bb,u))<1e-7:
                if not any(abs(t-x)+abs(u-y)<1e-6 for x,y in roots):roots.append((float(t),float(u)))
    return roots[0] if len(roots)==1 else None


def propose(contours, cancelled=None, issues=None):
    changed=deepcopy(contours);edits=[]
    for ci,(original,c) in enumerate(zip(contours,changed)):
        if excluded_from_check(c):continue
        segments=original['segments'];replacements={};used=set()
        for si,(kind,pa) in enumerate(segments):
            if cancelled and cancelled():raise InterruptedError('Проверка петель отменена')
            if kind!='B' or si in used:continue
            root=self_crossing(pa);sj=si;pb=pa
            if root:
                t,u=root;removed=[['B',trim(pa,t,u)]]
            elif si+1<len(segments) and segments[si+1][0]=='B' and si+1 not in used and math.dist(pa[-1],segments[si+1][1][0])<1e-9:
                sj=si+1;pb=segments[sj][1]
                if issues is not None:
                    ba=curve_bounds([['B',pa]]);bb=curve_bounds([['B',pb]])
                    if not any(i['kind']=='intersection' and i['ids']==[c['id']] and
                               max(ba[0],bb[0])-.01<=i['point'][0]<=min(ba[2],bb[2])+.01 and
                               max(ba[1],bb[1])-.01<=i['point'][1]<=min(ba[3],bb[3])+.01 for i in issues):continue
                root=adjacent_crossing(pa,pb)
                if not root:continue
                t,u=root;removed=[['B',trim(pa,t,1.)],['B',trim(pb,0.,u)]]
            else:continue
            box=curve_bounds(removed);diameter=math.hypot(box[2]-box[0],box[3]-box[1])
            # Larger / compound ambiguous loops stay for explicit design review.
            if diameter>10. or diameter<1e-6:continue
            left=trim(pa,0.,t);right=trim(pb,u,1.)
            point=[(a+b)/2 for a,b in zip(left[-1],right[0])]
            if math.dist(left[-1],right[0])>1e-7:continue
            left[-1]=point;right[0]=point
            replacements[si]=[['B',left],['B',right]]
            if sj!=si:replacements[sj]=[]
            used.update((si,sj))
            edits.append(dict(contour_index=ci,id=c['id'],layer=c['layer'],point=point,segments=[si,sj],parameters=[t,u],diameter_mm=diameter,removed_segments=removed))
        c['segments']=[v for i,s in enumerate(segments) for v in replacements.get(i,[deepcopy(s)])]
    return changed,edits
