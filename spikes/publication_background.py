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

from spikes.publication_hall_profiles import HALLS, COMPANIONS
from spikes.metadata import require, uuid
from spikes.reference_schema import pin as validate_pin
from spikes.publication_release import digest, encoded

SCRIPT_SHA256 = '1882f93098bd354b51ee73e1964a09a9760280b8361594815797031486e3e0c1'
CONCEPT_HALL_SHA256 = 'beead67c94be34546b8b6462e014b3bc22664afd4bcfc5d026b06bb923a607c1'
PATHS = {'lab-bg.js', 'lab-static.png'} | {f'tiles/r{r}c{c}.gif' for r in range(1,6) for c in range(1,5)}
MAX_PACKAGE = 3 * 1024 * 1024
PROFILES = {
    'lab-bg': dict(script='lab-bg.js',static='lab-static.png',api='LabBg',sha256=SCRIPT_SHA256),
    'archiv-bg': dict(script='archiv-bg.js',static='archiv-static.png',api='ArchivBg',sha256='8c95c62af2101ac37f4f7279000e3c345d7b87c5a74dd3220465c7f5a4f50abe'),
}


def profile(paths,script_hash=None):
    # Reviewed static concept room: the same bounded hall API, without GIF layers.
    if set(paths)=={'hala-bg.js','hala.png'} and script_hash==CONCEPT_HALL_SHA256:
        return dict(kind='hall',name='concept-room',prefix='hala-bg',script='hala-bg.js',static='hala.png',api='LabBg',sha256=CONCEPT_HALL_SHA256,layers=[],concept=True,room_height=306,paths=set(paths))
    for prefix,spec in PROFILES.items():
        expected={spec['script'],spec['static']}|{p for p in PATHS if p.endswith('.gif')}
        if set(paths)==expected:return dict(spec,prefix=prefix,paths=expected)
    for name,value in (HALLS|COMPANIONS).items():
        expected={'hala-bg.js','hala.png'}|{row[0] for row in value['layers']}
        if set(paths)==expected and script_hash==value['sha256']:
            return dict(value,name=name,kind='hall',prefix='hala-bg',script='hala-bg.js',static='hala.png',api='LabBg',paths=expected)
    raise ValueError('Incomplete, mixed or unreviewed background assets')


def descriptor(assets):
    require(isinstance(assets,dict),'Invalid background assets')
    for pin in assets.values():validate_pin(pin)
    script='hala-bg.js' if 'hala-bg.js' in assets else 'archiv-bg.js' if 'archiv-bg.js' in assets else 'lab-bg.js'
    require(script in assets,'Background script is missing')
    return profile(assets,assets[script]['sha256'])


def revision():
    from spikes import publication_hall_profiles
    return digest(Path(__file__).read_bytes()+Path(publication_hall_profiles.__file__).read_bytes())


def settings(value,spec=None):
    hall=(spec or {}).get('kind')=='hall' or spec is None and isinstance(value,dict) and 'x' in value
    keys={'scale','dim','x' if hall else 'parallax'}
    require(isinstance(value,dict) and set(value)==keys,'Invalid background settings')
    require(hall and value['scale']=='auto' or type(value['scale']) is int and 1<=value['scale']<=4,'Invalid background scale')
    for key in keys-{'scale'}:
        require(type(value[key]) in {int,float} and 0<=value[key]<=1,'Invalid background '+key)
    return value


def validate(value):
    require(isinstance(value,dict) and len(value)<=16,'Invalid domain backgrounds')
    for host,item in value.items():
        require(isinstance(host,str) and re.fullmatch(r'[a-z0-9][a-z0-9.-]{0,251}[a-z0-9]',host) and '..' not in host,'Invalid background hostname')
        require(isinstance(item,dict) and set(item)=={'settings','assets'},'Invalid background descriptor')
        require(isinstance(item['assets'],dict),'Incomplete background assets')
        spec=descriptor(item['assets'])
        settings(item['settings'],spec)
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


