import tempfile,unittest,os
from pathlib import Path
from unittest.mock import patch
from engine.save_outputs import publish_file

class CloudPublicationTests(unittest.TestCase):
    def test_existing_file_is_preserved_without_reading_it(self):
        with tempfile.TemporaryDirectory() as folder:
            src=Path(folder)/'source.dxf';target=Path(folder)/'target.dxf'
            src.write_bytes(b'new validated DXF');target.write_bytes(b'old cloud DXF')
            identity=target.stat().st_ino
            original_open=Path.open
            def open_file(path,*args,**kwargs):
                if path.name=='target.dxf':raise OSError(22,'Cloud file unavailable')
                return original_open(path,*args,**kwargs)
            with patch.object(Path,'open',open_file):backup=Path(publish_file(src,target))
            self.assertEqual(backup.stat().st_ino,identity)
            self.assertEqual(backup.read_bytes(),b'old cloud DXF')
            self.assertEqual(target.read_bytes(),b'new validated DXF')
            self.assertEqual(list(Path(folder).glob('.cdr-import-*')),[])

    def test_failed_commit_restores_old_file(self):
        with tempfile.TemporaryDirectory() as folder:
            src=Path(folder)/'source.dxf';target=Path(folder)/'target.dxf'
            src.write_bytes(b'new');target.write_bytes(b'old');identity=target.stat().st_ino
            replace=os.replace
            def replace_file(source,destination):
                if Path(source).name.startswith('.cdr-import-'):raise PermissionError('Cannot commit new file')
                return replace(source,destination)
            with patch('engine.save_outputs.os.replace',side_effect=replace_file):
                with self.assertRaises(PermissionError):publish_file(src,target)
            self.assertEqual(target.read_bytes(),b'old')
            self.assertEqual(target.stat().st_ino,identity)
            self.assertEqual(list(Path(folder).glob('.cdr-import-*')),[])
            self.assertEqual(list((Path(folder)/'_cdr_import_backups').iterdir()),[])

    def test_failed_rollback_reports_preserved_old_file_location(self):
        with tempfile.TemporaryDirectory() as folder:
            src=Path(folder)/'source.dxf';target=Path(folder)/'target.dxf'
            src.write_bytes(b'new');target.write_bytes(b'old');replace=os.replace
            calls=[]
            def replace_file(source,destination):
                calls.append((source,destination))
                if len(calls)>1:raise PermissionError('Simulated provider failure')
                return replace(source,destination)
            with patch('engine.save_outputs.os.replace',side_effect=replace_file):
                with self.assertRaisesRegex(RuntimeError,'Прежний файл сохранён здесь:'):
                    publish_file(src,target)
            saved=list((Path(folder)/'_cdr_import_backups').iterdir())
            self.assertEqual(len(saved),1)
            self.assertEqual(saved[0].read_bytes(),b'old')
