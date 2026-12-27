# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Pinned, reviewed local domain backgrounds; no free-form script injection."""
import base64
import io
import json
import os
from pathlib import Path
import re
import struct
import zipfile

from spikes.metadata import require, uuid
from spikes.reference_schema import pin as validate_pin
from spikes.publication_release import digest, encoded

SCRIPT_SHA256 = '1882f93098bd354b51ee73e1964a09a9760280b8361594815797031486e3e0c1'
PATHS = {'lab-bg.js', 'lab-static.png'} | {f'tiles/r{r}c{c}.gif' for r in range(1,6) for c in range(1,5)}
MAX_PACKAGE = 3 * 1024 * 1024
PROFILES = {
    'lab-bg': dict(script='lab-bg.js',static='lab-static.png',api='LabBg',sha256=SCRIPT_SHA256),
    'archiv-bg': dict(script='archiv-bg.js',static='archiv-static.png',api='ArchivBg',sha256='8c95c62af2101ac37f4f7279000e3c345d7b87c5a74dd3220465c7f5a4f50abe'),
}


def profile(paths):
    for prefix,spec in PROFILES.items():
        expected={spec['script'],spec['static']}|{p for p in PATHS if p.endswith('.gif')}
        if set(paths)==expected:return dict(spec,prefix=prefix,paths=expected)
    raise ValueError('Incomplete or mixed background assets')


def revision():
    return digest(Path(__file__).read_bytes())


def settings(value):
    require(isinstance(value,dict) and set(value)=={'scale','dim','parallax'}, 'Invalid background settings')
    require(type(value['scale']) is int and 1<=value['scale']<=4,'Background scale must be 1–4')
    for key in ('dim','parallax'):
        require(type(value[key]) in {int,float} and 0<=value[key]<=1,'Invalid background '+key)
    return value


def validate(value):
    require(isinstance(value,dict) and len(value)<=16,'Invalid domain backgrounds')
    for host,item in value.items():
        require(isinstance(host,str) and re.fullmatch(r'[a-z0-9][a-z0-9.-]{0,251}[a-z0-9]',host) and '..' not in host,'Invalid background hostname')
        require(isinstance(item,dict) and set(item)=={'settings','assets'},'Invalid background descriptor')
        settings(item['settings'])
        require(isinstance(item['assets'],dict),'Incomplete background assets')
        spec=profile(item['assets'])
        for path,pin in item['assets'].items():validate_pin(pin)
        require(item['assets'][spec['script']]['sha256']==spec['sha256'],'Background script requires code review')


def links(library,records,entities,hosts):
    validate(library.get('backgrounds',{}))
    require(not library.get('backgrounds') or library.get('layout')=='generic','Background requires shared generic layout')
    site=records[library['site_set_id']]
    canonical={s['hostname'] for s in site['config']['sites']}|{p['hostname'] for p in records.values() if p['schema']=='fpw-publication-page-v1' and p['site_set_id']==site['id'] and p['disclosure']=='candidate'}
    require(set(library.get('backgrounds',{}))<=canonical,'Background hostname is outside the site set')
    for item in library.get('backgrounds',{}).values():
        for pin in item['assets'].values():
            meta=entities.get(pin['artifact_id'])
            require(meta and pin['project_id']==library['project_id'] and pin['path']==f"artifacts/{pin['artifact_id']}/{meta.get('file')}",'Background source is unavailable')


def package(raw):
    require(isinstance(raw,bytes) and len(raw)<=MAX_PACKAGE,'Background ZIP exceeds limit')
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries={};names=set()
            roots={i.filename.split('/')[0] for i in archive.infolist()}
            require(len(roots)==1 and next(iter(roots)) in PROFILES,'Unknown or mixed background ZIP roots')
            prefix=next(iter(roots));spec=PROFILES[prefix]
            allowed={spec['script'],spec['static']}|{p for p in PATHS if p.endswith('.gif')}
            for info in archive.infolist():
                require(info.filename not in names and '\\' not in info.filename and not info.filename.startswith('/') and '..' not in info.filename.split('/'),'Unsafe background ZIP path')
                names.add(info.filename)
                require(info.filename.startswith(prefix+'/') and (info.external_attr>>16)&0o170000 != 0o120000,'Unsafe background ZIP entry')
                if info.is_dir():continue
                path=info.filename.removeprefix(prefix+'/')
                require(path in allowed|{'README.md'} and 0<=info.file_size<=1024*1024,'Unexpected background ZIP entry')
                require(sum(len(v) for v in entries.values())+info.file_size<=MAX_PACKAGE,'Expanded background ZIP exceeds limit')
                entries[path]=archive.read(info)
    except (zipfile.BadZipFile,RuntimeError,NotImplementedError) as error:
        raise ValueError('Invalid background ZIP') from error
    entries.pop('README.md',None)
    check_assets(entries)
    return entries


