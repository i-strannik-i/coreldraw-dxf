"""Publish checked import files beside the source, retaining replaced versions."""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import uuid


def io_path(path):
    """Use Windows extended paths without changing the machine's settings."""
    value = os.path.abspath(path)
    if os.name == 'nt' and not value.startswith('\\\\?\\'):
        value = ('\\\\?\\UNC\\' + value[2:]) if value.startswith('\\\\') else ('\\\\?\\' + value)
    return Path(value)


def display_path(path):
    value = str(path)
    if value.startswith('\\\\?\\UNC\\'):
        return '\\\\' + value[8:]
    return value[4:] if value.startswith('\\\\?\\') else value


def publish_file(source, target):
    source, target = io_path(source), io_path(target)
    if source.resolve() == target.resolve():
        raise ValueError('Output cannot replace itself')
    if target.is_symlink():
        raise ValueError('Refusing to overwrite a symbolic link: ' + str(target))
    if not source.is_file() or source.stat().st_size == 0:
        raise ValueError('Saved output is missing or empty: ' + str(source))
    fd, staged = tempfile.mkstemp(prefix='.cdr-import-', suffix='.tmp', dir=target.parent)
    os.close(fd)
    backup = None
    try:
        shutil.copyfile(source, staged)
        if target.exists():
            backup_dir = target.parent / '_cdr_import_backups'
            backup_dir.mkdir(exist_ok=True)
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            backup = backup_dir / (target.stem + '_' + stamp + '_' + uuid.uuid4().hex[:8] + target.suffix)
            # Keep the original file itself. Reading a cloud placeholder can
            # fail when its provider cannot download it; a same-volume rename
            # preserves its identity and contents without requiring hydration.
            os.replace(target, backup)
        try:
            os.replace(staged, target)
        except Exception as publish_error:
            if backup is not None:
                try:
                    os.replace(backup, target)
                except Exception as restore_error:
                    raise RuntimeError(
                        'Не удалось сохранить DXF и вернуть прежнее имя файла. '
                        'Прежний файл сохранён здесь: ' + display_path(backup)
                        + '. Ошибка сохранения: ' + str(publish_error)
                        + '. Ошибка восстановления: ' + str(restore_error)
                    ) from publish_error
            raise
    finally:
        Path(staged).unlink(missing_ok=True)
    return display_path(backup) if backup else None


def check_source(report):
    source = Path(report['source']).resolve(strict=True)
    if source.suffix.lower() != '.cdr':
        raise ValueError('Expected CDR source')
    if hashlib.sha256(source.read_bytes()).hexdigest() != report['sha256']:
        raise RuntimeError('Source CDR changed; repeat the import before saving')
    return source


def prepare_outputs(report_path):
    report_path = Path(report_path)
    report = json.loads(report_path.read_text(encoding='utf-8'))
    source = check_source(report)
    target = source.with_suffix('.dxf')
    backup = publish_file(report['dxf'], target)
    report.update(saved_dxf=str(target), dxf_backup=backup,
                  aspire_target=str(source.with_suffix('.crv3d')),
                  aspire_staging=str(report_path.parent / 'project.crv3d'))
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return report


def publish_job(report_path):
    report_path = Path(report_path)
    report = json.loads(report_path.read_text(encoding='utf-8'))
    source = check_source(report)
    staging = report_path.parent / 'project.crv3d'
    target = source.with_suffix('.crv3d')
    backup = publish_file(staging, target)
    report.update(saved_aspire=str(target), aspire_backup=backup)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    # Lua only reopens the job after this success marker has been written.
    (report_path.parent / 'published-job.txt').write_text(str(target), encoding='utf-8')
    return target
