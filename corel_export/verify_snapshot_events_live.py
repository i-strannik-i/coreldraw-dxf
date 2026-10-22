"""Opt-in COM regression: save/export while the GUI apartment receives events."""
from pathlib import Path
import queue
import sys
import tempfile
import threading
import time

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'engine')]
import corel_connection
import pythoncom
import win32com.client
import ezdxf
from vector_tools import CorelSession, prepare_export_request
from export_dxf import export_request


def main(major):
    corel_connection.configured_major = lambda: major
    app = corel_connection.connect()
    previous = app.ActiveDocument if app.Documents.Count else None
    doc = app.CreateDocument()
    events = []
    class Events:
        def OnSelectionChange(self, *args):events.append('selection')
    sink = win32com.client.WithEvents(doc, Events)
    try:
        doc.Unit = 3
        rectangle = doc.ActivePage.CreateLayer('CUT_OUT').CreateRectangle2(0, 0, 50, 40)
        text = doc.ActivePage.CreateLayer('INFO').CreateArtisticText(0, 100, 'AB12')
        rectangle.CreateSelection()
        original = (doc.FullFileName, bool(doc.Dirty), int(rectangle.StaticID))
        with tempfile.TemporaryDirectory(prefix='CorelDXF-events-') as temp:
            for selected in (True, False):
                replies = queue.Queue()
                target = Path(temp) / ('selection.dxf' if selected else 'page.dxf')
                def run():
                    pythoncom.CoInitialize()
                    request = None
                    try:
                        request = Path(prepare_export_request(CorelSession(), selected))
                        result = export_request(request, target, lambda *a, **kw: None, lambda _: False)
                        replies.put((result, None))
                    except BaseException as error:replies.put((None, repr(error)))
                    finally:
                        if request:
                            (request.parent/'snapshot.cdr').unlink(missing_ok=True)
                        pythoncom.CoUninitialize()
                worker = threading.Thread(target=run, daemon=True)
                worker.start()
                deadline = time.monotonic() + 45
                while worker.is_alive() and time.monotonic() < deadline:
                    pythoncom.PumpWaitingMessages()
                    time.sleep(.01)
                assert not worker.is_alive(), 'COM snapshot/export timed out'
                result, error = replies.get_nowait()
                assert error is None, error
                drawing = ezdxf.readfile(target)
                assert not list(drawing.modelspace().query('TEXT MTEXT'))
                assert len(drawing.modelspace()) == 1 if selected else len(drawing.modelspace()) > 1
                assert (doc.FullFileName, bool(doc.Dirty), int(app.ActiveSelectionRange.Item(1).StaticID)) == original
                assert app.ActiveSelectionRange.Count == 1
                assert text.Type == 6
                print('PASS', 'selection' if selected else 'page', 'unsaved drawing, text, selection, event pumping', flush=True)
        assert events, 'Expected document selection events'
    finally:
        sink.close()
        doc.Dirty = False
        doc.Close()
        if previous is not None:previous.Activate()


if __name__ == '__main__':main(int(sys.argv[1]))
