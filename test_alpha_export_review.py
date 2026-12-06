import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from corel_alpha.worker import process
from corel_alpha import diagnostics

class SingleExportReviewTests(unittest.TestCase):
    def packet(self,folder):
        points=[[0,0],[10,0],[10,10],[0,10],[0,0]]
        c=dict(id=1,layer='CUT_OUT',rgb=[0,0,0],closed=True,segments=[['L',[a,a,b,b]] for a,b in zip(points,points[1:])])
        return dict(schema=1,product='CorelDXFAlpha',mode='export',units='mm',target=str(Path(folder)/'review_alpha.dxf'),contours=[c,dict(copy.deepcopy(c),id=2)],require_export_review=True)
    def run_packet(self,folder,p):
        (Path(folder)/'geometry.json').write_text(json.dumps(p));return process(folder)
    def test_one_review_includes_source_and_dxf_and_approval_does_not_recalculate(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.packet(tmp);target=Path(p['target']);target.write_bytes(b'previous')
            post=dict(complete=True,issues=[dict(kind='short',ids=[1],layer='CUT_OUT',point=[0,0],approx=False)])
            with patch('vector_audit.audit',return_value=post):r=self.run_packet(tmp,p)
            self.assertEqual(r['confirmation_stage'],'review');self.assertTrue(r['postcheck']['complete'])
            self.assertTrue(r['issue_counts'].get('duplicate'));self.assertTrue(r['issue_counts'].get('short'))
            self.assertIn('Есть замечания',r['verification_summary'])
            self.assertNotIn('Ошибок не найдено',r['message'])
            self.assertEqual(target.read_bytes(),b'previous')
            p['review_accepted']=True
            with patch('optimize_curves.optimize',side_effect=AssertionError('recalculated after approval')):r=self.run_packet(tmp,p)
            self.assertNotIn('needs_confirmation',r);self.assertIn('saved_dxf',r);self.assertEqual(Path(r['backup']).read_bytes(),b'previous')
    def test_changed_packet_cannot_publish_approved_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.packet(tmp);self.run_packet(tmp,p);p['review_accepted']=True;p['contours'][0]['rgb']=[255,0,0]
            with self.assertRaisesRegex(ValueError,'изменился'):self.run_packet(tmp,p)
            self.assertFalse(Path(p['target']).exists())
    def test_changed_draft_cannot_publish_approved_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.packet(tmp);self.run_packet(tmp,p);p['review_accepted']=True
            with (Path(tmp)/'drawing.dxf').open('ab') as f:f.write(b'changed')
            with self.assertRaisesRegex(ValueError,'изменился'):self.run_packet(tmp,p)
            self.assertFalse(Path(p['target']).exists())
    def test_cancel_after_review_preserves_existing_dxf(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.packet(tmp);target=Path(p['target']);target.write_bytes(b'previous');self.run_packet(tmp,p)
            (Path(tmp)/'cancel').touch();p['review_accepted']=True
            with self.assertRaises(InterruptedError):self.run_packet(tmp,p)
            self.assertEqual(target.read_bytes(),b'previous')

class ArcFallbackTests(unittest.TestCase):
    def test_successful_contour_keeps_its_precision_when_other_contour_retries(self):
        from corel_alpha.worker import process
        from contour_dxf import polyline_vertices
        import ezdxf
        with tempfile.TemporaryDirectory() as folder:
            k=.5522847498307936
            cs=[dict(id=sid,layer='CUT_ON',rgb=[20,40,60],closed=False,segments=[['B',[[x+10,0],[x+10,10*k],[x+10*k,10],[x,10]]]]) for sid,x in ((1,0),(2,30))]
            p=dict(schema=1,product='CorelDXFAlpha',units='mm',mode='export',target=str(Path(folder)/'arc_alpha.dxf'),contours=cs,optimize=False,require_export_review=True)
            (Path(folder)/'geometry.json').write_text(json.dumps(p))
            issue=lambda sid:dict(kind='intersection',ids=[sid],layer='CUT_ON',point=[5+30*(sid-1),5],approx=False)
            stages=[dict(complete=True,issues=[issue(1),issue(2)])]+[dict(complete=True,issues=[issue(2)])]*3+[dict(complete=True,issues=[])]
            with patch('vector_audit.audit',side_effect=stages):r=process(folder)
            es=list(ezdxf.readfile(Path(folder)/'drawing.dxf').modelspace())
            self.assertEqual(list(es[0].get_points('xyb')),polyline_vertices(cs[0]['segments'],False,.01,True))
            self.assertGreater(len(es[1]),len(es[0]));self.assertTrue(all(e.has_arc for e in es))
            self.assertEqual(r['arc_fallback']['attempts'],5)

    def run_case(self,folder,persist=False,precision=False,force_lines=False):
        import ezdxf
        from corel_alpha.worker import process
        k=.5522847498307936
        def curve(sid,dx):
            return dict(id=sid,layer='CUT_ON',rgb=[20,40,60],closed=False,
                        segments=[['B',[[dx+10,0],[dx+10,10*k],[dx+10*k,10],[dx,10]]]])
        packet=dict(schema=1,product='CorelDXFAlpha',units='mm',mode='export',
                    target=str(Path(folder)/'arc_alpha.dxf'),contours=[curve(1,0),curve(2,30)],
                    cutting_profile='milling',optimize=False,require_export_review=True)
        (Path(folder)/'geometry.json').write_text(json.dumps(packet))
        bad=dict(complete=True,issues=[dict(kind='intersection',ids=[1],layer='CUT_ON',point=[5,5],approx=False)])
        good=dict(complete=True,issues=[])
        with patch('vector_audit.audit',side_effect=([bad]*6 if persist else [bad]*5+[good] if force_lines else [bad,bad,good] if precision else [bad,good])):
            result=process(folder)
        entities=list(ezdxf.readfile(Path(folder)/'drawing.dxf').modelspace())
        return result,entities,packet
    def test_retry_refines_affected_arcs_and_preserves_color(self):
        with tempfile.TemporaryDirectory() as folder:
            result,entities,packet=self.run_case(folder)
            self.assertEqual(result['arc_fallback']['objects'],1)
            self.assertTrue(entities[0].has_arc)
            self.assertTrue(entities[1].has_arc)
            self.assertEqual([e.rgb for e in entities],[(20,40,60)]*2)
            self.assertTrue(result['postcheck']['complete'])
    def test_refines_precision_without_flattening_whole_contours(self):
        with tempfile.TemporaryDirectory() as folder:
            result,entities,packet=self.run_case(folder,precision=True)
            self.assertEqual(result['arc_fallback']['attempts'],3)
            self.assertLessEqual(result['arc_fallback']['tolerance_mm'],.005)
            self.assertTrue(result['postcheck']['complete'])
            self.assertTrue(entities[0].has_arc)
            self.assertTrue(entities[1].has_arc)
    def test_lines_are_only_last_resort_and_unaffected_arcs_remain(self):
        with tempfile.TemporaryDirectory() as folder:
            result,entities,packet=self.run_case(folder,force_lines=True)
            self.assertEqual(result['arc_fallback']['attempts'],6)
            self.assertEqual(result['arc_fallback']['method'],'bounded_lines')
            self.assertFalse(entities[0].has_arc);self.assertTrue(entities[1].has_arc)
            self.assertEqual(result['dxf_geometry']['vertices'],sum(len(e) for e in entities))
            self.assertEqual(result['dxf_geometry']['arcs'],sum(sum(abs(p[4])>1e-14 for p in e) for e in entities))
            self.assertEqual(result['verification_summary'],'Итоговый DXF проверен. Ошибок не найдено.')
            self.assertNotIn('новое пересечение',result['message'])
            self.assertNotIn('0.001',result['message'])
            self.assertTrue(result['message'].endswith('Сохранить DXF?'))
            self.assertIn('новое пересечение',result['verification_details'])
            self.assertIn('отрезки, минимальный допуск 0.0001 мм',result['verification_details'])
    def test_persistent_defect_still_blocks_publication(self):
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'arc_alpha.dxf';target.write_bytes(b'previous')
            result,_,_=self.run_case(folder,True)
            self.assertTrue(result['blocked_export'])
            self.assertEqual(target.read_bytes(),b'previous')
            self.assertTrue((Path(folder)/'postcheck-failure.json').exists())
            self.assertNotIn('Ошибок не найдено',result.get('verification_summary',''))

    def test_unfinished_check_cannot_be_reported_clean(self):
        from corel_alpha.export_review import describe
        r=dict(contours=1,segments_before=3,segments_after=3,postcheck=dict(complete=False),issue_counts={})
        summary,message,_=describe(r)
        self.assertIn('не завершена',summary)
        self.assertNotIn('Ошибок не найдено',message)

    def test_unverified_loop_repair_is_not_presented_as_verified(self):
        from corel_alpha.export_review import describe
        r=dict(contours=1,segments_before=3,segments_after=3,postcheck=dict(complete=False),issue_counts={},loop_repair=dict(applied=1,max_diameter_mm=.145))
        summary,message,_=describe(r)
        self.assertIn('не завершена',summary)
        self.assertIn('итоговая проверка ещё не завершена',message)
        self.assertNotIn('эти петли устранены',message)

if __name__=='__main__':unittest.main()
