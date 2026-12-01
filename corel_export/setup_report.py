"""Persistent installer diagnostics and direct email delivery, without secrets."""
from datetime import datetime, timezone
import json
import hashlib
import os
from pathlib import Path
import platform
import re
import struct
import tempfile
import threading
import traceback
import uuid
import zipfile
import urllib.request

SUPPORT_EMAIL = 'strannik.rvs@yandex.ru'
REPORT_ENDPOINT = 'https://api.web3forms.com/submit'
# A public form key routes submissions to SUPPORT_EMAIL; it is not a mail password.
REPORT_ACCESS_KEY = '7832b3a7-d1eb-4825-9c1b-78371049f655'


def redact(value):
    if isinstance(value, dict):
        return {str(k): redact(v) for k, v in value.items()
                if not re.search(r'password|token|serial|product.?key|license.?key', str(k), re.I)}
    if isinstance(value, (tuple, list)):
        return [redact(v) for v in value[:200]]
    if not isinstance(value, str):
        return value if value is None or isinstance(value, (bool, int, float)) else redact(str(value))
    for key in ('TEMP', 'LOCALAPPDATA', 'APPDATA', 'USERPROFILE'):
        path = os.environ.get(key)
        if path:
            value = re.sub(re.escape(path), lambda _: '%' + key + '%', value, flags=re.I)
    value = re.sub(r'(?i)([a-z]:[\\/]Users[\\/])[^\\/\s\"\']+', r'\1<user>', value)
    value = re.sub(r'(?i)\b(password|token|serial|product.?key|license.?key)\s*[:=]\s*[^\s,;]+', r'\1=<removed>', value)
    return value if len(value)<=64000 else value[:64000]+'\n[Длинный фрагмент сокращён до 64000 символов]'


def system_info():
    info = {'windows': platform.platform(), 'architecture': platform.machine(),
            'installer_bits': struct.calcsize('P') * 8, 'python_runtime': platform.python_version()}
    if os.name == 'nt':
        import ctypes
        import winreg
        info['process_elevated'] = bool(ctypes.windll.shell32.IsUserAnAdmin())
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows NT\CurrentVersion') as key:
                for name in ('DisplayVersion', 'CurrentBuildNumber', 'UBR'):
                    try:info[name] = winreg.QueryValueEx(key, name)[0]
                    except OSError:pass
        except OSError:pass
    return info


def msi_errors(folder):
    """Keep diagnostic failure lines; do not copy MSI property/license dumps."""
    found = {}
    for path in Path(folder).glob('*.log'):
        try:
            with path.open('rb') as stream:
                prefix=stream.read(2)
                stream.seek(max(0, path.stat().st_size - 131072))
                data=stream.read()
            text=data.decode('utf-16-le' if prefix==b'\xff\xfe' else 'utf-8',errors='replace')
            lines=[line for line in text.splitlines()
                   if re.search(r'\bError\s+\d+|Return value 3|MainEngineThread is returning',line,re.I)
                   and not re.search(r'password|token|serial|product.?key|license',line,re.I)]
            if lines:found[path.name]=redact(lines[-30:])
        except OSError:pass
    return found


