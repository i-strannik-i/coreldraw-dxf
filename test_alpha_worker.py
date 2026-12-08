import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from corel_alpha.worker import process,validate

class AlphaWorkerTests(unittest.TestCase):
    def packet(self,folder,mode='export'):
        points=[(0,0),(10,0),(10,8),(0,8),(0,0)]
        segments=[['L',[a,a,b,b]] for a,b in zip(points,points[1:])]
        return {'schema':1,'product':'CorelDXFAlpha','units':'mm','mode':mode,'optimize':True,'target':str(Path(folder)/'drawing_alpha.dxf'),'contours':[{'id':1,'layer':'CUT_OUT','rgb':[0,0,0],'closed':True,'segments':segments}]}
    def run_packet(self,folder,packet):
        (Path(folder)/'geometry.json').write_text(json.dumps(packet),encoding='utf-8');return process(folder)
    def test_export_and_backup_preserve_old_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            p=self.packet(folder);target=Path(p['target']);target.write_bytes(b'previous')
            r=self.run_packet(folder,p)
            self.assertEqual(r['entities'],1);self.assertEqual(Path(r['backup']).read_bytes(),b'previous')
            import ezdxf
            d=ezdxf.readfile(target);self.assertEqual(d.header['$INSUNITS'],4)
            self.assertFalse(list(d.modelspace().query('TEXT MTEXT')))
    def test_stage_identifiers_survive_fast_transitions(self):
        from unittest.mock import patch
        from corel_alpha import worker
        statuses=[];write=worker.atomic_json
        def capture(path,value):
            if Path(path).name=='status.json':statuses.append(value)
            return write(path,value)
        with tempfile.TemporaryDirectory() as folder,patch.object(worker,'atomic_json',side_effect=capture):
            p=self.packet(folder);p.update(join_enabled=True,route_enabled=True)
            self.run_packet(folder,p)
        phases=[]
        for item in statuses:
            phase=item.get('details',{}).get('phase')
            if phase and (not phases or phases[-1]!=phase):phases.append(phase)
        self.assertEqual(phases,['duplicates','near','trash','geometry','simplify','route','dxf','save'])

    def test_check_does_not_write_dxf(self):
        with tempfile.TemporaryDirectory() as folder:
            r=self.run_packet(folder,self.packet(folder,'check'))
            self.assertTrue(r['ok']);self.assertFalse(list(Path(folder).glob('*.dxf')))
    def test_mixed_contour_colors_and_assigned_layer_color_survive(self):
        import ezdxf
        with tempfile.TemporaryDirectory() as folder:
            p=self.packet(folder);p['warnings_accepted']=True
            c=p['contours'][0];c.update(rgb=[255,0,0],layer_rgb=[12,34,56])
            other=json.loads(json.dumps(c));other.update(id=2,rgb=[0,0,255]);p['contours'].append(other)
            self.run_packet(folder,p);d=ezdxf.readfile(p['target'])
            self.assertEqual(d.layers.get('CUT_OUT').rgb,(12,34,56))
            self.assertEqual([e.rgb for e in d.modelspace()],[(255,0,0),(0,0,255)])
    def test_uniform_stroke_layer_color_and_override(self):
        import ezdxf
        for override,expected in [(False,(250,90,20)),(True,(12,34,56))]:
            with self.subTest(override=override),tempfile.TemporaryDirectory() as folder:
                p=self.packet(folder);p['contours'][0].update(rgb=[250,90,20],layer_rgb=[12,34,56],layer_override_color=override)
                self.run_packet(folder,p);d=ezdxf.readfile(p['target'])
                self.assertEqual(d.layers.get('CUT_OUT').rgb,expected)
                self.assertEqual(next(iter(d.modelspace())).rgb,(250,90,20))
    def test_invalid_colors_are_rejected(self):
        for color in ([300,0,0],[True,0,0],[1,2],None):
            p=self.packet('x');p['contours'][0]['rgb']=color
            with self.subTest(color=color),self.assertRaises(ValueError):validate(p)
    def test_duplicate_requires_confirmation(self):
        with tempfile.TemporaryDirectory() as folder:
            p=self.packet(folder);c=json.loads(json.dumps(p['contours'][0]));c['id']=2;p['contours'].append(c)
            r=self.run_packet(folder,p);self.assertTrue(r['needs_confirmation']);self.assertFalse(Path(p['target']).exists())
            p['warnings_accepted']=True;r=self.run_packet(folder,p);self.assertEqual(r['entities'],2)
    def test_cancel_preserves_existing_dxf(self):
        with tempfile.TemporaryDirectory() as folder:
            p=self.packet(folder);target=Path(p['target']);target.write_bytes(b'previous');(Path(folder)/'cancel').touch()
            with self.assertRaises(InterruptedError):self.run_packet(folder,p)
            self.assertEqual(target.read_bytes(),b'previous')
    def test_incomplete_audit_is_not_reported_as_user_cancellation(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            p=self.packet(folder);target=Path(p['target']);target.write_bytes(b'previous')
            result=dict(complete=False,issues=[],layers=[dict(layer='CUT_OUT',complete=False,comparison_limit_reached=True)])
            with patch('corel_alpha.diagnostics.audit_alpha',return_value=result):
                with self.assertRaisesRegex(ValueError,'предел сравнений'):
                    self.run_packet(folder,p)
            self.assertEqual(target.read_bytes(),b'previous')
    def test_packet_rejects_invalid_units_and_nonfinite_points(self):
        p=self.packet('x');p['units']='inch'
        with self.assertRaises(ValueError):validate(p)
        p=self.packet('x');p['contours'][0]['segments'][0][1][0]=[float('nan'),0]
        with self.assertRaises(ValueError):validate(p)
    def test_beta_output_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            p=self.packet(folder);p['target']=str(Path(folder)/'drawing.dxf');Path(p['target']).write_bytes(b'beta')
            with self.assertRaises(ValueError):self.run_packet(folder,p)
            self.assertEqual(Path(p['target']).read_bytes(),b'beta')
    def test_native_beta_uses_source_dxf_name_with_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            p=self.packet(folder);p.update(channel='beta',source=str(Path(folder)/'source.cdr'),target=str(Path(folder)/'source.dxf'))
            Path(p['target']).write_bytes(b'old dxf');r=self.run_packet(folder,p)
            self.assertEqual(Path(r['backup']).read_bytes(),b'old dxf');self.assertEqual(r['saved_dxf'],p['target'])
    def test_native_beta_cannot_overwrite_unrelated_name(self):
        with tempfile.TemporaryDirectory() as folder:
            p=self.packet(folder);p.update(channel='beta',source=str(Path(folder)/'source.cdr'),target=str(Path(folder)/'unrelated.dxf'))
            with self.assertRaises(ValueError):self.run_packet(folder,p)
    def test_frozen_worker_has_no_com_connection(self):
        exe=Path('corel_alpha/dist/worker/CorelDXFAlpha.Worker.exe')
        if not exe.exists():self.skipTest('Build the alpha worker for frozen integration check')
        with tempfile.TemporaryDirectory() as folder:
            p=self.packet(folder);(Path(folder)/'geometry.json').write_text(json.dumps(p))
            cp=subprocess.run([str(exe.resolve()),folder],timeout=30)
            self.assertEqual(cp.returncode,0)
            r=json.loads((Path(folder)/'result.json').read_text());self.assertFalse(r['com_modules_loaded']);self.assertFalse(r['worker_corel_connected'])
