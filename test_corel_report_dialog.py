from pathlib import Path
import tempfile
import time
import tkinter as tk
import unittest
from unittest.mock import patch
from corel_export.report_dialog import show_report
from corel_export.setup_report import SetupReport


class ReportWindowTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=tk.Tk();self.root.withdraw();self.addCleanup(self.root.destroy)
        self.report=SetupReport('test',self.temp.name,component='plugin')
        self.report.add('export','failure',failed=True)
        self.window=show_report(self.root,self.report)
        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)
        controls=list(descendants(self.window))
        self.button=next(w for w in controls if w.winfo_class()=='TButton' and w['text']=='Отправить на почту')
        self.label=next(w for w in controls if w.winfo_class()=='TLabel' and w.cget('textvariable'))
    def wait_for(self, text):
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            self.root.update()
            if text in self.label.cget('text'):return
            time.sleep(.01)
        self.fail(self.label.cget('text'))
    def test_success_disables_repeat_button_only_after_actual_sender_reply(self):
        with patch('corel_export.report_dialog.send_report',return_value={'accepted':True}) as sender:
            self.button.invoke();self.wait_for('Сервис принял')
            sender.assert_called_once_with(self.report)
            self.assertEqual(str(self.button['state']),'disabled')
    def test_failure_preserves_report_and_allows_retry(self):
        with patch('corel_export.report_dialog.send_report',side_effect=TimeoutError('network')):
            self.button.invoke();self.wait_for('Приём не подтверждён')
        self.assertEqual(str(self.button['state']),'normal')
        self.assertTrue(self.report.json_path.is_file())
        with patch('corel_export.report_dialog.send_report',return_value={'accepted':True}):
            self.button.invoke();self.wait_for('Сервис принял')
    def test_opening_or_closing_report_never_sends_it(self):
        with patch('corel_export.report_dialog.send_report') as sender:
            self.root.update();self.window.destroy();sender.assert_not_called()
