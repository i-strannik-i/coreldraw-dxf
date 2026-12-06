import sys,unittest,math
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent/'engine'))
import ezdxf
import convert_cdr
from contour_dxf import polyline_vertices
from corel_alpha.dxf_topology import adjacent_arc_crossings,tangent_return_contacts


def cusp():
    return [['B',[[90,132],[88,80],[54,36],[0,0]]],['B',[[0,0],[54,36],[44,36],[91,57]]]]


def emit(segments):
    d=ezdxf.new();e=d.modelspace().add_lwpolyline(polyline_vertices(segments,False,.05),format='xyb',dxfattribs={'layer':'CUT_ON'})
    return e


class DxfTopologyTests(unittest.TestCase):
    def test_existing_engraving_vertex_incidence_is_one_contact_not_many_spans(self):
        import tempfile
        from corel_alpha.dxf_topology import written_self_crossings
        c=dict(id=1,layer='V90_0.1mm',closed=False,_guard_keys=[0],segments=[
            ['L',[a,a,b,b]] for a,b in zip([(2,0),(0,0),(-1,1),(-1,-1)],[(0,0),(-1,1),(-1,-1),(0,0)])])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'glyph.dxf';d=ezdxf.new();m=d.modelspace()
            m.add_lwpolyline([(2,0),(0,0),(-1,1),(-1,-1),(0,0)],dxfattribs={'layer':c['layer']});d.saveas(p)
            self.assertEqual(len(written_self_crossings(p,[c],[c])),1)
            # Adding a new branch at the same coordinate increases incidence;
            # the original glyph cannot excuse the extra output contacts.
            e=next(iter(m));e.set_points([(2,0),(0,0),(-1,1),(-1,-1),(0,0),(1,1),(0,0)]);d.saveas(p)
            self.assertGreater(len(written_self_crossings(p,[c],[c])),1)
    def test_exact_cubic_line_self_crossing_below_flattening_error(self):
        from corel_alpha.diagnostics import audit_alpha
        from corel_alpha.dxf_topology import mixed_source_crossings
        x=.371234;y=x*x
        c=dict(id=1,layer='V90_3mm',closed=False,_guard_keys=[0],segments=[
            ['B',[[-1,1],[-1/3,-1/3],[1/3,-1/3],[1,1]]],
            ['L',[[1,1],[1,1],[x,y-.5],[x,y-.5]]],
            ['L',[[x,y-.5],[x,y-.5],[x,y+.00002],[x,y+.00002]]]])
        exact=mixed_source_crossings(c)
        self.assertEqual(len(exact),1);self.assertAlmostEqual(exact[0]['point'][1],y,places=9)
        r=audit_alpha([c],tolerance=.005)
        self.assertTrue(any(i.get('diagnostic')=='analytic_cubic_line_self_crossing' for i in r['issues']))
    def test_exact_written_check_finds_nonadjacent_arc_line_loop(self):
        import tempfile
        from corel_alpha.dxf_topology import written_self_crossings
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'loop.dxf';d=ezdxf.new()
            d.modelspace().add_lwpolyline([(0,0,.5),(10,0,0),(5,-5,0),(0,0,0)],format='xyb',dxfattribs={'layer':'CUT_OUT'})
            d.saveas(p);r=written_self_crossings(p,[dict(id=1,layer='CUT_OUT',_guard_keys=[0])])
            self.assertTrue(any(set(i['span_indices'])=={0,2} for i in r))
            self.assertTrue(any(math.dist(i['point'],(1.25,-1.25))<1e-6 for i in r))
    def test_open_flag_with_repeated_start_has_no_false_loop(self):
        import tempfile
        from corel_alpha.dxf_topology import written_self_crossings
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'seam.dxf';d=ezdxf.new()
            e=d.modelspace().add_lwpolyline([(0,0),(10,0),(5,5),(0,0)],dxfattribs={'layer':'CUT_OUT'});d.saveas(p)
            self.assertFalse(e.closed)
            self.assertEqual(written_self_crossings(p,[dict(id=1,layer='CUT_OUT')]),[])
            self.assertFalse(next(iter(ezdxf.readfile(p).modelspace())).closed)
    def test_midpoint_fit_creates_return_loop_but_tangent_fit_does_not(self):
        fit=convert_cdr.circle_fit
        with patch.object(convert_cdr,'circle_fit',side_effect=lambda p,t,*args:fit(p,t)):
            old=emit(cusp())
        meta=[dict(id=1,layer='CUT_ON')]
        defects=adjacent_arc_crossings([old],meta)
        self.assertTrue(defects);self.assertEqual(defects[0]['diagnostic'],'adjacent_arc_return_loop')
        good=emit(cusp())
        self.assertEqual(adjacent_arc_crossings([good],meta),[])
        self.assertEqual(tangent_return_contacts([old]),[])
        self.assertEqual(len(tangent_return_contacts([good])),1)
        self.assertLessEqual(len(good),len(old)+4)
        self.assertTrue(good.has_arc)

    def test_mirror_translation_and_reversal_preserve_safe_cusp(self):
        for mirror in (-1,1):
            segments=[[k,[[x*mirror+6000,y-4000] for x,y in p]] for k,p in cusp()]
            for value in (segments,[[k,list(reversed(p))] for k,p in reversed(segments)]):
                e=emit(value)
                self.assertEqual(adjacent_arc_crossings([e],[dict(id=2,layer='CUT_ON')]),[])

    def test_capture_rounding_of_return_controls_does_not_create_loop(self):
        value=cusp();value[1][1][1][1]+=.00004
        e=emit(value)
        self.assertEqual(adjacent_arc_crossings([e],[dict(id=3,layer='CUT_ON')]),[])
        self.assertTrue(e.has_arc);self.assertLess(len(e),30)

    def test_constrained_circle_retains_endpoint_tangent(self):
        for p,end in ((cusp()[0][1],'end'),(cusp()[1][1],'start')):
            # Subdivide once to obtain a short certified circular approximation.
            a,b=convert_cdr.split(p);q=b if end=='end' else a
            while (fit:=convert_cdr.circle_fit(q,.05,end)) is None:
                a,b=convert_cdr.split(q);q=b if end=='end' else a
            center,r,_,_=fit;anchor=q[-1] if end=='end' else q[0]
            tangent=[q[-1][k]-q[-2][k] if end=='end' else q[1][k]-q[0][k] for k in (0,1)]
            radial=[anchor[k]-center[k] for k in (0,1)]
            self.assertLess(abs(sum(a*b for a,b in zip(tangent,radial)))/(r*math.hypot(*tangent)),1e-10)
            for n in range(101):self.assertLessEqual(abs(math.dist(convert_cdr.bezier(q,n/100),center)-r),.05+1e-8)

    def test_information_layer_excluded(self):
        fit=convert_cdr.circle_fit
        with patch.object(convert_cdr,'circle_fit',side_effect=lambda p,t,*args:fit(p,t)):e=emit(cusp())
        self.assertEqual(adjacent_arc_crossings([e],[dict(id=1,layer='INFO')]),[])

    def test_two_arc_closed_lens_has_two_normal_shared_endpoints(self):
        d=ezdxf.new();e=d.modelspace().add_lwpolyline([(0,0,.2),(10,0,.2)],format='xyb',close=True)
        self.assertEqual(adjacent_arc_crossings([e],[dict(id=1,layer='CUT_OUT')]),[])


if __name__=='__main__':unittest.main()
