"""Coordinate-only export preparation; never modifies the Corel document."""
from collections import defaultdict
from copy import deepcopy
import math

from corel_alpha.cutting import excluded_from_check, curve_bounds


def tip_direction(contour,end):
    kind,p=contour['segments'][0 if end==0 else -1]
    anchor=p[0] if end==0 else p[-1]
    for other in (p[1:] if end==0 else p[-2::-1]):
        v=(anchor[0]-other[0],anchor[1]-other[1]);length=math.hypot(*v)
        if length>1e-10:return v[0]/length,v[1]/length
    return None


def without_plan(contours, plan):
    whole=set(plan['whole_ids']);partial=plan['partial'];ordinals=defaultdict(int);result=[]
    for c in contours:
        sid=c['id'];index=ordinals[sid];ordinals[sid]+=1
        if sid not in whole and index not in partial.get(str(sid),[]):result.append(c)
    return result


def join_paths(contours, tolerance, progress=None, isolated=None):
    """Join mutual unique tips within one layer/appearance, using bounded snaps.

    Each seam snaps to its midpoint. Endpoint and adjacent Bezier control move
    together, bounding curve displacement by half the join tolerance. No tiny
    cutting connector is introduced. Ambiguous branches stay open.
    """
    if not math.isfinite(tolerance) or not .001 <= tolerance <= 1:
        raise ValueError('Допуск соединения должен быть от 0,001 до 1 мм.')
    values=deepcopy(contours); bins=defaultdict(list); tips={}; candidates=defaultdict(list)
    def style(c):
        return c['layer'],tuple(c.get('rgb',[])),str(c.get('join_style',''))
    for i,c in enumerate(values):
        if c['closed'] or excluded_from_check(c):continue
        for end,p in enumerate((c['segments'][0][1][0],c['segments'][-1][1][-1])):
            key=(i,end);tips[key]=p;cell=(style(c),math.floor(p[0]/tolerance),math.floor(p[1]/tolerance));bins[cell].append(key)
    for key,p in tips.items():
        if progress:progress('Соединение концов',contour=key[0])
        i,end=key;st=style(values[i]);x,y=math.floor(p[0]/tolerance),math.floor(p[1]/tolerance)
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                for other in bins.get((st,x+dx,y+dy),[]):
                    if other==key:continue
                    # Never close a single line/two-edge sliver automatically.
                    if other[0]==i and len(values[i]['segments'])<3:continue
                    if math.dist(p,tips[other])<=tolerance:candidates[key].append(other)
    links={k:ns[0] for k,ns in candidates.items() if len(ns)==1 and len(candidates[ns[0]])==1 and candidates[ns[0]][0]==k}
    if isolated:
        links={key:other for key,other in links.items() if key[0] not in isolated and other[0] not in isolated}
    # A reversal at a seam is local: reject this seam, not the whole connected
    # component. Otherwise one overlapping edge discards every valid join in
    # a long detail, leaving many exact touching tips in the exported DXF.
    def toward_tip(key):
        return tip_direction(values[key[0]],key[1])
    blocked=[]
    for key,other in list(links.items()):
        if key>=other:continue
        a,b=toward_tip(key),toward_tip(other)
        # Opposite incoming/outgoing traversal means both tips point outward
        # in the same direction; joining would reverse over the cutting edge.
        if a and b and a[0]*b[0]+a[1]*b[1]>math.cos(math.radians(1)):
            blocked.append(dict(ids=[values[key[0]]['id'],values[other[0]]['id']],
                                layer=values[key[0]]['layer'],point=tips[key],reason='backtracking'))
            del links[key];del links[other]
    def set_start(segment, point):
        kind,p=segment;delta=[point[k]-p[0][k] for k in (0,1)]
        p[1]=[p[1][k]+delta[k] for k in (0,1)] if kind=='B' else list(point);p[0]=list(point)
    def set_end(segment, point):
        kind,p=segment;delta=[point[k]-p[-1][k] for k in (0,1)]
        p[2]=[p[2][k]+delta[k] for k in (0,1)] if kind=='B' else list(point);p[3]=list(point)
    ambiguous=sum(len(ns)>1 for ns in candidates.values());visited=set();output=[];bridges=[];merged=closed=0
    for seed,c in enumerate(values):
        if seed in visited:continue
        if c['closed'] or excluded_from_check(c) or not any((seed,e) in links for e in (0,1)):
            visited.add(seed);output.append(c);continue
        # Find a free endpoint of this chain; a component with no free tip is a cycle.
        component=set();stack=[seed]
        while stack:
            i=stack.pop()
            if i in component:continue
            component.add(i)
            stack.extend(links[(i,e)][0] for e in (0,1) if (i,e) in links)
        starts=sorted((i,e) for i in component for e in (0,1) if (i,e) not in links)
        start=starts[0] if starts else (min(component),0)
        i,enter=start;segments=[];ids=[];cycle=False;bridge_start=len(bridges);pending=None
        while i not in visited:
            visited.add(i);ids.extend(values[i].get('source_ids',[values[i]['id']]))
            part=values[i]['segments']
            if enter:part=[(kind,list(reversed(p))) for kind,p in reversed(part)]
            if pending is not None:set_start(part[0],pending)
            segments.extend(part)
            nxt=links.get((i,1-enter))
            if nxt is None:break
            a,b=segments[-1][1][-1],tips[nxt];distance=math.dist(a,b)
            midpoint=[(a[k]+b[k])/2 for k in (0,1)]
            if distance>0:bridges.append(distance)
            set_end(segments[-1],midpoint);pending=midpoint
            if nxt==start:
                set_start(segments[0],midpoint);cycle=True;break
            i,enter=nxt
        merged+=len(component)-1;closed+=int(cycle)
        local=bridges[bridge_start:]
        output.append(dict(values[start[0]],segments=segments,closed=cycle,source_ids=sorted(set(ids)),repairable=False,
                           _guard_keys=sorted({key for index in component for key in values[index].get('_guard_keys',[])}),
                           _join=dict(indices=sorted(component),joined=len(component)-1,closed=int(cycle),
                                      connectors=0,max_connector_mm=0.,max_gap_mm=max(local,default=0.),
                                      max_endpoint_shift_mm=max(local,default=0.)/2)))
    return output,dict(enabled=True,tolerance_mm=tolerance,joined=merged,closed=closed,
                       connectors=0,max_connector_mm=0.,max_gap_mm=max(bridges,default=0.),
                       max_endpoint_shift_mm=max(bridges,default=0.)/2,ambiguous_tips=ambiguous,
                       blocked_seams=blocked)


