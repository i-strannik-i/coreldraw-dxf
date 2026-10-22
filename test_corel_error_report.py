from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from corel_export.error_report import write_error_report


class ErrorReportTests(unittest.TestCase):
    def test_named_report_beside_drawing_contains_error_and_operations(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);job=folder/'job';job.mkdir()
            operations=job/'operations.log';operations.write_text('Подготовка копии',encoding='utf-8-sig')
            target=folder/'Матрешка пэт 2мм.dxf'
            result=Path(write_error_report(job/'request.txt',target,'Traceback: failure',operations))
            self.assertEqual(result,folder/'error'/'Матрешка пэт 2мм_error.txt')
            text=result.read_text(encoding='utf-8-sig')
            self.assertIn('Traceback: failure',text);self.assertIn('Подготовка копии',text)
            self.assertIn(str(target),text)

    def test_unwritable_drawing_folder_falls_back_to_job(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);job=folder/'job';job.mkdir()
            (folder/'error').write_bytes(b'occupied by a file')
            result=Path(write_error_report(job/'request.txt',folder/'drawing.dxf','failure'))
            self.assertEqual(result,job/'error.txt')
            self.assertIn('failure',result.read_text(encoding='utf-8-sig'))

    def test_failed_report_does_not_hide_original_error(self):
        with patch('corel_export.error_report.io_path',side_effect=OSError('no access')):
            self.assertIsNone(write_error_report('job/request.txt','drawing.dxf','original failure'))
