import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from corel_export.startup_guard import StartupGuard, recover_startup, restart_command, wait_for_previous_process


class StartupTests(unittest.TestCase):
    def test_real_recovery_child_waits_for_old_process_and_mutex(self):
        import uuid
        name = 'Local\\CorelDXFRecoveryTest-' + uuid.uuid4().hex
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            marker = folder / 'recovered.txt'
            child = folder / 'retry.py'
            child.write_text("""import os,sys,win32api,win32event,winerror
from corel_export.startup_guard import wait_for_previous_process
assert wait_for_previous_process(int(sys.argv[1]))
h=win32event.CreateMutex(None,False,os.environ['DXF_TEST_MUTEX'])
assert win32api.GetLastError()!=winerror.ERROR_ALREADY_EXISTS
open(os.environ['DXF_TEST_MARKER'],'w').write('recovered')
win32api.CloseHandle(h)
""", encoding='utf-8')
            script = """import os,sys,time,win32event
import corel_export.startup_guard as guard
h=win32event.CreateMutex(None,False,os.environ['DXF_TEST_MUTEX'])
guard.restart_command=lambda attempt,pid:[sys.executable,os.environ['DXF_TEST_CHILD'],str(pid)]
guard.StartupGuard(lambda:guard.recover_startup(0),timeout=.1).start()
time.sleep(5)
"""
            env = dict(os.environ, DXF_TEST_MUTEX=name, DXF_TEST_MARKER=str(marker), DXF_TEST_CHILD=str(child),
                       LOCALAPPDATA=str(folder), PYTHONPATH=str(Path.cwd()))
            completed = subprocess.run([sys.executable, '-c', script], env=env, timeout=4)
            self.assertEqual(completed.returncode, 75)
            deadline = time.monotonic() + 4
            while not marker.exists() and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertTrue(marker.exists(), 'Recovery child did not acquire the released mutex')
            self.assertEqual(marker.read_text(), 'recovered')

    def test_ready_window_is_not_restarted_during_later_operations(self):
        expired = Mock()
        guard = StartupGuard(expired, timeout=.03).start()
        self.assertTrue(guard.ready())
        guard.thread.join(1)
        expired.assert_not_called()

    def test_hung_startup_times_out_once_and_late_ready_cannot_hide_it(self):
        expired = threading.Event()
        guard = StartupGuard(expired.set, timeout=.01).start()
        self.assertTrue(expired.wait(1))
        self.assertFalse(guard.ready())
        self.assertTrue(guard.expired)
        guard.thread.join(1)

    def test_retry_preserves_tab_and_waits_for_old_pid(self):
        with patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'argv', ['VectorTools.exe', '--join']):
            command = restart_command(1, 1234)
        self.assertIn('--join', command)
        self.assertEqual(command[-4:], ['--startup-attempt', '1', '--restart-after-pid', '1234'])

    def test_first_timeout_retries_only_plugin_without_closing_corel(self):
        with patch('corel_export.startup_guard.log_startup'), \
                patch('corel_export.startup_guard.subprocess.Popen') as launch, \
                patch('corel_export.startup_guard.os._exit', side_effect=SystemExit) as exit_process:
            with self.assertRaises(SystemExit):
                recover_startup(0)
        self.assertEqual(launch.call_count, 1)
        self.assertEqual(launch.call_args.kwargs['env']['PYINSTALLER_RESET_ENVIRONMENT'], '1')
        exit_process.assert_called_once_with(75)

    def test_second_timeout_reports_error_instead_of_retry_loop(self):
        with patch('corel_export.startup_guard.log_startup'), \
                patch('corel_export.startup_guard.subprocess.Popen') as launch, \
                patch('ctypes.windll.user32.MessageBoxW') as message, \
                patch('corel_export.startup_guard.os._exit', side_effect=SystemExit) as exit_process:
            with self.assertRaises(SystemExit):
                recover_startup(1)
        launch.assert_called_once()
        self.assertIn('--report-startup-failure',launch.call_args.args[0])
        self.assertNotIn('--startup-attempt',launch.call_args.args[0])
        message.assert_not_called()
        exit_process.assert_called_once_with(2)

    def test_waiter_does_not_continue_before_previous_process_exits(self):
        process = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(.3)'])
        self.assertFalse(wait_for_previous_process(process.pid, timeout_ms=1))
        process.wait(timeout=3)
        self.assertTrue(wait_for_previous_process(process.pid, timeout_ms=1))

    def test_actual_hung_child_exits_and_releases_its_single_instance_mutex(self):
        import uuid
        import win32api
        import win32event
        name = 'Local\\CorelDXFStartupTest-' + uuid.uuid4().hex
        script = """import os,time,win32event
from corel_export.startup_guard import StartupGuard
mutex=win32event.CreateMutex(None,False,os.environ['DXF_TEST_MUTEX'])
StartupGuard(lambda:os._exit(75),timeout=.1).start()
time.sleep(5)
"""
        completed = subprocess.run([sys.executable, '-c', script], env=dict(os.environ, DXF_TEST_MUTEX=name), timeout=4)
        self.assertEqual(completed.returncode, 75)
        with self.assertRaises(Exception):
            handle = win32event.OpenMutex(0x100000, False, name)
            win32api.CloseHandle(handle)


if __name__ == '__main__':
    unittest.main()
