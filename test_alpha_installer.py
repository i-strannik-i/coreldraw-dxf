import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from corel_alpha import setup_alpha as setup
import test_alpha_workspace as workspace_tests

class AlphaInstallerTests(unittest.TestCase):
    def fixtures(self,temp):
        base=Path(temp);home=base/'alpha';appdata=base/'appdata';workspace=appdata/'Corel/CorelDRAW Graphics Suite 2026/Draw/Workspace';workspace.mkdir(parents=True)
        data=workspace_tests.AlphaWorkspaceTests().data();(workspace/'_default.cdws').write_bytes(data)
        package=base/'package';package.mkdir();(package/'CorelDXFAlpha.Panel.dll').write_bytes(b'new panel')
        return home,appdata,workspace,package,data
    def test_running_corel_blocks_all_writes(self):
        with tempfile.TemporaryDirectory() as temp:
            home,appdata,workspace,package,data=self.fixtures(temp)
            with patch.object(setup,'HOME',home),patch.object(setup,'running',return_value=True),patch.dict(os.environ,APPDATA=str(appdata)):
                with self.assertRaises(RuntimeError):setup.install(package,27)
            self.assertFalse(home.exists());self.assertEqual((workspace/'_default.cdws').read_bytes(),data)
    def test_install_is_separate_and_has_backup(self):
        with tempfile.TemporaryDirectory() as temp:
            home,appdata,workspace,package,data=self.fixtures(temp)
            beta=workspace.parent/'GMS/SkladCorelDXF_runtime';beta.mkdir(parents=True);(beta/'VectorTools.exe').write_bytes(b'working beta')
            with patch.object(setup,'HOME',home),patch.object(setup,'running',return_value=False),patch.dict(os.environ,APPDATA=str(appdata)):
                backup=setup.install(package,27)
            self.assertEqual((backup/'_default.cdws').read_bytes(),data)
            self.assertEqual((home/'27/runtime/CorelDXFAlpha.Panel.dll').read_bytes(),b'new panel')
            self.assertFalse(beta.exists())
            self.assertEqual((backup/'legacy/SkladCorelDXF_runtime/VectorTools.exe').read_bytes(),b'working beta')
    def test_commit_failure_rolls_back_workspaces_and_alpha_runtime(self):
        with tempfile.TemporaryDirectory() as temp:
            home,appdata,workspace,package,data=self.fixtures(temp);(workspace/'second.cdws').write_bytes(data)
            runtime=home/'27/runtime';runtime.mkdir(parents=True);(runtime/'CorelDXFAlpha.Panel.dll').write_bytes(b'previous alpha')
            replace=os.replace;commits=[]
            def replace_file(source,dest):
                if str(source).endswith('.alpha-pending'):
                    commits.append(dest)
                    if len(commits)==2:raise PermissionError('Workspace locked')
                return replace(source,dest)
            with patch.object(setup,'HOME',home),patch.object(setup,'running',return_value=False),patch.dict(os.environ,APPDATA=str(appdata)),patch.object(setup.os,'replace',side_effect=replace_file):
                with self.assertRaises(PermissionError):setup.install(package,27)
            self.assertEqual((runtime/'CorelDXFAlpha.Panel.dll').read_bytes(),b'previous alpha')
            for file in workspace.glob('*.cdws'):self.assertEqual(file.read_bytes(),data)
    def test_alpha_upgrade_replaces_runtime_and_archives_macro(self):
        with tempfile.TemporaryDirectory() as temp:
            home,appdata,workspace,package,data=self.fixtures(temp)
            previous=home/'27/runtime';previous.mkdir(parents=True);(previous/'CorelDXFAlpha.Panel.dll').write_bytes(b'alpha')
            gms=workspace.parent/'GMS';gms.mkdir();(gms/'SkladCorelDXF.gms').write_bytes(b'macro')
            with patch.object(setup,'HOME',home),patch.object(setup,'running',return_value=False),patch.dict(os.environ,APPDATA=str(appdata)):
                backup=setup.install(package,27)
            self.assertEqual((previous/'CorelDXFAlpha.Panel.dll').read_bytes(),b'new panel')
            self.assertEqual((backup/'runtime/CorelDXFAlpha.Panel.dll').read_bytes(),b'alpha')
            self.assertEqual((backup/'legacy/SkladCorelDXF.gms').read_bytes(),b'macro')
            self.assertFalse((gms/'SkladCorelDXF.gms').exists())
