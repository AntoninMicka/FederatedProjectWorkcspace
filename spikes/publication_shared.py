# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Project-owned shared blocks and static, dynamically fetched public projections."""
import re
import base64
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from spikes.metadata import require, uuid
from spikes import publication_schema as schema
from spikes.publication_release import encoded, digest
from spikes.project_publication import identifier

KINDS = {'header', 'footer', 'logo', 'list'}
SLOTS = {'header', 'footer', 'logo', 'lists'}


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
        require(isinstance(value['bindings'], dict) and len(value['bindings']) <= 32, 'Invalid shared bindings')
        for hostname, slots in value['bindings'].items():
            require(isinstance(hostname, str) and isinstance(slots, dict) and set(slots) <= SLOTS, 'Invalid shared slots')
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
    require(value['hostname'] not in hosts and set(value['bindings']) <= hosts, 'Content host or binding conflicts with website domains')
    for slots in value['bindings'].values():
        for slot, ids in slots.items():
            for aid in ids:
                item = records.get(aid)
                require(item and item['schema'] == schema.schema('shared-item') and item['site_set_id'] == site['id']
                        and item['kind'] == ('list' if slot == 'lists' else slot), 'Shared slot points to an incompatible item')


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
        return dict(project_id=project_id,site_set_id=site_set_id,expected_head=state[1],
                    library=next((v for v in values if v['schema']==schema.schema('shared-library')),None),
                    items=[dict(v,used_by=[host for lib in values if lib['schema']==schema.schema('shared-library')
                        for host,slots in lib['bindings'].items() if any(v['id'] in ids for ids in slots.values())])
                        for v in values if v['schema']==schema.schema('shared-item')])

    def save(self, request):
        required={'project_id','site_set_id','expected_head','operation_id','item_id','title','kind','versioned','payload'}
        require(isinstance(request,dict) and set(request)==required,'Invalid shared item request')
        service=self.service;service._authorize(request['project_id'],write=True)
        replay=service._replay('shared-save',request)
        if replay:return replay
        state,site=service._site(request['project_id'],request['site_set_id'])
        uuid(request['item_id']);old=state[4].get(request['item_id'])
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
        require(isinstance(request,dict) and set(request)=={'project_id','site_set_id','expected_head','operation_id','hostname','bindings'},'Invalid shared library request')
        service=self.service;service._authorize(request['project_id'],write=True)
        replay=service._replay('shared-configure',request)
        if replay:return replay
        state,site=service._site(request['project_id'],request['site_set_id'])
        aid=identifier(site['id'],'shared-library')
        value=dict(schema=schema.schema('shared-library'),id=aid,project_id=request['project_id'],site_set_id=site['id'],hostname=request['hostname'],bindings=request['bindings'])
        schema.record(value)
        old=state[4].get(aid)
        require(not old or old['hostname']==value['hostname'],'Content hostname is fixed; changing it requires an explicit migration')
        changes=service._record_changes(value,title='Sdílená knihovna')
        if old:changes[f'artifacts/{aid}/metadata.json']=state[2][f'artifacts/{aid}/metadata.json']
        return service._write('shared-configure',request,changes)

    def _logo(self,state,value):
        import struct
        aid=value['artifact_id'];require(aid in state[3] and state[3][aid]['privacy'] in {'project','public'},'Protected logo requires separate privacy review')
        meta=state[3][aid];require(self.service._readable(meta) and meta['kind']=='source' and meta.get('file','').endswith('.png'),'Shared logo is unavailable')
        raw=state[2][f"artifacts/{aid}/{meta['file']}"]
        require(raw.startswith(b'\x89PNG\r\n\x1a\n') and 33<=len(raw)<=8*1024*1024 and raw[12:16]==b'IHDR','Invalid shared PNG')
        w,h=struct.unpack('>II',raw[16:24]);require(0<w<=4096 and 0<h<=4096 and w*h<=16*1024*1024,'Shared PNG exceeds dimension limits')
        return raw,dict(artifact_id=aid,sha256=digest(raw),metadata_sha256=digest(encoded(meta)))

    def projection(self,state,site):
        libraries=[v for v in state[4].values() if v['schema']==schema.schema('shared-library') and v['site_set_id']==site['id']]
        if not libraries:return None
        lib=libraries[0];require(self.service._readable(state[3][lib['id']]) and state[3][lib['id']]['privacy'] in {'public','project'},'Protected shared library')
        items=[]
        for item in sorted(state[4].values(),key=lambda v:v['id']):
            if item['schema']!=schema.schema('shared-item') or item['site_set_id']!=site['id']:continue
            meta=state[3][item['id']];require(self.service._readable(meta) and meta['privacy'] in {'public','project'},'Protected shared item')
            public={k:item[k] for k in ('id','title','kind','revision','payload')};public['metadata_sha256']=digest(encoded(meta))
            if item['kind']=='logo':
                raw,pin=self._logo(state,item['payload']);public['logo_pin']=pin
            items.append(public)
        return dict(runtime_revision=digest(Path(__file__).read_bytes()),hostname=lib['hostname'],bindings=lib['bindings'],items=items,metadata_sha256=digest(encoded(state[3][lib['id']])))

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
        (root/'index.html').write_text('<!doctype html><html lang="cs"><head><meta charset="utf-8"><title>Sdílený obsah</title></head><body><h1>Sdílený obsah</h1></body></html>')
        for hostname,slots in shared['bindings'].items():
            path=output/hostname/'index.html'
            require(path.is_file(),'Shared binding page was not rendered')
            prefix=[];suffix=[]
            html=path.read_text()
            for slot in ('logo','header','lists','footer'):
                for aid in slots.get(slot,[]):
                    tag={'header':'header','footer':'footer','logo':'div','lists':'section'}[slot]
                    url='https://'+host+'/artifacts/'+aid+'/latest.json'
                    body=self.static(previews[aid]) if preview else 'Načítání sdíleného obsahu…'
                    block='<'+tag+' data-shared-url="'+escape(url,quote=True)+'" data-shared-kind="'+items[aid]['kind']+'" aria-live="polite">'+body+'</'+tag+'>'
                    pattern=r'<'+tag+r'\b[^>]*>.*?</'+tag+r'\s*>'
                    if slot in {'header','footer'} and re.search(pattern,html,re.S|re.I):
                        html=re.sub(pattern,lambda _:block,html,count=1,flags=re.S|re.I)
                    else:(suffix if slot in {'footer','lists'} else prefix).append(block)
            require(re.search(r'<body\b[^>]*>',html,re.I) and re.search(r'</body\s*>',html,re.I),'Shared blocks require an HTML body')
            html=re.sub(r'(<body\b[^>]*>)',lambda m:m[0]+''.join(prefix),html,count=1,flags=re.I)
            html=re.sub(r'</body\s*>',lambda m:''.join(suffix)+('' if preview else '<script>'+LOADER+'</script>')+m[0],html,count=1,flags=re.I)
            path.write_text(html)

    @staticmethod
    def static(item):
        p=item['payload']
        if item['kind']=='logo':
            image='<img src="'+escape(p['src'],quote=True)+'" alt="'+escape(p['alt'],quote=True)+'" style="max-width:100%;max-height:120px">'
            return '<a href="'+escape(p['url'],quote=True)+'">'+image+'</a>' if p['url'] else image
        return '<p>'+escape(p['text'])+'</p><ul>'+''.join('<li><a href="'+escape(x['url'],quote=True)+'">'+escape(x['label'])+'</a> '+escape(x['description'])+'</li>' for x in p['items'])+'</ul>'


