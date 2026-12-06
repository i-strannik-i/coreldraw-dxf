import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from corel_alpha.stabilize import route_invariants,digest
from corel_alpha import path_prepare,publish_beta

def line(i,x):return dict(id=i,layer='CUT_ON',closed=False,segments=[['L',[[x,0],[x,0],[x+1,0],[x+1,0]]]])
def square(i,x=0,size=10,layer='CUT_OUT'):
    ps=[(x,0),(x+size,0),(x+size,size),(x,size),(x,0)]
    return dict(id=i,layer=layer,closed=True,segments=[['L',[a,a,b,b]] for a,b in zip(ps,ps[1:])])

class StabilizationTests(unittest.TestCase):
    def test_route_independent_checks_and_real_reduction(self):
        r=route_invariants([line(1,0),line(2,100),line(3,2)])
        self.assertEqual((r['travel_before_mm'],r['travel_after_mm']),(198,98))
        self.assertTrue(r['geometry_unchanged'] and r['stable_baseline_verified'])
    def test_nested_order_not_just_shortest_distance(self):
        r=route_invariants([square(1),square(2,2,2)])
        self.assertEqual(r['precedence_pairs_checked'],1)
    def test_wrong_reported_distance_fails(self):
        original=path_prepare.order_paths
        def bad(cs):
            ordered,r=original(cs);r['layers'][0]['travel_after_mm']+=1;return ordered,r
        with patch('corel_alpha.stabilize.order_paths',side_effect=bad):
            with self.assertRaises(AssertionError):route_invariants([line(1,0),line(2,100)])
    def test_route_cannot_add_a_cutting_bridge(self):
        original=path_prepare.order_paths
        def bad(cs):
            ordered,r=original(cs);ordered=copy.deepcopy(ordered);ordered[0]['segments'].append(['L',[[1,0],[1,0],[100,0],[100,0]]]);return ordered,r
        with patch('corel_alpha.stabilize.order_paths',side_effect=bad):
            with self.assertRaisesRegex(AssertionError,'lost/repeated/changed'):route_invariants([line(1,0),line(2,100)])
    def test_layers_are_independent_operations(self):
        r=route_invariants([square(1),square(2,2,2,'CUT_IN')])
        self.assertEqual(r['cross_layer_dependencies'],0)
        self.assertEqual(r['layer_operations'],'independent')
        self.assertEqual(r['precedence_pairs_checked'],0)
    def test_aspire_path_merge_preserves_all_spans_and_detects_loss(self):
        import ezdxf
        from corel_alpha.aspire_check import compare_roundtrip
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source.dxf';back=Path(tmp)/'back.dxf'
            d=ezdxf.new();m=d.modelspace();m.add_lwpolyline([(0,0),(1,0)]);m.add_lwpolyline([(1,0),(2,0)]);d.saveas(source)
            d=ezdxf.new();e=d.modelspace().add_lwpolyline([(0,0),(1,0),(2,0)]);d.saveas(back)
            r=compare_roundtrip(source,back)
            self.assertEqual((r['original_open'],r['imported_open'],r['matched_spans']),(2,1,2))
            e.set_points([(0,0),(1,0)]);d.saveas(back)
            with self.assertRaises(ValueError):compare_roundtrip(source,back)
    def test_aspire_changed_arc_and_duplicate_span_are_rejected(self):
        import ezdxf
        from corel_alpha.aspire_check import compare_roundtrip
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source.dxf';back=Path(tmp)/'back.dxf'
            d=ezdxf.new();d.modelspace().add_lwpolyline([(0,0,.2),(1,1,0)],format='xyb');d.saveas(source)
            d=ezdxf.new();e=d.modelspace().add_lwpolyline([(0,0,.3),(1,1,0)],format='xyb');d.saveas(back)
            with self.assertRaises(ValueError):compare_roundtrip(source,back)
            e.set_points([(0,0,.2),(1,1,0)],format='xyb');d.modelspace().add_lwpolyline([(0,0,.2),(1,1,0)],format='xyb');d.saveas(back)
            with self.assertRaises(ValueError):compare_roundtrip(source,back)

    def test_native_closed_flag_requires_exact_seam_and_unchanged_spans(self):
        import ezdxf
        from corel_alpha.aspire_check import compare_roundtrip
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/'a.dxf',Path(tmp)/'b.dxf'
            d=ezdxf.new();m=d.modelspace();e=m.add_lwpolyline([(0,0),(1,0),(1,1),(0,0)],dxfattribs={'layer':'V90_0.1mm'});d.saveas(a)
            back=ezdxf.new();n=back.modelspace().add_lwpolyline([(0,0),(1,0),(1,1)],close=True,dxfattribs={'layer':'V90_0_1MM'});back.saveas(b)
            r=compare_roundtrip(a,b)
            self.assertEqual((r['original_closed'],r['imported_closed'],r['matched_spans']),(0,1,3))
            self.assertEqual(r['coincident_seam_flag_changes'],{'V90_0_1MM':1})
            e.set_points([(0,0),(1,0),(1,1),(0,.00001)]);d.saveas(a)
            with self.assertRaisesRegex(ValueError,'closed-contour'):compare_roundtrip(a,b)
            e.set_points([(0,0),(1,0),(1,1),(0,0)]);d.saveas(a)
            n.set_points([(0,0),(1,0),(2,1)]);back.saveas(b)
            with self.assertRaisesRegex(ValueError,'span changed'):compare_roundtrip(a,b)

    def test_native_layer_normalization_cannot_merge_distinct_layers(self):
        import ezdxf
        from corel_alpha.aspire_check import compare_roundtrip
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'a.dxf';d=ezdxf.new();m=d.modelspace()
            for layer in ('P_2.5mm','P_2_5mm'):m.add_lwpolyline([(0,0),(1,0)],dxfattribs={'layer':layer})
            d.saveas(p)
            with self.assertRaisesRegex(ValueError,'normalization collision'):compare_roundtrip(p,p)
    def test_release_gate_rejects_stale_incomplete_and_changed_dxf(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/'build/stabilization';out.mkdir(parents=True)
            fixtures=root/'local_regression';fixtures.mkdir();(fixtures/'manifest.json').write_text('{}')
            cases=[];seen=[]
            for name in ['ark','aluminum','snowman','curl','ark_layout','transparent']:
                import ezdxf
                d=out/(name+'.dxf');doc=ezdxf.new();m=doc.modelspace()
                for x in (0,10):m.add_lwpolyline([(x,0),(x+1,0),(x+1,1)],close=True,dxfattribs={'layer':'CUT_OUT'})
                doc.saveas(d)
                cases.append(dict(name=name,status='passed',route_geometry_identical=True,postcheck_complete=True,route_check={'stable_baseline_verified':True},dxf=str(d),closed=2,open=0))
                seen.append(dict(name=name,dxf_sha256=digest(d),closed=2,open=0,dimensions_checked=True,visual_checked=True,layer_checks=[dict(layer='CUT_OUT',active_layer='CUT_OUT',only_layer_selected=True,focused=True,closed=2,open=0,vector_validator=dict(checked=True,v_carving_mode=False,zero_length=0,overlaps=0,intersections=0,self_loops=0,reviewed_intersections=0,unresolved_intersections=0))]))
            report=dict(status='passed',version='test',runtime_sha256='runtime',installer_sha256='installer',automatic_tests={'passed':True},fixture_manifest_sha256=digest(fixtures/'manifest.json'),cases=cases)
            (out/'report.json').write_text(json.dumps(report));(out/'aspire-verification.json').write_text(json.dumps(dict(status='passed',version='test',cases=seen)))
            with patch.object(publish_beta,'ROOT',root),patch('corel_alpha.stabilize.runtime_digest',return_value='runtime'):
                publish_beta.verify_stabilization(dict(version='test',sha256='installer'),out)
                native=out/'aspire-verification.json'
                for bad in ({},dict(checked=True,v_carving_mode=False,zero_length=0,overlaps=0,intersections=1,self_loops=1,reviewed_intersections=1,unresolved_intersections=0)):
                    saved=seen[0]['layer_checks'][0]['vector_validator'];seen[0]['layer_checks'][0]['vector_validator']=bad
                    native.write_text(json.dumps(dict(status='passed',version='test',cases=seen)))
                    with self.assertRaisesRegex(ValueError,'Vector Validator'):publish_beta.verify_stabilization(dict(version='test',sha256='installer'),out)
                    seen[0]['layer_checks'][0]['vector_validator']=saved
                bad=dict(saved,overlaps=1,overlap_point_contacts=[dict(entity=999,span_indices=[0,1])])
                seen[0]['layer_checks'][0]['vector_validator']=bad
                native.write_text(json.dumps(dict(status='passed',version='test',cases=seen)))
                with self.assertRaisesRegex(ValueError,'verified point contacts'):publish_beta.verify_stabilization(dict(version='test',sha256='installer'),out)
                seen[0]['layer_checks'][0]['vector_validator']=saved
                native.write_text(json.dumps(dict(status='passed',version='test',cases=seen)))
                with self.assertRaisesRegex(ValueError,'changed'):publish_beta.verify_stabilization(dict(version='test',sha256='changed'),out)
                (out/'ark.dxf').write_bytes(b'new unverified DXF')
                with self.assertRaisesRegex(ValueError,'Aspire'):publish_beta.verify_stabilization(dict(version='test',sha256='installer'),out)
    def test_intentional_shared_boundary_requires_confirmation_and_original_geometry(self):
        import ezdxf
        from corel_alpha.native_acceptance import check,reviewed_overlaps
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'shared.dxf';d=ezdxf.new();m=d.modelspace();source=[]
            for sid,ps in enumerate(([(0,0),(10,0),(10,10),(0,10)],[(10,0),(20,0),(20,10),(10,10)])):
                m.add_lwpolyline(ps,close=True,dxfattribs={'layer':'CUT_OUT'})
                source.append(dict(id=sid,layer='CUT_OUT',closed=True,segments=[['L',[a,a,b,b]] for a,b in zip(ps,ps[1:]+ps[:1])]))
            d.saveas(p);written=list(m);actual=check(p)
            proof=dict(entities=[0,1],spans=[1,3],user_confirmed=True,confirmation='User explicitly confirmed the shared boundary')
            self.assertEqual(reviewed_overlaps('CUT_OUT',dict(intentional_shared_boundaries=[proof]),written,actual,source),2)
            with self.assertRaisesRegex(ValueError,'confirmation'):
                reviewed_overlaps('CUT_OUT',dict(intentional_shared_boundaries=[dict(proof,user_confirmed=False)]),written,actual,source)
            with self.assertRaisesRegex(ValueError,'original closed'):
                reviewed_overlaps('CUT_OUT',dict(intentional_shared_boundaries=[proof]),written,actual,source[:1])
            with self.assertRaisesRegex(ValueError,'positive-length'):
                reviewed_overlaps('CUT_OUT',{},written,actual,source)

    def test_native_mixed_contact_requires_measured_intersection_at_open_tip(self):
        import ezdxf
        from corel_alpha.native_acceptance import check,reviewed_overlaps
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'contact.dxf';d=ezdxf.new();m=d.modelspace()
            m.add_lwpolyline([(0,-1.001),(0,0)],dxfattribs={'layer':'CUT_ON'})
            m.add_lwpolyline([(-1,0,1),(1,0,0)],format='xyb',dxfattribs={'layer':'CUT_ON'})
            d.saveas(p);written=list(m);actual=check(p)
            hit=next(i for i in actual['issues'] if i['kind']=='intersection')
            proof=dict(entities=hit['entities'],spans=hit['spans'],point=hit['point'])
            self.assertEqual(reviewed_overlaps('CUT_ON',dict(overlap_branch_contacts=[proof]),written,actual,[]),1)
            with self.assertRaisesRegex(ValueError,'Unproved'):
                reviewed_overlaps('CUT_ON',dict(overlap_branch_contacts=[dict(proof,point=[99,99])]),written,actual,[])

    def test_information_layers_do_not_enter_native_geometry_checks(self):
        import ezdxf
        from corel_alpha.aspire_check import layer_inventory,compare_roundtrip
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/'a.dxf',Path(tmp)/'b.dxf';d=ezdxf.new();m=d.modelspace()
            m.add_lwpolyline([(0,0),(1,0)],dxfattribs={'layer':'CUT_OUT'});d.saveas(b)
            for layer in ('INFO','#'):m.add_lwpolyline([(0,0),(2,0)],dxfattribs={'layer':layer})
            d.saveas(a)
            self.assertEqual(layer_inventory(a),{'CUT_OUT':dict(closed=0,open=1)})
            self.assertTrue(compare_roundtrip(a,b)['passed'])

    def test_native_endpoint_contact_checks_actual_circle_and_line_spans(self):
        import ezdxf
        from corel_alpha.native_acceptance import check,reviewed_overlaps
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'tip.dxf';d=ezdxf.new();m=d.modelspace()
            # A circular tip followed by an almost tangent return line; the
            # second circle/line root lies outside the finite written spans.
            m.add_lwpolyline([(-1,1,.41421356237309503),(0,0,0),(-1,-.0005,0)],format='xyb',dxfattribs={'layer':'P'})
            d.saveas(p);written=list(m);actual=check(p)
            proof=dict(entities=[0,0],spans=[0,1],point=[0,0])
            self.assertEqual(reviewed_overlaps('P',dict(overlap_endpoint_contacts=[proof]),written,actual,[]),1)
            with self.assertRaisesRegex(ValueError,'shared endpoint'):
                reviewed_overlaps('P',dict(overlap_endpoint_contacts=[dict(proof,point=[1,1])]),written,actual,[])
            # An actual second root on both finite spans is a loop, even if
            # the tangent angle at the common endpoint is tiny.
            written[0].set_points([(-1,1,.41421356237309503),(0,0,0),(-1,.0005,0)],format='xyb')
            with self.assertRaisesRegex(ValueError,'second intersection'):
                reviewed_overlaps('P',dict(overlap_endpoint_contacts=[proof]),written,actual,[])

if __name__=='__main__':unittest.main()
