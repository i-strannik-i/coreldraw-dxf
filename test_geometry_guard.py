import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'engine'))
from corel_alpha.geometry_guard import identify,guarded,regressions,nesting

def path(i,pts,closed=True,layer='CUT_OUT'):
    return dict(id=i,layer=layer,closed=closed,segments=[['L',[a,a,b,b]] for a,b in zip(pts,pts[1:])])
def square(i,x=0,y=0,size=10):return path(i,[(x,y),(x+size,y),(x+size,y+size),(x,y+size),(x,y)])

class GeometryGuardTests(unittest.TestCase):
    def test_bad_contour_reverted_safe_reduction_kept(self):
        a=path(1,[(0,0),(5,0),(10,0),(10,10),(0,10),(0,0)])
        b=path(2,[(30,0),(35,0),(40,0),(40,10),(30,10),(30,0)])
        before=identify([a,b]);candidate=copy.deepcopy(before)
        candidate[0]['segments']=path(1,[(0,0),(10,10),(0,10),(10,0),(0,0)])['segments']
        candidate[1]['segments']=square(2,30)['segments']
        safe,reports=guarded(before,candidate,'test')
        byid={c['id']:c for c in safe}
        self.assertEqual(byid[1],before[0]);self.assertEqual(len(byid[2]['segments']),4)
        self.assertTrue(reports);self.assertEqual(before[0]['segments'],a['segments'])
    def test_removed_hole_restored_even_in_compound_shape(self):
        before=identify([square(1),square(1,2,2,2)])
        safe,r=guarded(before,before[:1],'test')
        self.assertEqual(len(safe),2);self.assertEqual(r[0]['kind'],'missing')
        self.assertEqual(r[0]['keys'],[[1]])
    def test_collapsed_closed_hole_restored(self):
        before=identify([square(1)]);candidate=identify([path(1,[(0,0),(10,0),(0,0)])])
        safe,r=guarded(before,candidate,'test')
        self.assertEqual(safe,before);self.assertIn('collapsed',{d['kind'] for d in r})
    def test_nesting_change_without_intersection_restores_only_changed_path(self):
        before=identify([square(1),square(2,2,2,2),square(3,30)])
        after=copy.deepcopy(before);after[1]['segments']=square(2,20,2,2)['segments']
        safe,r=guarded(before,after,'test')
        self.assertEqual({tuple(c['_guard_keys']):c for c in safe},{tuple(c['_guard_keys']):c for c in before})
        self.assertIn('nesting',{d['kind'] for d in r})
    def test_opening_a_closed_contour_is_rejected(self):
        before=identify([square(1)]);after=copy.deepcopy(before);after[0]['closed']=False
        safe,r=guarded(before,after,'test');self.assertEqual(safe,before);self.assertIn('closed',{d['kind'] for d in r})
    def test_same_location_old_defect_on_other_object_cannot_mask_new(self):
        before=identify([square(1),square(2,20)])
        old=[dict(kind='intersection',ids=[1],layer='CUT_OUT',point=[0,0])]
        new=[dict(kind='intersection',ids=[2],layer='CUT_OUT',point=[0,0])]
        self.assertTrue(regressions(before,before,old,new))
    def test_duplicate_defects_match_one_to_one(self):
        cs=identify([square(1)]);i=dict(kind='intersection',ids=[1],layer='CUT_OUT',point=[0,0])
        self.assertEqual(len(regressions(cs,cs,[i],[i,i])),1)
    def test_concave_bbox_does_not_count_as_nesting(self):
        outer=path(1,[(0,0),(10,0),(10,2),(2,2),(2,10),(0,10),(0,0)])
        self.assertEqual(nesting(identify([outer,square(2,5,5,1)])),set())
    def test_excluded_information_layers_not_guarded(self):
        cs=identify([square(1)]);cs[0]['layer']='INFO'
        self.assertEqual(guarded(cs,[],'test'),([],[]))
    def test_nesting_checked_across_operation_layers(self):
        before=identify([square(1),square(2,2,2,2)]);before[1]['layer']='CUT_IN'
        after=copy.deepcopy(before);after[1]['segments']=square(2,20,2,2)['segments']
        safe,r=guarded(before,after,'test')
        self.assertIn('nesting',{d['kind'] for d in r})
    def test_actual_dxf_open_flag_blocks_replacement(self):
        import json,tempfile,ezdxf
        from unittest.mock import patch
        from corel_alpha.worker import process
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);target=folder/'guard_alpha.dxf';target.write_bytes(b'previous')
            packet=dict(schema=1,product='CorelDXFAlpha',mode='export',units='mm',contours=[square(1)],target=str(target),optimize=False)
            (folder/'geometry.json').write_text(json.dumps(packet))
            read=ezdxf.readfile
            def opened(path):
                d=read(path);next(iter(d.modelspace())).closed=False;return d
            with patch('ezdxf.readfile',side_effect=opened):r=process(folder)
            self.assertTrue(r['blocked_export']);self.assertEqual(target.read_bytes(),b'previous')
            self.assertIn('closed',{d['kind'] for d in r['geometry_guard']})
    def test_cancel_never_accepts_incomplete_check(self):
        before=identify([square(1)]);after=copy.deepcopy(before);after[0]['segments']=square(1,1)['segments']
        with self.assertRaises(InterruptedError):guarded(before,after,'test',cancelled=lambda:True)

if __name__=='__main__':unittest.main()
