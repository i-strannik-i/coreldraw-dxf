"""Publish source, release, beta channel and shared mirror as one verified operation."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parent
REPO='i-strannik-i/coreldraw-dxf'
API='https://api.github.com/repos/'+REPO
BASE='https://github.com/'+REPO+'/releases/download/'
MANIFEST='CorelDXF-latest.json'


def digest_file(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def verify_package(dist):
    from corel_alpha.updates import validate
    import re
    info=json.loads((dist/MANIFEST).read_text(encoding='utf-8-sig'))
    validate(info,'0.0.0',27)
    installer=dist/info['file']
    if installer.stat().st_size!=info['size'] or digest_file(installer)!=info['sha256']:
        raise ValueError('Installer size or SHA-256 differs from manifest')
    for name in ('build.py','setup_alpha.py','worker.py','AlphaPanel.cs'):
        match=re.search(r'(?:VERSION|Version)\s*=\s*["\x27]([^"\x27]+)',(ROOT/name).read_text(encoding='utf-8-sig'))
        if not match or match[1]!=info['version']:raise ValueError('Source version differs: '+name)
    return info,installer


def atomic_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix=path.name+'.',suffix='.pending',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)
        os.replace(name,path)
    finally:Path(name).unlink(missing_ok=True)


def mirror_shared(installer,info,folder):
    from corel_alpha.updates import version
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True);manifest=folder/MANIFEST
    if manifest.exists() and version(json.loads(manifest.read_text(encoding='utf-8-sig'))['version'])>version(info['version']):
        raise ValueError('Refusing to downgrade shared channel')
    target=folder/info['file']
    if target.exists() and digest_file(target)!=info['sha256']:raise ValueError('Published version differs; increase version')
    if not target.exists():
        fd,name=tempfile.mkstemp(prefix=info['file']+'.',suffix='.pending',dir=folder)
        try:
            with os.fdopen(fd,'wb') as out,Path(installer).open('rb') as src:
                for chunk in iter(lambda:src.read(1024*1024),b''):out.write(chunk)
            if Path(name).stat().st_size!=info['size'] or digest_file(name)!=info['sha256']:raise ValueError('Shared installer verification failed')
            os.replace(name,target)
        finally:Path(name).unlink(missing_ok=True)
    atomic_json(manifest,info)
    if json.loads(manifest.read_text(encoding='utf-8'))!=info:raise ValueError('Shared manifest verification failed')
    return str(target)


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        result=super().redirect_request(req,fp,code,msg,headers,newurl)
        if result is not None and urllib.parse.urlsplit(req.full_url).netloc!=urllib.parse.urlsplit(newurl).netloc:
            result.remove_header('Authorization')
        return result


class GitHub:
    def __init__(self):
        cp=subprocess.run(['git','credential','fill'],input='protocol=https\nhost=github.com\n\n',text=True,capture_output=True,check=True,timeout=30)
        self.token=dict(line.split('=',1) for line in cp.stdout.splitlines() if '=' in line).get('password')
        if not self.token:raise RuntimeError('GitHub credential unavailable')
        self.opener=urllib.request.build_opener(SafeRedirect())
    def request(self,url,method='GET',data=None,content_type='application/json'):
        if not url.startswith((API+'/', 'https://uploads.github.com/repos/'+REPO+'/')):raise ValueError('Unexpected GitHub endpoint')
        headers={'Authorization':'Bearer '+self.token,'User-Agent':'CorelDXF-Release','Accept':'application/vnd.github+json','Content-Type':content_type}
        if isinstance(data,dict):data=json.dumps(data,ensure_ascii=False).encode('utf-8')
        with self.opener.open(urllib.request.Request(url,data=data,headers=headers,method=method),timeout=180) as r:return json.load(r)


def source_files():
    # Explicit allowlist: no local drawings, captures, documents or builds.
    paths=[]
    for folder in ('corel_alpha','corel_export','engine'):paths.extend((PROJECT/folder).glob('*.py'))
    paths.extend((PROJECT/'corel_alpha').glob('*.cs'));paths.extend((PROJECT/'corel_alpha/assets').glob('*.png'))
    paths.extend(PROJECT.glob('test_*.py'));paths.extend(PROJECT.glob('test_*.cs'))
    for name in ('.gitignore','AGENTS.md','STABILIZATION_RULES.md','README.md','RELEASE_NOTES.md','LICENSE','requirements.txt','build.py','publish_release.py','repair_toolbar.py','ПРАВИЛА_ЭКСПОРТА.txt','СПРАВКА_ПО_СЛОЯМ.txt','corel_alpha/README_RU.txt'):
        p=PROJECT/name
        if p.is_file():paths.append(p)
    return sorted(set(paths))


def publish_sources(gh,version):
    if (PROJECT/'.git').is_dir():
        return publish_local_sources(version)
    head=gh.request(API+'/git/ref/heads/main')['object']['sha'];commit=gh.request(API+'/git/commits/'+head)
    tree=gh.request(API+'/git/trees/'+commit['tree']['sha']+'?recursive=1')
    existing={x['path']:x['sha'] for x in tree['tree'] if x['type']=='blob'};entries=[]
    for path in source_files():
        name=path.relative_to(PROJECT).as_posix();data=path.read_bytes()
        sha=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
        if existing.get(name)==sha:continue
        blob=gh.request(API+'/git/blobs','POST',dict(content=base64.b64encode(data).decode('ascii'),encoding='base64'))
        entries.append(dict(path=name,mode='100644',type='blob',sha=blob['sha']))
    if not entries:return head
    tree=gh.request(API+'/git/trees','POST',dict(base_tree=commit['tree']['sha'],tree=entries))
    created=gh.request(API+'/git/commits','POST',dict(message='Release CorelDXF Beta '+version+' and verify both update channels',tree=tree['sha'],parents=[head]))
    gh.request(API+'/git/refs/heads/main','PATCH',dict(sha=created['sha'],force=False))
    return created['sha']


def git(*args):
    return subprocess.run(['git',*args],cwd=PROJECT,text=True,encoding='utf-8',capture_output=True,check=True,timeout=180).stdout.strip()


def publish_local_sources(version):
    """Use the isolated project repository; never stage production documents."""
    if Path(git('rev-parse','--show-toplevel')).resolve()!=PROJECT.resolve():raise ValueError('Wrong local repository')
    allowed={p.relative_to(PROJECT).as_posix() for p in source_files()}
    # NUL-delimited paths preserve Cyrillic, spaces and Git-quoted filenames.
    staged=set(filter(None,git('diff','--cached','--name-only','-z').split('\0')))
    dirty=set(filter(None,git('diff','--name-only','-z').split('\0')))
    if (staged|dirty)-allowed:raise ValueError('Unrelated tracked changes; publication stopped')
    git('fetch','origin','main')
    git('merge-base','--is-ancestor','origin/main','HEAD')
    git('add','--',*sorted(allowed))
    if git('diff','--cached','--name-only'):
        git('commit','-m','Release CorelDXF Beta '+version)
    git('push','origin','HEAD:main')
    return git('rev-parse','HEAD')


def sync_local_channel(info):
    if not (PROJECT/'.git').is_dir():return
    # This file is generated by this publication, not an editable user document.
    path=PROJECT/'releases/beta.json'
    if json.loads(path.read_text(encoding='utf-8-sig'))!=info:raise ValueError('Local channel changed during publication')
    if git('diff','--cached','--name-only'):raise ValueError('Staged changes appeared during publication')
    git('fetch','origin','main')
    remote=json.loads(git('show','origin/main:releases/beta.json'))
    if remote!=info:raise ValueError('Remote channel differs')
    git('restore','--source=HEAD','--worktree','--','releases/beta.json')
    git('merge','--ff-only','origin/main')


def verify_stabilization(info,folder=None):
    from corel_alpha.stabilize import runtime_digest,digest
    from corel_alpha.aspire_check import model_digest,compare_roundtrip,layer_inventory
    from corel_alpha.aspire_check import entities,native_layer_name
    from corel_alpha.dxf_topology import adjacent_arc_crossings,tangent_return_contacts
    from corel_alpha.native_acceptance import check as exact_native_check,reviewed_overlaps
    folder=Path(folder) if folder is not None else ROOT/'build/stabilization'
    report=json.loads((folder/'report.json').read_text(encoding='utf-8'))
    required={'ark','aluminum','snowman','curl','ark_layout','transparent'}
    if report.get('status')!='passed' or report.get('version')!=info['version']:
        raise ValueError('Stabilization suite is missing, failed, or for another version')
    if report.get('runtime_sha256')!=runtime_digest() or report.get('installer_sha256')!=info['sha256']:
        raise ValueError('Sources or installer changed after stabilization; rerun the full suite')
    if report.get('fixture_manifest_sha256')!=digest(ROOT/'local_regression/manifest.json'):
        raise ValueError('Private drawing set changed after stabilization')
    if not report.get('automatic_tests',{}).get('passed'):
        raise ValueError('Automatic tests were not verified')
    cases={c['name']:c for c in report['cases']}
    if set(cases)!=required or any(c['status']!='passed' or not c.get('route_geometry_identical') or not c.get('postcheck_complete') or not c.get('route_check',{}).get('stable_baseline_verified') for c in cases.values()):
        raise ValueError('Complete geometry and route verification is required for all six drawings')
    aspire=json.loads((folder/'aspire-verification.json').read_text(encoding='utf-8'))
    observed={c['name']:c for c in aspire['cases']}
    if aspire.get('status')!='passed' or aspire.get('version')!=info['version'] or set(observed)!=required:
        raise ValueError('Aspire import verification is incomplete')
    for name,c in cases.items():
        a=observed[name]
        imported=a.get('imported_dxf')
        if a.get('dxf_sha256')!=digest(c['dxf']) or not a.get('dimensions_checked') or not a.get('visual_checked'):
            raise ValueError('Aspire verification does not match the current DXF: '+name)
        if imported and (a.get('imported_dxf_sha256')!=digest(imported) or model_digest(imported)!=model_digest(c['dxf'])):
            raise ValueError('Aspire imported a different geometry or order: '+name)
        expected=layer_inventory(c['dxf']);checks={v['layer']:v for v in a.get('layer_checks',[])}
        written=entities(c['dxf'])
        exact=exact_native_check(c['dxf'])
        source=[]
        if any(v.get('vector_validator',{}).get('intentional_shared_boundaries') for v in checks.values()):
            fixture=json.loads((ROOT/'local_regression/manifest.json').read_text(encoding='utf-8'))
            item=next(v for v in fixture['cases'] if v['name']==name)
            source=json.loads((ROOT/'local_regression'/item['packet']).read_text(encoding='utf-8-sig'))['contours']
        if adjacent_arc_crossings(written,[dict(id=i,layer=e.dxf.layer) for i,e in enumerate(written)]):
            raise ValueError('Analytic DXF check found a return loop: '+name)
        contacts={(v['layer'],v['entity'],tuple(v['span_indices'])) for v in tangent_return_contacts(written)}
        if set(checks)!=set(expected):raise ValueError('Aspire requires an isolated check of every working layer: '+name)
        normalize=native_layer_name
        actual={normalize(k):v for k,v in layer_inventory(a['roundtrip_dxf'] if a.get('roundtrip_dxf') else c['dxf']).items()}
        for layer,v in checks.items():
            if v.get('active_layer')!=layer or not v.get('only_layer_selected') or not v.get('focused') or any(v.get(k)!=actual[normalize(layer)][k] for k in ('closed','open')):
                raise ValueError('Aspire active layer / isolated selection / counts not verified: '+name+' / '+layer)
            validator=v.get('vector_validator',{})
            if (validator.get('checked') is not True or validator.get('v_carving_mode') is not False
                    or validator.get('zero_length')!=0 or type(validator.get('overlaps')) is not int or validator['overlaps']<0
                    or validator.get('self_loops')!=0 or type(validator.get('intersections')) is not int
                    or validator['intersections']<0 or validator.get('reviewed_intersections')!=validator['intersections']
                    or validator.get('unresolved_intersections')!=0):
                raise ValueError('Aspire Vector Validator / loop review is incomplete: '+name+' / '+layer)
            reviewed=validator.get('overlap_point_contacts',[])
            contact_keys={(layer,v.get('entity'),tuple(v.get('span_indices',[]))) for v in reviewed}
            extra_marks=reviewed_overlaps(layer,validator,written,exact,source)
            if len(reviewed)+extra_marks!=validator['overlaps'] or len(contact_keys)!=len(reviewed) or not contact_keys<=contacts:
                raise ValueError('Aspire Overlaps require verified point contacts, not shared spans: '+name+' / '+layer)
        if a.get('closed')!=sum(v['closed'] for v in expected.values()) or a.get('open')!=sum(v['open'] for v in expected.values()):
            if not a.get('roundtrip_dxf'):raise ValueError('Unexplained Aspire contour-count change: '+name)
            proof=compare_roundtrip(c['dxf'],a['roundtrip_dxf'])
            if proof['imported_closed']!=a.get('closed') or proof['imported_open']!=a.get('open'):
                raise ValueError('Aspire roundtrip differs from observed counts: '+name)
    return report


def public_json(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'CorelDXF-Release-Verify'}),timeout=40) as r:return json.load(r)


def verify_public_release(info):
    base=BASE+'v'+info['version']+'/'
    if public_json(base+MANIFEST)!=info:raise ValueError('Public release manifest differs')
    h=hashlib.sha256();size=0
    with urllib.request.urlopen(urllib.request.Request(base+info['file'],headers={'User-Agent':'CorelDXF-Release-Verify'}),timeout=60) as r:
        for chunk in iter(lambda:r.read(1024*1024),b''):size+=len(chunk);h.update(chunk)
    if size!=info['size'] or h.hexdigest()!=info['sha256']:raise ValueError('Public installer verification failed')


def publish_release(gh,info,installer,commit):
    tag='v'+info['version']
    notes=(PROJECT/'RELEASE_NOTES.md').read_text(encoding='utf-8')
    section=notes.split('## '+info['version']+' beta',1)
    if len(section)!=2:raise ValueError('Release notes missing for version')
    body='CorelDXF Beta '+info['version']+' — встроенная панель CorelDRAW 2024–2026 x64.\n\n'
    body+=section[1].split('\n## ',1)[0].strip()+'\n\n'
    body+='Проверено в CorelDRAW 2026 на локальных копиях чертежей. CorelDRAW 2024/2025 требуют отдельной живой проверки.\nУстановка после закрытия CorelDRAW; предыдущая установка сохраняется в резервной копии.'
    try:release=gh.request(API+'/releases/tags/'+tag)
    except urllib.error.HTTPError as error:
        if error.code!=404:raise
        drafts=[r for r in gh.request(API+'/releases?per_page=100') if r['tag_name']==tag]
        if len(drafts)>1:raise RuntimeError('Multiple drafts for version')
        release=drafts[0] if drafts else gh.request(API+'/releases','POST',dict(tag_name=tag,target_commitish=commit,name='CorelDXF Beta '+info['version'],body=body,draft=True,prerelease=True))
    for path in (installer,ROOT/'dist'/MANIFEST):
        digest='sha256:'+digest_file(path);asset=next((x for x in release['assets'] if x['name']==path.name),None)
        if asset:
            if asset.get('digest')!=digest:raise ValueError('Existing release asset differs or cannot be verified')
            continue
        if not release['draft']:raise ValueError('Published release incomplete; refusing to alter it')
        url=release['upload_url'].split('{')[0]+'?name='+urllib.parse.quote(path.name)
        asset=gh.request(url,'POST',path.read_bytes(),'application/octet-stream')
        if asset.get('digest')!=digest:raise ValueError('Uploaded release asset digest differs')
    if release['draft']:release=gh.request(API+'/releases/'+str(release['id']),'PATCH',dict(draft=False,prerelease=True))
    verify_public_release(info)
    return release['html_url']


def publish_channel(gh,info):
    from corel_alpha.updates import version
    path=API+'/contents/releases/beta.json';old=gh.request(path);previous=json.loads(base64.b64decode(old['content']))
    if version(previous['version'])>version(info['version']):raise ValueError('Refusing to downgrade GitHub channel')
    if previous==info:return
    gh.request(path,'PUT',dict(message='Publish beta update channel '+info['version'],sha=old['sha'],branch='main',content=base64.b64encode(json.dumps(info,ensure_ascii=False,indent=2).encode()).decode()))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--publish',action='store_true');args=parser.parse_args()
    import sys
    sys.path.insert(0,str(PROJECT));from corel_alpha import updates
    dist=ROOT/'dist';info,installer=verify_package(dist)
    if not args.publish:
        print(json.dumps(dict(version=info['version'],status='local_only',next='python corel_alpha/publish_beta.py --publish'),ensure_ascii=False));return
    receipt=dist/'release-state.json';atomic_json(receipt,dict(version=info['version'],status='publishing',sha256=info['sha256']))
    try:
        print('Checking stabilization and Aspire acceptance',flush=True);verify_stabilization(info)
        gh=GitHub();print('Publishing release sources',flush=True);commit=publish_sources(gh,info['version'])
        print('Publishing and verifying GitHub release',flush=True);url=publish_release(gh,info,installer,commit)
        print('Publishing shared installer and channel',flush=True);shared=mirror_shared(installer,info,updates.shared_folder())
        print('Advancing GitHub beta channel',flush=True);publish_channel(gh,info)
        atomic_json(PROJECT/'releases/beta.json',info)
        for attempt in range(31):
            remote=updates.check('0.0.0',27)
            if remote['version']==info['version'] and remote['checked_sources']==2 and updates.remote_manifest(updates.CHANNEL_URL)==info:break
            if attempt==30:raise ValueError('Public channel cache has not refreshed; publication is not verified')
            print('Waiting for public update channel cache',flush=True);time.sleep(10)
        sync_local_channel(info)
        atomic_json(receipt,dict(version=info['version'],status='published_verified',sha256=info['sha256'],source_commit=commit,url=url,shared=shared,checked_sources=2))
        print(json.dumps(dict(version=info['version'],status='published_verified',url=url,shared=shared),ensure_ascii=False),flush=True)
    except Exception as error:
        atomic_json(receipt,dict(version=info['version'],status='publication_incomplete',error=str(error),sha256=info['sha256']));raise


if __name__=='__main__':main()
