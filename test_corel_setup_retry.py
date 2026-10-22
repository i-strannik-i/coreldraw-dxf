"""Shutdown races and retry in the same installer window."""
from pathlib import Path
import gc
import os
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import Mock, patch

from corel_export import setup_corel as setup


class ShutdownTests(unittest.TestCase):
    def test_reopened_corel_restarts_shutdown_wait(self):
        cancelled = Mock()
        cancelled.is_set.return_value = False
        cancelled.wait.return_value = False
        status = Mock()
        with patch.object(setup, 'corel_running', side_effect=[True, False, True, False, False, False]):
            self.assertTrue(setup.wait_for_corel_exit(cancelled, status))
        self.assertEqual(sum('продолжится автоматически' in call.args[0] for call in status.call_args_list), 2)

    def test_cancel_stops_wait_without_touching_corel(self):
        cancelled = threading.Event()
        def running():
            cancelled.set()
            return True
        with patch.object(setup, 'corel_running', side_effect=running):
            self.assertFalse(setup.wait_for_corel_exit(cancelled, Mock(), interval=0))

    def exercise_window(self, cancel_first=False, fail_first_probe=False, launch_fails=False):
        # Tk objects must be collected on their owner thread, including cycles
        # retained by callbacks from a previous test window.
        gc.collect()
        was_enabled = gc.isenabled()
        gc.disable()
        self.addCleanup(gc.collect)
        if was_enabled:
            self.addCleanup(gc.enable)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            state = {'running': True}
            preflight = {'ok': True, 'workspace_path': str(folder / 'Workspace'), 'gms_path': str(folder / 'GMS')}
            results = [preflight, {'ok': True}]
            if fail_first_probe:
                results.insert(0, {'ok': False, 'kind': 'corel', 'message': 'Corel ещё завершает работу.'})
            probe = Mock(side_effect=results)
            install = Mock(return_value=folder / 'backup')
            launch = Mock(side_effect=[OSError('test launch failure'), Mock()] if launch_fails else None)

            def drive(root):
                root.withdraw()
                real_destroy = root.destroy
                root.destroy = Mock()
                def descendants(widget):
                    for child in widget.winfo_children():
                        yield child
                        yield from descendants(child)
                widgets = list(descendants(root))
                button = next(w for w in widgets if isinstance(w, ttk.Button) and w.cget('text') == 'Определение версии…')
                def until(predicate):
                    end = time.monotonic() + 6
                    while time.monotonic() < end:
                        root.update()
                        if predicate():
                            return
                        time.sleep(.01)
                    self.fail('Installer did not reach expected state: ' + str(button.cget('text')))
                def waiting_message():
                    return any(isinstance(w, ttk.Label) and 'продолжится автоматически' in str(w.cget('text')) for w in widgets)
                try:
                    until(waiting_message)
                    probe.assert_not_called()
                    install.assert_not_called()
                    if cancel_first:
                        button.invoke()
                        until(lambda: button.cget('text') == 'Проверить и установить')
                        install.assert_not_called()
                        state['running'] = False
                        button.invoke()
                    else:
                        state['running'] = False
                    if fail_first_probe:
                        until(lambda: button.cget('text') == 'Проверить и установить')
                        install.assert_not_called()
                        button.invoke()
                    if launch_fails:
                        until(lambda: button.cget('text') == 'Повторить запуск CorelDRAW')
                        root.destroy.assert_not_called()
                        button.invoke()
                    until(lambda: root.destroy.called)
                    install.assert_called_once()
                    self.assertEqual(probe.call_args.kwargs['major'], 27)
                    self.assertEqual(launch.call_args.args[0], [str(folder / 'CorelDRW.exe')])
                finally:
                    for timer in root.tk.call('after', 'info'):
                        root.after_cancel(timer)
                    real_destroy()

            with patch.object(setup, 'detect_installations', return_value=({27: folder / 'CorelDRW.exe'}, 27)), \
                    patch.object(setup, 'corel_executable', return_value=folder / 'CorelDRW.exe'), \
                    patch.object(setup, 'corel_running', side_effect=lambda: state['running']), \
                    patch.object(setup, 'run_probe', probe), patch.object(setup, 'install', install), \
                    patch.object(setup.subprocess, 'Popen', launch), \
                    patch.object(setup.zipfile, 'ZipFile') as archive, \
                    patch.object(tk.Tk, 'mainloop', drive):
                archive.return_value.__enter__.return_value.namelist.return_value = []
                setup.main()

    def test_closing_corel_continues_in_original_window(self):
        self.exercise_window()

    def test_cancel_then_retry_in_original_window(self):
        self.exercise_window(cancel_first=True)

    def test_failed_probe_then_retry_in_original_window(self):
        self.exercise_window(fail_first_probe=True)

    def test_launch_failure_keeps_window_and_retry_does_not_reinstall(self):
        self.exercise_window(launch_fails=True)


