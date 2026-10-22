import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch
import urllib.error
import zipfile

from corel_export.setup_report import SetupReport, redact, send_report, SUPPORT_EMAIL, REPORT_ENDPOINT, msi_errors


class SetupReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.report = SetupReport('test', self.temp.name)
        key=patch('corel_export.setup_report.REPORT_ACCESS_KEY','public-test-form-key')
        key.start();self.addCleanup(key.stop)

    def response(self, payload):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(payload).encode()
        return response

    def test_prerequisite_failure_survives_temporary_probe_folder_removal(self):
        with tempfile.TemporaryDirectory() as probe:
            file=Path(probe)/'preflight.json'
            file.write_text(json.dumps({'kind':'vba','ok':False,'version':'25.2','message':'InitializeVBA failed'}))
            self.report.add('preflight',json.loads(file.read_text()),failed=True)
        saved=json.loads(self.report.json_path.read_text(encoding='utf-8-sig'))
        self.assertEqual(saved['events'][-1]['details']['version'],'25.2')
        self.assertTrue(self.report.failure)
        self.assertIn('InitializeVBA failed',self.report.text_path.read_text(encoding='utf-8-sig'))

    def test_hresult_and_full_exception_are_recorded(self):
        try:raise OSError(5,'Denied')
        except OSError as error:self.report.error('failure',error)
        saved=json.loads(self.report.json_path.read_text(encoding='utf-8-sig'))
        self.assertIn('Traceback',saved['events'][-1]['details']['traceback'])

    def test_redacts_paths_and_secrets(self):
        with patch.dict(os.environ,{'USERPROFILE':r'C:\Users\Designer','TEMP':r'C:\Users\Designer\Temp'}):
            value=redact({'message':r'C:\Users\Designer\Temp\probe.json C:\Users\Other\file token=secret',
                          'password':'hidden','serial':'hidden','version':'25.2'})
        self.assertNotIn('Designer',json.dumps(value));self.assertNotIn('Other',json.dumps(value))
        self.assertNotIn('secret',json.dumps(value));self.assertNotIn('password',value)
        self.assertEqual(value['version'],'25.2')

    def test_local_zip_contains_only_diagnostic_files(self):
        with zipfile.ZipFile(self.report.package()) as archive:
            self.assertEqual(set(archive.namelist()),{'report.json','report.txt'})

    def test_no_network_during_report_collection(self):
        with patch('corel_export.setup_report.urllib.request.urlopen') as http:
            self.report.add('failure','VBA',failed=True);self.report.package()
            http.assert_not_called()

    def test_send_contains_full_report_and_no_smtp_credentials(self):
        self.report.add('preflight',{'version':'25.1','message':'VBA unavailable'},failed=True)
        with patch('corel_export.setup_report.urllib.request.urlopen',return_value=self.response({'success':'true'})) as http:
            result=send_report(self.report)
        request=http.call_args.args[0];payload=json.loads(request.data)
        self.assertEqual(REPORT_ENDPOINT,request.full_url)
        self.assertIn('VBA unavailable',payload['message']);self.assertIn('25.1',payload['message'])
        self.assertEqual(payload['access_key'],'public-test-form-key')
        self.assertEqual(result['recipient'],SUPPORT_EMAIL)

    def test_http_success_with_false_body_is_not_marked_sent(self):
        with patch('corel_export.setup_report.urllib.request.urlopen',return_value=self.response({'success':'false','message':'Activation required'})):
            with self.assertRaises(RuntimeError):send_report(self.report)
        self.assertFalse(list(Path(self.temp.name).glob('*.delivery.json')))
        self.assertTrue(self.report.json_path.is_file())

    def test_timeout_retains_report_and_does_not_claim_delivery(self):
        with patch('corel_export.setup_report.urllib.request.urlopen',side_effect=TimeoutError('timeout')):
            with self.assertRaises(TimeoutError):send_report(self.report)
        self.assertTrue(self.report.archive_path.is_file())
        self.assertFalse(list(Path(self.temp.name).glob('*.delivery.json')))

    def test_missing_form_key_retains_report_without_network(self):
        with patch('corel_export.setup_report.REPORT_ACCESS_KEY',''), \
             patch('corel_export.setup_report.urllib.request.urlopen') as http:
            with self.assertRaises(RuntimeError):send_report(self.report)
            http.assert_not_called()
        self.assertTrue(self.report.archive_path.is_file())

    def test_confirmed_report_not_resent_but_new_failure_can_be_sent(self):
        with patch('corel_export.setup_report.urllib.request.urlopen',return_value=self.response({'success':True})) as http:
            send_report(self.report);send_report(self.report)
            self.assertEqual(http.call_count,1)
            self.report.add('another_failure','New exception',failed=True)
            send_report(self.report)
            self.assertEqual(http.call_count,2)

    def test_unwritable_log_does_not_abort_installer(self):
        with patch('corel_export.setup_report.os.replace',side_effect=PermissionError('No access')):
            self.assertFalse(self.report.add('failure','VBA',failed=True))
        self.assertIn('No access',self.report.storage_error)

    def test_system_contains_no_username_hostname_or_environment_dump(self):
        keys=set(self.report.data['system'])
        self.assertFalse(keys & {'username','hostname','environment','license','serial'})

    def test_msi_failure_codes_without_property_or_license_dump(self):
        folder=Path(self.temp.name)
        (folder/'vba.log').write_text('Error 1722. Package failure\nProperty(S): USERNAME=Designer\nError 1603 license key=secret\nMainEngineThread is returning 1603\n',encoding='utf-16')
        found=msi_errors(folder)
        self.assertIn('1722',str(found));self.assertIn('1603',str(found))
        self.assertNotIn('Designer',str(found));self.assertNotIn('secret',str(found))

    def test_default_unwritable_folder_falls_back_to_temp(self):
        original=os.replace
        primary=Path(self.temp.name)/'readonly'
        fallback=Path(self.temp.name)/'fallback'
        def replace(source,target):
            if Path(target).is_relative_to(primary):raise PermissionError('Primary denied')
            return original(source,target)
        with patch.dict(os.environ,{'LOCALAPPDATA':str(primary)}), \
             patch('corel_export.setup_report.tempfile.gettempdir',return_value=str(fallback)), \
             patch('corel_export.setup_report.os.replace',side_effect=replace):
            report=SetupReport('fallback-test')
        self.assertTrue(report.json_path.is_file())
        self.assertTrue(report.json_path.is_relative_to(fallback))
        self.assertIsNone(report.storage_error)
