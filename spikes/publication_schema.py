# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Closed project publication records; declarations alone never grant authority."""
import re

from spikes.metadata import MAX_FILE, parse_json, require, uuid, timestamp
from spikes.publication_release import encoded, digest, build_manifest
from spikes.reference_schema import _version

_WRITE = object()
PREFIX = 'fpw-publication-'
FIELDS = {
    'shared-library': 'project_id site_set_id hostname bindings',
    'shared-item': 'project_id site_set_id title kind versioned revision payload history',
    'page': 'project_id site_set_id slug hostname title status markdown images related disclosure placement source_pin',
    'site-set': 'project_id title portal_id config renderer template catalog origin',
    'input': 'project_id site_set_id snapshot input_digest',
    'release': 'project_id site_set_id input_id input_digest release_id manifest asset_ids',
    'build': 'project_id site_set_id release_artifact_id release_id input_digest generated_by generated_at operation_id',
    'release-approval': 'project_id site_set_id release_artifact_id release_id input_digest approved_by approved_at operation_id',
    'release-revocation': 'project_id approval_id revoked_by revoked_at reason operation_id',
    'public-selection': 'source_project_id recipient_project_id site_set_id source range projection scope output_proof approved_by approved_at operation_id',
    'selection-revocation': 'source_project_id selection_id revoked_by revoked_at reason operation_id',
}


def schema(kind):
    require(kind in FIELDS, 'Unknown publication record kind')
    return PREFIX + kind + '-v1'


