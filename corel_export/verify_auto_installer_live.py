"""Opt-in end-to-end EXE test. Installs locally; uses only an owned empty Corel."""
import hashlib
import gc
import json
from pathlib import Path
import subprocess
import sys
import time

from setup_corel import corel_executable, corel_running


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def wait_until(predicate, seconds, description):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.5)
    raise RuntimeError('Timeout: ' + description)


def close_owned_empty(app):
    import win32api
    import win32event
    import win32process
    if app.Documents.Count:
        raise RuntimeError('A document was opened during the test. Corel was left open; close it manually after saving.')
    _, pid = win32process.GetWindowThreadProcessId(int(app.FrameWork.MainFrameWindow.Handle))
    handle = win32api.OpenProcess(0x100000, False, pid)
    app.Quit()
    return handle


def finish_close(handle):
    import win32event
    gc.collect()
    try:
        # Release all COM references before waiting. Corel can keep its COM
        # server alive after closing the window while clients hold references.
        wait_until(lambda: win32event.WaitForSingleObject(handle, 0) == 0, 30, 'owned Corel shutdown')
    finally:
        handle.Close()


def main(installer, major):
    import win32com.client
    if corel_running():
        raise RuntimeError('Close Corel manually first. The live test never closes an existing user session.')
    installer = Path(installer).resolve(strict=True)
    executable = corel_executable(major)
    app = win32com.client.gencache.EnsureDispatch(f'CorelDRAW.Application.{major}')
    app.Visible = True
    assert app.Documents.Count == 0
    gms = Path(app.GMSManager.UserGMSPath)
    workspace = Path(app.UserWorkspacePath)
    runtime = gms / 'SkladCorelDXF_runtime'
    backups = workspace.parent / 'SkladDXF_backups'
    expected_runtime = Path(__file__).parent / 'dist/CorelDXF'
    results = []
    for scenario in ('open', 'closed'):
        # The second scenario starts after closing only the empty instance
        # launched by the first successful installation.
        if scenario == 'closed':
            closing = close_owned_empty(app)
            app = None
            finish_close(closing)
        before = set(backups.iterdir()) if backups.exists() else set()
        old_hash = digest(runtime / 'VectorTools.exe')
        process = subprocess.Popen([str(installer)])
        print('Started real EXE scenario:', scenario, flush=True)
        if scenario == 'open':
            time.sleep(8)
            assert process.poll() is None, 'Installer exited instead of waiting for Corel'
            assert (set(backups.iterdir()) if backups.exists() else set()) == before
            assert digest(runtime / 'VectorTools.exe') == old_hash
            print('PASS waiting: no installation writes while Corel is open', flush=True)
            closing = close_owned_empty(app)
            app = None
            finish_close(closing)
        deadline = time.monotonic() + 240
        last = time.monotonic()
        while process.poll() is None and time.monotonic() < deadline:
            time.sleep(.5)
            if time.monotonic() - last >= 10:
                print('Waiting for automatic install, macro verification and installer exit:', scenario, flush=True)
                last = time.monotonic()
        if process.poll() is None:
            raise RuntimeError('Installer did not close automatically. It was left open for inspection.')
        assert process.returncode == 0, process.returncode
        wait_until(corel_running, 20, 'automatic Corel launch')
        app = win32com.client.gencache.EnsureDispatch(f'CorelDRAW.Application.{major}')
        assert int(app.VersionMajor) == major
        assert app.InitializeVBA()
        assert app.GMSManager.RunMacro('SkladCorelDXF', 'ExportDXF.InstallationCheck') == 'SKLAD_DXF_OK'
        assert json.loads((runtime / 'corel-target.json').read_text()) == {'major': major}
        for tool in ('CorelDXF', 'VectorTools', 'HotkeySettings', 'UpdateCorelDXF'):
            assert digest(runtime / (tool + '.exe')) == digest(expected_runtime / (tool + '.exe')), tool
        created = set(backups.iterdir()) - before
        assert len(created) == 1, created
        backup = created.pop()
        assert (backup / 'manifest.json').is_file()
        results.append(dict(scenario=scenario, passed=True, corel_version=str(app.Version),
                            installer_closed=True, corel_launched=True, backup=str(backup)))
        print('PASS automatic install, backup, all four installed EXEs, Corel launch and installer exit:', scenario, flush=True)
    # Leave the final automatically launched Corel open, as the installer promises.
    output = Path(__file__).parent / 'build/compatibility/auto-installer-live-0.12.2.json'
    output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print('ALL REAL EXE SCENARIOS PASSED:', executable, flush=True)


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]))
