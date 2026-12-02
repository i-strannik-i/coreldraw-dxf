"""Per-user native beta installer. No VBA, VSTA or elevation required."""
import csv
import ctypes
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import ttk
import winreg
import zipfile

try:
    from .workspace import merge_workspace
except ImportError:
    from workspace import merge_workspace
try:
    from corel_export.setup_report import SetupReport,send_report
except ImportError:
    from setup_report import SetupReport,send_report

VERSION='0.15.10'
HOME=Path(os.environ['LOCALAPPDATA'])/'CorelDXFAlpha'


def installations():
    result={}
    for major in (25,26,27):
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,f'CorelDRAW.Application.{major}\\CLSID') as key:clsid=winreg.QueryValue(key,None)
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,'CLSID\\'+clsid+'\\LocalServer32') as key:command=winreg.QueryValue(key,None)
            path=Path(command.split('"')[1] if command.startswith('"') else command.split(' /')[0])
            if path.is_file():result[major]=path
        except OSError:pass
    return result


def running():
    cp=subprocess.run(['tasklist','/FI','IMAGENAME eq CorelDRW.exe','/FO','CSV','/NH'],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,check=True)
    return any(row and row[0].lower()=='coreldrw.exe' for row in csv.reader(cp.stdout.decode('utf-8',errors='replace').splitlines()))


def install(package,major):
    if running():raise RuntimeError('Закройте CorelDRAW, сохранив документы.')
    draw=Path(os.environ['APPDATA'])/'Corel'/f'CorelDRAW Graphics Suite {major+1999}'/'Draw'
    workspace=draw/'Workspace';files=list(workspace.glob('*.cdws'))
    if not (workspace/'_default.cdws').exists():raise RuntimeError('Один раз откройте и закройте выбранную версию CorelDRAW, затем повторите установку.')
    base=HOME/str(major);base.mkdir(parents=True,exist_ok=True)
    target=base/'runtime';stage=Path(tempfile.mkdtemp(prefix='pending-',dir=base))
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S_%f');backup=HOME/'backups'/stamp;backup.mkdir(parents=True)
    if not stage.resolve().is_relative_to(HOME.resolve()) or not target.resolve().is_relative_to(HOME.resolve()):raise RuntimeError('Alpha runtime path escaped its own directory')
    changed=[];committed=[];old_runtime=None;runtime_committed=False;legacy_moved=[]
    try:
        shutil.copytree(package,stage,dirs_exist_ok=True)
        assembly=target/'CorelDXFAlpha.Panel.dll'
        for path in files:
            try:updated=merge_workspace(path.read_bytes(),assembly)
            except ValueError:
                if path.name=='_default.cdws':raise
                continue
            saved=backup/path.name;shutil.copy2(path,saved);changed.append((path,updated,saved))
        if running():raise RuntimeError('Corel запущен во время подготовки. Закройте его и повторите установку.')
        if target.exists():old_runtime=backup/'runtime';os.replace(target,old_runtime)
        os.replace(stage,target)
        runtime_committed=True
        for path,data,saved in changed:
            pending=path.with_suffix('.alpha-pending');pending.write_bytes(data);os.replace(pending,path);committed.append((path,saved))
        for name in ('SkladCorelDXF.gms','SkladCorelDXF_runtime'):
            legacy=draw/'GMS'/name
            if legacy.exists():
                if not legacy.resolve().is_relative_to((draw/'GMS').resolve()):raise RuntimeError('Legacy runtime path escaped GMS')
                saved=backup/'legacy'/name;saved.parent.mkdir(exist_ok=True);os.replace(legacy,saved);legacy_moved.append((legacy,saved))
        (backup/'manifest.json').write_text(json.dumps({'version':VERSION,'major':major,'runtime':str(target),'workspaces':[str(p) for p,_,_ in changed]},ensure_ascii=False,indent=2),encoding='utf-8')
        return backup
    except Exception:
        for legacy,saved in reversed(legacy_moved):os.replace(saved,legacy)
        for path,saved in reversed(committed):shutil.copy2(saved,path)
        if target.exists() and runtime_committed:
            if not target.resolve().is_relative_to(HOME.resolve()):raise RuntimeError('Unsafe Alpha rollback path')
            shutil.rmtree(target)
        if old_runtime is not None and old_runtime.exists():os.replace(old_runtime,target)
        raise
    finally:
        if stage.exists():
            if not stage.resolve().is_relative_to(HOME.resolve()):raise RuntimeError('Unsafe Alpha staging path')
            shutil.rmtree(stage)