def record(value):
    require(isinstance(value, dict), 'Invalid publication record')
    name = value.get('schema')
    kind = next((k for k in FIELDS if isinstance(name, str) and name.startswith(PREFIX + k + '-v')), None)
    require(kind is not None, 'Unknown publication schema')
    _version(name, PREFIX + kind + '-', (1,), 'publication')
    expected={'schema','id',*FIELDS[kind].split()}
    require(expected<=set(value)<=expected|({'collections','description','path','aliases','idea_map','editorial'} if kind=='page' else {'layout','defaults','content_pages','backgrounds'} if kind=='shared-library' else set()),'Invalid publication record fields')
    for key in ('id', 'project_id', 'source_project_id', 'recipient_project_id', 'site_set_id',
                'input_id', 'release_artifact_id', 'approval_id', 'selection_id', 'operation_id',
                'approved_by', 'revoked_by', 'generated_by'):
        if key in value: uuid(value[key])
    for key in ('approved_at', 'revoked_at', 'generated_at'):
        if key in value: timestamp(value[key])
    for key in ('input_digest', 'release_id'):
        if key in value:
            require(isinstance(value[key], str) and len(value[key]) == 64
                    and all(c in '0123456789abcdef' for c in value[key]), 'Invalid publication digest')
    if kind in {'shared-library','shared-item'}:
        from spikes.publication_shared import validate_record
        validate_record(value, kind)
    elif kind == 'page':
        from spikes.publication_routing import validate_page
        validate_page(value)
        collections(value.get('collections',[]))
        if 'editorial' in value:
            from spikes.publication_editorial import validate as validate_editorial
            validate_editorial(value['editorial'])
        if 'idea_map' in value:
            from spikes.publication_idea_map import validate
            validate(value['idea_map'])
        require(isinstance(value.get('description',''),str) and len(value.get('description',''))<=512 and '\0' not in value.get('description',''),'Invalid page description')
        require(isinstance(value['slug'],str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}',value['slug']), 'Invalid page slug')
        require(value['placement'] in {'page','home','profile','timeline'} and value['disclosure'] in {'candidate','hold'}, 'Invalid page scope')
        require(isinstance(value['hostname'],str) and re.fullmatch(r'[a-z0-9][a-z0-9.-]{0,251}[a-z0-9]',value['hostname']) and '..' not in value['hostname'], 'Invalid page hostname')
        for field,limit in [('title',200),('status',512),('markdown',128*1024)]:
            require(isinstance(value[field],str) and 0<len(value[field])<=limit and '\0' not in value[field], 'Invalid page text')
        require(isinstance(value['images'],list) and len(value['images'])<=16 and isinstance(value['related'],list) and len(value['related'])<=32 and len(value['related'])==len(set(value['related'])), 'Invalid page media/navigation')
        require(all(isinstance(x,str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}',x) for x in value['related']), 'Invalid related page')
        require(value['source_pin'] is None or isinstance(value['source_pin'],dict), 'Invalid page source pin')
        for image in value['images']:
            require(isinstance(image,dict) and set(image)=={'pin','alt','caption','role'} and isinstance(image['pin'],dict), 'Invalid image pin')
            require(image['role'] in {'hero','gallery'} and all(isinstance(image[k],str) and 0<len(image[k])<=2048 for k in ('alt','caption')), 'Image descriptions are required')
    elif kind == 'site-set':
        require(value['portal_id'] == 'main' and isinstance(value['title'], str)
                and 0 < len(value['title']) <= 200, 'Invalid publication site set')
        config = value['config']
        require(isinstance(config, dict) and set(config) == {'schema_version', 'sites'}
                and type(config['schema_version']) is int and config['schema_version'] == 2
                and isinstance(config['sites'], list) and 0 < len(config['sites']) <= 32,
                'Invalid publication configuration')
        require(isinstance(value['catalog'], list) and len(value['catalog']) <= 1000,
                'Invalid publication catalog')
        renderer, template = value['renderer'], value['template']
        require(isinstance(renderer, dict) and set(renderer) == {'module_id','module_version','runtime_revision'}
                and renderer['module_id'] == 'cz.proofofidea.publication-experiment-registry'
                and isinstance(renderer['module_version'], str) and re.fullmatch(r'\d+\.\d+\.\d+',renderer['module_version'])
                and isinstance(renderer['runtime_revision'], str) and re.fullmatch(r'[0-9a-f]{64}',renderer['runtime_revision']),
                'Invalid publication renderer')
        require(isinstance(template, dict) and set(template) == {'artifact_id','sha256','size'}
                and isinstance(template['sha256'],str) and re.fullmatch(r'[0-9a-f]{64}',template['sha256'])
                and type(template['size']) is int and 0 <= template['size'] <= 1024*1024, 'Invalid publication template')
        uuid(template['artifact_id'])
        hosts=[]
        for site in config['sites']:
            require(isinstance(site,dict) and {'hostname','presentation','sections','title','description','catalog'} <= set(site)
                    and set(site) <= {'hostname','presentation','sections','title','description','catalog','contacts','links','cv','timeline'},
                    'Invalid publication site fields')
            require(isinstance(site['hostname'],str) and re.fullmatch(r'[a-z0-9][a-z0-9.-]{0,251}[a-z0-9]',site['hostname'])
                    and '..' not in site['hostname'] and '.' in site['hostname'],'Invalid publication hostname')
            require(isinstance(site['presentation'],str) and site['presentation'] in {'standard','proof-of-idea','proof-of-idea-original'} and isinstance(site['sections'],list)
                    and all(isinstance(part,str) for part in site['sections'])
                    and site['sections'] and len(site['sections']) == len(set(site['sections']))
                    and set(site['sections']) <= {'profile','cv','timeline'},'Invalid publication sections')
            require(isinstance(site['title'],str) and site['title'].strip() and len(site['title']) <= 128
                    and isinstance(site['description'],str) and site['description'].strip() and len(site['description']) <= 512,
                    'Invalid publication title/description')
            require(isinstance(site['catalog'],dict) and set(site['catalog']) == {'kind','title'}
                    and isinstance(site['catalog']['kind'],str) and site['catalog']['kind'] in {'sandbox','realized','both'}
                    and isinstance(site['catalog']['title'],str) and site['catalog']['title'].strip(),'Invalid publication catalog')
            for k in ('contacts','links','cv','timeline'):
                require(isinstance(site.get(k,[]),list) and len(site.get(k,[])) <= 1000,'Invalid publication section data')
            if site['presentation']=='proof-of-idea-original':
                require(site['hostname']=='proofofidea.cz' and site['sections']==['profile'], 'Original presentation requires its exact domain and sections')
            hosts.append(site['hostname'])
        require(len(hosts)==len(set(hosts)),'Duplicate publication hostname')
        seen=set()
        for item in value['catalog']:
            require(isinstance(item,dict) and set(item)=={'source_project_id','selection_id','authorization','hostnames'},'Invalid catalog selection fields')
            uuid(item['source_project_id']);uuid(item['selection_id'])
            require(isinstance(item['authorization'],dict) and isinstance(item['hostnames'],list)
                    and item['hostnames'] and all(isinstance(h,str) for h in item['hostnames'])
                    and len(item['hostnames'])==len(set(item['hostnames'])) and set(item['hostnames'])<=set(hosts),
                    'Invalid catalog selection scope')
            key=(item['source_project_id'],item['selection_id']);require(key not in seen,'Duplicate public catalog selection');seen.add(key)
        require(value['origin'] is None or isinstance(value['origin'], dict), 'Invalid publication origin')
    elif kind == 'input':
        require(isinstance(value['snapshot'], dict)
                and digest(encoded(value['snapshot'])) == value['input_digest'], 'Publication input digest mismatch')
    elif kind == 'release':
        manifest = value['manifest']
        require(isinstance(manifest, dict) and set(manifest) == {'schema','input_digest','hostnames','routing_sha256','assets'}
                and manifest['schema'] == 'fpw-publication-materialized-release-v1'
                and isinstance(manifest['assets'],list) and 0 < len(manifest['assets']) <= 1000
                and all(isinstance(a,dict) and set(a) == {'path','size','sha256','content_type'}
                        and isinstance(a['path'],str) and type(a['size']) is int and a['size'] >= 0 for a in manifest['assets'])
                and digest(encoded(manifest)) == value['release_id']
                and manifest.get('input_digest') == value['input_digest'], 'Publication release digest mismatch')
        require(isinstance(value['asset_ids'], dict) and value['asset_ids']
                and set(value['asset_ids']) == {a['path'] for a in manifest['assets']}, 'Invalid release asset mapping')
        for id_ in value['asset_ids'].values(): uuid(id_)
    elif kind == 'public-selection':
        require(isinstance(value['source'], dict) and value['source'].get('project_id') == value['source_project_id']
                and value['source'].get('privacy') == 'public', 'Public selection requires explicit public source')
        require(isinstance(value['range'], dict) and set(value['range']) == {'start','end'}
                and type(value['range']['start']) is int and value['range']['start'] == 0
                and type(value['range']['end']) is int and value['range']['end'] >= 0, 'Invalid public selection range')
        require(value['scope'] == 'catalog-projection-only', 'Unsupported public disclosure scope')
        p = value['projection']
        require(isinstance(p, dict) and set(p) == {'name', 'description', 'url', 'kind', 'updated'},
                'Invalid public catalog projection')
        require(all(isinstance(p[k], str) and len(p[k]) <= size for k, size in
                    [('name', 128), ('description', 4096), ('url', 2048), ('updated', 64)])
                and p['name'].strip() and p['description'].strip() and not any('\0' in p[k] for k in ('name','description','url','updated')) and isinstance(p['kind'],str) and p['kind'] in {'sandbox', 'realized'}, 'Invalid catalog fields')
        from urllib.parse import urlsplit
        url = urlsplit(p['url'])
        require(url.scheme == 'https' and url.hostname and not url.username and not url.password,
                'Public catalog URL requires HTTPS without credentials')
        timestamp(p['updated']); require(isinstance(value['output_proof'], dict), 'Output proof required')
    elif kind.endswith('revocation'):
        require(isinstance(value['reason'], str) and 0 < len(value['reason']) <= 1000, 'Revocation reason required')
    return kind


def records(files, entities):
    result = {}
    for id_, meta in entities.items():
        path = f'artifacts/{id_}/publication.json'
        tags = [t for t in meta.get('tags', ()) if t.startswith(PREFIX)]
        if path not in files:
            require(not tags, 'Publication record content is missing')
            continue
        value = parse_json(files[path], MAX_FILE); record(value)
        require(value['id'] == id_ and tags == [value['schema']], 'Publication identity/schema tag mismatch')
        result[id_] = value
    for value in result.values():
        kind=record(value)
        if kind in {'shared-library','shared-item'}:
            site=result.get(value['site_set_id'])
            require(site and site['schema']==schema('site-set') and site['project_id']==value['project_id'], 'Shared library site set is missing')
            from spikes.publication_shared import validate_links
            validate_links(value, result, entities)
        if kind=='page':
            from spikes.publication_idea_map import validate_links
            validate_links(value,result,entities)
            from spikes.publication_editorial import validate_links as validate_editorial_links
            validate_editorial_links(value,result,entities)
            require(value['site_set_id'] in result and result[value['site_set_id']]['schema']==schema('site-set') and result[value['site_set_id']]['project_id']==value['project_id'], 'Page site set is missing')
            if value['disclosure']=='hold':require(entities[value['id']]['privacy']=='local-only', 'Held pages must stay local-only')
            roots={s['hostname'] for s in result[value['site_set_id']]['config']['sites']}
            from spikes.publication_routing import validate_pages
            validate_pages(result[value['site_set_id']], [p for p in result.values() if p['schema']==schema('page') and p['site_set_id']==value['site_set_id']])
        if kind=='site-set':
            template=value['template'];aid=template['artifact_id']
            require(aid in entities and 'file' in entities[aid],'Project template is missing')
            raw=files[f"artifacts/{aid}/{entities[aid]['file']}"]
            require(len(raw)==template['size'] and digest(raw)==template['sha256'],'Project template content differs')
        if kind=='input':
            snapshot=value['snapshot'];context=snapshot.get('context',{})
            require(context.get('project_id')==value['project_id'] and context.get('site_set_id')==value['site_set_id']
                    and context.get('configuration_pin',{}).get('artifact_id')==value['site_set_id']
                    and context.get('configuration_pin',{}).get('project_id')==value['project_id']
                    and context.get('configuration_pin',{}).get('path')==f"artifacts/{value['site_set_id']}/publication.json"
                    and context.get('input_privacy') in {'project','public','confidential','local-only'},'Invalid publication input provenance')
        if kind in {'build','release-approval'}:
            release=result.get(value['release_artifact_id'])
            require(release and release['schema']==schema('release') and all(release[k]==value[k] for k in ('project_id','site_set_id','release_id','input_digest')),
                    'Publication build/approval points to another release')
        if kind in {'release-revocation','selection-revocation'}:
            original=result.get(value['approval_id' if kind=='release-revocation' else 'selection_id'])
            require(original and original['schema']==schema('release-approval' if kind=='release-revocation' else 'public-selection'),
                    'Revocation approval is missing')
        if kind!='release':continue
        inputs = result.get(value['input_id'])
        require(inputs and inputs['schema'] == schema('input')
                and inputs['input_digest'] == value['input_digest'] and inputs['project_id']==value['project_id']
                and inputs['site_set_id']==value['site_set_id']
                and inputs['snapshot'].get('routing_sha256')==value['manifest']['routing_sha256'], 'Release inputs are missing or routing differs')
        contents = {}
        for asset in value['manifest']['assets']:
            id_ = value['asset_ids'][asset['path']]
            require(id_ in entities and 'file' in entities[id_], 'Release asset is missing')
            contents[asset['path']] = files[f"artifacts/{id_}/{entities[id_]['file']}"]
        m = value['manifest']
        require(build_manifest(value['input_digest'], contents, m['hostnames'], m['routing_sha256']) == m,
                'Project release assets differ from manifest')
    return result


def protect(base, candidate, base_entities, entities, token):
    before, after = records(base, base_entities), records(candidate, entities)
    changed = {i for i in before.keys() | after.keys() if before.get(i) != after.get(i)}
    if changed:
        require(token is _WRITE, 'Publication records require the native publication service')
    for id_ in before:
        if before[id_]['schema'] not in {schema('site-set'),schema('page'),schema('shared-library'),schema('shared-item')}:
            require(after.get(id_) == before[id_], 'Publication evidence and releases are immutable')


def collections(value):
    require(isinstance(value,list) and len(value)<=12,'Too many generated lists')
    identifiers=set()
    for item in value:
        require(isinstance(item,dict) and set(item)=={'id','title','source','kind','sort','limit','layout','include'},'Invalid generated list')
        require(isinstance(item['id'],str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}',item['id']) and item['id'] not in identifiers,'Invalid generated list ID');identifiers.add(item['id'])
        require(isinstance(item['title'],str) and 0<len(item['title'])<=200,'Invalid list title')
        require(item['source'] in {'pages','outputs','cv','timeline'} and item['kind'] in {'all','sandbox','realized'} and item['sort'] in {'source','title','title-desc','date','date-desc'},'Invalid list source or sort')
        require(type(item['limit']) is int and 1<=item['limit']<=100 and item['layout'] in {'cards','list','timeline'},'Invalid list presentation')
        require(isinstance(item['include'],list) and len(item['include'])<=100 and all(isinstance(s,str) and 0<len(s)<=512 for s in item['include']),'Invalid list selection')
    return value
