import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from corel_alpha import updates


class NativeUpdateTests(unittest.TestCase):
    def manifest(self,version='0.13.1',data=b'installer'):
        return dict(product='CorelDXF',channel='beta',version=version,file='SetupCorelDXF-'+version+'.exe',size=len(data),sha256=hashlib.sha256(data).hexdigest(),corel_majors=[25,26,27])
    def test_version_order_and_current(self):
        self.assertTrue(updates.validate(self.manifest('0.13.10'),'0.13.9',27)['available'])
        self.assertFalse(updates.validate(self.manifest('0.13.0'),'0.13.0',27)['available'])
        self.assertFalse(updates.validate(self.manifest('0.12.9'),'0.13.0',27)['available'])
    def test_invalid_manifest_and_product_are_rejected(self):
        for key,value in [('version','../bad'),('channel','alpha'),('product','other'),('file','../run.exe'),('size',-1),('sha256','bad'),('corel_majors',[25])]:
            m=self.manifest();m[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):updates.validate(m,'0.13.0',27)
    def test_shared_fallback_when_network_is_offline(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);(folder/updates.MANIFEST).write_text(json.dumps(self.manifest()))
            with patch.object(updates,'remote_manifest',side_effect=OSError('offline')):
                info=updates.check('0.13.0',27,folder)
            self.assertTrue(info['available']);self.assertEqual(info['_folder'],str(folder.resolve()))
    def test_highest_version_across_both_sources(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);(folder/updates.MANIFEST).write_text(json.dumps(self.manifest('0.13.1')))
            with patch.object(updates,'remote_manifest',return_value=self.manifest('0.13.2')):
                info=updates.check('0.13.0',27,folder)
            self.assertEqual(info['version'],'0.13.2');self.assertIn('/v0.13.2/',info['_url'])
    def test_stage_verifies_real_bytes_and_rejects_corruption(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);m=self.manifest();(folder/updates.MANIFEST).write_text(json.dumps(m));(folder/m['file']).write_bytes(b'installer')
            with patch.object(updates,'remote_manifest',side_effect=OSError('offline')),patch.object(updates,'shared_folder',return_value=folder):
                info=updates.check('0.13.0',27,folder);target=updates.stage(info,'0.13.0',27,folder/'cache');self.assertEqual(target.read_bytes(),b'installer')
                (folder/m['file']).write_bytes(b'corrupted')
                with self.assertRaises(ValueError):updates.stage(info,'0.13.0',27,folder/'other-cache')
                self.assertFalse(list((folder/'other-cache').glob('*.exe')))
    def test_changed_manifest_and_arbitrary_remote_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            m=self.manifest();m['_url']='https://evil.example/run.exe'
            with self.assertRaises(ValueError):updates.stage(m,'0.13.0',27,Path(temp))
            with self.assertRaises(ValueError):updates.urlopen('https://evil.example/manifest.json')
    def test_both_sources_unavailable_give_clear_error(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(updates,'remote_manifest',side_effect=OSError('offline')):
            with self.assertRaisesRegex(ValueError,'недоступна'):updates.check('0.13.0',27,Path(temp))
