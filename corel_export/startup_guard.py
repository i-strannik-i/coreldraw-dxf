"""Bounded GUI startup; recovery never terminates or changes CorelDRAW."""
import faulthandler
import os
from pathlib import Path
import subprocess
import sys
import threading
import time


def log_startup(message, stack=False):
    try:
        folder = Path(os.environ.get('LOCALAPPDATA', os.environ.get('TEMP', '.'))) / 'SkladCorelDXF'
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / 'startup.log'
        if path.exists() and path.stat().st_size > 65536:
            os.replace(path, folder / 'startup-previous.log')
        with path.open('a', encoding='utf-8') as stream:
            stream.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")} pid={os.getpid()} {message}\n')
            stream.flush()
            if stack:
                faulthandler.dump_traceback(file=stream, all_threads=True)
    except (OSError, RuntimeError):
        pass


class StartupGuard:
    def __init__(self, on_timeout, timeout=20):
        self.on_timeout = on_timeout
        self.timeout = timeout
        self.event = threading.Event()
        self.lock = threading.Lock()
        self.expired = False
        self.thread = threading.Thread(target=self._watch, name='DXF-startup-watchdog', daemon=True)

    def start(self):
        self.thread.start()
        return self

    def _watch(self):
        if self.event.wait(self.timeout):
            return
        with self.lock:
            if self.event.is_set():
                return
            self.expired = True
        self.on_timeout()

    def ready(self):
        with self.lock:
            if self.expired:
                return False
            self.event.set()
            return True


def wait_for_previous_process(pid, timeout_ms=10000):
    import win32api
    import win32event
    try:
        process = win32api.OpenProcess(0x100000, False, pid)
    except Exception:
        return True  # The previous process has already exited.
    try:
        return win32event.WaitForSingleObject(process, timeout_ms) == 0
    finally:
        process.Close()


def restart_command(attempt, pid):
    args = [sys.executable]
    if not getattr(sys, 'frozen', False):
        args.append(str(Path(__file__).with_name('vector_tools.py')))
    mode = next((arg for arg in sys.argv[1:] if arg in ('--export', '--check', '--join', '--help')), '--export')
    return args + [mode, '--startup-attempt', str(attempt), '--restart-after-pid', str(pid)]


def recover_startup(attempt):
    log_startup('startup timeout; attempt=' + str(attempt), stack=True)
    if attempt == 0:
        try:
            # The new process waits for this PID before taking the UI mutex.
            subprocess.Popen(restart_command(1, os.getpid()), env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1'))
            log_startup('automatic retry launched')
        except OSError as error:
            log_startup('retry launch failed: ' + str(error))
        else:
            os._exit(75)
    command=[sys.executable]
    if not getattr(sys,'frozen',False):command.append(str(Path(__file__).with_name('vector_tools.py')))
    try:
        subprocess.Popen(command+['--report-startup-failure'],env=dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT='1'))
    except OSError:
        pass
    else:
        os._exit(2)
    import ctypes
    ctypes.windll.user32.MessageBoxW(None,
        'CorelDRAW не ответил при подключении плагина.\n'
        'Сохраните чертежи и перезапустите Corel, затем нажмите DXF.\n'
        'Чертежи не изменялись. Подробности: %LOCALAPPDATA%\\SkladCorelDXF\\startup.log',
        'DXF — подключение к CorelDRAW', 0x10010)
    os._exit(2)
