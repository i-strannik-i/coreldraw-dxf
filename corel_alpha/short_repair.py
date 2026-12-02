"""Conservative short-edge repair proposals; original coordinates stay untouched."""
from collections import Counter, defaultdict
from copy import deepcopy
import math

from corel_alpha.cutting import excluded_from_check
from corel_alpha.diagnostics import audit_alpha, group_markers


def short_length(segment):
    return sum(math.dist(a, b) for a, b in zip(segment[1], segment[1][1:]))


def propose(contours, tolerance, selected=None, cancelled=None):
    """Collapse independent tiny lines into the following line or cubic.

    Moving the start of the following line by the length of the removed edge
    bounds both directed Hausdorff distances. Never chain these moves within
    one proposal. Half the profile budget is reserved for later DXF fitting.
    """
    if not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError('Invalid repair tolerance')
    budget = min(.01, tolerance / 2)
    changed = deepcopy(contours)
    edits = []; total = eligible = 0; ordinals = defaultdict(int)
    for ci, (before, after) in enumerate(zip(contours, changed)):
        sid = before['id']; subpath = ordinals[sid]; ordinals[sid] += 1
        if excluded_from_check(before):
            continue
        segments = before['segments']; replacements = {}; removed = set(); used = set(); bounds = []
        for si, segment in enumerate(segments):
            if cancelled and cancelled():
                raise InterruptedError('Исправление отменено')
            length = short_length(segment)
            if not 1e-9 < length < .01:
                continue
            if selected is not None and not (sid in selected['ids'] and before['layer'] == selected['layer']
                    and math.dist(segment[1][0], selected['point']) < 1e-7):
                continue
            total += 1
            if not before.get('repairable', True):
                continue
            ni = (si + 1) % len(segments)
            # Closed seam pairs need rotation; leave them for manual review.
            if ni == 0 or len(segments) - len(removed) <= (3 if before['closed'] else 1):
                continue
            following = segments[ni]
            if segment[0] != 'L' or following[0] not in ('L', 'B') or si in used or ni in used:
                continue
            a, b, c = segment[1][0], segment[1][-1], following[1][-1]
            if length > budget or math.dist(b, following[1][0]) > 1e-9 or math.dist(a, c) < .01:
                continue
            # Existing broken paths must not be silently patched.
            if any(math.dist(x[1][-1], y[1][0]) > 1e-7 for x, y in zip(segments, segments[1:])):
                continue
            if before['closed'] and math.dist(segments[-1][1][-1], segments[0][1][0]) > 1e-7:
                continue
            if following[0] == 'L':
                replacements[ni] = ['L', [a, a, c, c]]
            else:
                # Translate the first control with the start to retain its
                # tangent vector. Bernstein weights bound the displacement
                # by |a-b| everywhere on the replacement cubic.
                p = following[1]
                control = [p[1][k]+a[k]-b[k] for k in (0, 1)]
                replacements[ni] = ['B', [a, control, p[2], p[3]]]
            removed.add(si); used.update((si, ni)); bounds.append(length)
        if removed:
            after['segments'] = [replacements.get(i, deepcopy(s)) for i, s in enumerate(segments) if i not in removed]
            eligible += len(removed)
            edits.append(dict(contour_index=ci, id=sid, subpath=subpath, segments=after['segments'],
                              removed=len(removed), max_deviation_mm=max(bounds)))
    from corel_alpha.geometry_guard import identify,guarded
    safe,guard_report=guarded(identify(contours),identify(changed),'Исправление коротких сегментов',allowance=2*budget+1e-6,cancelled=cancelled)
    accepted={c['_guard_keys'][0]:c for c in safe}
    edits=[e for e in edits if accepted[e['contour_index']]['segments']==e['segments']]
    eligible=sum(e['removed'] for e in edits)
    changed=[accepted[i] for i in range(len(contours))]
    checked = lambda values: [c for c in values if not excluded_from_check(c)]
    baseline = audit_alpha(checked(contours), tolerance=.005, cancelled=cancelled)
    post = audit_alpha(checked(changed), tolerance=.005, cancelled=cancelled)
    critical = {'zero', 'gap', 'intersection', 'overlap', 'duplicate', 'open', 'spike'}
    existing = defaultdict(list)
    for issue in baseline['issues']:
        if issue['kind'] in critical:
            existing[(issue['kind'], issue['layer'], tuple(issue['ids']))].append(issue['point'])
    allowance = 2*max((e['max_deviation_mm'] for e in edits), default=0)+1e-6
    new = False
    for issue in post['issues']:
        if issue['kind'] not in critical:
            continue
        points = existing[(issue['kind'], issue['layer'], tuple(issue['ids']))]
        nearest = min(range(len(points)), key=lambda i: math.dist(points[i], issue['point']), default=None)
        if nearest is None or math.dist(points[nearest], issue['point']) > allowance:
            new = True
            break
        points.pop(nearest)
    # Match locations too: equal counts must not hide a newly created crossing.
    rejected = bool((guard_report and not eligible) or new or not baseline['complete'] or not post['complete'] or (selected is not None and total>1))
    if rejected:
        edits = []; eligible = 0; post = baseline
    return dict(count=eligible, requested=total, skipped=total-eligible, edits=edits,
                max_deviation_mm=max((e['max_deviation_mm'] for e in edits), default=0),
                budget_mm=budget, rejected=rejected,geometry_guard=guard_report, issues=post['issues'],
                issue_counts=dict(Counter(i['kind'] for i in post['issues'])),
                marker_groups=group_markers(post['issues'], .1))
