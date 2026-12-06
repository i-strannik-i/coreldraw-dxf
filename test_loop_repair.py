import math
import sys
import unittest
import json,tempfile
from copy import deepcopy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'engine'))
from corel_alpha.loop_repair import self_crossing,split,trim,propose


def cubic():
    # x=20(t^3-13t/16), y=20(t^2-t); crossing at t=1/4,3/4.
    return [[0.,0.],[-65/12,-20/3],[-65/6,-20/3],[3.75,0.]]


def contour(segments, layer='V_3mm'):
    return dict(id=1,layer=layer,closed=False,segments=segments)


class LoopRepairTest(unittest.TestCase):
    def test_exact_cubic_root_and_outer_tails(self):
        p=cubic();t,u=self_crossing(p)
        self.assertAlmostEqual(t,.25);self.assertAlmostEqual(u,.75)
        source=[contour([['B',p]])];before=deepcopy(source)
        fixed,edits=propose(source)
        self.assertEqual(source,before);self.assertEqual(len(edits),1)
        self.assertEqual(len(fixed[0]['segments']),2)
        for actual,expected in zip(fixed[0]['segments'],[['B',trim(p,0,t)],['B',trim(p,u,1)]]):
            for a,b in zip(actual[1],expected[1]):self.assertLess(math.dist(a,b),1e-10)
        self.assertEqual(fixed[0]['segments'][0][1][-1],fixed[0]['segments'][1][1][0])
        self.assertEqual(fixed[0]['closed'],False)
        self.assertEqual(propose(fixed)[1],[])

    def test_adjacent_halves_have_same_repair(self):
        p=cubic();a,b=split(p,.5)
        fixed,edits=propose([contour([['B',a],['B',b]])])
        self.assertEqual(len(edits),1)
        self.assertEqual(edits[0]['segments'],[0,1])
        self.assertEqual(len(fixed[0]['segments']),2)
        self.assertLess(math.dist(fixed[0]['segments'][0][1][-1],[-3.75,-3.75]),1e-8)

    def test_closed_hole_and_excluded_layers_untouched(self):
        p=[[0,0],[0,2],[2,2],[2,0]]
        hole=contour([['B',p],['L',[[2,0],[2,0],[0,0],[0,0]]]])
        hole['closed']=True
        cs=[hole,contour([['B',cubic()]],'INFO'),contour([['B',cubic()]],'#')]
        fixed,edits=propose(cs)
        self.assertEqual(fixed,cs);self.assertEqual(edits,[])

    def test_separate_intersecting_contours_not_trimmed(self):
        cs=[contour([['L',[[0,0],[0,0],[10,10],[10,10]]]]),contour([['L',[[0,10],[0,10],[10,0],[10,0]]]])]
        self.assertEqual(propose(cs),(cs,[]))

    def test_export_requires_one_review_before_replacing_previous_file(self):
        from corel_alpha.worker import process
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);target=folder/'checked_alpha.dxf';target.write_bytes(b'previous')
            packet=dict(schema=1,product='CorelDXFAlpha',units='mm',mode='export',optimize=True,
                        target=str(target),contours=[contour([['B',cubic()]])],require_export_review=True)
            (folder/'geometry.json').write_text(json.dumps(packet));r=process(folder)
            self.assertEqual(r['loop_repair']['applied'],1)
            self.assertTrue(r['needs_confirmation']);self.assertIn('петли: 1',r['message'])
            self.assertIn('В исходном чертеже',r['message'])
            self.assertIn('В подготовленном DXF эти петли устранены',r['message'])
            self.assertNotIn('Предлагается удалить',r['message'])
            self.assertEqual(target.read_bytes(),b'previous')
            packet['review_accepted']=True;(folder/'geometry.json').write_text(json.dumps(packet));r=process(folder)
            self.assertNotIn('needs_confirmation',r);self.assertEqual(r['loop_repair']['applied'],1)
            self.assertEqual(Path(r['backup']).read_bytes(),b'previous')


if __name__=='__main__':unittest.main()

