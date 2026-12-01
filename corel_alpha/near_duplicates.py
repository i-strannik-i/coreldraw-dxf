"""Closed equal contours under a small translation; never overlap-only removal."""
import math
from collections import defaultdict
from duplicate_geometry import contour_key
from corel_alpha.cutting import curve_bounds, excluded_from_check

MAX_SHIFT_MM = .2
MAX_RELATIVE_SHIFT = .05


def near_duplicate_plan(contours, enabled=False, limit=MAX_SHIFT_MM):
    if not math.isfinite(limit) or not 0 < limit <= 1:
        raise ValueError('Предел смещения почти дублей: больше 0 и не более 1 мм.')
    totals=defaultdict(int);members=[]
    for c in contours:
        sid=c['id'];index=totals[sid];totals[sid]+=1
        if not enabled or excluded_from_check(c) or not c['closed']:continue
        x0,y0,x1,y1=curve_bounds(c['segments'])
        w,h=x1-x0,y1-y0
        if min(w,h)<=1e-8:continue
        cx,cy=(x0+x1)/2,(y0+y1)/2
        local=dict(c,segments=[(kind,[[x-cx,y-cy] for x,y in points]) for kind,points in c['segments']])
        # Same sequence of cubic controls, modulo direction/start and numerical
        # noise only. Different shapes, radii and scales cannot share this key.
        key=(c['layer'],contour_key(local))
        members.append(dict(id=sid,subpath=index,key=key,x=cx,y=cy,width=w,height=h))
    anchors=defaultdict(list);selected=defaultdict(list);details=[];check_ids=set()
    # Compare to retained anchors, not other removed copies: no transitive
    # chaining of a row of genuine neighboring holes across the drawing.
    for m in sorted(members,key=lambda m:(m['id'],m['subpath'])):
        ix,iy=math.floor(m['x']/limit),math.floor(m['y']/limit)
        candidates=[]
        for dx in (-1,0,1):
            for dy in (-1,0,1):candidates.extend(anchors.get((m['key'],ix+dx,iy+dy),[]))
        keep=None
        for a in sorted(candidates,key=lambda a:(a['id'],a['subpath'])):
            distance=math.hypot(m['x']-a['x'],m['y']-a['y'])
            allowed=min(limit,MAX_RELATIVE_SHIFT*min(m['width'],m['height']))
            if 1e-7 < distance <= allowed+1e-10:
                keep=a;break
        if keep is None:
            anchors[(m['key'],ix,iy)].append(m);continue
        dx,dy=m['x']-keep['x'],m['y']-keep['y']
        selected[m['id']].append(m['subpath'])
        check_ids.update((m['id'],keep['id']))
        details.append(dict(id=m['id'],subpath=m['subpath'],keep_id=keep['id'],keep_subpath=keep['subpath'],
                            layer=m['key'][0],dx_mm=dx,dy_mm=dy,distance_mm=math.hypot(dx,dy)))
    whole=sorted(sid for sid,parts in selected.items() if len(parts)==totals[sid])
    return dict(whole_ids=whole,partial={str(sid):parts for sid,parts in selected.items() if sid not in whole},
                check_ids=sorted(check_ids),count=len(details),details=details,
                limit_mm=limit,max_relative_shift=MAX_RELATIVE_SHIFT)
