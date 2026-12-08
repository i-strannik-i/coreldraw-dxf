import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parent/'engine'))
from vector_audit import audit,ambiguous_endpoints


def contour(points,sid=1,closed=False,layer='CUT_ON'):
    return dict(id=sid,layer=layer,closed=closed,segments=[('L',[a,a,b,b]) for a,b in zip(points,points[1:])])


class AuditTests(unittest.TestCase):
    def test_open_end_join_is_not_crossing(self):
        self.assertFalse(audit([contour([(0,0),(10,0)]),contour([(10,0),(20,0)],2)])['issues'])
        self.assertFalse(audit([contour([(0,0),(10,0),(10,10),(0,0)])])['issues'])

    def test_each_layer_has_independent_limit(self):
        a=contour([(0,0),(0,0),(10,0)],layer='OUT')
        b=contour([(0,0),(0,0),(10,0)],2,layer='BACK_OUT')
        result=audit([a,b],limit=1)
        self.assertEqual({i['layer'] for i in result['issues']},{'OUT','BACK_OUT'})
        self.assertFalse(result['complete'])
    def test_unlimited_findings_preserve_more_than_1000_crossings(self):
        cs=[contour([(x,-1),(x,1)],sid=x+1) for x in range(1001)]
        cs.append(contour([(-1,0),(1002,0)],sid=2000))
        capped=audit(cs)
        full=audit(cs,limit=None)
        self.assertFalse(capped['complete'])
        self.assertTrue(capped['layers'][0]['issue_limit_reached'])
        self.assertTrue(full['complete'])
        self.assertEqual(len(full['issues']),1001)
        from vector_audit import require_complete
        with self.assertRaisesRegex(ValueError,'предел списка'):
            require_complete(capped)
        require_complete(full)
    def test_results_follow_category_order(self):
        c=[contour([(0,0),(0,0),(10,0),(5,0)],layer='CUT_OUT'),
           contour([(6,-5),(6,5)],2,layer='CUT_OUT'),
           contour([(6,-5),(6,5)],3,layer='CUT_OUT')]
        kinds=[i['kind'] for i in audit(c)['issues']]
        order=['duplicate','zero','overlap','intersection','open']
        self.assertEqual(set(kinds),set(order))
        self.assertEqual(kinds,sorted(kinds,key=order.index))

    def test_rectangle_no_false_intersections(self):
        result=audit([contour([(0,0),(10,0),(10,10),(0,10),(0,0)],closed=True)])
        self.assertEqual(result['issues'],[])

    def test_crossing_location(self):
        r=audit([contour([(0,0),(10,10)]),contour([(0,10),(10,0)],2)])
        self.assertEqual(r['issues'][0]['point'],(5,5))
        self.assertEqual(r['issues'][0]['ids'],[1,2])

    def test_backtrack_detected_even_adjacent(self):
        r=audit([contour([(0,0),(10,0),(5,0)])])
        self.assertEqual(r['issues'][0]['kind'],'overlap')

    def test_bowtie_self_intersection(self):
        r=audit([contour([(0,0),(10,10),(0,10),(10,0),(0,0)],closed=True)])
        self.assertEqual(len(r['issues']),1)

    def test_layers_always_separate(self):
        c=[contour([(0,0),(10,10)]),contour([(0,10),(10,0)],2,layer='V_3')]
        self.assertFalse(audit(c)['issues'])
        self.assertFalse(audit(c,tolerance=1)['issues'])

    def test_tolerance_changes_curve_resolution(self):
        c=dict(id=1,layer='CUT_ON',closed=False,segments=[('B',[(0,0),(0,10),(10,10),(10,0)])])
        self.assertGreater(audit([c],tolerance=.001)['segments'],audit([c],tolerance=.1)['segments'])

    def test_invalid_tolerance(self):
        for value in [0, -1, float('nan'), float('inf'), 2]:
            with self.assertRaises(ValueError):audit([],tolerance=value)

    def test_cancel_and_progress(self):
        c=[contour([(0,0),(10,10)])]
        calls=[]
        audit(c,progress=lambda *args:calls.append(args))
        self.assertEqual(calls[0][:3],('CUT_ON',1,1))
        with self.assertRaises(InterruptedError):audit(c,cancelled=lambda:True)

    def test_zero_and_open(self):
        r=audit([contour([(0,0),(0,0),(10,0)],layer='CUT_OUT')])
        self.assertEqual({i['kind'] for i in r['issues']},{'zero','open'})

    def test_ambiguous_join_is_blocked(self):
        c=[contour([(0,0),(1,0)]),contour([(1,0),(2,0)],2),contour([(1,0),(1,1)],3)]
        self.assertTrue(ambiguous_endpoints(c,.1))

    def test_unique_chain_allowed(self):
        self.assertFalse(ambiguous_endpoints([contour([(0,0),(1,0)]),contour([(1.05,0),(2,0)],2)],.1))
