# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Project-owned shared blocks and static, dynamically fetched public projections."""
import re
import base64
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from spikes.metadata import require, uuid
from spikes import publication_schema as schema
from spikes.publication_release import encoded, digest
from spikes.project_publication import identifier

KINDS = {'header', 'footer', 'logo', 'list'}
SLOTS = {'header', 'footer', 'logo', 'navigation', 'lists'}


def text(value, limit=200):
    require(isinstance(value, str) and len(value) <= limit and '\0' not in value, 'Invalid shared text')


def link(value):
    text(value, 2048)
    parsed = urlsplit(value)
    require(parsed.scheme == 'https' and parsed.hostname and not parsed.username and not parsed.password,
            'Shared links require HTTPS without credentials')


def payload(value, kind):
    require(isinstance(value, dict), 'Invalid shared payload')
    if kind == 'logo':
        require(set(value) == {'artifact_id', 'alt', 'url'}, 'Invalid shared logo')
        uuid(value['artifact_id']); text(value['alt']); require(value['alt'].strip(), 'Logo description is required')
        if value['url']: link(value['url'])
    else:
        require(set(value) == {'text', 'items'}, 'Invalid shared block')
        text(value['text'], 8192)
        require(isinstance(value['items'], list) and len(value['items']) <= 100, 'Too many shared list items')
        for item in value['items']:
            require(isinstance(item, dict) and set(item) == {'label', 'url', 'description'}, 'Invalid shared list item')
            text(item['label']); require(item['label'].strip(), 'Item label is required')
            text(item['description'], 2048); link(item['url'])


def validate_record(value, kind):
    if kind == 'shared-library':
        host = value['hostname']
        require(isinstance(host, str) and re.fullmatch(r'[a-z0-9][a-z0-9.-]{0,251}[a-z0-9]', host)
                and '.' in host and '..' not in host, 'Invalid content hostname')
        require(isinstance(value.get('layout','existing'),str) and value.get('layout','existing') in {'existing','generic'},'Invalid shared layout')
        require(isinstance(value.get('defaults',{}),dict) and set(value.get('defaults',{}))<=SLOTS,'Invalid default slots')
        selected=value.get('content_pages',{})
        require(isinstance(selected,dict) and len(selected)<=32 and all(isinstance(h,str) and isinstance(a,str) for h,a in selected.items()),'Invalid root content mapping')
        for aid in selected.values():uuid(aid)
        from spikes.publication_background import validate
        validate(value.get('backgrounds',{}))
        require(not selected or value.get('layout')=='generic','Root content selection requires the generic layout')
        require(isinstance(value['bindings'], dict) and len(value['bindings']) <= 32, 'Invalid shared bindings')
        for hostname, slots in [(None,value.get('defaults',{})),*value['bindings'].items()]:
            require((hostname is None or isinstance(hostname, str)) and isinstance(slots, dict) and set(slots) <= SLOTS, 'Invalid shared slots')
            for slot, ids in slots.items():
                require(isinstance(ids, list) and len(ids) <= (12 if slot == 'lists' else 1)
                        and all(isinstance(i,str) for i in ids) and len(ids) == len(set(ids)), 'Invalid shared selection')
                for aid in ids: uuid(aid)
    else:
        text(value['title']); require(value['title'].strip(), 'Shared title is required')
        require(isinstance(value['kind'],str) and value['kind'] in KINDS and type(value['versioned']) is bool, 'Invalid shared type or version mode')
        require(type(value['revision']) is int and value['revision'] >= 1, 'Invalid shared revision')
        payload(value['payload'], value['kind'])
        require(isinstance(value['history'], list) and len(value['history']) <= 100, 'Shared history limit exceeded')
        require(value['versioned'] or not value['history'], 'Unversioned items cannot retain public-library history')
        require(not value['versioned'] or len(value['history']) == value['revision'] - 1, 'Incomplete shared history')
        for index, old in enumerate(value['history'], 1):
            require(isinstance(old, dict) and set(old) == {'revision','title','payload'} and old['revision'] == index, 'Invalid shared history')
            text(old['title']); payload(old['payload'], value['kind'])


