from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from corel_export.check_pipeline import export_check_result, SharedCheck
from corel_export.export_dxf import export_request, GeometryBlocked
from corel_export.vector_tools import prepare_export_request
import test_corel_layer_selection as layer_tests
import test_corel_shared_check as shared_tests


class TextExportTests(unittest.TestCase):
    def test_changing_text_to_unsupported_object_invalidates_cached_check(self):
        session = shared_tests.Session()
        session.skipped = [10]
        session.text_ids = [10]
        pipeline = SharedCheck(session)
        with patch('corel_export.check_pipeline.audit', return_value={'complete': True, 'issues': []}):
            pipeline.run(.1, False, None, lambda: False)
            session.text_ids = []
            second = pipeline.run(.1, False, None, lambda: False)
        self.assertFalse(second['reused'])
        self.assertIsNotNone(export_check_result(second)[1])

    def test_snapshot_restores_saved_document_identity_even_on_failure(self):
        for fails in (False, True):
            restored=[]
            class Range(list):
                @property
                def Count(self):return len(self)
                def Add(self, shape):self.append(shape)
                def CreateSelection(self):
                    app.ActiveSelectionRange=Range(self)
                    restored.append('select')
            shapes=Range([SimpleNamespace(Type=3,Visible=True,Layer=SimpleNamespace(Visible=True,Name='CUT_OUT')) for _ in range(2)])
            page=SimpleNamespace(Index=1, Shapes=shapes, Activate=lambda:restored.append('page'))
            doc = SimpleNamespace(FullFileName='original.cdr', Dirty=True,
                ActivePage=page, MasterPage=SimpleNamespace(Layers=[SimpleNamespace(Shapes=[SimpleNamespace(Type=9)])]), Pages=lambda i:page)
            def copy(*args):
                doc.FullFileName = 'snapshot.cdr'
                doc.Dirty = False
                if fails:
                    raise RuntimeError('copy failed')
                Path(args[0]).write_bytes(b'copy')
            doc.SaveAsCopy=copy
            app=SimpleNamespace(ActiveSelectionRange=Range(),CreateShapeRange=Range,CreateStructSaveAsOptions=SimpleNamespace)
            def clear():
                app.ActiveSelectionRange=Range()
                restored.append('clear')
            doc.ClearSelection=clear
            session = SimpleNamespace(current=lambda: None, doc=doc,app=app)
            if fails:
                with self.assertRaises(RuntimeError):
                    prepare_export_request(session, False)
            else:
                request=Path(prepare_export_request(session, False))
                self.assertTrue(request.is_file())
                self.assertEqual(request.read_text(encoding='utf-16').splitlines()[1], 'original.dxf')
                (request.parent/'snapshot.cdr').unlink();request.unlink();request.parent.rmdir()
            self.assertEqual(doc.FullFileName, 'original.cdr')
            self.assertTrue(doc.Dirty)
            self.assertEqual(restored, ['select', 'page', 'clear'])
            self.assertEqual(app.ActiveSelectionRange.Count, 0)

    def payload(self, skipped, text_ids):
        return dict(result={'complete': True, 'issues': []}, skipped=skipped, text_ids=text_ids,
                    duplicates_moved=0, reused=False)

    def test_only_text_may_wait_for_export_copy_validation(self):
        checked, error = export_check_result(self.payload([10, 11], [10, 11]))
        self.assertIsNone(error)
        self.assertEqual(checked['text_pending'], 2)
        _, error = export_check_result(self.payload([10, 11, 12], [10, 11]))
        self.assertIsNotNone(error)

    def test_incomplete_or_zero_source_still_blocks(self):
        for result in ({'complete': False, 'issues': []}, {'complete': True, 'issues': [{'kind': 'zero'}]}):
            payload = self.payload([10], [10])
            payload['result'] = result
            self.assertIsNotNone(export_check_result(payload)[1])

    def test_text_classification_does_not_accept_powerclip_or_bitmap(self):
        session = layer_tests.LayerSelectionTests().make_session()
        text, bitmap = session.page.Shapes[:2]
        text.Type = 6
        bitmap.Type = 5
        _, skipped = session.snapshot(False)
        self.assertEqual(session.text_ids, [text.StaticID])
        self.assertEqual(set(skipped), {text.StaticID, bitmap.StaticID})
        text.PowerClip = object()
        session.snapshot(False)
        self.assertEqual(session.text_ids, [])

    def test_outline_audit_cannot_be_replaced_by_clean_source_audit(self):
        for pending, outlined in ((1, 1), (0, 1)):
            with self.subTest(pending=pending), tempfile.TemporaryDirectory() as folder:
                folder = Path(folder)
                source = folder / 'snapshot.cdr'
                source.touch()
                request = folder / 'request.txt'
                target = folder / 'drawing.dxf'
                request.write_text(f'{source}\n{target}\npage\n', encoding='utf-16')
                clean = dict(complete=True, issues=[], text_pending=pending)
                report = {'text_objects_outlined': outlined, 'validation': {}, 'vector_check': {
                    'complete': True, 'issues': [{'kind': 'zero', 'layer': 'CUT_OUT'}]}}
                with patch('convert_cdr.convert', return_value=report) as convert, patch('save_outputs.publish_file') as publish:
                    with self.assertRaises(GeometryBlocked):
                        export_request(request, target, lambda *a, **kw: None, prechecked=clean)
                    if pending:
                        self.assertTrue(convert.call_args.kwargs['check_vectors'])
                    publish.assert_not_called()

    def test_outline_intersections_require_confirmation(self):
        from import_progress import ConversionCancelled
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            source = folder / 'snapshot.cdr'
            source.touch()
            request = folder / 'request.txt'
            target = folder / 'drawing.dxf'
            request.write_text(f'{source}\n{target}\npage\n', encoding='utf-16')
            checked = dict(complete=True, issues=[], text_pending=1)
            report = {'text_objects_outlined': 1, 'validation': {}, 'vector_check': {
                'complete': True, 'issues': [{'kind': 'intersection', 'layer': 'CUT_OUT'}]}}
            with patch('convert_cdr.convert', return_value=report), patch('save_outputs.publish_file') as publish:
                with self.assertRaises(ConversionCancelled):
                    export_request(request, target, lambda *a, **kw: None, lambda _: False, prechecked=checked)
                publish.assert_not_called()


if __name__ == '__main__':
    unittest.main()