def checked_join(contours, tolerance, baseline_issues, audit, progress=None):
    candidate,report=join_paths(contours,tolerance,progress)
    rejected=0;isolated=set()
    for attempt in range(4):
        if not any('_join' in c for c in candidate):break
        result=audit(candidate)
        defects=new_critical(baseline_issues,result['issues'],1e-5)
        # A pre-existing crossing between separate source paths must not mask
        # the new self-crossing created when those paths become one toolpath.
        self_rejected=set();interior_members=set()
        for c in candidate:
            if '_join' not in c:continue
            if not any(len(i['ids'])==1 and c['id'] in i['ids'] and i['kind'] in ('intersection','overlap') for i in result['issues']):continue
            own=audit([c])
            own_defects=[i for i in own['issues'] if i['kind'] in ('intersection','overlap')]
            if not own_defects:continue
            previous=[]
            for index in c['_join']['indices']:
                previous.extend(audit([contours[index]])['issues'])
            if new_critical(previous,own_defects,1e-5):
                self_rejected.add(id(c))
                # Detach only a source path crossing the interior of another
                # part of this chain. Keep all other safe seams in the chain.
                from contour_dxf import distance_to_chord
                from vector_audit import flatten
                for defect in new_critical(previous,own_defects,1e-5):
                    point=defect['point'];choices=[]
                    for index in c['_join']['indices']:
                        part=contours[index];segments=part['segments']
                        if min(math.dist(point,segments[0][1][0]),math.dist(point,segments[-1][1][-1]))<=tolerance:continue
                        for kind,points in segments:
                            vertices=[points[0],points[-1]] if kind=='L' else flatten(points,.001)
                            if any(distance_to_chord(point,a,b)<=.005 for a,b in zip(vertices,vertices[1:])):
                                length=sum(math.dist(a,b) for _,ps in segments for a,b in zip(ps,ps[1:]))
                                choices.append((length,index));break
                    if choices:interior_members.add(min(choices)[1])
        if interior_members-isolated and attempt<3:
            isolated.update(interior_members);rejected+=len(self_rejected)
            originals=[dict(deepcopy(c),_join_rejected=True) if i in isolated else c for i,c in enumerate(contours)]
            candidate,report=join_paths(originals,tolerance,progress,isolated=isolated)
            continue
        if not defects and not self_rejected:break
        implicated={sid for i in defects for sid in i['ids']}
        changed=False;next_values=[]
        for c in candidate:
            if '_join' in c and (c['id'] in implicated or id(c) in self_rejected or attempt==3):
                next_values.extend(dict(deepcopy(contours[i]),_join_rejected=True) for i in c['_join']['indices']);rejected+=1;changed=True
            else:next_values.append(c)
        if not changed:
            candidate=deepcopy(contours);rejected+=sum('_join' in c for c in next_values);break
        candidate=next_values
    accepted=[c['_join'] for c in candidate if '_join' in c]
    for key in ('joined','closed','connectors'):report[key]=sum(c[key] for c in accepted)
    report['max_connector_mm']=max((c['max_connector_mm'] for c in accepted),default=0.)
    report['max_gap_mm']=max((c['max_gap_mm'] for c in accepted),default=0.)
    report['max_endpoint_shift_mm']=max((c['max_endpoint_shift_mm'] for c in accepted),default=0.)
    report['rejected_components']=rejected
    if rejected:
        report['rejected']=not bool(accepted)
        report['reason']='Цепочки с новыми пересечениями или дефектами оставлены без соединения'
    return candidate,report


