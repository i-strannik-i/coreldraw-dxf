import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from engine.save_outputs import publish_file, io_path


@unittest.skipUnless(os.name == 'nt', 'Windows path regression')
class LongPublicationTests(unittest.TestCase):
    def test_long_cyrillic_path_preserves_old_dxf_and_publishes_new(self):
        with tempfile.TemporaryDirectory(dir=io_path(tempfile.gettempdir())) as temp:
            folder = Path(temp) / ('Производство_' * 5) / ('Чертежи_' * 7) / ('Матрёшка_' * 7)
            io_path(folder).mkdir(parents=True)
            target = folder / ('Пэт молочный_' * 4 + '.dxf')
            self.assertGreater(len(str(target)), 260)
            io_path(target).write_bytes(b'previous DXF')
            source = Path(temp) / 'converted.dxf'
            source.write_bytes(b'validated new DXF')
            backup = publish_file(source, target)
            self.assertEqual(io_path(target).read_bytes(), b'validated new DXF')
            self.assertEqual(io_path(backup).read_bytes(), b'previous DXF')
            self.assertEqual(list(io_path(folder).glob('.cdr-import-*')), [])

    def test_backup_failure_does_not_replace_existing_dxf(self):
        with tempfile.TemporaryDirectory() as temp:
            source, target = Path(temp)/'source.dxf', Path(temp)/'target.dxf'
            source.write_bytes(b'new');target.write_bytes(b'old')
            with patch('engine.save_outputs.shutil.copyfileobj', side_effect=OSError('backup failed')):
                with self.assertRaises(OSError):publish_file(source, target)
            self.assertEqual(target.read_bytes(), b'old')
            self.assertEqual(list(Path(temp).glob('.cdr-import-*')), [])
