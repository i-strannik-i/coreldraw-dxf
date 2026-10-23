"""Publish a verified native beta; credentials stay in memory, never in files."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import urllib.error
import urllib.parse
import urllib.request

ROOT=Path(__file__).resolve().parent
REPO='i-strannik-i/coreldraw-dxf'


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--publish',action='store_true');args=parser.parse_args()
    manifest=ROOT/'dist/CorelDXF-latest.json';info=json.loads(manifest.read_text())
    installer=ROOT/'dist'/info['file']
    if hashlib.sha256(installer.read_bytes()).hexdigest()!=info['sha256']:raise ValueError('Installer hash mismatch')
    credential=subprocess.run(['git','credential','fill'],input='protocol=https\nhost=github.com\n\n',text=True,capture_output=True,check=True)
    fields=dict(line.split('=',1) for line in credential.stdout.splitlines() if '=' in line)
    token=fields.get('password')
    if not token:raise RuntimeError('GitHub credential is unavailable')
    def request(url,method='GET',data=None,content_type='application/json'):
        if not url.startswith(('https://api.github.com/repos/'+REPO+'/', 'https://uploads.github.com/repos/'+REPO+'/')):raise ValueError('Unexpected GitHub endpoint')
        headers={'Authorization':'Bearer '+token,'User-Agent':'CorelDXF-Release','Accept':'application/vnd.github+json','Content-Type':content_type}
        if isinstance(data,dict):data=json.dumps(data,ensure_ascii=False).encode('utf-8')
        with urllib.request.urlopen(urllib.request.Request(url,data=data,headers=headers,method=method),timeout=180) as response:
            return json.load(response)
    api='https://api.github.com/repos/'+REPO
    tag='v'+info['version']
    sha=subprocess.run(['git','rev-parse','HEAD'],text=True,capture_output=True,check=True).stdout.strip()
    body='''Встроенная бета-панель CorelDRAW 2024–2026 x64 без VBA. Геометрия обрабатывается отдельным процессом.

- Заменяет предыдущую альфу и внешнюю VBA-бету с резервной копией для отката.
- Картинки пропускаются на любых слоях, включая группы; текст экспортируется кривыми из временной копии.
- Тест автоматически переносит точные дубли внутри каждого слоя на технические слои, исключённые из DXF. Совпадения между слоями допустимы.
- Список дефектов, разнесённые метки и переход к месту. Кнопка «Убрать метки» сохраняет перенесённые дубли.
- Автоматическая проверка бета-канала GitHub и папки beta; «Установить обновление» появляется только при наличии новой версии. Размер и SHA-256 проверяются до запуска.
- Установщик ждёт закрытия Corel, заменяет прежнюю версию, запускает Corel и закрывается.

266 автоматических тестов прошли. Реальные проверки: CorelDRAW 2026, пропуск растров, экспорт, перенос дублей, отмена и установка обновления. CorelDRAW 2024/2025 на этой машине не проверены.
PowerClip и объекты мастер-страницы пока не поддерживаются. Проверка обязательной замкнутости зависит от назначения слоя. Оптимизация применяется к DXF.
'''
    try:release=request(api+'/releases/tags/'+tag)
    except urllib.error.HTTPError as error:
        if error.code!=404:raise
        drafts=[r for r in request(api+'/releases?per_page=100') if r.get('tag_name')==tag]
        if len(drafts)>1:raise RuntimeError('Multiple release drafts exist for this version')
        release=drafts[0] if drafts else request(api+'/releases','POST',{'tag_name':tag,'target_commitish':sha,'name':'CorelDXF Beta '+info['version']+' — встроенная панель','body':body,'draft':True,'prerelease':True})
    for path in (installer,manifest):
        digest='sha256:'+hashlib.sha256(path.read_bytes()).hexdigest()
        existing=next((a for a in release.get('assets',[]) if a['name']==path.name),None)
        if existing:
            if existing.get('digest')!=digest:raise RuntimeError('Existing asset differs; do not overwrite a published version')
            continue
        if not release['draft']:raise RuntimeError('Refusing to add assets to a published release')
        endpoint=release['upload_url'].split('{')[0]+'?name='+urllib.parse.quote(path.name)
        asset=request(endpoint,'POST',path.read_bytes(),'application/octet-stream')
        if asset.get('digest') and asset['digest']!=digest:raise RuntimeError('Uploaded hash differs')
    if args.publish and release['draft']:
        release=request(api+'/releases/'+str(release['id']),'PATCH',{'draft':False,'prerelease':True})
    print(json.dumps({'url':release['html_url'],'draft':release['draft'],'tag':tag},ensure_ascii=False))


if __name__=='__main__':main()
