"""Native beta updates: GitHub plus shared folder, verified before execution."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import urllib.request

REPO='i-strannik-i/coreldraw-dxf'
MANIFEST='CorelDXF-latest.json'
BASE='https://github.com/'+REPO+'/releases/'
CHANNEL_URL='https://raw.githubusercontent.com/'+REPO+'/main/releases/beta.json'


def version(value):
    if not isinstance(value,str) or not re.fullmatch(r'\d+\.\d+\.\d+',value):
        raise ValueError('Некорректная версия обновления')
    return tuple(map(int,value.split('.')))


def validate(info,current,major):
    info=dict(info);v=info.get('version');version(v)
    if info.get('product')!='CorelDXF' or info.get('channel')!='beta':
        raise ValueError('Другой продукт или канал обновлений')
    if info.get('file')!='SetupCorelDXF-'+v+'.exe':raise ValueError('Некорректное имя установщика')
    if major not in info.get('corel_majors',[]):raise ValueError('Версия Corel не поддерживается обновлением')
    if type(info.get('size')) is not int or not 0<info['size']<1024**3:raise ValueError('Некорректный размер обновления')
    if not re.fullmatch('[0-9a-f]{64}',str(info.get('sha256',''))):raise ValueError('Некорректная контрольная сумма')
    info['available']=version(v)>version(current)
    return info


def urlopen(url):
    if url!=CHANNEL_URL and not url.startswith((BASE+'latest/download/',BASE+'download/')):
        raise ValueError('Недопустимый сервер обновлений')
    return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'CorelDXF-Native-Updater'}),timeout=20)


def remote_manifest(url):
    with urlopen(url) as response:data=response.read(65537)
    if len(data)>65536:raise ValueError('Слишком большой манифест')
    return json.loads(data)


def shared_folder():
    return Path.home()/'Yandex.Disk/Производство/чертежи фрезер/_плагины/beta'


def check(current,major,folder=None):
    folder=Path(folder) if folder is not None else shared_folder()
    candidates=[];errors=[]
    try:
        info=validate(json.loads((folder/MANIFEST).read_text(encoding='utf-8-sig')),current,major)
        info['_folder']=str(folder.resolve());candidates.append(info)
    except Exception as error:errors.append('Папка: '+str(error))
    try:
        latest=validate(remote_manifest(CHANNEL_URL),current,major)
        pinned=validate(remote_manifest(BASE+'download/v'+latest['version']+'/'+MANIFEST),current,major)
        if latest!=pinned:raise ValueError('Выпуск изменился, повторите проверку')
        latest['_url']=BASE+'download/v'+latest['version']+'/'+latest['file'];candidates.append(latest)
    except Exception as error:errors.append('GitHub: '+str(error))
    if not candidates:raise ValueError('Проверка обновлений недоступна. '+'; '.join(errors))
    result=max(candidates,key=lambda item:version(item['version']))
    result['checked_sources']=len(candidates)
    return result


def stage(info,current,major,cache):
    clean=validate(info,current,major)
    if not clean['available']:raise ValueError('Более новая версия не найдена')
    if '_url' in info:
        expected=BASE+'download/v'+clean['version']+'/'+clean['file']
        if info['_url']!=expected:raise ValueError('Недопустимый адрес установщика')
        fresh=validate(remote_manifest(BASE+'download/v'+clean['version']+'/'+MANIFEST),current,major)
        stream=lambda:urlopen(expected)
    else:
        folder=Path(info.get('_folder',''))
        if folder.resolve()!=shared_folder().resolve():raise ValueError('Папка обновлений изменилась')
        fresh=validate(json.loads((folder/MANIFEST).read_text(encoding='utf-8-sig')),current,major)
        stream=lambda:(folder/clean['file']).open('rb')
    for key in ('version','file','size','sha256'):
        if fresh[key]!=clean[key]:raise ValueError('Выпуск изменился, повторите проверку')
    cache=Path(cache);cache.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(suffix='.download',dir=cache);pending=Path(name)
    try:
        sha=hashlib.sha256();size=0
        with os.fdopen(fd,'wb') as output,stream() as source:
            while True:
                data=source.read(1024*1024)
                if not data:break
                size+=len(data)
                if size>clean['size']:raise ValueError('Размер установщика не совпал')
                sha.update(data);output.write(data)
        if size!=clean['size'] or sha.hexdigest()!=clean['sha256']:raise ValueError('Контрольная сумма установщика не совпала')
        target=cache/clean['file'];os.replace(pending,target);return target
    finally:pending.unlink(missing_ok=True)
