# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Project-owned editorial pages and inert, private portfolio previews."""
import base64
import hashlib
from html import escape
import re
import struct
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from spikes.metadata import MAX_FILE, require, uuid
from spikes.project_publication import identifier
from spikes import publication_release as releases
from spikes import publication_schema as schema


class PublicationPages:
    def __init__(self, service):self.service=service

    def list(self,project_id,site_set_id):
        state,_=self.service._site(project_id,site_set_id)
        return dict(project_id=project_id,site_set_id=site_set_id,expected_head=state[1],
            image_sources=[dict(id=i,title=m['title'],privacy=m['privacy']) for i,m in state[3].items() if m['kind']=='source' and str(m.get('file','')).endswith('.png') and self.service._readable(m)],pages=[v for v in state[4].values()
            if v['schema']==schema.schema('page') and v['site_set_id']==site_set_id and self.service._readable(state[3][v['id']]) and all(pin['artifact_id'] in state[3] and self.service._readable(state[3][pin['artifact_id']]) for pin in ([v['source_pin']] if v['source_pin'] else [])+[i['pin'] for i in v['images']])])

    def _pin(self,state,artifact_id):
        ws,head,files,entities,_,_=state
        require(artifact_id in entities and self.service._readable(entities[artifact_id]),'Page source is unavailable')
        meta=entities[artifact_id];path=f"artifacts/{artifact_id}/{meta['file']}"
        return self.service.references.pinned(meta.get('project_id',self.pid),head,path,files[path],meta)

    @staticmethod
    def _fields(request):
        required={'project_id','site_set_id','expected_head','operation_id','page_id','slug','hostname','title','status','markdown','images','related','disclosure','placement','source_artifact_id'}
        require(isinstance(request,dict) and required<=set(request)<=required|{'collections','description','path','aliases','idea_map','editorial'},'Invalid editorial page request')

    def save(self,request):
        self._fields(request);service=self.service;self.pid=request['project_id'];service._authorize(self.pid,write=True)
        replay=service._replay('page-save',request)
        if replay:return replay
        state,site=service._site(self.pid,request['site_set_id']);require(state[1]==request['expected_head'],'Page project changed')
        return service._write('page-save',request,self._changes(request,state,site))

    def save_many(self,request):
        require(isinstance(request,dict) and set(request)=={'project_id','site_set_id','expected_head','operation_id','pages'},'Invalid editorial batch')
        require(isinstance(request['pages'],list) and 0<len(request['pages'])<=64 and len(releases.encoded(request))<=2*1024*1024,'Editorial batch exceeds limits')
        require(all(isinstance(p,dict) and not set(p)&{'project_id','site_set_id','expected_head','operation_id'} and isinstance(p.get('page_id'),str) for p in request['pages']),'Invalid editorial batch item')
        ids=[p['page_id'] for p in request['pages']];require(len(ids)==len(set(ids)),'Duplicate page identity in batch')
        service=self.service;self.pid=request['project_id'];service._authorize(self.pid,write=True)
        replay=service._replay('pages-save-many',request)
        if replay:return replay
        state,site=service._site(self.pid,request['site_set_id']);require(state[1]==request['expected_head'],'Page project changed')
        context={k:request[k] for k in ('project_id','site_set_id','expected_head','operation_id')};changes={}
        for item in request['pages']:
            value=dict(item,**context);self._fields(value);changes.update(self._changes(value,state,site))
        return service._write('pages-save-many',request,changes)

    def _changes(self,request,state,site):
        service=self.service
        uuid(request['page_id']);old=state[4].get(request['page_id'])
        require(not old or old['schema']==schema.schema('page') and old['site_set_id']==request['site_set_id'],'Page identity collision')
        require(not old or old['disclosure']!='hold' or request['disclosure']=='hold','Held material requires a separate explicit disclosure review')
        require(request['placement']!='page' or '.' in request['hostname'],'Invalid proposed page address')
        require(request['placement']=='page' or request['hostname'] in {s['hostname'] for s in site['config']['sites']},'Unknown root page')
        require(request['disclosure']!='hold' or service.boundary=='same-node','Held material is local-only')
        require(request['disclosure']!='hold' or request['placement']=='page','Held content must have a separate private page')
        held={p['slug'] for p in state[4].values() if p['schema']==schema.schema('page') and p['disclosure']=='hold'}
        require(request['disclosure']=='hold' or not held.intersection(request['related']),'Held pages cannot enter candidate navigation')
        images=[]
        for image in request['images']:
            require(set(image)=={'artifact_id','alt','caption','role'},'Invalid selected image')
            images.append(dict(pin=self._pin(state,image['artifact_id']),**{k:image[k] for k in ('alt','caption','role')}))
        source=self._pin(state,request['source_artifact_id']) if request['source_artifact_id'] else None
        value={k:request[k] for k in ('project_id','site_set_id','slug','hostname','title','status','markdown','related','disclosure','placement')}
        if 'description' in request:value['description']=request['description']
        elif old and 'description' in old:value['description']=old['description']
        if 'collections' in request:value['collections']=schema.collections(request['collections'])
        elif old and 'collections' in old:value['collections']=old['collections']
        for key in ('path','aliases','idea_map','editorial'):
            if key in request:value[key]=request[key]
            elif old and key in old:value[key]=old[key]
        for key in ('idea_map','editorial'):
            if request.get(key,False) is None:value.pop(key,None)
        value.update(schema=schema.schema('page'),id=request['page_id'],images=images,source_pin=source)
        require(not old or all(value.get(k,default)==old.get(k,default) for k,default in [('hostname',None),('path','/'),('aliases',[])]),
                'Use the confirmed page move to change an existing address')
        from spikes.publication_routing import validate_pages
        validate_pages(site, [value, *[p for p in state[4].values() if p['schema']==schema.schema('page') and p['site_set_id']==value['site_set_id'] and p['id']!=value['id']]])
        for other in state[4].values():
            if other['schema']==schema.schema('page') and other['site_set_id']==value['site_set_id'] and other['id']!=value['id']:
                require(other['slug']!=value['slug'],'Duplicate page slug')
        privacy='local-only' if value['disclosure']=='hold' else 'project'
        if privacy=='project':
            ids=[p['pin']['artifact_id'] for p in images]+([source['artifact_id']] if source else [])
            require(all(state[3][i]['privacy'] in {'project','public'} for i in ids),'Protected sources require separate privacy review')
        changes=service._record_changes(value,privacy=privacy,title=value['title'])
        if old:changes[f"artifacts/{value['id']}/metadata.json"]=state[2][f"artifacts/{value['id']}/metadata.json"]
        return changes

    def _raw(self,state,pin):
        _,_,files,entities,_,_=state;aid=pin['artifact_id']
        require(aid in entities and self.service._readable(entities[aid]),'Preview source is unavailable')
        path=f"artifacts/{aid}/{entities[aid]['file']}"
        require(path==pin['path'] and releases.digest(files[path])==pin['sha256']
            and releases.digest(releases.encoded(entities[aid]))==pin['metadata_sha256'],'Preview source changed; reselect it')
        return files[path]

    def route_preview(self,request):
        from spikes.publication_routing import addresses, validate_page, validate_pages, url
        require(set(request)=={'project_id','site_set_id','page_id','expected_head','hostname','path','aliases','keep_previous'},'Invalid page move preview')
        require(type(request['keep_previous']) is bool,'Choose whether to retain the previous address')
        service=self.service;service._authorize(request['project_id'],write=True)
        state,site=service._site(request['project_id'],request['site_set_id'])
        require(state[1]==request['expected_head'],'Page project changed')
        old=state[4].get(request['page_id'])
        require(old and old['schema']==schema.schema('page') and old['site_set_id']==site['id'] and old['placement']=='page'
                and service._readable(state[3][old['id']]),'Select a standalone page to move')
        require(old['disclosure']!='hold' or service.boundary=='same-node','Held material is local-only')
        value=dict(old,hostname=request['hostname'],path=request['path'],aliases=request['aliases'])
        validate_page(value)
        previous=dict(hostname=old['hostname'],path=old.get('path','/'))
        if request['keep_previous'] and previous!=dict(hostname=value['hostname'],path=value['path']) and previous not in value['aliases']:
            value['aliases']=[*value['aliases'],previous]
        others=[p for p in state[4].values() if p['schema']==schema.schema('page') and p['site_set_id']==site['id'] and p['id']!=old['id']]
        validate_pages(site,[value,*others])
        manual=[]
        old_url=url(old)
        for page in [old,*others]:
            if old_url in page['markdown'] and service._readable(state[3][page['id']]):
                manual.append(dict(page_id=page['id'],title=page['title']))
        plan=dict(page_id=value['id'],before=previous,after=dict(hostname=value['hostname'],path=value['path']),aliases=value['aliases'],
            affected_hostnames=sorted({a['hostname'] for p in (old,value) for a in addresses(p)}),manual_links=manual,
            expected_head=state[1])
        return dict(plan=plan,preview_sha256=releases.digest(releases.encoded(plan)))

    def relocate(self,request):
        required={'project_id','site_set_id','page_id','expected_head','hostname','path','aliases','keep_previous','operation_id','preview_sha256','approved'}
        require(set(request)==required and request['approved'] is True,'Confirm the exact page move preview')
        service=self.service;service._authorize(request['project_id'],write=True)
        replay=service._replay('page-route',request)
        if replay:return replay
        preview=self.route_preview({k:v for k,v in request.items() if k not in {'operation_id','preview_sha256','approved'}})
        require(preview['preview_sha256']==request['preview_sha256'],'Page move preview changed')
        state,_=service._site(request['project_id'],request['site_set_id']);old=state[4][request['page_id']]
        require(state[1]==request['expected_head'],'Page project changed')
        plan=preview['plan'];value=dict(old,hostname=plan['after']['hostname'],path=plan['after']['path'],aliases=plan['aliases'])
        changes=service._record_changes(value,privacy=state[3][old['id']]['privacy'],title=value['title'])
        changes[f"artifacts/{old['id']}/metadata.json"]=state[2][f"artifacts/{old['id']}/metadata.json"]
        return service._write('page-route',request,changes)

    def projection(self,state,site,mode):
        service=self.service;site_set_id=site['id'];pages=[];assets={};proof=[];asset_pins={}
        selected=[v for v in state[4].values() if v['schema']==schema.schema('page') and v['site_set_id']==site_set_id and v['disclosure']==mode]
        require(selected,'No editorial pages in this preview')
        for value in sorted(selected,key=lambda p:p['slug']):
            require(service._readable(state[3][value['id']]),'Page is unavailable at this boundary')
            if value['source_pin']:self._raw(state,value['source_pin'])
            images=[]
            for image in value['images']:
                raw=self._raw(state,image['pin'])
                require(raw.startswith(b'\x89PNG\r\n\x1a\n') and 33<=len(raw)<=8*1024*1024 and raw[12:16]==b'IHDR','Only selected PNG assets are supported')
                width,height=struct.unpack('>II',raw[16:24]);require(0<width<=4096 and 0<height<=4096 and width*height<=16*1024*1024,'PNG dimensions exceed limits')
                name='assets/'+releases.digest(raw)+'.png';assets[name]=base64.b64encode(raw).decode();asset_pins[name]=image['pin']
                images.append(dict(path=name,**{k:image[k] for k in ('alt','caption','role')}))
            pages.append(dict(collections=value.get('collections',[]),**{k:value[k] for k in ('slug','hostname','title','status','markdown','related','disclosure','placement')},images=images))
            proof.append(dict(page_id=value['id'],sha256=releases.digest(releases.encoded(value)),metadata_sha256=releases.digest(releases.encoded(state[3][value['id']]))))
        require(len(assets)<=128 and sum(len(base64.b64decode(v)) for v in assets.values())<=releases.MAX_RELEASE,'Site graph assets exceed limits')
        return pages,assets,asset_pins,proof

    def preview(self,project_id,site_set_id,mode='candidate',hostname=None,path='/'):
        require(mode in {'candidate','hold'},'Invalid portfolio preview mode')
        service=self.service;service._authorize(project_id,write=True)
        require(mode!='hold' or service.boundary=='same-node','Held material is unavailable at this boundary')
        state,site=service._site(project_id,site_set_id)
        pages,assets,asset_pins,proof=self.projection(state,site,mode)
        _,_,root,version,runtime=service._module()
        require(version==site['renderer']['module_version'] and runtime==site['renderer']['runtime_revision'],'Review the site-set renderer version before previewing')
        template=site['template'];aid=template['artifact_id'];require(service._readable(state[3][aid]),'Template is unavailable')
        template_raw=state[2][f"artifacts/{aid}/{state[3][aid]['file']}"]
        require(template_raw==releases.read_file(root/'templates/site.html'),'Template runtime changed')
        catalog,pins,heads=service._catalog(project_id,site)
        snapshot,_=service.cms._inputs(root,site['config'],version,runtime,registry=b'{}',template=template_raw,
            context=dict(project_id=project_id,site_set_id=site_set_id,project_head=state[1],pages=proof,mode=mode,public_selections=pins))
        entry=next((p['hostname'] for p in pages if p['placement']=='home'),site['config']['sites'][0]['hostname'] if mode=='candidate' else pages[0]['hostname'])
        snapshot.update(catalog_projection=catalog,portfolio_projection=dict(mode=mode,pages=pages,entry_host=entry),portfolio_assets=assets)
        from spikes.publication_routing import projection as route_projection, hosts as route_hosts
        routes=route_projection([v for v in state[4].values() if v['schema']==schema.schema('page') and v['site_set_id']==site_set_id and v['disclosure']==mode])
        if routes:
            from spikes.publication_routing import revision
            snapshot.update(page_routes=routes,page_routing_revision=revision())
        require(len(assets)<=128 and sum(len(base64.b64decode(v)) for v in assets.values())<=releases.MAX_RELEASE,'Site graph assets exceed limits')
        if mode=='candidate':
            from spikes.publication_shared import SharedContent
            shared=SharedContent(service).projection(state,site)
            if shared:snapshot['shared_content']=shared
        input_identity={k:v for k,v in snapshot.items() if k!='portfolio_assets'}
        require(len(releases.encoded(input_identity))<=MAX_FILE,'Site graph descriptor exceeds limits')
        hosts=sorted({p['hostname'] for p in pages}|({s['hostname'] for s in site['config']['sites']} if mode=='candidate' else set()))
        hosts=sorted(set(hosts)|route_hosts(routes))
        if snapshot.get('shared_content'):hosts=sorted(set(hosts)|{snapshot['shared_content']['hostname']})
        require(len(hosts)<=32,'Site graph supports at most 32 total domains')
        if hostname is not None:
            require(hostname in hosts,'Preview domain is outside the selected disclosure mode');entry=hostname
        with tempfile.TemporaryDirectory(prefix='portfolio-preview-',dir=service.cms._root()) as t:
            output=Path(t)/'sites';service.cms._run(root,releases.encoded(site['config']),output,inputs=snapshot)
            if snapshot.get('shared_content'):
                SharedContent(service).render(output,snapshot,preview=True)
            files=releases.files(output,hosts)
            preview_digest=releases.digest(releases.encoded(input_identity))
            routing=releases.digest(releases.encoded(dict(hostnames=hosts,entry_host=entry,preview_only=True)))
            cache=releases.publish(service.cms._root()/'publication-graph-previews',preview_digest,output,hosts,routing)
        require(service._snapshot(project_id)[1]==state[1],'Project changed during preview')
        for pid,head in heads.items():require(service._snapshot(pid)[1]==head,'A list source changed during preview')
        html=self._combined(files,mode,entry,path)
        require(len(html.encode())<=24*1024*1024,'Portfolio preview exceeds output limits')
        manifest=[dict(path=p,size=len(raw),sha256=releases.digest(raw)) for p,raw in sorted(files.items())]
        result=dict(project_id=project_id,site_set_id=site_set_id,mode=mode,hostname=entry,expected_head=state[1],preview_only=True,preview_id=cache.release_id,
            preview_sha256=releases.digest(releases.encoded(input_identity)),html=html,files=manifest,
            pages=[dict(hostname=h,title=next((p['title'] for p in pages if p['hostname']==h),h)) for h in hosts])
        if service.boundary=='same-node':
            from spikes.publication_routing import resolve_preview
            result['entry_file']=str(cache.root/resolve_preview(files,entry,path)[2])
        return result

    @staticmethod
    def _combined(files,mode,entry,path='/'):
        """An inert preview of exactly one host, with only that host's styles/assets."""
        from spikes.publication_routing import resolve_preview
        hosts=sorted({p.split('/')[0] for p in files if p.endswith('/index.html')})
        entry,path,key=resolve_preview(files,entry,path)
        page_prefix=key.rsplit('/',1)[0]+'/'
        text=files[key].decode()
        from spikes.publication_background import inert
        text=inert(text,files,entry)
        # Release previews resolve mutable references from this release's frozen files.
        from spikes.publication_shared import SharedContent,shared_asset_key,preview_bindings
        text=preview_bindings(text,files,entry)
        from spikes.metadata import parse_json
        def shared_block(match):
            tag,attributes,url=match.group(1),match.group(2),match.group(3)
            key=shared_asset_key(url)
            if key not in files:return match.group(0)
            item=parse_json(files[key],MAX_FILE)
            if item['kind']=='logo':
                image=urlsplit(item['payload']['src']);raw=files.get(image.hostname+image.path)
                if raw is not None:item['payload']['src']='data:image/png;base64,'+base64.b64encode(raw).decode()
            return '<'+tag+attributes+'>'+SharedContent.static(item,tree=tag=='nav')+'</'+tag+'>'
        text=re.sub(r'<(header|footer|div|nav|section)([^>]* data-shared-url="([^"]+)"[^>]*)>.*?</\1>',shared_block,text,flags=re.S)
        for href in re.findall(r'<link[^>]*href="([^"]+/(?:layout\.css|styles/[0-9a-f]{64}\.css))"[^>]*>',text):
            key=shared_asset_key(href)
            if key in files:text+='<style>'+files[key].decode()+'</style>'
        styles=''.join(re.findall(r'<style[^>]*>.*?</style>',text,re.S))
        body=re.search(r'<body[^>]*>(.*?)</body>',text,re.S).group(1)
        body=re.sub(r'<script\b[^>]*>.*?</script>','',body,flags=re.S|re.I)
        def navigation(match):
            value=match[1]
            if value.startswith('#'):return match[0]
            parsed=urlsplit(value)
            if parsed.hostname in hosts:
                if parsed.hostname==entry and parsed.path in {path,path+'index.html'}:
                    return 'href="#'+escape(parsed.fragment,quote=True)+'"'
                return 'aria-disabled="true" title="Jinou stránku otevřete v levém seznamu"'
            for host in hosts:
                for prefix in ('https://'+host+'/', '../'+host+'/index.html'):
                    if value.startswith(prefix):
                        if host==entry:
                            fragment=value.partition('#')[2]
                            return 'href="#'+escape(fragment,quote=True)+'"'
                        return 'aria-disabled="true" title="Jinou doménu otevřete v levém seznamu"'
            return match.group()
        body=re.sub(r'href="([^\"]*)"',navigation,body)
        for path,raw in files.items():
            prefix=page_prefix
            if path.startswith(prefix) and path.endswith('.png'):
                body=body.replace('src="'+path[len(prefix):]+'"','src="data:image/png;base64,'+base64.b64encode(raw).decode()+'"')
        def frozen_image(match):
            if match[2].startswith('data:'):return match[0]
            source=urlsplit(match[2]);key=(source.hostname or '')+source.path
            raw=files.get(key)
            if raw is not None and raw.startswith(b'\x89PNG\r\n\x1a\n'):return match[1]+'data:image/png;base64,'+base64.b64encode(raw).decode()+match[3]
            return match[0]
        body=re.sub(r'(<img\b[^>]*\bsrc=")([^"]+)(")',frozen_image,body)
        csp="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
        background=bool(re.search(r'<style\b[^>]*\bdata-lab-background(?:\s|>)',text))
        classes=('shared-layout'+(' lab-background-host' if background else '')) if re.search(r'class="shared-layout(?: |")',text) else ''
        return '<!doctype html><html lang="cs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="'+escape(csp,quote=True)+'"><title>'+escape(entry)+' – neveřejný náhled</title>'+styles+'</head><body'+(' class="'+classes+'"' if classes else '')+'>'+body+'</body></html>'