def remaining_join_pairs(contours,tolerance):
    """Explain every residual tip pair, including colors lost in CAM selection.

    An unclassified, mutually unique pair is an incomplete calculation, not a
    successful optimization. Same-color output may not retain stroke width in
    DXF, so the export packet also retains its explicit style exclusion reason.
    """
    bins=defaultdict(list);tips=[];neighbors=defaultdict(list);pairs=[]
    for i,c in enumerate(contours):
        if c['closed'] or excluded_from_check(c):continue
        for end,p in enumerate((c['segments'][0][1][0],c['segments'][-1][1][-1])):
            tips.append((i,end,p));bins[(c['layer'],math.floor(p[0]/tolerance),math.floor(p[1]/tolerance))].append(len(tips)-1)
    for key,(i,end,p) in enumerate(tips):
        x,y=math.floor(p[0]/tolerance),math.floor(p[1]/tolerance)
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                for other in bins.get((contours[i]['layer'],x+dx,y+dy),[]):
                    if other<=key:continue
                    j,oe,q=tips[other]
                    if i==j and len(contours[i]['segments'])<3:continue
                    if math.dist(p,q)>tolerance:continue
                    pairs.append((key,other))
                    if (contours[i].get('rgb')==contours[j].get('rgb') and contours[i].get('join_style')==contours[j].get('join_style')):
                        neighbors[key].append(other);neighbors[other].append(key)
    result=[]
    for key,other in pairs:
        i,end,p=tips[key];j,oe,q=tips[other];a,b=contours[i],contours[j]
        first,second=tip_direction(a,end),tip_direction(b,oe)
        if a.get('rgb')!=b.get('rgb'):reason='different_color'
        elif a.get('join_style')!=b.get('join_style'):reason='different_style'
        elif first and second and sum(x*y for x,y in zip(first,second))>math.cos(math.radians(1)):reason='backtracking'
        elif len(neighbors[key])>1 or len(neighbors[other])>1:reason='ambiguous'
        elif a.get('_join_rejected') or b.get('_join_rejected'):reason='validation_rejected'
        else:reason='unresolved'
        result.append(dict(reason=reason,layer=a['layer'],ids=[a['id'],b['id']],
                           point=[(p[k]+q[k])/2 for k in (0,1)],distance_mm=math.dist(p,q),
                           colors=[a.get('rgb'),b.get('rgb')]))
    return result


def new_critical(before, after, allowance=1e-6):
    """Compare spatial defects; joining may legitimately change source IDs."""
    critical={'intersection','overlap','zero','gap','spike'}
    old=defaultdict(list)
    for i in before:
        if i['kind'] in critical:old[(i['kind'],i['layer'])].append(i['point'])
    return [i for i in after if i['kind'] in critical and not any(
        math.dist(i['point'],p)<=allowance for p in old[(i['kind'],i['layer'])])]


def order_paths(contours, progress=None):
    """Order within layer/appearance blocks; conservative enclosure dependencies.

    Strictly enclosing control-hull bounds impose inside-first precedence. This
    deliberately orders some non-nested shapes conservatively too; it never
    invents cutting connectors or changes starts/directions. Layers stay blocks.
    """
    from route_order import optimize_route
    groups=defaultdict(list);untouched=[]
    for c in contours:
        if excluded_from_check(c):untouched.append(c)
        else:groups[c['layer']].append(c)
    result=[];before=after=0.;changed=0;details=[]
    for layer,items in groups.items():
        if progress:progress('Порядок резки',layer=layer)
        if len(items)>10000:raise ValueError('Порядок резки: более 10000 контуров в слое. Разделите обработку.')
        order,a,b=optimize_route(items,bounds_func=curve_bounds,progress=progress)
        result.extend(items[i] for i in order);before+=a;after+=b;changed+=sum(i!=j for i,j in enumerate(order))
        details.append(dict(layer=layer,contours=len(items),travel_before_mm=a,travel_after_mm=b))
    result.extend(untouched)
    return result,dict(enabled=True,changed_positions=changed,travel_before_mm=before,travel_after_mm=after,layers=details,
                       scope='within_layer_no_machine_origin',cam_may_reorder=True)
