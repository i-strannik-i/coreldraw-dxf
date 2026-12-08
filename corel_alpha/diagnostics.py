"""Alpha diagnostics, including narrow backtracking spikes between straight edges."""
import math
from vector_audit import audit
from duplicate_geometry import duplicate_groups,duplicate_removals


def quarantine_plan(contours):
    """Exact duplicates within each layer; cross-layer matches are intentional."""
    groups=duplicate_groups(contours)
    from corel_alpha.contained_duplicates import groups as contained_groups
    already={(m['id'],m['subpath']) for g in groups if g.get('mode')=='subpaths' for m in g['members'][1:]}
    groups.extend(g for g in contained_groups(contours) if (g['members'][1]['id'],g['members'][1]['subpath']) not in already)
    whole,partial=duplicate_removals(groups)
    counts={}
    for c in contours:counts[c['id']]=counts.get(c['id'],0)+1
    for sid,indexes in partial.items():
        if len(indexes)==counts[sid]:whole.add(sid)
    partial={str(sid):sorted(indexes) for sid,indexes in partial.items() if sid not in whole}
    return dict(whole_ids=sorted(whole),partial=partial,
                check_ids=sorted({sid for g in groups for sid in g['ids']}),
                count=sum(len(g['copies']) for g in groups))


def group_markers(issues, tolerance=.1):
    """Group display marks only; retain every diagnostic and its original number.

    Use distance to the first point to avoid chaining a cluster across the page.
    """
    if not math.isfinite(tolerance) or tolerance<=0:
        raise ValueError('Marker tolerance must be positive')
    groups=[]
    cells={}
    for number,issue in enumerate(issues,1):
        x,y=issue['point'];cx,cy=math.floor(x/tolerance),math.floor(y/tolerance)
        candidates=[]
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                candidates.extend(cells.get((issue['layer'],cx+dx,cy+dy),[]))
        match=next((g for g in candidates if math.dist(g['point'],(x,y))<=tolerance),None)
        if match is None:
            match=dict(point=[x,y],layer=issue['layer'],numbers=[])
            groups.append(match);cells.setdefault((issue['layer'],cx,cy),[]).append(match)
        match['numbers'].append(number)
    return groups


def audit_alpha(contours, **options):
    # The export guard needs every finding, not the legacy UI's first 1000.
    # A full finding list does not disable the independent comparison budget.
    options.setdefault('limit',None)
    # A zero span splits ordinal adjacency in the shared crossing detector.
    # Diagnose it explicitly, then check crossings on the remaining spans so
    # a normal corner next to a zero node is not also reported as a crossing.
    cleaned=[];zeros=[]
    for c in contours:
        segments=[]
        for kind,points in c['segments']:
            if all(math.dist(points[0],p)<1e-9 for p in points):
                zeros.append(dict(kind='zero',point=points[0],ids=[c['id']],layer=c['layer'],approx=False))
            else:segments.append((kind,points))
        if segments:cleaned.append(dict(c,segments=segments))
    result = audit(cleaned, **options)
    result['issues'].extend(zeros)
    from corel_alpha.dxf_topology import mixed_source_crossings
    matched=set()
    for c in cleaned:
        for exact in mixed_source_crossings(c):
            candidates=[n for n,i in enumerate(result['issues']) if n not in matched and i['kind']=='intersection'
                        and i['layer']==exact['layer'] and i['ids']==exact['ids']
                        and i.get('owners')==exact.get('owners') and math.dist(i['point'],exact['point'])<=options.get('tolerance',.005)*2]
            if candidates:
                n=min(candidates,key=lambda n:math.dist(result['issues'][n]['point'],exact['point']))
                result['issues'][n]=exact;matched.add(n)
            else:result['issues'].append(exact);matched.add(len(result['issues'])-1)
    for contour in contours:
        if options.get('cancelled') and options['cancelled']():
            raise InterruptedError('Проверка отменена')
        segments = contour['segments']
        for _,points in segments:
            length=sum(math.dist(a,b) for a,b in zip(points,points[1:]))
            if 1e-9<length<.01:
                result['issues'].append(dict(kind='short',point=points[0],ids=[contour['id']],layer=contour['layer'],approx=True))
        pairs = list(zip(segments, segments[1:]))
        if contour['closed'] and len(segments)>1:
            pairs.append((segments[-1], segments[0]))
        for (ka, a), (kb, b) in pairs:
            if math.dist(a[-1], b[0])>1e-7:
                result['issues'].append(dict(kind='gap',point=a[-1],ids=[contour['id']],layer=contour['layer'],approx=False))
                continue
            if ka!='L' or kb!='L':
                continue
            u=(a[-1][0]-a[0][0],a[-1][1]-a[0][1])
            v=(b[-1][0]-b[0][0],b[-1][1]-b[0][1])
            lu,lv=math.hypot(*u),math.hypot(*v)
            if min(lu,lv)<.5:
                continue
            cosine=(u[0]*v[0]+u[1]*v[1])/(lu*lv)
            width=abs(u[0]*v[1]-u[1]*v[0])/max(lu,lv)
            if cosine < -math.cos(math.radians(1)) and width<=.1:
                result['issues'].append(dict(kind='spike',point=a[-1],ids=[contour['id']],layer=contour['layer'],approx=True))
    return result