def validate_links(value, records, entities):
    if value['schema'] == schema.schema('shared-item'):
        if value['kind'] == 'logo':
            for revision in [value,*value['history']]:
                aid = revision['payload']['artifact_id']
                require(aid in entities and entities[aid]['kind'] == 'source' and entities[aid].get('file','').endswith('.png'), 'Shared logo requires a PNG source')
        return
    libraries = [v for v in records.values() if v['schema'] == schema.schema('shared-library') and v['site_set_id'] == value['site_set_id']]
    require(len(libraries) == 1, 'Duplicate shared library')
    site = records[value['site_set_id']]
    hosts = {s['hostname'] for s in site['config']['sites']} | {p['hostname'] for p in records.values()
        if p['schema'] == schema.schema('page') and p['site_set_id'] == site['id'] and p['disclosure'] == 'candidate'}
    hosts.update(a['hostname'] for p in records.values() if p['schema']==schema.schema('page') and p['site_set_id']==site['id'] and p['disclosure']=='candidate' for a in p.get('aliases',[]))
    from spikes.publication_background import links
    links(value,records,entities,hosts)
    require(value['hostname'] not in hosts and set(value['bindings']) <= hosts, 'Content host or binding conflicts with website domains')
    roots={s['hostname'] for s in site['config']['sites']}
    for host,aid in value.get('content_pages',{}).items():
        page=records.get(aid)
        require(host in roots and page and page['schema']==schema.schema('page') and page['site_set_id']==site['id'] and page['hostname']==host and page['disclosure']=='candidate' and page['placement']!='page','Invalid selected root page')
    generated={generated_id(site['id'],kind):kind for kind in ('header','footer','directory')}
    for slots in [value.get('defaults',{}),*value['bindings'].values()]:
        for slot, ids in slots.items():
            for aid in ids:
                expected='list' if slot in {'lists','navigation'} else slot
                if aid in generated:
                    require(expected==('list' if generated[aid]=='directory' else generated[aid]),'Incompatible generated shared item')
                    continue
                item = records.get(aid)
                require(item and item['schema'] == schema.schema('shared-item') and item['site_set_id'] == site['id']
                        and item['kind'] == expected, 'Shared slot points to an incompatible item')


def generated_id(site_set_id,kind):
    return identifier(site_set_id,'shared-generated-'+kind)


