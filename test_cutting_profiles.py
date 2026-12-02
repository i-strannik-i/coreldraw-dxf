import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from corel_alpha.cutting import trash_plan, profile_settings, curve_bounds
from corel_alpha.worker import process


def contour(points, sid=1, layer='CUT_OUT', closed=True):
    return dict(id=sid,layer=layer,closed=closed,rgb=[0,0,0],
                segments=[['L',[a,a,b,b]] for a,b in zip(points,points[1:])])


def square(size=10,sid=1,layer='CUT_OUT',x=0):
    return contour([(x,0),(x+size,0),(x+size,size),(x,size),(x,0)],sid,layer)


class CuttingProfileTests(unittest.TestCase):
    def run_job(self, folder, contours, **options):
        packet=dict(schema=1,product='CorelDXFAlpha',units='mm',mode='export',
                    target=str(Path(folder)/'result_alpha.dxf'),contours=contours,
                    optimize=True)
        packet.update(options)
        (Path(folder)/'geometry.json').write_text(json.dumps(packet),encoding='utf-8')
        return process(folder)

    def test_strict_one_mm_boundary(self):
        items=[square(.99,1),square(1.,2,x=5),square(1.01,3)]
        plan=trash_plan(items,True)
        self.assertEqual(plan['whole_ids'],[1])
        self.assertEqual(plan['count'],1)

    def test_long_thin_geometry_is_retained(self):
        c=contour([(0,0),(100,0),(100,.2),(0,.2),(0,0)])
        self.assertEqual(trash_plan([c],True)['count'],0)

    def test_short_segment_in_large_part_is_retained(self):
        c=contour([(0,0),(.001,0),(10,0),(10,10),(0,10),(0,0)])
        self.assertEqual(trash_plan([c],True)['count'],0)

    def test_only_small_compound_subpath_is_relocated(self):
        plan=trash_plan([square(10,7),square(.5,7,x=3)],True)
        self.assertEqual(plan['whole_ids'],[])
        self.assertEqual(plan['partial'],{'7':[1]})

    def test_excluded_layers_and_disabled_separation(self):
        items=[square(.2,1,'INFO'),square(.2,2,' # '),square(.2,3)]
        self.assertEqual(trash_plan(items,True)['whole_ids'],[3])
        self.assertEqual(trash_plan(items,False)['count'],0)

    def test_exact_cubic_bounds(self):
        p=[(0,0),(0,1),(1,1),(1,0)]
        self.assertEqual(curve_bounds([('B',p)]),[0,0,1,.75])

    def test_profile_totals_and_invalid_mode(self):
        for name,tol in [('plotter',.02),('laser',.05),('milling',.1)]:
            self.assertEqual(profile_settings(dict(cutting_profile=name))['tolerance'],tol)
        with self.assertRaises(ValueError):profile_settings(dict(cutting_profile='invalid'))

    def test_preparation_blocks_export_until_host_relocation(self):
        for items in ([square(),square(10,2)], [square(.2)]):
            with self.subTest(items=items),tempfile.TemporaryDirectory() as folder:
                target=Path(folder)/'result_alpha.dxf';target.write_bytes(b'previous')
                r=self.run_job(folder,items,prepare_cutting=True,separate_trash=True,warnings_accepted=True)
                self.assertTrue(r['needs_preparation'])
                self.assertEqual(target.read_bytes(),b'previous')

    def test_info_and_hash_excluded_from_diagnostics_but_exported(self):
        crossed=[(0,0),(10,10),(0,10),(10,0),(0,0)]
        with tempfile.TemporaryDirectory() as folder:
            r=self.run_job(folder,[contour(crossed,1,'INFO'),contour(crossed,2,'#')])
            self.assertEqual(r['issue_counts'],{})
            self.assertEqual(r['entities'],2)
            self.assertEqual(r['postcheck']['contours'],0)

    def test_profiles_write_expected_arcs_and_postcheck(self):
        import ezdxf
        r=10;k=r*4*(math.sqrt(2)-1)/3
        controls=[[(r,0),(r,k),(k,r),(0,r)],[(0,r),(-k,r),(-r,k),(-r,0)],
                  [(-r,0),(-r,-k),(-k,-r),(0,-r)],[(0,-r),(k,-r),(r,-k),(r,0)]]
        c=dict(id=1,layer='CUT_OUT',closed=True,rgb=[0,0,0],segments=[('B',p) for p in controls])
        for name in ('plotter','laser','milling'):
            with self.subTest(profile=name),tempfile.TemporaryDirectory() as folder:
                result=self.run_job(folder,[c],cutting_profile=name,warnings_accepted=True)
                self.assertTrue(result['postcheck']['complete'])
                d=ezdxf.readfile(result['saved_dxf']);entity=next(iter(d.modelspace()))
                arcs=any(abs(p[4])>1e-10 for p in entity)
                self.assertEqual(arcs,name!='plotter')
                self.assertEqual(d.header['$INSUNITS'],4)

    def test_new_post_optimization_intersection_blocks_publication(self):
        bad=contour([(0,0),(10,10),(0,10),(10,0),(0,0)])['segments']
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'result_alpha.dxf';target.write_bytes(b'previous')
            with patch('optimize_curves.optimize',return_value=bad):
                r=self.run_job(folder,[square()])
                self.assertTrue(r['geometry_guard'])
                self.assertTrue(r['needs_confirmation'])
            self.assertEqual(target.read_bytes(),b'previous')

    def test_internal_gap_still_blocks_export(self):
        c=square();c['segments'][1][1][0]=[10,1]
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'result_alpha.dxf';target.write_bytes(b'previous')
            r=self.run_job(folder,[c],warnings_accepted=True)
            self.assertTrue(r['blocked_export']);self.assertGreater(r['issue_counts']['gap'],0)
            self.assertEqual(target.read_bytes(),b'previous')

    def test_source_confirmation_does_not_bypass_new_dxf_warning(self):
        bad=contour([(0,0),(10,10),(0,10),(10,0),(0,0)])['segments']
        with tempfile.TemporaryDirectory() as folder:
            with patch('optimize_curves.optimize',return_value=bad):
                for accepted in (False,True):
                    r=self.run_job(folder,[square()],warnings_accepted=True,post_warnings_accepted=accepted)
                    self.assertTrue(r['geometry_guard'])
                    self.assertTrue(r['postcheck']['complete'])
                    import ezdxf
                    d=ezdxf.readfile(Path(folder)/'result_alpha.dxf')
                    self.assertEqual(len(d.modelspace()),1)


if __name__=='__main__':unittest.main()
