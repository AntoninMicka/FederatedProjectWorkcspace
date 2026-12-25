# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Map an editorial ZIP into a reviewed native site-graph import plan, never grants."""
import base64
import hashlib
import json
from pathlib import Path,PurePosixPath
import re
from urllib.parse import urlsplit
from uuid import UUID,uuid5
import zipfile

from spikes.metadata import require
from spikes.project_publication import now
from spikes import publication_schema as schema


def selected_text(text):
    lines=[]
    for line in text.splitlines():
        if re.match(r'^\s*(?:\*\*)?Redakční poznámka|^#{1,6}\s+Poznámky pro redakci',line,re.I):break
        lines.append(line)
    return '\n'.join(lines).strip()


def prepare_archive(path,service,project_id,site_set_id,portal_targets):
    service._authorize(project_id,write=True)
    state,site=service._site(project_id,site_set_id)
    require(isinstance(portal_targets,dict) and set(portal_targets)=={'home','profile','timeline'},'Explicit portal role mapping is required')
    require(set(portal_targets.values())<=set(s['hostname'] for s in site['config']['sites']),'Portal mapping exceeds the existing site set')
    archive=Path(path).read_bytes();require(len(archive)<=32*1024*1024,'Archive exceeds limits');archive_sha=hashlib.sha256(archive).hexdigest()
    ids=lambda name:str(uuid5(UUID(site_set_id),name))
    originals={}
    for id_,meta in state[3].items():
        imported=meta.get('import',{});revision=imported.get('source_revision','')
        if meta['kind']=='source' and revision.startswith('zip-sha256:') and '#' in revision:
            member=revision.split('#',1)[1];originals.setdefault(member,[]).append((id_,imported.get('content_sha256')))
    existing={p['slug']:p for p in state[4].values() if p['schema']==schema.schema('page') and p['site_set_id']==site_set_id}
    sources=[];pages=[];source_map={};stamp=now()
    with zipfile.ZipFile(__import__('io').BytesIO(archive)) as z:
        names=z.namelist();require(len(names)==len(set(names)) and len(names)<=256 and sum(i.file_size for i in z.infolist())<=64*1024*1024,'Invalid or oversized archive')
        for name in names:require(not PurePosixPath(name).is_absolute() and '..' not in PurePosixPath(name).parts and '\\' not in name,'Unsafe archive member')
        portfolio=json.loads(z.read('text/portfolio.json'));require(isinstance(portfolio.get('projects'),list) and 0<len(portfolio['projects'])<=24,'Invalid editorial portfolio')
        manifests={};disclosures={}
        for item in portfolio['projects']:
            slug=item['slug'];require(isinstance(slug,str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}',slug),'Invalid editorial slug')
            manifest=json.loads(z.read('obrazky/'+slug+'/manifest.json'));manifests[slug]=manifest
            disclosures[slug]='candidate' if item.get('publication_state')=='candidate' and all('hold' not in image.get('publication_state','') and 'review-only' not in PurePosixPath(image['path']).parts for image in manifest['images']) else 'hold'
        def source(member,privacy):
            if member in source_map:return source_map[member]
            raw=z.read(member);sha=hashlib.sha256(raw).hexdigest();previous=originals.get(member,[])
            known=next((id_ for id_,digest in previous if digest==sha),None)
            if known:
                require(state[3][known]['privacy']==privacy,'Existing source privacy differs; review reclassification separately');source_map[member]=known;return known
            aid=ids('source:'+member+':'+sha);source_map[member]=aid
            value=dict(artifact_id=aid,filename=PurePosixPath(member).name,title=member,description='Uživatelem dodaný redakční podklad, nikoli souhlas s publikací.',tags=['publication-editorial-source'],privacy=privacy,created_at=stamp,content=base64.b64encode(raw).decode(),sha256=sha,source_url=None,source_author=None,source_created_at=None,source_revision='zip-sha256:'+archive_sha+'#'+member)
            if previous:value['supersedes']=previous[-1][0]
            sources.append(value);return aid
        def page(value):
            old=existing.get(value['slug']);value['page_id']=old['id'] if old else ids('page:'+value['slug'])
            if old:
                old_images=[dict(artifact_id=i['pin']['artifact_id'],**{k:i[k] for k in ('alt','caption','role')}) for i in old['images']]
                same=all(old[k]==value[k] for k in ('slug','hostname','title','status','markdown','related','disclosure','placement')) and old_images==value['images'] and (old['source_pin']['artifact_id'] if old['source_pin'] else None)==value['source_artifact_id']
                if same:return
                # User-edited text is not replaced when the source document is unchanged.
                if old['source_pin'] and old['source_pin']['artifact_id']==value['source_artifact_id']:
                    value['markdown']=old['markdown']
            pages.append(value)
        candidates=[p['slug'] for p in portfolio['projects'] if disclosures[p['slug']]=='candidate']
        for item in portfolio['projects']:
            slug=item['slug'];disclosure=disclosures[slug];privacy='local-only' if disclosure=='hold' else 'project';member='text/'+item['content'];text=selected_text(z.read(member).decode());text=re.sub(r'^# [^\n]+\n+','',text,count=1)
            url=urlsplit(item['target_url']);require(url.scheme=='https' and url.hostname and not url.username and not url.password and url.path in {'','/'} and not url.query and not url.fragment,'Invalid proposed page URL')
            images=[]
            for image in manifests[slug]['images']:
                member_image='obrazky/'+slug+'/'+image['path'];require(hashlib.sha256(z.read(member_image)).hexdigest()==image['sha256'],'Image differs from supplied manifest')
                images.append(dict(artifact_id=source(member_image,privacy),alt=image['alt'],caption=image['caption'],role='hero' if image['role'].startswith('hero') else 'gallery'))
            page(dict(slug=slug,hostname=url.hostname,title=item['title'],status=item['status'],markdown=text,images=images,related=[s for s in item['related'] if s in candidates],disclosure=disclosure,placement='page',source_artifact_id=source(member,privacy)))
        for role,slug in [('home','catalog'),('profile','portfolio'),('timeline','project-links')]:
            member='text/'+portfolio['portal'][role];text=selected_text(z.read(member).decode());sections=re.split(r'^##\s+',text,flags=re.M)[1:]
            if role=='home':
                require(sections,'Home editorial block is missing');body=sections[0].split('\n',1)[1].strip();title=sections[1].split('\n',1)[0].strip() if len(sections)>1 else 'Projekty'
            elif sections:title,body=sections[0].split('\n',1);body=body.strip()
            else:title='Projekty a experimenty';body='\n'.join(line for line in text.splitlines() if line.startswith('['))
            page(dict(slug=slug,hostname=portal_targets[role],title=title,status='Redakční návrh k revizi',markdown=body,images=[],related=candidates if role!='timeline' else [],disclosure='candidate',placement=role,source_artifact_id=source(member,'project')))
    require(pages,'Archive has no new page data')
    return dict(schema='fpw-site-graph-import-v1',project_id=project_id,site_set_id=site_set_id,expected_head=state[1],sources=sources,pages=pages),dict(archive_sha256=archive_sha,new_sources=len(sources),changed_pages=len(pages),candidate_projects=len(candidates),held_projects=sum(v=='hold' for v in disclosures.values()))
