"""Check text export on disposable documents and a copy of the open drawing."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import shutil
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import corel_connection
from export_dxf import export_request, read_request
from import_progress import ConversionCancelled
from vector_tools import CorelSession, prepare_export_request
from check_pipeline import export_check_result


def main(major):
    import ezdxf
    with patch.object(corel_connection, 'configured_major', return_value=major):
        app = corel_connection.connect()
        previous = app.ActiveDocument if app.Documents.Count else None
        before = (previous.FullFileName, previous.Dirty, previous.ActivePage.Index,
                  tuple(int(s.StaticID) for s in app.ActiveSelectionRange)) if previous is not None else None
        doc = app.CreateDocument()
        doc.Unit = 3
        try:
            with tempfile.TemporaryDirectory(prefix='CorelDXF-outline-test-') as temp:
                folder = Path(temp)
                doc.ActivePage.CreateLayer('CUT_OUT').CreateRectangle2(0, 0, 50, 40)
                info = doc.ActivePage.CreateLayer('INFO').CreateArtisticText(0, 60, 'INFO Тест')
                labels = doc.ActivePage.CreateLayer('LABELS')
                text = labels.CreateArtisticText(0, 100, 'AB12')
                text.Rotate(25)
                paragraph = labels.CreateParagraphText(0, 140, 100, 120, 'Paragraph test')
                text_ids = [int(text.StaticID), int(paragraph.StaticID)]
                checked, error = export_check_result(dict(result={'complete': True, 'issues': []},
                    skipped=text_ids, text_ids=text_ids, duplicates_moved=0, reused=False))
                assert error is None
                source = folder / 'snapshot.cdr'
                options = app.CreateStructSaveAsOptions()
                options.Filter = 1795
                options.EmbedVBAProject = False
                doc.SaveAsCopy(str(source), options)
                old_hash = hashlib.sha256(source.read_bytes()).hexdigest()
                request = folder / 'request.txt'
                target = folder / 'outlined.dxf'
                request.write_text(f'{source}\n{target}\npage\n1\n', encoding='utf-16')
                # These unrelated labels are expected not to intersect.
                report = export_request(request, target, lambda *a, **kw: None, prechecked=checked)
                drawing = ezdxf.readfile(target)
                assert not list(drawing.modelspace().query('TEXT MTEXT'))
                assert len(drawing.modelspace().query('LWPOLYLINE[layer=="INFO"]')) > 0
                assert len(drawing.modelspace().query('LWPOLYLINE[layer=="LABELS"]')) > 0
                assert report['text_objects_outlined'] == 3
                assert report['vector_check']['complete']
                assert info.Type == text.Type == paragraph.Type == 6
                assert hashlib.sha256(source.read_bytes()).hexdigest() == old_hash
                print('PASS INFO, rotated and paragraph text become curves; live text and source unchanged', flush=True)
        finally:
            doc.Dirty = False
            doc.Close()
            if previous is not None:
                previous.Activate()
                assert before == (previous.FullFileName, previous.Dirty, previous.ActivePage.Index,
                                  tuple(int(s.StaticID) for s in app.ActiveSelectionRange))
        if previous is not None and '--current' in sys.argv:
            session = CorelSession()
            _, skipped = session.snapshot(False)
            unsupported = [sid for sid in skipped if sid not in session.text_ids]
            assert not unsupported, unsupported
            source_path = Path(previous.FullFileName)
            source_hash = hashlib.sha256(source_path.read_bytes()).hexdigest() if source_path.is_file() else None
            folder = Path(tempfile.mkdtemp(prefix='CorelDXF-current-outlined-'))
            source = folder / 'snapshot.cdr'
            prepared = Path(prepare_export_request(session, False))
            snapshot, _, _, page = read_request(prepared)
            shutil.copy2(snapshot, source)
            request = folder / 'request.txt'
            target = folder / 'checked.dxf'
            request.write_text(f'{source}\n{target}\npage\n{page}\n', encoding='utf-16')
            last = [0.0]
            def progress(stage, **info):
                if time.monotonic() - last[0] > 5:
                    print(stage, info, flush=True)
                    last[0] = time.monotonic()
            checked = dict(complete=True, issues=[], text_pending=len(session.text_ids))
            try:
                report = export_request(request, target, progress, lambda _: False, prechecked=checked)
                print('PASS CURRENT', json.dumps({'text_objects': report['text_objects_outlined'],
                    'entities': report['entities'], 'check_complete': report['vector_check']['complete'],
                    'issues': dict(Counter(i['kind'] for i in report['vector_check']['issues'])),
                    'test_dxf': str(target)}, ensure_ascii=False), flush=True)
            except ConversionCancelled:
                print('CURRENT requires warning confirmation; no production DXF written', flush=True)
                report = json.loads((folder / 'output/report.json').read_text(encoding='utf-8'))
                print('CURRENT WARNINGS', Counter(i['kind'] for i in report['vector_check']['issues']), flush=True)
            drawing = ezdxf.readfile(folder / 'output/drawing.dxf')
            assert not list(drawing.modelspace().query('TEXT MTEXT'))
            assert source_hash is None or hashlib.sha256(source_path.read_bytes()).hexdigest() == source_hash
            assert before == (previous.FullFileName, previous.Dirty, previous.ActivePage.Index,
                              tuple(int(s.StaticID) for s in app.ActiveSelectionRange))
            assert all(previous.ActivePage.FindShape(StaticID=sid).Type == 6 for sid in session.text_ids)
            print('PASS CURRENT source drawing, text types, selection and saved file preserved', flush=True)


if __name__ == '__main__':
    main(int(sys.argv[1]))