def read_package(raw,roots):
    require(isinstance(raw,bytes) and len(raw)<=MAX_PACKAGE,'Background ZIP exceeds limit')
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            require(len(archive.infolist())<=256,'Too many background ZIP entries')
            require({i.filename.split('/')[0] for i in archive.infolist()}<=roots,'Unknown background ZIP root')
            entries={};names=set()
            for info in archive.infolist():
                require(info.filename not in names and '\\' not in info.filename and not info.filename.startswith('/') and '..' not in info.filename.split('/'),'Unsafe background ZIP path')
                names.add(info.filename)
                require((info.external_attr>>16)&0o170000 != 0o120000,'Unsafe background ZIP entry')
                if info.is_dir():continue
                require(0<=info.file_size<=1024*1024,'Background file exceeds limit')
                require(sum(len(v) for v in entries.values())+info.file_size<=MAX_PACKAGE,'Expanded background ZIP exceeds limit')
                entries[info.filename]=archive.read(info)
            return entries
    except (zipfile.BadZipFile,RuntimeError,NotImplementedError) as error:
        raise ValueError('Invalid background ZIP') from error


def package(raw):
    entries=read_package(raw,set(PROFILES)|{'hala-bg'})
    roots={p.split('/')[0] for p in entries};require(len(roots)==1,'Unknown or mixed background ZIP roots')
    prefix=next(iter(roots));entries={p.removeprefix(prefix+'/'):v for p,v in entries.items()}
    entries.pop('README.md',None)
    spec=check_assets(entries);require(prefix==spec['prefix'],'Background paths differ from reviewed profile')
    return entries


def laboratories(raw):
    entries=read_package(raw,{'laboratore'});entries.pop('laboratore/README.md',None);groups={}
    for path,value in entries.items():
        parts=path.split('/');require(len(parts)==4 and parts[1] in HALLS and parts[2]=='hala-bg','Unexpected laboratory ZIP entry')
        groups.setdefault(parts[1],{})[parts[3]]=value
    require(set(groups)==set(HALLS),'Incomplete laboratory bundle')
    for name,assets in groups.items():require(check_assets(assets).get('name')==name,'Laboratory script differs from folder')
    return groups


def companions(raw):
    entries=read_package(raw,set(COMPANIONS)|{'README.md'});entries.pop('README.md',None);groups={}
    for path,value in entries.items():
        parts=path.split('/');require(len(parts)==3 and parts[0] in COMPANIONS and parts[1]=='hala-bg','Unexpected companion ZIP entry')
        groups.setdefault(parts[0],{})[parts[2]]=value
    require(set(groups)==set(COMPANIONS),'Incomplete companion bundle')
    for host,assets in groups.items():require(check_assets(assets).get('name')==host,'Companion script differs from folder')
    return groups


def check_assets(entries):
    script='hala-bg.js' if 'hala-bg.js' in entries else 'archiv-bg.js' if 'archiv-bg.js' in entries else 'lab-bg.js'
    require(script in entries,'Background script is missing');spec=profile(entries,digest(entries[script]))
    require(digest(entries[spec['script']])==spec['sha256'],'Background script requires code review')
    hall=spec.get('kind')=='hall';png=entries[spec['static']]
    require(len(png)>=24 and png.startswith(b'\x89PNG\r\n\x1a\n'),'Invalid static background PNG')
    dimensions_png=struct.unpack('>II',png[16:24])
    require(all(256<=n<=2048 for n in dimensions_png) if spec.get('concept') else dimensions_png==((544,368) if hall else (1024,640)),'Invalid static background PNG dimensions')
    dimensions={row[0]:(row[3],row[4]) for row in spec['layers']} if hall else {p:(256,128) for p in spec['paths'] if p.endswith('.gif')}
    for path,dim in dimensions.items():
        raw=entries[path];require(len(raw)>=10 and raw[:6] in {b'GIF87a',b'GIF89a'} and struct.unpack('<HH',raw[6:10])==dim,'Invalid background GIF')
    return spec


