"""Run compiled capture restoration with deferred native activation doubles."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest


class NativeCaptureTests(unittest.TestCase):
    def test_delayed_activation_restores_page_and_rejects_wrong_document(self):
        root = Path(__file__).resolve().parent
        panel = root/'corel_alpha/dist/CorelDXFAlpha.Panel.dll'
        framework = Path(os.environ.get('WINDIR', 'C:/Windows'))/'Microsoft.NET/Framework64/v4.0.30319'
        if not panel.exists() or not (framework/'csc.exe').exists():
            self.skipTest('Build the Windows native panel first')
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);exe=folder/'CaptureNativeTest.exe'
            refs=[framework/'WPF'/n for n in ('PresentationFramework.dll','PresentationCore.dll','WindowsBase.dll')]
            subprocess.run([str(framework/'csc.exe'),'/nologo','/target:exe','/platform:x64',
                            '/out:'+str(exe),'/reference:'+str(panel),
                            *['/reference:'+str(p) for p in refs],'/reference:System.Xaml.dll',
                            '/reference:Microsoft.CSharp.dll',str(root/'test_alpha_capture_native.cs')],
                           check=True,capture_output=True)
            shutil.copy2(panel,folder/panel.name)
            for scenario in ('restore','refuse','no-color','disk-copy','dirty-copy','bad-copy-ids'):
                with self.subTest(scenario=scenario):
                    cp=subprocess.run([str(exe),str(folder/scenario),scenario],capture_output=True,text=True,timeout=15)
                    self.assertEqual(cp.returncode,0,cp.stdout+cp.stderr)


if __name__=='__main__':unittest.main()