class DetectionTests(unittest.TestCase):
    def detect(self, majors, paths):
        with patch.object(setup, 'discover', return_value=majors), \
                patch.object(setup, 'corel_executable', side_effect=lambda major: Path(f'C:/Corel/{major}/CorelDRW.exe')), \
                patch.object(setup, 'running_corel_paths', return_value=paths):
            return setup.detect_installations()

    def test_single_version_without_running_corel(self):
        self.assertEqual(self.detect([25], [])[1], 25)

    def test_running_2024_preferred_over_installed_2026(self):
        self.assertEqual(self.detect([25, 27], ['c:/corel/25/CORELDRW.EXE'])[1], 25)

    def test_newest_version_when_corel_is_closed(self):
        self.assertEqual(self.detect([25, 26, 27], [])[1], 27)

    def test_multiple_running_versions_require_selection(self):
        self.assertIsNone(self.detect([25, 27], ['C:/Corel/25/CorelDRW.exe', 'C:/Corel/27/CorelDRW.exe'])[1])

    def test_unknown_running_process_requires_selection(self):
        self.assertIsNone(self.detect([27], [None])[1])

    def test_unsupported_versions_do_not_start_installation(self):
        with self.assertRaises(RuntimeError):
            self.detect([24], [])

    def test_invalid_64_bit_installation_is_skipped(self):
        with patch.object(setup, 'discover', return_value=[25, 27]), \
                patch.object(setup, 'corel_executable', side_effect=[RuntimeError('32 bit'), Path('C:/Corel/27/CorelDRW.exe')]), \
                patch.object(setup, 'running_corel_paths', return_value=[]):
            executables, major = setup.detect_installations()
        self.assertEqual(major, 27)
        self.assertEqual(list(executables), [27])


class LaunchTests(unittest.TestCase):
    def exercise_frozen_launch(self, fails=False):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            bundle = folder / '_MEI123'
            executable = folder / 'Corel/CorelDRW.exe'
            previous = str(bundle)
            state = {'dll_path': previous}
            kernel = Mock()
            def get_directory(size, buffer):
                buffer.value = previous
                return len(previous)
            def set_directory(value):
                state['dll_path'] = value
                return 1
            kernel.GetDllDirectoryW.side_effect = get_directory
            kernel.SetDllDirectoryW.side_effect = set_directory
            def spawn(args, **kwargs):
                self.assertIsNone(state['dll_path'])
                self.assertNotIn('_PYI_ARCHIVE_FILE', kwargs['env'])
                self.assertEqual(kwargs['env']['PATH'], str(folder / 'system'))
                self.assertEqual(kwargs['env']['KEEP'], 'unchanged')
                self.assertEqual(kwargs['cwd'], str(executable.parent))
                if fails:
                    raise OSError('launch failed')
                return 'child'
            environment = {'PATH': os.pathsep.join([str(bundle), str(bundle / 'dlls'), str(folder / 'system')]),
                           '_PYI_ARCHIVE_FILE': 'installer.exe', 'KEEP': 'unchanged'}
            with patch.object(sys, 'frozen', True, create=True), \
                    patch.object(sys, '_MEIPASS', str(bundle), create=True), \
                    patch.dict(os.environ, environment, clear=True), \
                    patch.object(setup.ctypes, 'WinDLL', return_value=kernel), \
                    patch.object(setup.subprocess, 'Popen', side_effect=spawn):
                if fails:
                    with self.assertRaises(OSError):
                        setup.launch_corel(executable)
                else:
                    self.assertEqual(setup.launch_corel(executable), 'child')
                self.assertEqual(os.environ['_PYI_ARCHIVE_FILE'], 'installer.exe')
            self.assertEqual(state['dll_path'], previous)

    def test_corel_does_not_inherit_temporary_installer_libraries(self):
        self.exercise_frozen_launch()

    def test_dll_path_restored_when_launch_fails(self):
        self.exercise_frozen_launch(fails=True)


if __name__ == '__main__':
    unittest.main()