class SharedContent:
    def __init__(self, service): self.service = service

    def list(self, project_id, site_set_id):
        state, _ = self.service._site(project_id, site_set_id)
        values = [v for v in state[4].values() if v.get('site_set_id') == site_set_id
                  and v['schema'] in {schema.schema('shared-library'), schema.schema('shared-item')}
                  and self.service._readable(state[3][v['id']])]
        # Never return a logo whose source has become private at this boundary.
        values = [v for v in values if v['schema'] != schema.schema('shared-item') or v['kind'] != 'logo'
                  or all(self.service._readable(state[3][x['payload']['artifact_id']]) for x in [v,*v['history']])]
        library=next((v for v in values if v['schema']==schema.schema('shared-library')),None)
        site=state[4][site_set_id]
        generated=self.generated(state,site,library) if library else []
        bindings=self.bindings(state,site,library) if library else {}
        return dict(project_id=project_id,site_set_id=site_set_id,expected_head=state[1],generated_items=generated,
                    library=next((v for v in values if v['schema']==schema.schema('shared-library')),None),
                    items=[dict(v,used_by=[host for host,slots in bindings.items() if any(v['id'] in ids for ids in slots.values())])
                        for v in values if v['schema']==schema.schema('shared-item')])

    def save(self, request):
        required={'project_id','site_set_id','expected_head','operation_id','item_id','title','kind','versioned','payload'}
        require(isinstance(request,dict) and set(request)==required,'Invalid shared item request')
        service=self.service;service._authorize(request['project_id'],write=True)
        replay=service._replay('shared-save',request)
        if replay:return replay
        state,site=service._site(request['project_id'],request['site_set_id'])
        uuid(request['item_id']);require(request['item_id'] not in {generated_id(site['id'],k) for k in ('header','footer','directory')},'Generated items are read-only');old=state[4].get(request['item_id'])
        require(not old or old['schema']==schema.schema('shared-item') and old['site_set_id']==site['id'],'Shared item identity collision')
        require(not old or old['versioned']==request['versioned'] and old['kind']==request['kind'],'Shared type and version mode are fixed after creation')
        history=[] if not old else list(old['history'])
        if old and old['versioned']:history.append({k:old[k] for k in ('revision','title','payload')})
        value=dict(schema=schema.schema('shared-item'),id=request['item_id'],project_id=request['project_id'],site_set_id=site['id'],
                   **{k:request[k] for k in ('title','kind','versioned','payload')},revision=1 if not old else old['revision']+1,history=history)
        schema.record(value)
        if value['kind']=='logo':self._logo(state,value['payload'])
        changes=service._record_changes(value,title=value['title'])
        if old:changes[f"artifacts/{old['id']}/metadata.json"]=state[2][f"artifacts/{old['id']}/metadata.json"]
        return service._write('shared-save',request,changes)

    def configure(self, request):
        require(isinstance(request,dict) and {'project_id','site_set_id','expected_head','operation_id','hostname','bindings'}<=set(request)<={'project_id','site_set_id','expected_head','operation_id','hostname','bindings','layout','defaults','content_pages'},'Invalid shared library request')
        service=self.service;service._authorize(request['project_id'],write=True)
        replay=service._replay('shared-configure',request)
        if replay:return replay
        state,site=service._site(request['project_id'],request['site_set_id'])
        aid=identifier(site['id'],'shared-library')
        value=dict(schema=schema.schema('shared-library'),id=aid,project_id=request['project_id'],site_set_id=site['id'],hostname=request['hostname'],bindings=request['bindings'])
        old=state[4].get(aid)
        if old and 'backgrounds' in old:value['backgrounds']=old['backgrounds']
        for key in ('layout','defaults','content_pages'):
            if key in request:value[key]=request[key]
            elif old and key in old:value[key]=old[key]
        schema.record(value)
        require(not old or old['hostname']==value['hostname'],'Content hostname is fixed; changing it requires an explicit migration')
        changes=service._record_changes(value,title='Sdílená knihovna')
        if old:changes[f'artifacts/{aid}/metadata.json']=state[2][f'artifacts/{aid}/metadata.json']
        return service._write('shared-configure',request,changes)

    def bindings(self,state,site,lib):
        defaults=dict(header=[generated_id(site['id'],'header')],footer=[generated_id(site['id'],'footer')],navigation=[generated_id(site['id'],'directory')]) if lib.get('layout')=='generic' else {}
        defaults.update(lib.get('defaults',{}))
        hosts={s['hostname'] for s in site['config']['sites']}|{p['hostname'] for p in state[4].values() if p['schema']==schema.schema('page') and p['site_set_id']==site['id'] and p['disclosure']=='candidate'}
        return {h:dict(defaults,**lib['bindings'].get(h,{})) for h in sorted(hosts)} if defaults or lib.get('layout')=='generic' else dict(lib['bindings'])

    def generated(self,state,site,library):
        entries={s['hostname']:dict(label=s['title'],url='https://'+s['hostname']+'/',description=s['description']) for s in site['config']['sites']}
        for page in sorted(state[4].values(),key=lambda v:v['id']):
            if page['schema']!=schema.schema('page') or page['site_set_id']!=site['id'] or page['disclosure']!='candidate' or page['placement']!='page':continue
            pins=([page['source_pin']] if page['source_pin'] else [])+[v['pin'] for v in page['images']]
            if any(not self.service._readable(state[3][aid]) or state[3][aid]['privacy'] not in {'public','project'} for aid in [page['id']]+[pin['artifact_id'] for pin in pins]):continue
            description=page.get('description') or summary(page['markdown'])
            entries[page['hostname']+(page.get('path','/') if page.get('path','/')!='/' else '')]=dict(label=page['title'],url='https://'+page['hostname']+page.get('path','/'),description=description)
        for host,aid in library.get('content_pages',{}).items():
            page=state[4][aid];require(self.service._readable(state[3][aid]) and state[3][aid]['privacy'] in {'project','public'},'Protected root page')
            entries[host]['description']=page.get('description') or summary(page['markdown'])
        entries.pop(library['hostname'],None)
        payloads={'directory':dict(text='Weby a poddomény',items=[entries[h] for h in sorted(entries)]),
                  'header':dict(text=site['title'],items=[]),'footer':dict(text=site['title'],items=[])}
        return [dict(id=generated_id(site['id'],kind),title={'directory':'Weby a poddomény','header':'Společná hlavička','footer':'Společné zápatí'}[kind],kind='list' if kind=='directory' else kind,revision=1,payload=payloads[kind],generated=True,versioned=False,history=[]) for kind in ('header','directory','footer')]

    def _logo(self,state,value):
        import struct
        aid=value['artifact_id'];require(aid in state[3] and state[3][aid]['privacy'] in {'project','public'},'Protected logo requires separate privacy review')
        meta=state[3][aid];require(self.service._readable(meta) and meta['kind']=='source' and meta.get('file','').endswith('.png'),'Shared logo is unavailable')
        raw=state[2][f"artifacts/{aid}/{meta['file']}"]
        require(raw.startswith(b'\x89PNG\r\n\x1a\n') and 33<=len(raw)<=8*1024*1024 and raw[12:16]==b'IHDR','Invalid shared PNG')
        w,h=struct.unpack('>II',raw[16:24]);require(0<w<=4096 and 0<h<=4096 and w*h<=16*1024*1024,'Shared PNG exceeds dimension limits')
        return raw,dict(artifact_id=aid,sha256=digest(raw),metadata_sha256=digest(encoded(meta)))

    def library(self,state,site):
        libraries=[v for v in state[4].values() if v['schema']==schema.schema('shared-library') and v['site_set_id']==site['id']]
        if not libraries:return None
        lib=libraries[0];require(self.service._readable(state[3][lib['id']]) and state[3][lib['id']]['privacy'] in {'public','project'},'Protected shared library')
        return lib

    def projection(self,state,site):
        lib=self.library(state,site)
        if lib is None:return None
        items=[]
        for item in sorted(state[4].values(),key=lambda v:v['id']):
            if item['schema']!=schema.schema('shared-item') or item['site_set_id']!=site['id']:continue
            meta=state[3][item['id']];require(self.service._readable(meta) and meta['privacy'] in {'public','project'},'Protected shared item')
            public={k:item[k] for k in ('id','title','kind','revision','payload')};public['metadata_sha256']=digest(encoded(meta))
            if item['kind']=='logo':
                raw,pin=self._logo(state,item['payload']);public['logo_pin']=pin
            items.append(public)
        items.extend(dict(v,metadata_sha256=digest(encoded(v))) for v in self.generated(state,site,lib))
        bindings=self.bindings(state,site,lib)
        from spikes.publication_background import projection
        from spikes.publication_idea_map import projection as idea_projection
        from spikes.publication_editorial import projection as editorial_projection
        return dict(root_pages={h:dict(id=a,slug=state[4][a]['slug']) for h,a in lib.get('content_pages',{}).items()},layout=lib.get('layout','existing'),runtime_revision=digest(Path(__file__).read_bytes()),hostname=lib['hostname'],bindings=bindings,items=items,metadata_sha256=digest(encoded(state[3][lib['id']])),**projection(self.service,state,lib),**idea_projection(state,site),**editorial_projection(self.service,state,site))

    def render(self,output,snapshot,*,preview=False):
        shared=snapshot.get('shared_content')
        if not shared:return
        require(shared['runtime_revision']==digest(Path(__file__).read_bytes()),'Prepared shared renderer changed')
        host=shared['hostname'];root=output/host;root.mkdir(parents=True,exist_ok=True)
        items={i['id']:i for i in shared['items']};state=None;previews={}
        for item in items.values():
            value={k:item[k] for k in ('id','title','kind','revision','payload')}
            if item['kind']=='logo':
                if state is None:state=self.service._snapshot(snapshot['context']['project_id'])
                raw,pin=self._logo(state,item['payload']);require(pin==item['logo_pin'],'Shared logo changed during build')
                path='assets/'+digest(raw)+'.png';target=root/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
                value['payload']=dict(alt=item['payload']['alt'],url=item['payload']['url'],src='https://'+host+'/'+path)
            previews[item['id']]=value
            if item['kind']=='logo':previews[item['id']]=dict(value,payload=dict(value['payload'],src='data:image/png;base64,'+base64.b64encode(raw).decode()))
            target=root/'artifacts'/item['id']/'latest.json';target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(encoded(value))
        (root/'layout.css').write_text(LAYOUT_CSS)
        runtime_revision=digest(LOADER.encode())
        (root/'runtime.js').write_text('document.currentScript.dataset.revision="'+runtime_revision+'";\n'+LOADER)
        (root/'bindings.json').write_bytes(encoded(dict(schema='fpw-publication-runtime-v1',
            bindings=shared['bindings'],kinds={aid:item['kind'] for aid,item in items.items()},
            stylesheet_revision=digest(LAYOUT_CSS.encode()),runtime_revision=runtime_revision)))
        stylesheet=root/layout_asset()
        stylesheet.parent.mkdir(parents=True,exist_ok=True)
        stylesheet.write_bytes(LAYOUT_CSS.encode())
        (root/'index.html').write_text('<!doctype html><html lang="cs"><head><meta charset="utf-8"><title>Sdílený obsah</title></head><body><h1>Sdílený obsah</h1></body></html>')
        for hostname,slots in shared['bindings'].items():
            paths=sorted((output/hostname).rglob('index.html'))
            require(paths,'Shared binding page was not rendered')
            for path in paths:
                if path.parent==output/hostname and (output/hostname/'_routes.json').is_file():
                    import json
                    table=json.loads((output/hostname/'_routes.json').read_text())['routes']
                    if '/' in table and table['/']['hostname']!=hostname:continue
                require(path.is_file(),'Shared binding page was not rendered')
                prefix=[];suffix=[]
                html=path.read_text()
                if shared.get('layout')=='generic':
                    main=re.search(r'<main\b[^>]*>(.*?)</main\s*>',html,re.S|re.I)
                    require(main,'Generic layout requires rendered main content')
                    main_text=main[1]
                    if path==output/hostname/'index.html' and hostname in shared.get('root_pages',{}):
                        main_text=selected_article(main_text,shared['root_pages'][hostname]['slug'])
                        main_text=re.sub(r'<h2>(.*?)</h2>',r'<h1>\1</h1>',main_text,count=1,flags=re.S)
                    title=re.search(r'<title[^>]*>.*?</title>',html,re.S|re.I)
                    description=re.search(r'<meta\b[^>]*name=[\"\']description[\"\'][^>]*>',html,re.I)
                    canonical=re.search(r'<link\b[^>]*rel=[\"\']canonical[\"\'][^>]*>',html,re.I)
                    styles='<style>'+LAYOUT_CSS+'</style>' if preview and 'portfolio_projection' not in snapshot else '<link rel="stylesheet" href="/_shared/'+host+'/'+layout_asset()+'"><link data-shared-stylesheet rel="stylesheet" href="/_shared/'+host+'/layout.css">'
                    html='<!doctype html><html lang="cs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'+(title[0] if title else '<title>'+escape(hostname)+'</title>')+(description[0] if description else '')+(canonical[0] if canonical else '')+styles+'</head><body class="shared-layout"><a class="skip-link" href="#page-content">Přejít na obsah</a><main id="page-content">'+main_text+'</main></body></html>'
                for slot in ('logo','header','navigation','lists','footer'):
                    for aid in slots.get(slot,[]):
                        tag={'header':'header','footer':'footer','logo':'div','navigation':'nav','lists':'section'}[slot]
                        url='/_shared/'+host+'/artifacts/'+aid+'/latest.json'
                        inline=preview and 'portfolio_projection' not in snapshot
                        body=self.static(previews[aid],tree=slot=='navigation') if inline else 'Načítání sdíleného obsahu…'
                        block='<'+tag+(' aria-label="Weby a poddomény"' if slot=='navigation' else '')+' data-shared-url="'+escape(url,quote=True)+'" data-shared-kind="'+items[aid]['kind']+'" aria-live="polite">'+body+'</'+tag+'>'
                        if slot=='navigation' and shared.get('layout')=='generic':
                            # The full directory stays available without pushing the
                            # page introduction below a screenful of unrelated cards.
                            block='<details class="shared-directory"><summary>Weby a poddomény</summary>'+block+'</details>'
                        pattern=r'<'+tag+r'\b[^>]*>.*?</'+tag+r'\s*>'
                        if slot in {'header','footer'} and re.search(pattern,html,re.S|re.I):
                            html=re.sub(pattern,lambda _:block,html,count=1,flags=re.S|re.I)
                        else:(suffix if slot in {'footer','lists'} else prefix).append(block)
                require(re.search(r'<body\b[^>]*>',html,re.I) and re.search(r'</body\s*>',html,re.I),'Shared blocks require an HTML body')
                html=re.sub(r'(<body\b[^>]*>)',lambda m:m[0]+''.join(prefix),html,count=1,flags=re.I)
                html=re.sub(r'</body\s*>',lambda m:''.join(suffix)+('' if preview else '<script src="/_shared/'+host+'/runtime.js" data-shared-library="'+host+'" defer></script>')+m[0],html,count=1,flags=re.I)
                path.write_text(html)
        from spikes.publication_background import render
        render(self.service,output,snapshot,preview=preview)
        from spikes.publication_idea_map import render as render_ideas
        render_ideas(output,snapshot,preview=preview)
        from spikes.publication_editorial import render as render_editorial
        render_editorial(output,snapshot,preview=preview)

    @staticmethod
    def static(item, *, tree=False):
        p=item['payload']
        if item['kind']=='logo':
            image='<img src="'+escape(p['src'],quote=True)+'" alt="'+escape(p['alt'],quote=True)+'" style="max-width:100%;max-height:120px">'
            return '<a href="'+escape(p['url'],quote=True)+'">'+image+'</a>' if p['url'] else image
        if tree:
            hosts=[urlsplit(x['url']).hostname or '' for x in p['items']]
            parents=directory_parents([x['url'] for x in p['items']])
            def branch(parent):
                result=[]
                for i,x in enumerate(p['items']):
                    if parents[i]!=parent:continue
                    nested=branch(i)
                    result.append('<li><a href="'+escape(x['url'],quote=True)+'">'+escape(x['label'])+'</a><span class="shared-domain-host">'+escape(hosts[i]+urlsplit(x['url']).path)+'</span>'+('<p class="shared-domain-description">'+escape(x['description'])+'</p>' if x['description'] else '')+nested+'</li>')
                return ('<ul'+(' class="shared-domain-tree" aria-label="Hlavní domény"' if parent is None else ' aria-label="Poddomény"')+'>'+''.join(result)+'</ul>') if result else ''
            return '<p>Hlavní domény</p>'+branch(None)
        return '<p>'+escape(p['text'])+'</p><ul>'+''.join('<li><a href="'+escape(x['url'],quote=True)+'">'+escape(x['label'])+'</a> '+escape(x['description'])+'</li>' for x in p['items'])+'</ul>'


