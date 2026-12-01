"""Regression for hidden objects in an otherwise visible Corel layer."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from corel_export.vector_tools import prepare_export_request

class SnapshotVisibilityTests(unittest.TestCase):
    def session(self, folder, locked=False):
        app=SimpleNamespace()
        class Range(list):
            @property
            def Count(self):return len(self)
            def Add(self,shape):self.append(shape)
            def CreateSelection(self):
                # Corel silently omits hidden/locked objects; empty range is a no-op.
                if self:app.ActiveSelectionRange=Range(s for s in self if s.Visible and not s.Locked)
        layer=SimpleNamespace(Name='INFO',Visible=True)
        visible=SimpleNamespace(StaticID=1,Type=3,Visible=True,Locked=locked,Layer=layer)
        hidden=SimpleNamespace(StaticID=2,Type=3,Visible=False,Locked=False,Layer=layer)
        page=SimpleNamespace(Index=2,Shapes=[visible,hidden],Activate=lambda:None)
        app.CreateShapeRange=Range
        app.ActiveSelectionRange=Range([] if locked else [visible])
        app.CreateStructSaveAsOptions=SimpleNamespace
        def save(path,options):
            app.saved_ids=[s.StaticID for s in app.ActiveSelectionRange]
            Path(path).write_bytes(b'snapshot')
        doc=SimpleNamespace(FullFileName=str(Path(folder)/'drawing.cdr'),Dirty=False,ActivePage=page,
            MasterPage=SimpleNamespace(Layers=[]),Pages=lambda _:page,SaveAsCopy=save)
        doc.ClearSelection=lambda:setattr(app,'ActiveSelectionRange',Range())
        return SimpleNamespace(app=app,doc=doc,current=lambda:None)

    def test_hidden_info_is_omitted_and_original_selection_restored(self):
        with tempfile.TemporaryDirectory() as folder, patch('tempfile.gettempdir',return_value=folder):
            session=self.session(folder)
            request=Path(prepare_export_request(session,False))
            self.assertEqual(session.app.saved_ids,[1])
            self.assertEqual([s.StaticID for s in session.app.ActiveSelectionRange],[1])
            self.assertEqual(request.read_text(encoding='utf-16').splitlines()[2:],['page','1'])
            self.assertFalse(session.doc.Dirty)

    def test_visible_locked_object_is_not_silently_omitted(self):
        with tempfile.TemporaryDirectory() as folder, patch('tempfile.gettempdir',return_value=folder):
            session=self.session(folder,locked=True)
            with self.assertRaisesRegex(ValueError,'INFO .*ID 1'):
                prepare_export_request(session,False)
            self.assertFalse(hasattr(session.app,'saved_ids'))
            self.assertEqual(session.app.ActiveSelectionRange.Count,0)

    def test_all_hidden_objects_give_clear_error(self):
        with tempfile.TemporaryDirectory() as folder, patch('tempfile.gettempdir',return_value=folder):
            session=self.session(folder)
            session.doc.ActivePage.Shapes[0].Visible=False
            session.doc.ClearSelection()
            with self.assertRaisesRegex(ValueError,'нет видимых объектов'):
                prepare_export_request(session,False)
            self.assertFalse(hasattr(session.app,'saved_ids'))