def check_assets(entries):
    spec=profile(entries)
    require(digest(entries[spec['script']])==spec['sha256'],'Background script requires code review')
    png=entries[spec['static']];require(len(png)>=24 and png.startswith(b'\x89PNG\r\n\x1a\n') and struct.unpack('>II',png[16:24])==(1024,640),'Invalid static background PNG')
    for path,raw in entries.items():
        if path.endswith('.gif'):
            require(len(raw)>=10 and raw[:6] in {b'GIF87a',b'GIF89a'} and struct.unpack('<HH',raw[6:10])==(256,128),'Invalid background GIF')


class Backgrounds:
    def __init__(self,service):self.service=service

    def import_package(self,request):
        require(set(request)=={'project_id','site_set_id','expected_head','operation_id','package_base64','package_sha256'},'Invalid background import request')
        require(isinstance(request['package_base64'],str) and len(request['package_base64'])<=4*((MAX_PACKAGE+2)//3),'Encoded background ZIP exceeds limit')
        raw=base64.b64decode(request['package_base64'],validate=True)
        require(digest(raw)==request['package_sha256'],'Background package digest differs')
        assets=package(raw);service=self.service;service._authorize(request['project_id'],write=True)
        replay=service._replay('background-import',request)
        if replay:return replay
        state,site=service._site(request['project_id'],request['site_set_id']);require(state[1]==request['expected_head'],'Background project changed')
        from spikes.project_publication import identifier
        changes={}
        for path,raw in assets.items():
            aid=identifier(site['id'],'lab-background:'+path+':'+digest(raw));filename=Path(path).name
            if aid in state[3]:
                require(state[2][f"artifacts/{aid}/{state[3][aid]['file']}"]==raw,'Background asset identity collision');continue
            meta=service._metadata(aid,filename,'Pozadí domény — '+path,tags=['publication-background-source'])
            changes[f'artifacts/{aid}/metadata.json']=encoded(meta);changes[f'artifacts/{aid}/{filename}']=raw
        require(changes,'Background assets are already imported')
        return service._write('background-import',request,changes)

    def select(self,request):
        require(set(request)=={'project_id','site_set_id','expected_head','operation_id','hostname','settings','assets'},'Invalid background selection')
        service=self.service;service._authorize(request['project_id'],write=True)
        replay=service._replay('background-select',request)
        if replay:return replay
        state,site=service._site(request['project_id'],request['site_set_id']);require(state[1]==request['expected_head'],'Background project changed')
        from spikes.project_publication import identifier
        from spikes import publication_schema as schema
        library=state[4].get(identifier(site['id'],'shared-library'));require(library and library.get('layout')=='generic','Configure shared generic layout first')
        assets=request['assets'];require(isinstance(assets,dict),'Invalid background asset selection')
        if assets:profile(assets)
        chosen={}
        for path,aid in assets.items():
            uuid(aid);meta=state[3].get(aid);require(meta and meta['privacy'] in {'project','public'} and service._readable(meta),'Protected background asset')
            file=f"artifacts/{aid}/{meta['file']}";chosen[path]=service.references.pinned(request['project_id'],state[1],file,state[2][file],meta)
        if assets:check_assets({path:state[2][pin['path']] for path,pin in chosen.items()})
        value=dict(library,backgrounds=dict(library.get('backgrounds',{})))
        if assets:value['backgrounds'][request['hostname']]=dict(settings=settings(request['settings']),assets=chosen)
        else:value['backgrounds'].pop(request['hostname'],None)
        if not value['backgrounds']:value.pop('backgrounds')
        schema.record(value)
        links(value,state[4],state[3],set())
        changes=service._record_changes(value,title='Sdílená knihovna');changes[f"artifacts/{value['id']}/metadata.json"]=state[2][f"artifacts/{value['id']}/metadata.json"]
        return service._write('background-select',request,changes)


def projection(service,state,library):
    from spikes.publication_pages import PublicationPages
    pages=PublicationPages(service)
    for item in library.get('backgrounds',{}).values():
        for pin in item['assets'].values():
            meta=state[3][pin['artifact_id']]
            require(meta['privacy'] in {'project','public'} and service._readable(meta),'Protected background source')
            pages._raw(state,pin)
    return dict(backgrounds=library['backgrounds'],background_runtime_revision=revision()) if library.get('backgrounds') else {}


def css(value,spec=None):
    scale=value['scale'];dim=value['dim']
    raw=('html{background:#0b0d11}body.shared-layout.lab-background-host{isolation:isolate;'
            f'background:linear-gradient(rgba(11,13,17,{dim}),rgba(11,13,17,{dim})),url("/lab-bg/lab-static.png") 0 0 / {1024*scale}px {640*scale}px repeat #0b0d11;'
            '}body.shared-layout.lab-background-host.lab-background-active{background:transparent}'
            '.shared-layout>.lab-bg{width:auto;margin:0}'
            '.shared-layout .lab-bg img{max-width:none;border-radius:0}'
            '.lab-background-toggle{position:fixed;right:12px;bottom:12px;z-index:10;min-height:44px;padding:8px 12px;border:1px solid #71808e;border-radius:8px;background:#12161b;color:#f2f4f7;font:14px system-ui;cursor:pointer}'
            '.lab-background-toggle:focus-visible{outline:3px solid #8bd3ff;outline-offset:3px}')
    if spec:return raw.replace('/lab-bg/lab-static.png','/'+spec['prefix']+'/'+spec['static']).replace('>.lab-bg','>.'+spec['prefix']).replace('.lab-bg img','.'+spec['prefix']+' img')
    return raw


CONTROLS=r'''(()=>{
const api=window.LabBg;if(!api)return;
const script=document.currentScript,calm=matchMedia('(prefers-reduced-motion: reduce)');
let manual=false,parallax=Number(script.dataset.parallax);
const set=api.set.bind(api),pause=api.pause.bind(api),play=api.play.bind(api);
const button=document.createElement('button');button.type='button';button.className='lab-background-toggle';
function apply(){const stopped=manual||calm.matches;set({parallax:stopped?0:parallax});stopped?pause():play();button.textContent=calm.matches?'Pohyb omezený v systému':stopped?'Spustit pozadí':'Pozastavit pozadí';button.disabled=calm.matches;button.setAttribute('aria-pressed',String(stopped));}
api.pause=()=>{manual=true;apply()};api.play=()=>{manual=false;apply()};
api.set=p=>{const safe={};if(Number.isFinite(p.scale))safe.scale=Math.max(1,Math.min(4,Math.round(p.scale)));if(Number.isFinite(p.dim))safe.dim=Math.max(0,Math.min(1,p.dim));if(Number.isFinite(p.parallax))parallax=Math.max(0,Math.min(1,p.parallax));set(safe);apply()};
button.addEventListener('click',()=>{manual=!manual;apply()});calm.addEventListener('change',apply);
document.body.classList.add('lab-background-active');document.body.append(button);apply();
})();'''


def render(service,output,snapshot,*,preview=False):
    shared=snapshot.get('shared_content',{});backgrounds=shared.get('backgrounds',{})
    if not backgrounds:return
    require(shared.get('background_runtime_revision')==revision(),'Prepared background renderer changed')
    from spikes.publication_pages import PublicationPages
    state=service._snapshot(snapshot['context']['project_id']);pages=PublicationPages(service)
    for host,item in backgrounds.items():
        spec=profile(item['assets']);prefix=spec['prefix']
        root=output/host
        require(root.is_dir(),'Background target was not rendered')
        for path,pin in item['assets'].items():
            raw=pages._raw(state,pin);target=root/prefix/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        (root/prefix/'controls.js').write_text(CONTROLS.replace('window.LabBg','window.'+spec['api']))
        attrs=' '.join(f'data-{key}="{value}"' for key,value in item['settings'].items())
        static='/'+prefix+'/'+spec['static']
        block='<style data-lab-background>'+css(item['settings'],spec)+'</style>'
        scripts='<script src="/'+prefix+'/'+spec['script']+'" defer '+attrs+'></script><script src="/'+prefix+'/controls.js" defer '+attrs+'></script>'
        if preview:scripts=''
        for path in root.rglob('index.html'):
            html=path.read_text()
            if 'class="shared-layout"' not in html:continue
            html=html.replace('class="shared-layout"','class="shared-layout lab-background-host"',1)
            page_block=block
            if preview:
                relative=Path(os.path.relpath(root/prefix/spec['static'],path.parent)).as_posix()
                page_block=block.replace(static,relative)
            path.write_text(html.replace('</head>',page_block+'</head>',1).replace('</body>',scripts+'</body>',1))


def inert(text,files,host):
    marker=re.search(r'<style\b[^>]*\bdata-lab-background(?:\s|>).*?</style>',text,re.S)
    if not marker:return text
    style=marker[0]
    for prefix,spec in PROFILES.items():
        path='/'+prefix+'/'+spec['static']
        pattern=r'(["\'])(?:/|(?:\.\./)*)'+re.escape(prefix+'/'+spec['static'])+r'\1'
        if re.search(pattern,style):
            raw=files.get(host+path);require(raw is not None,'Frozen static background is missing')
            uri='data:image/png;base64,'+base64.b64encode(raw).decode()
            converted=re.sub(pattern,lambda m:m[1]+uri+m[1],style)
            return text[:marker.start()]+converted+text[marker.end():]
    require('data:image/png;base64,' in style,'Frozen static background is missing')
    return text
