"""Run the real compiled panel against a Corel API double; no Corel documents."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from corel_alpha.cutting import trash_plan
sys.path.insert(0,str(Path(__file__).resolve().parent/'engine'))
from corel_alpha.near_duplicates import near_duplicate_plan


class NativeQuarantineTests(unittest.TestCase):
    def test_real_panel_whole_partial_and_validation(self):
        root=Path(__file__).resolve().parent
        panel=root/'corel_alpha/dist/CorelDXFAlpha.Panel.dll'
        framework=Path(os.environ.get('WINDIR','C:/Windows'))/'Microsoft.NET/Framework64/v4.0.30319'
        if not panel.exists() or not (framework/'csc.exe').exists():
            self.skipTest('Build native panel on Windows first')
        def square(size,sid,x=0):
            points=[(x,0),(x+size,0),(x+size,size),(x,size),(x,0)]
            return dict(id=sid,layer='CUT_OUT',closed=True,segments=[['L',[a,a,b,b]] for a,b in zip(points,points[1:])])
        contours=[square(10,1),square(.3,1,3),square(.5,2,20)]
        data=dict(packet=dict(contours=contours),result=dict(trash_plan=trash_plan(contours,True)))
        with tempfile.TemporaryDirectory() as temp:
            temp=Path(temp);exe=temp/'NativeRelocationTest.exe'
            refs=[framework/'WPF'/n for n in ('PresentationFramework.dll','PresentationCore.dll','WindowsBase.dll')]
            subprocess.run([str(framework/'csc.exe'),'/nologo','/target:exe','/platform:x64','/out:'+str(exe),
                            *['/reference:'+str(p) for p in refs],'/reference:'+str(panel),
                            '/reference:System.Xaml.dll','/reference:Microsoft.CSharp.dll','/reference:System.Web.Extensions.dll',
                            str(root/'test_alpha_quarantine_native.cs')],check=True,capture_output=True)
            shutil.copy2(panel,temp/panel.name)
            packet=temp/'input.json';packet.write_text(json.dumps(data),encoding='utf-8')
            for scenario in ('move','locked','stale','focus','context','unsupported','unsupportedlocked','captureplan','restoreselection','exclusions','emptymessage'):
                with self.subTest(scenario=scenario):
                    cp=subprocess.run([str(exe),str(packet),scenario],capture_output=True,text=True,timeout=30)
                    self.assertEqual(cp.returncode,0,cp.stdout+cp.stderr)
            from corel_alpha.zero_separation import plan_zeros
            z=square(10,1);a=z['segments'][0][1][-1]
            z['segments'].insert(1,['L',[a,a,a,a]])
            zero_contours=[z,square(2,1,30),dict(id=2,layer='CUT_OUT',closed=False,segments=[['L',[[20,0]]*4]])]
            data=dict(packet=dict(contours=zero_contours,source='test.cdr'),result=dict(zero_plan=plan_zeros(zero_contours)))
            packet=temp/'input-zero.json';packet.write_text(json.dumps(data),encoding='utf-8')
            for scenario in ('zeros','zerosstale','zeroswrongdoc'):
                cp=subprocess.run([str(exe),str(packet),scenario],capture_output=True,text=True,timeout=30)
                self.assertEqual(cp.returncode,0,cp.stdout+cp.stderr)
            near=[square(10,1),square(10,1,.1),square(10,2,.15)]
            data=dict(packet=dict(contours=near),result=dict(near_duplicate_plan=near_duplicate_plan(near,True)))
            packet.write_text(json.dumps(data),encoding='utf-8')
            cp=subprocess.run([str(exe),str(packet),'move','near_duplicate_plan'],capture_output=True,text=True,timeout=30)
            self.assertEqual(cp.returncode,0,cp.stdout+cp.stderr)
            from corel_alpha.short_repair import propose
            c=square(10,1)
            a,b=c['segments'][0][1][0],c['segments'][0][1][-1];tiny=[.005,0]
            c['segments'][0:1]=[['L',[a,a,tiny,tiny]],['L',[tiny,tiny,b,b]]]
            repair_contours=[c,square(2,1,30)]
            plan=propose(repair_contours,.1)
            self.assertEqual(plan['count'],1)
            data=dict(packet=dict(contours=repair_contours),result=dict(repair_plan=plan,issues=[],marker_groups=[]))
            packet.write_text(json.dumps(data),encoding='utf-8')
            for scenario in ('repair','repairlocked','repairstale'):
                cp=subprocess.run([str(exe),str(packet),scenario],capture_output=True,text=True,timeout=30)
                self.assertEqual(cp.returncode,0,cp.stdout+cp.stderr)


if __name__=='__main__':unittest.main()
