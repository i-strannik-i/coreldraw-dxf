import hashlib,json,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
from corel_alpha import publish_beta as release

class ReleasePublicationTests(unittest.TestCase):
    def test_local_commits_push_and_channel_fast_forward_exclude_private_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);remote=root/'remote.git';work=root/'work';other=root/'other'
            def run(folder,*args):
                return subprocess.run(['git',*args],cwd=folder,capture_output=True,text=True,check=True).stdout.strip()
            run(root,'init','--bare',str(remote));run(root,'clone',str(remote),str(work))
            run(work,'switch','-c','main');run(work,'config','user.name','Test');run(work,'config','user.email','test@example.invalid')
            (work/'releases').mkdir();(work/'releases/beta.json').write_text('{}');(work/'source.py').write_text('old')
            run(work,'add','source.py','releases/beta.json');run(work,'commit','-m','Initial');run(work,'push','origin','main')
            (work/'source.py').write_text('new');(work/'Правила экспорта.txt').write_text('rules');(work/'private.cdr').write_bytes(b'production drawing')
            with patch.object(release,'PROJECT',work),patch.object(release,'source_files',return_value=[work/'source.py',work/'Правила экспорта.txt']):
                sha=release.publish_local_sources('test')
                self.assertEqual(sha,run(work,'rev-parse','origin/main'))
                self.assertNotIn('private.cdr',run(work,'ls-files'))
                (work/'Правила экспорта.txt').write_text('updated rules')
                sha=release.publish_local_sources('test2')
                self.assertEqual(sha,run(work,'rev-parse','origin/main'))
                run(root,'clone','-b','main',str(remote),str(other))
                run(other,'config','user.name','Test');run(other,'config','user.email','test@example.invalid')
                info={'version':'test'};(other/'releases/beta.json').write_text(json.dumps(info))
                run(other,'add','releases/beta.json');run(other,'commit','-m','Channel');run(other,'push','origin','main')
                (work/'releases/beta.json').write_text(json.dumps(info))
                release.sync_local_channel(info)
                self.assertEqual(run(work,'rev-parse','HEAD'),run(work,'rev-parse','origin/main'))
                self.assertEqual(run(work,'diff','--name-only'),'')
                self.assertEqual((work/'private.cdr').read_bytes(),b'production drawing')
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