def directory_parents(hosts):
    """Use the nearest listed ancestor, never guess a registrable domain."""
    urls=[urlsplit(h if '://' in h else 'https://'+h+'/') for h in hosts]
    result=[]
    for i,child in enumerate(urls):
        candidates=[j for j,parent in enumerate(urls) if j!=i and
            (child.hostname==parent.hostname and child.path!=parent.path and child.path.startswith(parent.path.rstrip('/')+'/')
             or child.hostname.endswith('.'+parent.hostname) and (parent.path or '/')=='/')]
        result.append(max(candidates,key=lambda j:len(urls[j].hostname)+len(urls[j].path),default=None))
    return result


LOADER=r'''(()=>{
const script=document.currentScript,library=script?.dataset.sharedLibrary;
const base=library?'/_shared/'+library+'/':null;
const owner=window.__fpwSharedRuntime||(window.__fpwSharedRuntime={});
if(library)owner[library]?.stop();
let stopped=false,configurationGeneration=0,signature=null,replacement=null;
const safe=u=>{const x=new URL(u);if(x.protocol!=='https:'||x.username||x.password)throw Error('URL');return x.href;};
const generations=new WeakMap();
async function load(el){const generation=(generations.get(el)||0)+1;generations.set(el,generation);try{
 const response=await fetch(el.dataset.sharedUrl,{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(10000)});
 if(!response.ok)throw Error('HTTP');const value=await response.json();if(value.kind!==el.dataset.sharedKind)throw Error('Type');
 if(generations.get(el)!==generation)return;
 const p=value.payload,fragment=document.createDocumentFragment();
 if(value.kind==='logo'){const img=document.createElement('img');const image=new URL(safe(p.src));const shared=new URL(el.dataset.sharedUrl,location.href).pathname.match(/^\/_shared\/([^/]+)\//);img.src=shared&&image.hostname===shared[1]&&/^\/assets\/[0-9a-f]{64}\.png$/.test(image.pathname)?'/_shared/'+shared[1]+image.pathname:image.href;img.alt=p.alt;img.style.maxWidth='100%';img.style.maxHeight='120px';if(p.url){const a=document.createElement('a');a.href=safe(p.url);a.append(img);fragment.append(a);}else fragment.append(img);}
 else if(el.tagName==='NAV'){
  const urls=p.items.map(item=>new URL(safe(item.url))),hosts=urls.map(u=>u.hostname),parents=urls.map((child,i)=>{let parent=null;urls.forEach((candidate,j)=>{if(j!==i&&((child.hostname===candidate.hostname&&child.pathname!==candidate.pathname&&child.pathname.startsWith(candidate.pathname.replace(/\/$/,'')+'/'))||(child.hostname.endsWith('.'+candidate.hostname)&&candidate.pathname==='/'))&&(parent===null||candidate.hostname.length+candidate.pathname.length>urls[parent].hostname.length+urls[parent].pathname.length))parent=j;});return parent;});
  const title=document.createElement('p');title.textContent='Hlavní domény';fragment.append(title);
  const branch=parent=>{const ul=document.createElement('ul');ul.setAttribute('aria-label',parent===null?'Hlavní domény':'Poddomény');if(parent===null)ul.className='shared-domain-tree';p.items.forEach((item,i)=>{if(parents[i]!==parent)return;const li=document.createElement('li'),a=document.createElement('a'),host=document.createElement('span');a.href=safe(item.url);a.textContent=item.label;host.className='shared-domain-host';host.textContent=hosts[i]+urls[i].pathname;li.append(a,host);if(item.description){const description=document.createElement('p');description.className='shared-domain-description';description.textContent=item.description;li.append(description);}const nested=branch(i);if(nested.childElementCount)li.append(nested);ul.append(li);});return ul;};fragment.append(branch(null));
 }
 else{if(p.text){const text=document.createElement('p');text.textContent=p.text;fragment.append(text);}const ul=document.createElement('ul');for(const item of p.items){const li=document.createElement('li'),a=document.createElement('a');a.href=safe(item.url);a.textContent=item.label;li.append(a);if(item.description)li.append(document.createTextNode(' '+item.description));ul.append(li);}fragment.append(ul);}
 el.replaceChildren(fragment);el.removeAttribute('data-shared-error');
 }catch(_){if(generations.get(el)!==generation)return;el.textContent='Sdílený obsah je nyní nedostupný.';el.setAttribute('data-shared-error','true');}}
async function refresh(){
 if(stopped)return;
 const generation=++configurationGeneration;
 if(base)try{
  const response=await fetch(base+'bindings.json',{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(10000)});
  if(!response.ok)throw Error('Configuration HTTP');const config=await response.json();
  if(stopped||configurationGeneration!==generation)return;
  if(config.schema!=='fpw-publication-runtime-v1'||!Object.hasOwn(config.bindings,location.hostname))throw Error('Configuration');
  const slots=config.bindings[location.hostname],kinds=config.kinds;
  const tags={logo:'div',header:'header',navigation:'nav',lists:'section',footer:'footer'};
  for(const [slot,ids] of Object.entries(slots)){
   if(!Object.hasOwn(tags,slot)||!Array.isArray(ids))throw Error('Slot');
   for(const id of ids)if(!/^[0-9a-f-]{36}$/.test(id)||kinds[id]!==({navigation:'list',lists:'list'}[slot]||slot))throw Error('Item');
  }
  if(!/^[0-9a-f]{64}$/.test(config.runtime_revision)||!/^[0-9a-f]{64}$/.test(config.stylesheet_revision))throw Error('Revision');
  const css=document.querySelector('[data-shared-stylesheet]');
  if(css&&css.dataset.revision!==config.stylesheet_revision){css.href=base+'layout.css?v='+config.stylesheet_revision;css.dataset.revision=config.stylesheet_revision;}
  if(config.runtime_revision!==script.dataset.revision&&!replacement){
   replacement=document.createElement('script');replacement.src=base+'runtime.js?v='+config.runtime_revision;replacement.dataset.sharedLibrary=library;
   replacement.onerror=()=>{replacement.remove();replacement=null;};document.body.append(replacement);
  }
  const next=JSON.stringify(slots);
  if(signature!==next){
   const main=document.querySelector('main');if(!main)throw Error('Main');
   const open=Boolean(document.querySelector('.shared-directory')?.open);
   document.querySelectorAll('[data-shared-url],.shared-directory').forEach(el=>el.remove());
   const prefix=document.createDocumentFragment(),suffix=document.createDocumentFragment();
   for(const slot of ['logo','header','navigation','lists','footer'])for(const id of slots[slot]||[]){
    const el=document.createElement(tags[slot]);el.dataset.sharedUrl=base+'artifacts/'+id+'/latest.json';el.dataset.sharedKind=kinds[id];el.setAttribute('aria-live','polite');el.textContent='Načítání sdíleného obsahu…';
    let block=el;
    if(slot==='navigation'){el.setAttribute('aria-label','Weby a poddomény');if(document.body.classList.contains('shared-layout')){block=document.createElement('details');block.className='shared-directory';block.open=open;const title=document.createElement('summary');title.textContent='Weby a poddomény';block.append(title,el);}}
    if(slot==='header'||slot==='footer'){const previous=[...document.body.children].find(child=>child.tagName===tags[slot].toUpperCase());previous?.remove();}
    (slot==='lists'||slot==='footer'?suffix:prefix).append(block);
   }
   main.before(prefix);main.after(suffix);signature=next;
  }
  document.documentElement.removeAttribute('data-shared-config-error');
  document.querySelector('[data-shared-status]')?.remove();
 }catch(_){
  if(stopped||configurationGeneration!==generation)return;
  document.documentElement.setAttribute('data-shared-config-error','true');
  let status=document.querySelector('[data-shared-status]');
  if(!status){status=document.createElement('p');status.dataset.sharedStatus='';status.setAttribute('role','status');document.body.append(status);}
  status.textContent='Aktualizaci sdílené knihovny se nepodařilo ověřit.';
 }
 if(!stopped&&configurationGeneration===generation)document.querySelectorAll('[data-shared-url]').forEach(load);
}
const pageshow=event=>{if(event.persisted)refresh();},visible=()=>{if(!document.hidden)refresh();};
window.addEventListener('pageshow',pageshow);document.addEventListener('visibilitychange',visible);
const interval=setInterval(()=>{if(!document.hidden)refresh();},60000);
if(library)owner[library]={stop(){stopped=true;script.remove();clearInterval(interval);window.removeEventListener('pageshow',pageshow);document.removeEventListener('visibilitychange',visible);}};
refresh();
})();'''


