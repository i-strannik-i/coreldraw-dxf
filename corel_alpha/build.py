"""Build the native CorelDXF beta panel, worker and installer."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile

root=Path(__file__).resolve().parent;project=root.parent
VERSION='0.15.22'


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--reuse-worker',action='store_true');args=parser.parse_args()
    dist=root/'dist';dist.mkdir(exist_ok=True)
    framework=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319'
    refs=[framework/'WPF'/n for n in ('PresentationFramework.dll','PresentationCore.dll','WindowsBase.dll')]
    subprocess.run([str(framework/'csc.exe'),'/nologo','/target:library','/platform:x64','/out:'+str(dist/'CorelDXFAlpha.Panel.dll'),
                    '/resource:'+str(root/'assets/film-layers-example.png')+',FilmLayersExample',*['/reference:'+str(p) for p in refs],'/reference:System.Xaml.dll','/reference:Microsoft.CSharp.dll','/reference:System.Web.Extensions.dll',str(root/'AlphaPanel.cs')],check=True)
    if not args.reuse_worker:
        subprocess.run([sys.executable,'-m','PyInstaller','--noconfirm','--onedir','--windowed','--name','CorelDXFAlpha.Worker',
                        '--paths',str(project),'--paths',str(project/'engine'),'--paths',str(project/'corel_export'),
                        '--exclude-module','win32com','--exclude-module','pythoncom','--exclude-module','corel_connection',
                        '--hidden-import','setup_report','--distpath',str(root/'build/worker'),'--workpath',str(root/'build/pyinstaller-worker'),
                        '--specpath',str(root/'build'),str(root/'worker.py')],check=True)
    shutil.copytree(root/'build/worker/CorelDXFAlpha.Worker',dist/'worker',dirs_exist_ok=True)
    archive=root/'build/alpha.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        z.write(dist/'CorelDXFAlpha.Panel.dll','CorelDXFAlpha.Panel.dll')
        for path in (dist/'worker').rglob('*'):
            if path.is_file():z.write(path,path.relative_to(dist))
        z.write(project/'LICENSE','LICENSE')
        z.write(root/'README_RU.txt','README_RU.txt')
        z.write(root/'assets/film-layers-example.png','film-layers-example.png')
        for filename in ('ПРАВИЛА_ЭКСПОРТА.txt','СПРАВКА_ПО_СЛОЯМ.txt'):
            z.write(project/filename,filename)
        licenses=project/'corel_export/package/CorelDXF_2024/licenses'
        for path in licenses.glob('*'):
            if path.is_file():z.write(path,'licenses/'+path.name)
    name='SetupCorelDXF-'+VERSION
    subprocess.run([sys.executable,'-m','PyInstaller','--noconfirm','--onefile','--windowed','--name',name,
                    '--paths',str(project/'corel_export'),'--paths',str(project/'engine'),'--add-data',str(archive)+';.',
                    '--distpath',str(dist),'--workpath',str(root/'build/setup'),'--specpath',str(root/'build'),str(root/'setup_alpha.py')],check=True)
    installer=dist/(name+'.exe')
    (dist/'CorelDXF-latest.json').write_text(json.dumps({'product':'CorelDXF','version':VERSION,'channel':'beta','architecture':'native-panel','file':installer.name,'size':installer.stat().st_size,'sha256':hashlib.sha256(installer.read_bytes()).hexdigest(),'corel_majors':[25,26,27]},indent=2),encoding='utf-8')
    (dist/'release-state.json').write_text(json.dumps({'version':VERSION,'status':'local_only','sha256':hashlib.sha256(installer.read_bytes()).hexdigest()},indent=2),encoding='utf-8')
    print('Local build only. To publish and verify both channels: python corel_alpha/publish_beta.py --publish',flush=True)


if __name__=='__main__':main()
