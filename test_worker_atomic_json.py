import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from corel_alpha.worker import atomic_json


class AtomicStatusTests(unittest.TestCase):
    def test_transient_windows_sharing_violation_is_retried(self):
        import os
        real_replace=os.replace
        attempts=[]
        def replace(source,target):
            attempts.append(1)
            if len(attempts)<3:raise PermissionError('Windows sharing violation')
            return real_replace(source,target)
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'status.json';target.write_text('{"old":true}')
            with patch('corel_alpha.worker.os.replace',side_effect=replace),patch('corel_alpha.worker.time.sleep'):
                atomic_json(target,dict(state='done'))
            self.assertEqual(json.loads(target.read_text()),dict(state='done'))
            self.assertEqual(len(attempts),3)
            self.assertFalse(target.with_suffix('.writing').exists())

    def test_permanent_failure_is_bounded_and_preserves_previous_json(self):
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'status.json';target.write_text('{"old":true}')
            with patch('corel_alpha.worker.os.replace',side_effect=PermissionError('locked')) as replace,patch('corel_alpha.worker.time.sleep'):
                with self.assertRaises(PermissionError):atomic_json(target,dict(state='done'))
            self.assertEqual(replace.call_count,10)
            self.assertEqual(json.loads(target.read_text()),dict(old=True))


if __name__=='__main__':unittest.main()
