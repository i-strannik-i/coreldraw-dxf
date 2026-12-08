import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'engine'))
from corel_alpha.diagnostics import audit_alpha,group_markers,quarantine_plan

def contour(points,closed=True,layer='OUT',sid=1):
    return dict(id=sid,layer=layer,closed=closed,segments=[('L',[a,a,b,b]) for a,b in zip(points,points[1:])])

class AlphaDiagnosticTests(unittest.TestCase):
    def test_alpha_validation_is_not_truncated_at_1000_marks(self):
        cs=[contour([(x,-1),(x,1)],False,'V90',x+1) for x in range(1001)]
        cs.append(contour([(-1,0),(1002,0)],False,'V90',2000))
        r=audit_alpha(cs)
        self.assertTrue(r['complete'])
        self.assertEqual(len(r['issues']),1001)
    def test_narrow_spike_is_reported_where_standard_crossing_test_has_no_crossing(self):
        c=contour([(0,0),(50,0),(1,.01),(0,10),(0,0)])
        r=audit_alpha([c]);s=[i for i in r['issues'] if i['kind']=='spike']
        self.assertTrue(s);self.assertEqual(s[0]['point'],(50,0))
    def test_normal_corner_is_not_spike(self):
        r=audit_alpha([contour([(0,0),(20,0),(20,10),(0,10),(0,0)])])
        self.assertEqual(r['issues'],[])
    def test_known_errors_are_all_detected(self):
        cs=[contour([(0,0),(10,0),(10,10)],False),contour([(20,0),(30,10),(20,10),(30,0),(20,0)],sid=2)]
        a=contour([(40,0),(50,0),(50,10),(40,10),(40,0)],sid=3);cs.extend([a,dict(a,id=4)])
        cs.extend([contour([(60,0),(80,0)],False,'V90',5),contour([(70,0),(90,0)],False,'V90',6)])
        kinds={i['kind'] for i in audit_alpha(cs)['issues']}
        self.assertTrue({'open','intersection','duplicate','overlap'}<=kinds,kinds)
    def test_open_engraving_is_allowed(self):
        self.assertFalse(audit_alpha([contour([(0,0),(20,0)],False,'V90')])['issues'])
    def test_internal_gap(self):
        c=contour([(0,0),(10,0),(10,10)],False);c['segments'][1][1][0]=(11,0)
        self.assertIn('gap',{i['kind'] for i in audit_alpha([c])['issues']})
    def test_zero_length_is_not_lost_before_optimization(self):
        c=contour([(0,0),(0,0),(10,0),(10,10),(0,10),(0,0)])
        self.assertIn('zero',{i['kind'] for i in audit_alpha([c])['issues']})
        self.assertNotIn('intersection',{i['kind'] for i in audit_alpha([c])['issues']})
    def test_isolated_zero_and_closed_bezier_loop_are_not_confused(self):
        zero=contour([(0,0),(0,0)],False)
        self.assertEqual([i['kind'] for i in audit_alpha([zero])['issues']],['zero'])
        curve=dict(id=2,layer='V90',closed=True,segments=[('B',[(0,0),(10,10),(-10,10),(0,0)])])
        self.assertNotIn('zero',{i['kind'] for i in audit_alpha([curve])['issues']})
    def test_near_marks_group_without_losing_errors_or_chaining(self):
        issues=[dict(point=p,layer='OUT') for p in [(0,0),(.08,0),(.16,0)]]
        before=repr(issues);groups=group_markers(issues)
        self.assertEqual([g['numbers'] for g in groups],[[1,2],[3]])
        self.assertEqual(repr(issues),before)
    def test_different_layers_and_distant_points_stay_separate(self):
        groups=group_markers([dict(point=(0,0),layer='OUT'),dict(point=(0,0),layer='D4'),dict(point=(.5,0),layer='OUT')])
        self.assertEqual(len(groups),3)
    def test_cross_layer_matches_are_not_duplicates(self):
        a=contour([(0,0),(10,0)],False,'V90',1);b=dict(a,id=2,layer='D4')
        result=audit_alpha([a,b])
        self.assertNotIn('duplicate',{i['kind'] for i in result['issues']})
        self.assertNotIn('cross_layer_duplicate',{i['kind'] for i in result['issues']})
        self.assertEqual(quarantine_plan([a,b])['count'],0)
    def test_plan_moves_only_extra_whole_objects_in_same_layer(self):
        a=contour([(0,0),(10,0)],False,'V90',1)
        plan=quarantine_plan([a,dict(a,id=2),dict(a,id=3,layer='D4')])
        self.assertEqual(plan['whole_ids'],[2]);self.assertEqual(plan['check_ids'],[1,2]);self.assertEqual(plan['count'],1)
    def test_plan_extracts_only_repeated_subpath(self):
        a=contour([(0,0),(10,0)],False,'V90',1)
        b=contour([(20,0),(30,0)],False,'V90',1)
        plan=quarantine_plan([a,dict(a),b])
        self.assertEqual(plan['whole_ids'],[]);self.assertEqual(plan['partial'],{'1':[1]})
    def test_short_segment_and_zero_are_distinct(self):
        c=contour([(0,0),(.005,0),(10,0),(10,10),(0,10),(0,0)])
        kinds={i['kind'] for i in audit_alpha([c])['issues']}
        self.assertIn('short',kinds);self.assertNotIn('zero',kinds)
