import copy,json,tempfile,unittest
from pathlib import Path
from corel_alpha import worker
from corel_alpha.zero_separation import plan_zeros,without_zeros

def line(a,b):return ['L',[list(a),list(a),list(b),list(b)]]
def sample():return dict(id=1,layer='OUT',closed=True,repairable=True,rgb=[0,0,0],segments=[line((0,0),(10,0)),['B',[[10,0]]*4],line((10,0),(10,10)),line((10,10),(0,10)),line((0,10),(0,0))])

class ZeroSeparationTests(unittest.TestCase):
 def test_exact_zero_removed_without_changing_other_segments_or_closure(self):
  c=sample();before=copy.deepcopy(c);p=plan_zeros([c]);after=without_zeros([c],p)
  self.assertEqual(c,before);self.assertEqual(p['count'],1)
  self.assertEqual(after[0]['segments'],c['segments'][:1]+c['segments'][2:]);self.assertTrue(after[0]['closed'])
 def test_real_short_line_and_closed_bezier_loop_are_retained(self):
  c=sample();c['segments'][1]=['B',[[10,0],[10.001,.001],[10.001,-.001],[10,0]]]
  self.assertEqual(plan_zeros([c])['count'],0)
 def test_excluded_layers_and_unrepairable_shapes_are_untouched(self):
  for layer in ['INFO','#']:
   c=sample();c['layer']=layer;self.assertEqual(plan_zeros([c])['count'],0)
  c=sample();c['repairable']=False;p=plan_zeros([c]);self.assertEqual(p['count'],0);self.assertEqual(p['skipped'],1)
 def test_whole_zero_subpath_and_subpath_indexes(self):
  c=dict(sample(),segments=[line((1,1),(1,1))],closed=False)
  p=plan_zeros([c,sample()]);self.assertEqual(p['count'],2);self.assertEqual([e['subpath'] for e in p['edits']],[0,1]);self.assertEqual(len(without_zeros([c,sample()],p)),1)
 def test_broken_path_is_not_silently_repaired(self):
  c=sample();c['segments'][2][1][0]=[11,0];self.assertEqual(plan_zeros([c])['count'],0)
 def test_zero_preparation_does_not_publish_before_native_transfer(self):
  with tempfile.TemporaryDirectory() as tmp:
   job=Path(tmp);p=dict(schema=1,product='CorelDXFAlpha',units='mm',mode='export',prepare_cutting=True,target=str(job/'test_alpha.dxf'),contours=[sample()])
   (job/'geometry.json').write_text(json.dumps(p));r=worker.process(job)
   self.assertTrue(r['needs_preparation']);self.assertEqual(r['zero_plan']['count'],1);self.assertFalse(Path(p['target']).exists())
 def test_optimization_preview_removes_zeros_only_in_working_copy(self):
  with tempfile.TemporaryDirectory() as tmp:
   job=Path(tmp);p=dict(schema=1,product='CorelDXFAlpha',units='mm',mode='optimize',prepare_cutting=False,contours=[sample()]);before=copy.deepcopy(p)
   (job/'geometry.json').write_text(json.dumps(p));r=worker.process(job)
   self.assertEqual(r['cleanup_preview']['zeros'],1);self.assertNotIn('zero',r['issue_counts']);self.assertEqual(p,before)

class ZeroExportProposalTests(unittest.TestCase):
 def test_export_proposal_is_staged_and_one_approval_publishes_exact_draft(self):
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as tmp:
   job=Path(tmp);target=job/'test_alpha.dxf';target.write_bytes(b'old')
   p=dict(schema=1,product='CorelDXFAlpha',units='mm',mode='export',prepare_cutting=True,preview_zero_repair=True,require_export_review=True,target=str(target),contours=[sample()])
   (job/'geometry.json').write_text(json.dumps(p));r=worker.process(job)
   self.assertTrue(r['needs_confirmation']);self.assertEqual(r['zero_plan']['count'],1);self.assertNotIn('zero',r['issue_counts'])
   self.assertIn('Найдено нулевых сегментов: 1',r['message'])
   self.assertIn('Применить перечисленные исправления и сохранить DXF?',r['message'])
   self.assertEqual(target.read_bytes(),b'old')
   draft=(job/'drawing.dxf').read_bytes();p['review_accepted']=True;(job/'geometry.json').write_text(json.dumps(p))
   with patch('corel_alpha.zero_separation.plan_zeros',side_effect=AssertionError('recomputed after approval')):r=worker.process(job)
   self.assertEqual(target.read_bytes(),draft);self.assertNotIn('needs_confirmation',r)

if __name__=='__main__':unittest.main()