class SetupReport:
    def __init__(self, version, folder=None, *, component='installer'):
        self.lock = threading.RLock()
        self.failure = False
        self.storage_error = None
        self.allow_fallback = folder is None
        stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
        self.id = uuid.uuid4().hex
        self.folder = Path(folder or Path(os.environ.get('LOCALAPPDATA', tempfile.gettempdir())) / 'SkladCorelDXF/setup-logs')
        self.stem = ('setup-' if component=='installer' else 'runtime-') + version + '-' + stamp + '-' + self.id[:8]
        self.json_path = self.folder / (self.stem + '.json')
        self.text_path = self.folder / (self.stem + '.txt')
        self.archive_path = self.folder / (self.stem + '.zip')
        self.data = {'schema': 1, 'report_id': self.id, 'installer_version': version, 'component':component,
                     'created_utc': datetime.now(timezone.utc).isoformat(), 'system': redact(system_info()),
                     'events': []}
        self.add('report_started')

    def add(self, stage, details=None, *, failed=False):
        with self.lock:
            self.failure |= failed
            self.data['events'].append({'utc': datetime.now(timezone.utc).isoformat(),
                                        'stage': stage, 'failed': failed, 'details': redact(details)})
            self.data['events'] = self.data['events'][-200:]
            return self.save()

    def error(self, stage, error):
        return self.add(stage, {'exception_type': type(error).__name__, 'message': str(error),
                               'traceback': ''.join(traceback.format_exception(type(error), error, error.__traceback__)),
                               'hresult': getattr(error, 'hresult', None),
                               'winerror': getattr(error, 'winerror', None)}, failed=True)

    def save(self):
        with self.lock:
            # A report failure must never prevent installation or recovery.
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                encoded = json.dumps(redact(self.data), ensure_ascii=False, indent=2)
                for path, text in ((self.json_path, encoded),
                                   (self.text_path, 'CorelDXF — '+('отчёт установщика' if self.data.get('component') == 'installer' else 'отчёт об ошибке плагина')+'\n\n' + encoded)):
                    staged = path.with_suffix(path.suffix + '.tmp')
                    staged.write_text(text, encoding='utf-8-sig')
                    os.replace(staged, path)
                self.storage_error = None
                return True
            except OSError as error:
                self.storage_error = str(error)
                if self.allow_fallback:
                    self.allow_fallback = False
                    self.folder = Path(tempfile.gettempdir()) / 'SkladCorelDXF/setup-logs'
                    self.json_path = self.folder / (self.stem + '.json')
                    self.text_path = self.folder / (self.stem + '.txt')
                    self.archive_path = self.folder / (self.stem + '.zip')
                    return self.save()
                return False

    def package(self):
        with self.lock:
            if not self.save():raise OSError('Не удалось сохранить отчёт: ' + str(self.storage_error))
            staged = self.archive_path.with_suffix('.zip.tmp')
            with zipfile.ZipFile(staged, 'w', zipfile.ZIP_DEFLATED) as archive:
                archive.write(self.json_path, 'report.json')
                archive.write(self.text_path, 'report.txt')
            os.replace(staged, self.archive_path)
            return self.archive_path


def send_report(report):
    """Submit only after the user clicks Send. No SMTP passwords in the EXE."""
    report.package()
    if not REPORT_ACCESS_KEY:
        raise RuntimeError('Доставка отчётов ещё не подключена. Локальный отчёт сохранён: ' + str(report.archive_path))
    receipt = report.folder / (report.stem + '.delivery.json')
    text = report.text_path.read_text(encoding='utf-8-sig')
    digest = hashlib.sha256(text.encode('utf-8')).hexdigest()
    if receipt.exists():
        previous = json.loads(receipt.read_text(encoding='utf-8'))
        if previous.get('report_sha256') == digest and previous.get('service') == 'Web3Forms':return previous
    data = json.dumps({'access_key': REPORT_ACCESS_KEY, 'from_name': 'CorelDXF installer', 'name': 'CorelDXF installer',
        'subject': f'CorelDXF {report.data["installer_version"]}: '+('ошибка установки' if report.data.get('component')=='installer' else 'ошибка плагина')+f' [{report.id[:8]}]',
        'report_id': report.id,
        'message': text}, ensure_ascii=False).encode('utf-8')
    if len(data) > 1_000_000:
        raise ValueError('Отчёт слишком большой для отправки. Сохранён полный ZIP: ' + str(report.archive_path))
    request = urllib.request.Request(REPORT_ENDPOINT, data=data, method='POST', headers={
        'Content-Type': 'application/json; charset=utf-8', 'Accept': 'application/json',
        'User-Agent': 'CorelDXF-Setup/' + report.data['installer_version']})
    with urllib.request.urlopen(request, timeout=25) as response:
        result = json.loads(response.read(32768).decode('utf-8'))
    if str(result.get('success')).lower() != 'true':
        raise RuntimeError('Сервис не принял отчёт: ' + str(result.get('message', 'неизвестная ошибка')))
    accepted = {'accepted_utc': datetime.now(timezone.utc).isoformat(), 'report_id': report.id,
                'recipient': SUPPORT_EMAIL, 'service': 'Web3Forms', 'report_sha256': digest}
    # Save a receipt so repeated clicks do not resend a confirmed submission.
    staged = receipt.with_suffix('.json.tmp')
    try:
        staged.write_text(json.dumps(accepted, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(staged, receipt)
    except OSError:
        accepted['local_receipt_saved'] = False
    return accepted