def summary(markdown):
    """A bounded plain-text excerpt; never evaluate HTML or Markdown links."""
    paragraphs=re.split(r'\n\s*\n',markdown)
    paragraph=next((p for p in paragraphs if p.strip() and not p.lstrip().startswith('#')),paragraphs[0])
    paragraph=re.sub(r'!?\[([^\]]*)\]\([^)]*\)',r'\1',paragraph)
    return re.sub(r'\s+',' ',re.sub(r'[#*_`<>]','',paragraph)).strip()[:512]


LAYOUT_CSS="""
:root{color-scheme:dark;--bg:#0b0d10;--panel:#12161b;--text:#f2f4f7;--muted:#aab3bd;--line:#252b33;--accent:#8bd3ff;--accent2:#d5ff8b}
*{box-sizing:border-box}
body.shared-layout{margin:0;color:var(--text);background:radial-gradient(circle at 15% 0%,rgba(139,211,255,.10),transparent 32rem),radial-gradient(circle at 85% 25%,rgba(213,255,139,.07),transparent 28rem),var(--bg);font:1.05rem/1.7 Inter,ui-sans-serif,system-ui,sans-serif}
.shared-layout>header,.shared-layout>footer,.shared-layout>nav,.shared-layout>div,.shared-layout>section,.shared-layout>main,.shared-layout>.shared-directory{width:min(1080px,calc(100% - 40px));margin-inline:auto}
.shared-layout>header{padding-block:1.5rem;font-weight:700;letter-spacing:.02em;border-bottom:1px solid var(--line)}
.shared-layout>header p,.shared-layout>footer p{margin:0}
.shared-layout>main{padding-block:clamp(2.5rem,7vw,5.5rem)}
.shared-layout>main>article{max-width:900px}
.shared-layout>footer{padding-block:2rem 3rem;border-top:1px solid var(--line);color:var(--muted);font-size:.92rem}
.shared-layout a{color:var(--accent);overflow-wrap:anywhere;text-underline-offset:.2em}
.shared-layout a:hover{color:var(--accent2)}
.shared-layout h1{max-width:960px;font-size:clamp(2.5rem,6.5vw,5.5rem);line-height:1.02;letter-spacing:-.05em;margin:0 0 1.75rem;text-wrap:balance}
.shared-layout h2{margin:2.5rem 0 1rem;font-size:clamp(1.5rem,3vw,2.1rem);letter-spacing:-.025em;line-height:1.2}
.shared-layout h3{line-height:1.3}
.shared-layout main p,.shared-layout main li{color:var(--muted)}
.shared-layout main strong{color:var(--text)}
.shared-layout main h1+p{font-size:clamp(1.2rem,2.3vw,1.5rem);color:var(--accent)}
.shared-layout img{max-width:100%;height:auto;border-radius:1rem}
.shared-layout figure{margin:1.5rem 0}
.shared-layout pre{overflow:auto;padding:1rem;background:var(--panel)}
.shared-layout .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:1rem}
.shared-layout .card{padding:1.5rem;border:1px solid var(--line);border-radius:1.25rem;background:var(--panel)}
.shared-layout .shared-directory{border-bottom:1px solid var(--line)}
.shared-directory>summary{padding-block:.85rem;cursor:pointer;color:var(--muted);font-size:.92rem;width:fit-content}
.shared-directory>summary:hover,.shared-directory>summary:focus-visible{color:var(--accent)}
.shared-directory nav{padding-bottom:1rem}
.shared-directory nav>p{margin:.5rem 0;color:var(--muted)}
.shared-directory nav ul{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:.75rem;padding:0;list-style:none}
.shared-directory nav li{padding:1rem;background:var(--panel);border:1px solid var(--line);border-radius:1rem;color:var(--muted);font-size:.92rem}
.shared-directory nav li>a{display:block;font-weight:650;margin-bottom:.3rem}
.shared-directory nav .shared-domain-tree{display:block}
.shared-directory nav .shared-domain-tree>li{margin-block:1rem}
.shared-directory nav .shared-domain-tree ul{display:block;margin:.75rem 0 0 .4rem;padding-left:1rem;border-left:1px solid var(--line)}
.shared-directory nav .shared-domain-tree ul>li{border:0;border-radius:0;padding:.65rem 0 .65rem .5rem}
.shared-domain-host{display:block;font-size:.8rem;color:var(--accent);overflow-wrap:anywhere}
.shared-directory nav .shared-domain-description{margin:.35rem 0;color:var(--muted)}
.shared-layout .skip-link{position:absolute;left:-10000px}
.shared-layout .skip-link:focus{left:1rem;top:1rem;background:var(--panel);padding:.5rem;z-index:10}
@media(max-width:600px){.shared-layout>main{padding-block:2.5rem}.shared-directory nav ul{grid-template-columns:1fr}}
@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto!important}}
"""


