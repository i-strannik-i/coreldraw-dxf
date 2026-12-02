"""Plans for separating exactly constant segments without moving any geometry."""
from collections import defaultdict
from copy import deepcopy
import math
from corel_alpha.cutting import excluded_from_check


def plan_zeros(contours):
    edits=[];details=[];ordinals=defaultdict(int);skipped=0
    for ci,c in enumerate(contours):
        sid=c['id'];subpath=ordinals[sid];ordinals[sid]+=1
        if excluded_from_check(c):continue
        candidates=[i for i,(_,ps) in enumerate(c['segments']) if all(math.dist(ps[0],p)<1e-9 for p in ps)]
        exact=[i for i in candidates if all(p==c['segments'][i][1][0] for p in c['segments'][i][1])]
        if not c.get('repairable',True):skipped+=len(candidates);continue
        segments=c['segments']
        pairs=list(zip(segments,segments[1:]))
        if c['closed']:pairs.append((segments[-1],segments[0]))
        if any(math.dist(a[1][-1],b[1][0])>1e-7 for a,b in pairs):skipped+=len(candidates);continue
        skipped+=len(candidates)-len(exact)
        if not exact:continue
        remove=set(exact)
        edits.append(dict(contour_index=ci,id=sid,subpath=subpath,closed=c['closed'],
                          segments=[deepcopy(s) for i,s in enumerate(segments) if i not in remove]))
        for si in exact:
            kind,ps=segments[si]
            details.append(dict(id=sid,subpath=subpath,segment=si,kind=kind,point=ps[0],closed=c['closed'],layer=c['layer']))
    return dict(count=len(details),skipped=skipped,edits=edits,details=details,check_ids=sorted({d['id'] for d in details}))


def without_zeros(contours,plan):
    edits={e['contour_index']:e for e in plan['edits']}
    result=[]
    for i,c in enumerate(contours):
        if i not in edits:result.append(c)
        elif edits[i]['segments']:result.append(dict(c,segments=edits[i]['segments']))
    return result
