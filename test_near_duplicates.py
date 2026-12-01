import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent/'engine'))
from corel_alpha.near_duplicates import near_duplicate_plan
from corel_alpha.worker import process


def square(sid,x=0,y=0,size=4,layer='D4',closed=True):
    pts=[(x,y),(x+size,y),(x+size,y+size),(x,y+size),(x,y)]
    return dict(id=sid,layer=layer,closed=closed,segments=[('L',[a,a,b,b]) for a,b in zip(pts,pts[1:])])


class NearDuplicateTests(unittest.TestCase):
    def test_same_shape_reversed_and_rotated_start(self):
        a=square(1);b=square(2,.1297,-.0001)
        b['segments']=[(kind,list(reversed(pts))) for kind,pts in reversed(b['segments'])]
        b['segments']=b['segments'][1:]+b['segments'][:1]
        p=near_duplicate_plan([a,b],True)
        self.assertEqual(p['whole_ids'],[2])
        self.assertAlmostEqual(p['details'][0]['dx_mm'],.1297)
        self.assertAlmostEqual(p['details'][0]['dy_mm'],-.0001)
        self.assertEqual(p['details'][0]['keep_id'],1)

    def test_large_coordinates_do_not_change_result(self):
        p=near_duplicate_plan([square(1,9292,-8668),square(2,9291.8703,-8668.0001)],True)
        self.assertEqual(p['count'],1)

    def test_cross_layers_info_hash_and_open_paths_are_retained(self):
        for layer in ('OTHER','INFO','#'):
            self.assertEqual(near_duplicate_plan([square(1),square(2,.1,layer=layer)],True)['count'],0)
        self.assertEqual(near_duplicate_plan([square(1,layer='INFO'),square(2,.1,layer='INFO')],True)['count'],0)
        self.assertEqual(near_duplicate_plan([square(1,closed=False),square(2,.1,closed=False)],True)['count'],0)

    def test_exact_duplicates_remain_the_exact_stage_responsibility(self):
        self.assertEqual(near_duplicate_plan([square(1),square(2)],True)['count'],0)

    def test_threshold_and_relative_bound(self):
        self.assertEqual(near_duplicate_plan([square(1),square(2,.2)],True)['count'],1)
        self.assertEqual(near_duplicate_plan([square(1),square(2,.2001)],True)['count'],0)
        self.assertEqual(near_duplicate_plan([square(1,size=1),square(2,.13,size=1)],True)['count'],0)

    def test_different_size_or_shape_is_never_removed(self):
        self.assertEqual(near_duplicate_plan([square(1),square(2,.1,size=4.01)],True)['count'],0)
        b=square(2,.1);b['segments'][0][1][1]=[.2,.2]
        self.assertEqual(near_duplicate_plan([square(1),b],True)['count'],0)

    def test_no_transitive_chaining(self):
        p=near_duplicate_plan([square(1),square(2,.15),square(3,.3)],True)
        self.assertEqual(p['whole_ids'],[2])

    def test_partial_compound_keeps_other_subpaths(self):
        p=near_duplicate_plan([square(1),square(1,.1),square(1,20)],True)
        self.assertEqual(p['partial'],{'1':[1]})
        self.assertEqual(p['whole_ids'],[])

    def test_disabled(self):
        self.assertEqual(near_duplicate_plan([square(1),square(2,.1)],False)['count'],0)

    def test_export_waits_for_native_relocation(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);target=root/'test_alpha.dxf';target.write_bytes(b'old')
            packet=dict(schema=1,product='CorelDXFAlpha',units='mm',mode='export',
                        target=str(target),contours=[square(1),square(2,.1297)],
                        prepare_cutting=True,separate_near_duplicates=True,warnings_accepted=True,post_warnings_accepted=True)
            (root/'geometry.json').write_text(json.dumps(packet),encoding='utf-8')
            r=process(root)
            self.assertTrue(r['needs_preparation'])
            self.assertEqual(r['near_duplicate_plan']['count'],1)
            self.assertEqual(target.read_bytes(),b'old')
            packet['contours']=packet['contours'][:1]
            (root/'geometry.json').write_text(json.dumps(packet),encoding='utf-8')
            self.assertEqual(process(root)['entities'],1)


if __name__=='__main__':unittest.main()
