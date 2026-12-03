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
