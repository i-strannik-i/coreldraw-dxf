import copy,json,math,tempfile,unittest
from pathlib import Path
from corel_alpha.path_prepare import join_paths,order_paths,checked_join,remaining_join_pairs
from corel_alpha.worker import process


def path(sid,points,closed=False,layer='CUT_OUT',rgb=None):
    return dict(id=sid,layer=layer,rgb=rgb or [0,0,0],closed=closed,segments=[['L',[a,a,b,b]] for a,b in zip(points,points[1:])])

class PathPreparationTests(unittest.TestCase):
    def test_join_preserves_every_source_point_and_reverses(self):
        source=[path(1,[(0,0),(10,0)]),path(2,[(20,0),(10.01,0)])];old=copy.deepcopy(source)
        joined,r=join_paths(source,.02)
        self.assertEqual(source,old);self.assertEqual(len(joined),1);self.assertEqual(r['joined'],1)
        self.assertAlmostEqual(r['max_endpoint_shift_mm'],.005)
        self.assertEqual(joined[0]['segments'][-1][1][-1],(20,0));self.assertEqual(joined[0]['source_ids'],[1,2]);self.assertEqual(len(joined[0]['segments']),2)
    def test_cycle_and_short_line_not_closed(self):
        joined,r=join_paths([path(1,[(0,0),(10,0),(10,10),(0,10),(0,.01)])],.02)
        self.assertTrue(joined[0]['closed']);self.assertEqual(r['closed'],1)
        joined,r=join_paths([path(1,[(0,0),(.005,0)])],.02)
        self.assertFalse(joined[0]['closed'])
    def test_ambiguous_tip_does_not_choose_neighbor(self):
        cs=[path(1,[(0,0),(10,0)]),path(2,[(10.01,0),(20,0)]),path(3,[(10,.01),(20,10)])]
        joined,r=join_paths(cs,.02);self.assertEqual(len(joined),3);self.assertGreater(r['ambiguous_tips'],0)
    def test_exclusions_layers_and_appearance_do_not_join(self):
        for second in (path(2,[(10.01,0),(20,0)],layer='OTHER'),path(2,[(10.01,0),(20,0)],rgb=[255,0,0])):
            self.assertEqual(len(join_paths([path(1,[(0,0),(10,0)]),second],.02)[0]),2)
        cs=[path(1,[(0,0),(10,0)],layer='INFO'),path(2,[(10.01,0),(20,0)],layer='INFO')]
        self.assertEqual(join_paths(cs,.02)[0],cs)
    def test_route_preserves_geometry_and_orders_holes(self):
        cs=[path(1,[(0,0),(20,0),(20,20),(0,20),(0,0)],True),path(2,[(5,5),(6,5),(6,6),(5,6),(5,5)],True)]
        old=copy.deepcopy(cs);ordered,r=order_paths(cs)
        self.assertEqual([c['id'] for c in ordered],[2,1]);self.assertEqual(cs,old)
        self.assertEqual(sorted(ordered,key=lambda c:c['id']),cs)
    def test_backtracking_seam_does_not_undo_other_joins_in_chain(self):
        from corel_alpha.diagnostics import audit_alpha
        cs=[path(1,[(0,0),(10,0)]),path(2,[(10,0),(10,10)]),path(3,[(10,10),(10,5)])]
        baseline=audit_alpha(cs,tolerance=.005)
        joined,r=checked_join(cs,.02,baseline['issues'],lambda values:audit_alpha(values,tolerance=.005))
        self.assertEqual(len(joined),2);self.assertEqual(r['joined'],1);self.assertEqual(r['rejected_components'],0)
        self.assertEqual(len(r['blocked_seams']),1)
        remaining=remaining_join_pairs(joined,.02)
        self.assertEqual([p['reason'] for p in remaining],['backtracking'])
    def test_residual_pairs_have_explicit_color_reason(self):
        cs=[path(1,[(0,0),(10,0)]),path(2,[(10,0),(20,0)],rgb=[55,52,53])]
        joined,r=join_paths(cs,.02);remaining=remaining_join_pairs(joined,.02)
        self.assertEqual(r['joined'],0);self.assertEqual(len(remaining),1);self.assertEqual(remaining[0]['reason'],'different_color')
    def test_completed_chain_has_no_remaining_joinable_tips(self):
        cs=[path(1,[(0,0),(10,0)]),path(2,[(10,0),(20,0)]),path(3,[(20,0),(30,0)])]
        joined,r=join_paths(cs,.02)
        self.assertEqual(r['joined'],2);self.assertEqual(remaining_join_pairs(joined,.02),[])
    def test_invalid_join_budget(self):
        for t in (0,-1,2,float('nan')):
            with self.assertRaises(ValueError):join_paths([],t)
    def run_packet(self,p):
        with tempfile.TemporaryDirectory() as tmp:
            job=Path(tmp);p=dict(p,schema=1,product='CorelDXFAlpha',units='mm',mode=p.get('mode','optimize'),target=str(job/'fixture_alpha.dxf'))
            (job/'geometry.json').write_text(json.dumps(p));return process(job)
    def test_worker_join_and_fitting_are_actual_output_geometry(self):
        r=self.run_packet(dict(contours=[path(1,[(0,0),(10,0)]),path(2,[(10.01,0),(20,0)])],join_enabled=True,join_tolerance_mm=.02,optimize=True))
        self.assertEqual(r['contours'],1);self.assertEqual(r['segments_after'],1);self.assertEqual(r['join_report']['joined'],1)
    def test_new_bridge_intersection_is_rejected(self):
        cs=[path(1,[(0,0),(10,0)]),path(2,[(10.02,0),(20,0)]),path(3,[(10.01,-2),(10.01,2)])]
        r=self.run_packet(dict(contours=cs,join_enabled=True,join_tolerance_mm=.03,optimize=False))
        self.assertEqual(r['contours'],3);self.assertTrue(r['join_report']['rejected'])
    def test_bad_component_does_not_cancel_safe_components(self):
        cs=[path(1,[(0,0),(10,0)]),path(2,[(10.02,0),(20,0)]),path(3,[(10.01,-2),(10.01,2)]),path(4,[(50,0),(60,0)]),path(5,[(60.01,0),(70,0)])]
        r=self.run_packet(dict(contours=cs,join_enabled=True,join_tolerance_mm=.03,optimize=False))
        self.assertEqual(r['contours'],4);self.assertEqual(r['join_report']['joined'],1);self.assertEqual(r['join_report']['rejected_components'],1)
    def test_source_crossing_cannot_become_a_self_crossing_chain(self):
        from corel_alpha.diagnostics import audit_alpha
        cs=[path(1,[(0,0),(10,0),(10,10),(0,10)]),
            path(2,[(0,10),(0,-.2)]),
            path(3,[(50,0),(60,0)]),path(4,[(60,0),(70,0)])]
        original=copy.deepcopy(cs)
        audit=lambda values:audit_alpha(values,tolerance=.005)
        baseline=audit(cs)
        self.assertTrue(any(i['kind']=='intersection' for i in baseline['issues']))
        joined,r=checked_join(cs,.02,baseline['issues'],audit)
        self.assertEqual(cs,original)
        self.assertEqual(r['rejected_components'],1)
        self.assertEqual(r['joined'],1)
        self.assertEqual(len(joined),3)
        self.assertTrue(all(not any(i['kind'] in ('intersection','overlap') for i in audit([c])['issues']) for c in joined))
    def test_loop_detaches_only_crossing_member_preserving_safe_chain_seams(self):
        from corel_alpha.diagnostics import audit_alpha
        cs=[path(1,[(0,0),(10,0)]),path(2,[(10,0),(10,10),(0,10)]),
            path(3,[(0,10),(0,-.2)])]
        audit=lambda values:audit_alpha(values,tolerance=.005)
        joined,r=checked_join(cs,.02,audit(cs)['issues'],audit)
        self.assertEqual(r['joined'],1)
        self.assertEqual(len(joined),2)
        self.assertEqual(next(c for c in joined if c['id']==3)['segments'],cs[2]['segments'])
        self.assertTrue(all(not any(i['kind'] in ('intersection','overlap') for i in audit([c])['issues']) for c in joined))
    def test_preview_cleans_without_touching_input(self):
        square=path(1,[(0,0),(10,0),(10,10),(0,10),(0,0)],True);other=dict(copy.deepcopy(square),id=2)
        cs=[square,other,path(3,[(20,0),(20.2,0),(20.2,.2),(20,.2),(20,0)],True)];old=copy.deepcopy(cs)
        r=self.run_packet(dict(contours=cs,separate_trash=True));self.assertEqual(r['contours'],1);self.assertEqual(cs,old)
        self.assertEqual(r['cleanup_preview'],dict(duplicates=1,near_duplicates=0,trash=1))
    def test_clean_export_needs_no_review(self):
        cs=[path(1,[(0,0),(10,0),(10,10),(0,10),(0,0)],True)]
        r=self.run_packet(dict(contours=cs,mode='export',require_export_review=True))
        self.assertNotIn('needs_confirmation',r);self.assertIn('saved_dxf',r)

if __name__=='__main__':unittest.main()