def launch(exe):
    kernel=ctypes.windll.kernel32
    previous=ctypes.create_unicode_buffer(32768);kernel.GetDllDirectoryW(len(previous),previous)
    if getattr(sys,'frozen',False):kernel.SetDllDirectoryW(None)
    try:
        si=subprocess.STARTUPINFO();si.dwFlags|=subprocess.STARTF_USESHOWWINDOW;si.wShowWindow=3
        subprocess.Popen([str(exe)],startupinfo=si,env={k:v for k,v in os.environ.items() if not k.startswith('_PYI_')})
    finally:
        if getattr(sys,'frozen',False):kernel.SetDllDirectoryW(previous.value or None)


def main():
    found=installations()
    root=tk.Tk();root.title('CorelDXF Beta '+VERSION);root.geometry('680x470')
    frame=ttk.Frame(root,padding=22);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='CorelDXF Beta',font=('Segoe UI',22,'bold')).pack(anchor='w')
    ttk.Label(frame,text='Отдельная встроенная панель для CorelDRAW 2024–2026 x64.\nУстановка в профиль пользователя. Компонент VBA не требуется.',wraplength=620).pack(anchor='w',pady=12)
    choices={f'CorelDRAW {m+1999} (v{m})':m for m in found}
    version=tk.StringVar(value=list(choices)[-1] if choices else '')
    ttk.Combobox(frame,textvariable=version,values=list(choices),state='readonly').pack(fill='x')
    status=tk.StringVar(value='Сохраните документы. Если Corel открыт, установщик дождётся его закрытия.')
    ttk.Label(frame,textvariable=status,wraplength=620).pack(anchor='w',pady=16)
    logs=tk.Text(frame,height=8,wrap='word');logs.pack(fill='both',expand=True)
    row=ttk.Frame(frame);row.pack(fill='x',pady=(12,0))
    events=queue.Queue();cancel=threading.Event();state={'busy':False}
    report=SetupReport(VERSION,HOME/'install-logs',component='installer')
    def work():
        try:
            major=choices[version.get()];report.add('target',{'major':major,'executable':str(found[major])})
            while running():
                events.put(('status','Сохраните файлы и закройте CorelDRAW. Установка продолжится автоматически.'))
                if cancel.wait(1):raise InterruptedError('Ожидание отменено. Ничего не установлено.')
            events.put(('status','Установка панели и обработчика Alpha…'))
            bundled=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'alpha.zip'
            with tempfile.TemporaryDirectory(prefix='CorelDXFAlpha-setup-') as temp:
                folder=Path(temp)
                with zipfile.ZipFile(bundled) as archive:
                    for entry in archive.infolist():
                        if not (folder/entry.filename).resolve().is_relative_to(folder.resolve()):raise ValueError('Unsafe package path')
                    archive.extractall(folder)
                backup=install(folder,major)
            report.add('installed',{'backup':str(backup)});events.put(('status','Бета установлена. Запуск CorelDRAW…'));launch(found[major]);events.put(('done','Готово. В Corel появится панель CorelDXF Beta.'))
        except Exception as error:
            report.error('alpha_install',error);events.put(('error',str(error)))
    def start():
        if state['busy']:return
        if not choices:status.set('Не найден CorelDRAW 2024–2026 x64.');return
        state['busy']=True;cancel.clear();button.configure(state='disabled');threading.Thread(target=work,daemon=True).start()
    button=ttk.Button(row,text='Установить бету',command=start);button.pack(side='left')
    ttk.Button(row,text='Отменить ожидание',command=cancel.set).pack(side='left',padx=8)
    def copy():root.clipboard_clear();root.clipboard_append('CorelDXF Beta '+VERSION+'\n'+status.get()+'\n'+logs.get('1.0','end'))
    ttk.Button(row,text='Копировать журнал',command=copy).pack(side='right')
    def send():
        def worker():
            try:send_report(report);events.put(('status','Сервис принял отчёт для strannik.rvs@yandex.ru.'))
            except Exception as error:events.put(('status','Приём не подтверждён: '+str(error)))
        threading.Thread(target=worker,daemon=True).start()
    ttk.Button(frame,text='Отправить отчёт на почту',command=send).pack(anchor='w',pady=(8,0))
    def poll():
        while not events.empty():
            kind,text=events.get_nowait();status.set(text);logs.insert('end',text+'\n');logs.see('end')
            if kind in ('error','done'):state['busy']=False;button.configure(state='normal')
            if kind=='done':root.after(2200,root.destroy);return
        root.after(200,poll)
    def close():
        if state['busy']:cancel.set();status.set('Ожидаю завершения текущего этапа.');return
        root.destroy()
    root.protocol('WM_DELETE_WINDOW',close);root.after(200,poll);root.after(500,start);root.mainloop()


if __name__=='__main__':main()