LOADER=r'''(()=>{
const safe=u=>{const x=new URL(u);if(x.protocol!=='https:'||x.username||x.password)throw Error('URL');return x.href;};
const generations=new WeakMap();
async function load(el){const generation=(generations.get(el)||0)+1;generations.set(el,generation);try{
 const response=await fetch(el.dataset.sharedUrl,{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(10000)});
 if(!response.ok)throw Error('HTTP');const value=await response.json();if(value.kind!==el.dataset.sharedKind)throw Error('Type');
 if(generations.get(el)!==generation)return;
 const p=value.payload,fragment=document.createDocumentFragment();
 if(value.kind==='logo'){const img=document.createElement('img');img.src=safe(p.src);img.alt=p.alt;img.style.maxWidth='100%';img.style.maxHeight='120px';if(p.url){const a=document.createElement('a');a.href=safe(p.url);a.append(img);fragment.append(a);}else fragment.append(img);}
 else{if(p.text){const text=document.createElement('p');text.textContent=p.text;fragment.append(text);}const ul=document.createElement('ul');for(const item of p.items){const li=document.createElement('li'),a=document.createElement('a');a.href=safe(item.url);a.textContent=item.label;li.append(a);if(item.description)li.append(document.createTextNode(' '+item.description));ul.append(li);}fragment.append(ul);}
 el.replaceChildren(fragment);el.removeAttribute('data-shared-error');
 }catch(_){if(generations.get(el)!==generation)return;el.textContent='Sdílený obsah je nyní nedostupný.';el.setAttribute('data-shared-error','true');}}
const elements=[...document.querySelectorAll('[data-shared-url]')];const refresh=()=>elements.forEach(load);refresh();
window.addEventListener('pageshow',event=>{if(event.persisted)refresh();});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});
setInterval(()=>{if(!document.hidden)refresh();},60000);
})();'''
