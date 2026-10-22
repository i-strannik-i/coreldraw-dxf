"""Keep export failure reports beside the designer's drawing when possible."""
from datetime import datetime
from pathlib import Path
import os
import tempfile

from save_outputs import io_path, display_path


def write_error_report(request, target, details, operations=None):
    text = f'CorelDRAW → DXF\n{datetime.now().isoformat(timespec="seconds")}\nDXF: {target}\n\n{details}'
    if operations:
        try:
            text += '\n\nЖурнал операций:\n' + io_path(operations).read_text(encoding='utf-8-sig')
        except OSError:
            pass
    paths = []
    if target:
        target = Path(target)
        paths.append(target.parent / 'error' / (target.stem + '_error.txt'))
    paths.append(Path(request).parent / 'error.txt')
    for path in paths:
        staged = None
        try:
            output = io_path(path)
            output.parent.mkdir(parents=True, exist_ok=True)
            fd, staged = tempfile.mkstemp(prefix='.error-', suffix='.tmp', dir=output.parent)
            with os.fdopen(fd, 'w', encoding='utf-8-sig') as stream:
                stream.write(text)
            os.replace(staged, output)
            return display_path(output)
        except OSError:
            continue
        finally:
            if staged:
                try:Path(staged).unlink(missing_ok=True)
                except OSError:pass
    return None