class Backgrounds:
    def __init__(self,service):self.service=service

    def import_package(self,request):
        require(set(request)=={'project_id','site_set_id','expected_head','operation_id','package_base64','package_sha256'},'Invalid background import request')
        require(isinstance(request['package_base64'],str) and len(request['package_base64'])<=4*((MAX_PACKAGE+2)//3),'Encoded background ZIP exceeds limit')
        raw=base64.b64decode(request['package_base64'],validate=True)
        require(digest(raw)==request['package_sha256'],'Background package digest differs')
        return self._import(request,package(raw))

    def import_laboratories(self,request):
        require(set(request)=={'project_id','site_set_id','expected_head','operation_id','package_base64','package_sha256'},'Invalid laboratory import request')
        require(isinstance(request['package_base64'],str) and len(request['package_base64'])<=4*((MAX_PACKAGE+2)//3),'Encoded background ZIP exceeds limit')
        raw=base64.b64decode(request['package_base64'],validate=True);require(digest(raw)==request['package_sha256'],'Background package digest differs')
        groups=laboratories(raw)
        return self._import(request,{name+'/'+p:v for name,assets in groups.items() for p,v in assets.items()},action='laboratory-import')

    def import_companions(self,request):
        require(set(request)=={'project_id','site_set_id','expected_head','operation_id','package_base64','package_sha256'},'Invalid companion import request')
        require(isinstance(request['package_base64'],str) and len(request['package_base64'])<=4*((MAX_PACKAGE+2)//3),'Encoded background ZIP exceeds limit')
        raw=base64.b64decode(request['package_base64'],validate=True);require(digest(raw)==request['package_sha256'],'Background package digest differs')
        groups=companions(raw)
        return self._import(request,{host+'/'+p:v for host,assets in groups.items() for p,v in assets.items()},action='companion-import')

    def _import(self,request,assets,action='background-import'):
        service=self.service;service._authorize(request['project_id'],write=True)
        replay=service._replay(action,request)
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
        return service._write(action,request,changes)

    def select(self,request):
        require(set(request)=={'project_id','site_set_id','expected_head','operation_id','hostname','settings','assets'},'Invalid background selection')
        return self._select(request,{request['hostname']:{k:request[k] for k in ('settings','assets')}},'background-select')

    def select_many(self,request):
        require(set(request)=={'project_id','site_set_id','expected_head','operation_id','backgrounds'},'Invalid background batch selection')
        require(isinstance(request['backgrounds'],dict) and 0<len(request['backgrounds'])<=16,'Invalid background batch size')
        return self._select(request,request['backgrounds'],'background-select-many')

    def _select(self,request,selections,action):
        service=self.service;service._authorize(request['project_id'],write=True)
        replay=service._replay(action,request)
        if replay:return replay
        state,site=service._site(request['project_id'],request['site_set_id']);require(state[1]==request['expected_head'],'Background project changed')
        from spikes.project_publication import identifier
        from spikes import publication_schema as schema
        library=state[4].get(identifier(site['id'],'shared-library'));require(library and library.get('layout')=='generic','Configure shared generic layout first')
        value=dict(library,backgrounds=dict(library.get('backgrounds',{})))
        for host,item in selections.items():
            require(isinstance(item,dict) and set(item)=={'settings','assets'} and isinstance(item['assets'],dict),'Invalid background selection')
            chosen={}
            for path,aid in item['assets'].items():
                uuid(aid);meta=state[3].get(aid);require(meta and meta['privacy'] in {'project','public'} and service._readable(meta),'Protected background asset')
                file=f"artifacts/{aid}/{meta['file']}";chosen[path]=service.references.pinned(request['project_id'],state[1],file,state[2][file],meta)
            if chosen:
                spec=check_assets({p:state[2][pin['path']] for p,pin in chosen.items()})
                value['backgrounds'][host]=dict(settings=settings(item['settings'],spec),assets=chosen)
            else:value['backgrounds'].pop(host,None)
        if not value['backgrounds']:value.pop('backgrounds')
        schema.record(value);links(value,state[4],state[3],set())
        changes=service._record_changes(value,title='Sdílená knihovna');changes[f"artifacts/{value['id']}/metadata.json"]=state[2][f"artifacts/{value['id']}/metadata.json"]
        return service._write(action,request,changes)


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
    if (spec or {}).get('kind')=='hall':return hall_css(value,spec)
    scale=value['scale'];dim=value['dim']
    raw=('html{background:#0b0d11}body.shared-layout.lab-background-host{isolation:isolate;'
            f'background:linear-gradient(rgba(11,13,17,{dim}),rgba(11,13,17,{dim})),url("/lab-bg/lab-static.png") 0 0 / {1024*scale}px {640*scale}px repeat #0b0d11;'
            '}body.shared-layout.lab-background-host.lab-background-active{background:transparent}'
            '.shared-layout>.lab-bg{width:auto;margin:0}'
            '.shared-layout .lab-bg img{max-width:none;border-radius:0}'
            '.lab-background-toggle{position:fixed;right:12px;bottom:12px;z-index:10;min-height:44px;padding:8px 12px;border:1px solid #71808e;border-radius:8px;background:#12161b;color:#f2f4f7;font:14px system-ui;cursor:pointer}'
            '.lab-background-toggle:focus-visible,.lab-foreground-control input:focus-visible{outline:3px solid #8bd3ff;outline-offset:3px}'
            '.lab-background-controls{position:fixed;right:12px;bottom:12px;z-index:10;display:flex;flex-wrap:wrap;justify-content:flex-end;align-items:center;gap:8px;max-width:calc(100vw - 24px);padding:4px 8px;border:1px solid #71808e;border-radius:8px;background:#12161b;color:#f2f4f7;font:14px system-ui}'
            '.shared-layout>.lab-background-controls{width:auto;margin:0}'
            '.lab-background-controls .lab-background-toggle{position:static}'
            '.lab-foreground-control{display:flex;align-items:center;gap:6px;max-width:100%}'
            '.lab-foreground-control input{width:clamp(72px,10vw,140px);max-width:100%;min-height:44px;margin:0}'
            '.lab-foreground-control output{min-width:4ch;text-align:right}'
            '@media(max-width:500px){.lab-foreground-control span{display:none}}')
    if spec:return raw.replace('/lab-bg/lab-static.png','/'+spec['prefix']+'/'+spec['static']).replace('>.lab-bg','>.'+spec['prefix']).replace('.lab-bg img','.'+spec['prefix']+' img')
    return raw


def hall_css(value,spec=None):
    height=(spec or {}).get('room_height',368)
    scale=value['scale'];dim=value['dim'];x=value['x'];number=2 if scale=='auto' else scale
    selector='body.shared-layout.lab-background-host'
    result=('html{background:#0b0d11}'+selector+'{isolation:isolate;image-rendering:pixelated;'
        f'--hall-scale:{number};background-color:#0b0d11;background-image:linear-gradient(rgba(11,13,17,{dim}),rgba(11,13,17,{dim})),url("/hala-bg/hala.png");'
        f'background-size:100% 100%,calc(544px * var(--hall-scale)) calc({height}px * var(--hall-scale));'
        f'background-position:center,calc(50% + {x-.5:.8f} * max(0px,100vw - 544px * var(--hall-scale))) center;'
        'background-repeat:no-repeat;background-attachment:fixed;}'
        +selector+'.lab-background-active{background:transparent}')
    if scale=='auto':
        for n in range(3,17):result+=f'@media(min-width:{544*(n-1)+1}px),(min-height:{height*(n-1)+1}px)'+'{'+selector+'{'+f'--hall-scale:{n}'+'}}'
    legacy=css(dict(scale=2,dim=dim,parallax=0))
    return result+legacy[legacy.index('.shared-layout>.lab-bg'):]+'.shared-layout img{image-rendering:auto}.shared-layout .lab-bg img{image-rendering:pixelated}@media(min-width:1100px){body.lab-background-host>header,body.lab-background-host>main,body.lab-background-host>footer,body.lab-background-host>.shared-directory{width:900px}}'


FOREGROUND_CONTROLS=r'''function mountControls(button){
const controls=document.createElement('div');controls.className='lab-background-controls';controls.setAttribute('role','group');controls.setAttribute('aria-label','Zobrazení pozadí');
const label=document.createElement('label'),name=document.createElement('span'),range=document.createElement('input'),value=document.createElement('output');label.className='lab-foreground-control';name.textContent='Popředí';range.type='range';range.min='0';range.max='100';range.step='1';range.value='75';range.setAttribute('aria-label','Viditelnost popředí');value.textContent='75 %';
const original=new WeakMap();let level=0.75;
function foreground(){for(const e of document.body.children){if(['SCRIPT','STYLE'].includes(e.tagName)||['lab-bg','archiv-bg','lab-background-controls'].some(c=>e.classList.contains(c)))continue;
let item=original.get(e);if(level===1){if(item){e.style.opacity=item.opacity;e.inert=item.inert;original.delete(e)}continue}
if(!item){item={opacity:e.style.opacity,inert:e.inert,computed:Number(getComputedStyle(e).opacity)};original.set(e,item)}e.style.opacity=String(level*item.computed);e.inert=level===0||item.inert}}
range.addEventListener('input',()=>{level=Number(range.value)/100;foreground();value.textContent=range.value+' %'});
label.append(name,range,value);controls.append(button,label);document.body.append(controls);
foreground();new MutationObserver(foreground).observe(document.body,{childList:true});
}'''


HALL_CONTROLS=r'''(()=>{
const api=window.LabBg;if(!api)return;
const calm=matchMedia('(prefers-reduced-motion: reduce)');let manual=false,automatic=document.currentScript.dataset.scale==='auto';
const roomHeight=+(document.currentScript.dataset.roomHeight||368);
const set=api.set.bind(api),pause=api.pause.bind(api),play=api.play.bind(api);
const button=document.createElement('button');button.type='button';button.className='lab-background-toggle';
function apply(){const stopped=manual||calm.matches;stopped?pause():play();button.textContent=calm.matches?'Pohyb omezený v systému':stopped?'Spustit pozadí':'Pozastavit pozadí';button.disabled=calm.matches;button.setAttribute('aria-pressed',String(stopped));}
api.pause=()=>{manual=true;apply()};api.play=()=>{manual=false;apply()};
function fit(){if(automatic)set({scale:Math.min(16,Math.max(2,Math.ceil(Math.max(innerWidth/544,innerHeight/roomHeight))))})}
api.set=p=>{const safe={};if(p.scale==='auto'){automatic=true;safe.scale='auto'}else if(Number.isFinite(p.scale)){automatic=false;safe.scale=Math.max(1,Math.min(4,Math.round(p.scale)))}for(const k of ['dim','x'])if(Number.isFinite(p[k]))safe[k]=Math.max(0,Math.min(1,p[k]));set(safe);fit();apply()};
addEventListener('resize',fit);fit();
button.addEventListener('click',()=>{manual=!manual;apply()});calm.addEventListener('change',apply);
document.body.classList.add('lab-background-active');mountControls(button);apply();
})();'''.replace('mountControls(button);',FOREGROUND_CONTROLS+'\nmountControls(button);')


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
document.body.classList.add('lab-background-active');mountControls(button);apply();
})();'''.replace('mountControls(button);',FOREGROUND_CONTROLS+'\nmountControls(button);')


def render(service,output,snapshot,*,preview=False):
    shared=snapshot.get('shared_content',{});backgrounds=shared.get('backgrounds',{})
    if not backgrounds:return
    require(shared.get('background_runtime_revision')==revision(),'Prepared background renderer changed')
    from spikes.publication_pages import PublicationPages
    state=service._snapshot(snapshot['context']['project_id']);pages=PublicationPages(service)
    for host,item in backgrounds.items():
        spec=descriptor(item['assets'])
        settings(item['settings'],spec);prefix=spec['prefix']
        root=output/host
        require(root.is_dir(),'Background target was not rendered')
        for path,pin in item['assets'].items():
            raw=pages._raw(state,pin);target=root/prefix/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        (root/prefix/'controls.js').write_text(HALL_CONTROLS if spec.get('kind')=='hall' else CONTROLS.replace('window.LabBg','window.'+spec['api']))
        attrs=' '.join(f'data-{key}="{value}"' for key,value in item['settings'].items())
        if spec.get('room_height'):attrs+=' data-room-height="'+str(spec['room_height'])+'"'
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
    for prefix,spec in [*PROFILES.items(),('hala-bg',dict(static='hala.png'))]:
        path='/'+prefix+'/'+spec['static']
        pattern=r'(["\'])(?:/|(?:\.\./)*)'+re.escape(prefix+'/'+spec['static'])+r'\1'
        if re.search(pattern,style):
            raw=files.get(host+path);require(raw is not None,'Frozen static background is missing')
            uri='data:image/png;base64,'+base64.b64encode(raw).decode()
            converted=re.sub(pattern,lambda m:m[1]+uri+m[1],style)
            return text[:marker.start()]+converted+text[marker.end():]
    require('data:image/png;base64,' in style,'Frozen static background is missing')
    return text