def layout_asset():
    """Immutable implementation dependency; latest content remains dynamic."""
    return 'styles/'+digest(LAYOUT_CSS.encode())+'.css'


def selected_article(html, slug):
    """Keep the exact reviewed module output, including nested catalogue cards."""
    class Article(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.depth=0;self.start=None;self.result=None
            self.lines=[0]
            for match in re.finditer('\n',html):self.lines.append(match.end())
        def source_offset(self):
            line,column=self.getpos();return self.lines[line-1]+column
        def handle_starttag(self,tag,attrs):
            if tag!='article' or self.result is not None:return
            if self.depth:self.depth+=1
            elif dict(attrs).get('id')==slug:self.start=self.source_offset();self.depth=1
        def handle_endtag(self,tag):
            if tag=='article' and self.depth:
                self.depth-=1
                if not self.depth:self.result=html[self.start:html.index('>',self.source_offset())+1]
    parser=Article();parser.feed(html)
    require(parser.result is not None,'Selected root content was not rendered')
    return parser.result


def shared_asset_key(url):
    """Resolve public canonical or same-origin shared URLs against a manifest."""
    address=urlsplit(url)
    if address.scheme in {'http','https'} and address.hostname:return address.hostname+address.path
    if not address.scheme and not address.netloc and address.path.startswith('/_shared/'):
        return address.path[len('/_shared/'):]
    return None


def preview_bindings(html,files,hostname):
    """Resolve live slot assignments from this release, without running scripts."""
    marker=re.search(r'<script\b[^>]*data-shared-library="([^"]+)"',html)
    if not marker:return html  # Legacy inline loaders keep their pinned slots.
    library=marker[1];key=library+'/bindings.json'
    if key not in files:return html
    from spikes.metadata import parse_json
    config=parse_json(files[key],1024*1024)
    if hostname not in config['bindings']:return html
    html=re.sub(r'<(header|footer|div|nav|section)\b[^>]*data-shared-url="[^"]+"[^>]*>.*?</\1>','',html,flags=re.S)
    html=re.sub(r'<details class="shared-directory">.*?</details>','',html,flags=re.S)
    prefix=[];suffix=[]
    for slot in ('logo','header','navigation','lists','footer'):
        for aid in config['bindings'][hostname].get(slot,[]):
            tag={'logo':'div','header':'header','navigation':'nav','lists':'section','footer':'footer'}[slot]
            block='<'+tag+' data-shared-url="/_shared/'+library+'/artifacts/'+aid+'/latest.json" data-shared-kind="'+config['kinds'][aid]+'">Načítání sdíleného obsahu…</'+tag+'>'
            if slot=='navigation' and 'class="shared-layout"' in html:
                block='<details class="shared-directory"><summary>Weby a poddomény</summary>'+block+'</details>'
            if slot in {'header','footer'}:
                # The page's own main content is never a shared slot.
                parts=re.split(r'(<main\b[^>]*>.*?</main>)',html,maxsplit=1,flags=re.S)
                for index in (0,2):
                    if index<len(parts):parts[index]=re.sub(r'<'+tag+r'\b[^>]*>.*?</'+tag+r'>','',parts[index],count=1,flags=re.S)
                html=''.join(parts)
            (suffix if slot in {'lists','footer'} else prefix).append(block)
    html=re.sub(r'(<body\b[^>]*>)',lambda m:m[0]+''.join(prefix),html,count=1)
    return re.sub(r'</body>',lambda m:''.join(suffix)+m[0],html,count=1)
