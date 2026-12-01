import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent/'engine'))
from corel_alpha.short_repair import propose
from corel_alpha.worker import process


def line(a,b):return ['L',[a,a,b,b]]
def sample(layer='CUT_ON'):
    return dict(id=1,layer=layer,closed=False,segments=[line([0,0],[.005,.005]),line([.005,.005],[1,0])])


class ShortRepairTests(unittest.TestCase):
    def test_straight_bound_endpoints_and_input_unchanged(self):
        c=sample();original=json.dumps(c);r=propose([c],.02)
        self.assertEqual(r['count'],1);self.assertEqual(json.dumps(c),original)
        self.assertEqual(r['edits'][0]['segments'],[line([0,0],[1,0])])
        self.assertLessEqual(r['max_deviation_mm'],r['budget_mm'])

    def test_cubic_bound_and_tangent(self):
        c=sample();p=[[.005,.005],[.2,.3],[.8,.3],[1,0]];c['segments'][1]=['B',p]
        r=propose([c],.1);self.assertEqual(r['count'],1)
        q=r['edits'][0]['segments'][0][1]
        for k in (0,1):self.assertAlmostEqual(p[1][k]-p[0][k],q[1][k]-q[0][k])
        def point(ps,t):return [sum(ps[i][k]*w for i,w in enumerate([(1-t)**3,3*(1-t)**2*t,3*(1-t)*t*t,t**3])) for k in (0,1)]
        for n in range(101):self.assertLessEqual(math.dist(point(p,n/100),point(q,n/100)),r['max_deviation_mm']+1e-12)

    def test_new_crossing_rejects_entire_batch(self):
        obstacle=dict(id=2,layer='CUT_ON',closed=False,segments=[line([.002,-.001],[.002,.001])])
        r=propose([sample(),obstacle],.1)
        self.assertTrue(r['rejected']);self.assertEqual(r['count'],0);self.assertEqual(r['edits'],[])

    def test_same_count_at_a_new_location_is_rejected(self):
        def audit(point):return dict(complete=True,issues=[dict(kind='intersection',layer='CUT_ON',ids=[1,2],point=point)])
        with patch('corel_alpha.short_repair.audit_alpha',side_effect=[audit([1,1]),audit([2,2])]):
            r=propose([sample()],.1)
        self.assertTrue(r['rejected']);self.assertEqual(r['count'],0)

    def test_info_hash_locked_and_short_cubic_are_manual(self):
        for layer in ('INFO','#'):
            self.assertEqual(propose([sample(layer)],.1)['count'],0)
        c=sample();c['repairable']=False;self.assertEqual(propose([c],.1)['skipped'],1)
        c=sample();c['segments'][0][0]='B';self.assertEqual(propose([c],.1)['count'],0)

    def test_selected_closed_and_adjacent_edges(self):
        a=sample();b=dict(sample(),id=2)
        r=propose([a,b],.1,dict(ids=[1],layer='CUT_ON',point=[0,0]))
        self.assertEqual(r['count'],1);self.assertEqual(r['edits'][0]['id'],1)
        points=[[0,0],[.005,0],[1,0],[1,1],[0,1],[0,0]]
        c=dict(id=3,layer='OUT',closed=True,segments=[line(a,b) for a,b in zip(points,points[1:])])
        r=propose([c],.1);self.assertEqual(r['count'],1)
        segs=r['edits'][0]['segments'];self.assertEqual(segs[0][1][0],segs[-1][1][-1])
        c=sample();c['segments'].insert(1,line([.005,.005],[.006,.005]));c['segments'][2]=line([.006,.005],[1,0])
        r=propose([c],.1);self.assertLessEqual(r['count'],1)

    def test_worker_preview_never_exports(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);packet=dict(schema=1,product='CorelDXFAlpha',units='mm',mode='check',contours=[sample()],repair_short={'selected':None})
            (p/'geometry.json').write_text(json.dumps(packet))
            r=process(p);self.assertEqual(r['repair_plan']['count'],1)
            self.assertFalse((p/'drawing.dxf').exists())

    def test_cancel(self):
        with self.assertRaises(InterruptedError):propose([sample()],.1,cancelled=lambda:True)


if __name__=='__main__':unittest.main()
