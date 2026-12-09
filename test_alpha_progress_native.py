"""Exercise the compiled export window's progress, decision and outcome states."""
import os,shutil,subprocess,tempfile,unittest
from pathlib import Path

class NativeProgressTests(unittest.TestCase):
    def test_native_host_filter_cannot_stall_wpf_queue(self):
        root=Path(__file__).resolve().parent;panel=root/'corel_alpha/dist/CorelDXFAlpha.Panel.dll'
        framework=Path(os.environ.get('WINDIR','C:/Windows'))/'Microsoft.NET/Framework64/v4.0.30319'
        if not panel.exists() or not (framework/'csc.exe').exists():self.skipTest('Windows native build required')
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp);exe=tmp/'NativeMessagePumpTest.exe'
            subprocess.run([str(framework/'csc.exe'),'/nologo','/target:exe','/platform:x64','/out:'+str(exe),
                '/reference:'+str(panel),*['/reference:'+str(framework/'WPF'/n) for n in ('PresentationFramework.dll','PresentationCore.dll','WindowsBase.dll')],
                '/reference:System.Xaml.dll',str(root/'test_alpha_native_message_pump.cs')],check=True,capture_output=True)
            shutil.copy2(panel,tmp/panel.name)
            for mode in ('cancel','empty-document','window-filter'):
                with self.subTest(mode=mode):
                    result=subprocess.run([str(exe),mode],capture_output=True,text=True,timeout=20)
                    self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_cold_launch_returns_to_native_host_cancels_and_repeats(self):
        root=Path(__file__).resolve().parent;panel=root/'corel_alpha/dist/CorelDXFAlpha.Panel.dll'
        framework=Path(os.environ.get('WINDIR','C:/Windows'))/'Microsoft.NET/Framework64/v4.0.30319'
        if not panel.exists() or not (framework/'csc.exe').exists():self.skipTest('Windows native build required')
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp);exe=tmp/'ExportLaunchNativeTest.exe'
            subprocess.run([str(framework/'csc.exe'),'/nologo','/target:exe','/platform:x64','/out:'+str(exe),
                '/reference:'+str(panel),*['/reference:'+str(framework/'WPF'/n) for n in ('PresentationFramework.dll','PresentationCore.dll','WindowsBase.dll')],
                '/reference:System.Xaml.dll',str(root/'test_alpha_export_launch_native.cs')],check=True,capture_output=True)
            shutil.copy2(panel,tmp/panel.name)
            for mode in ('cancel','empty-document','check-cancel','check-empty-document'):
                with self.subTest(mode=mode):
                    result=subprocess.run([str(exe),mode],capture_output=True,text=True,timeout=20)
                    self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_progress_confirmation_cancellation_and_results(self):
        root=Path(__file__).resolve().parent;panel=root/'corel_alpha/dist/CorelDXFAlpha.Panel.dll'
        framework=Path(os.environ.get('WINDIR','C:/Windows'))/'Microsoft.NET/Framework64/v4.0.30319'
        if not panel.exists() or not (framework/'csc.exe').exists():self.skipTest('Windows native build required')
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp);exe=tmp/'ProgressNativeTest.exe'
            subprocess.run([str(framework/'csc.exe'),'/nologo','/target:exe','/platform:x64','/out:'+str(exe),
                '/reference:'+str(panel),*['/reference:'+str(framework/'WPF'/n) for n in ('PresentationFramework.dll','PresentationCore.dll','WindowsBase.dll')],
                '/reference:System.Xaml.dll',str(root/'test_alpha_progress_native.cs')],check=True,capture_output=True)
            shutil.copy2(panel,tmp/panel.name)
            for mode in ('success','cancel','failure','check-success','check-cancel','check-failure','optimize'):
                with self.subTest(mode=mode):
                    result=subprocess.run([str(exe),mode,str(tmp)],capture_output=True,text=True,timeout=20)
                    self.assertEqual(result.returncode,0,result.stdout+result.stderr)

if __name__=='__main__':unittest.main()
