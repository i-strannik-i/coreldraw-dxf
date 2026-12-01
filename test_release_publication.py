import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from corel_alpha import publish_beta as release

class ReleasePublicationTests(unittest.TestCase):
    def package(self,folder,version='1.2.3'):
        data=b'verified installer';p=folder/('SetupCorelDXF-'+version+'.exe');p.write_bytes(data)
        info=dict(product='CorelDXF',channel='beta',version=version,file=p.name,size=len(data),sha256=hashlib.sha256(data).hexdigest(),corel_majors=[25,26,27])
        return p,info
    def test_shared_channel_advances_only_after_verified_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);installer,info=self.package(folder);target=folder/'shared'
            release.mirror_shared(installer,info,target)
            self.assertEqual(json.loads((target/release.MANIFEST).read_text()),info)
            self.assertEqual((target/info['file']).read_bytes(),installer.read_bytes())
    def test_corrupt_same_version_does_not_replace_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);installer,info=self.package(folder);target=folder/'shared';target.mkdir()
            (target/info['file']).write_bytes(b'changed')
            previous=dict(info,version='1.2.2');release.atomic_json(target/release.MANIFEST,previous)
            with self.assertRaises(ValueError):release.mirror_shared(installer,info,target)
            self.assertEqual(json.loads((target/release.MANIFEST).read_text()),previous)
    def test_shared_channel_cannot_be_downgraded(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);installer,info=self.package(folder);target=folder/'shared';target.mkdir()
            release.atomic_json(target/release.MANIFEST,dict(info,version='2.0.0'))
            with self.assertRaisesRegex(ValueError,'downgrade'):release.mirror_shared(installer,info,target)
            self.assertFalse((target/info['file']).exists())
    def test_source_allowlist_excludes_production_data_and_builds(self):
        paths=[p.relative_to(release.PROJECT).as_posix() for p in release.source_files()]
        self.assertIn('corel_alpha/AlphaPanel.cs',paths)
        self.assertIn('AGENTS.md',paths)
        self.assertTrue(all(not p.endswith(('.cdr','.dxf','.odt','.docx','.json','.exe')) and '/build/' not in p and '/dist/' not in p for p in paths))
    def test_redirect_strips_github_credential_on_other_host(self):
        import urllib.request
        req=urllib.request.Request('https://api.github.com/file',headers={'Authorization':'Bearer secret'})
        redirected=release.SafeRedirect().redirect_request(req,None,302,'found',{},'https://release-assets.githubusercontent.com/file')
        self.assertIsNone(redirected.get_header('Authorization'))

if __name__=='__main__':unittest.main()
