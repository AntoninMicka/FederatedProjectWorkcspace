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
    require(set(value) == {'schema', 'id', *FIELDS[kind].split()}, 'Invalid publication record fields')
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
    if kind == 'site-set':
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
        if before[id_]['schema'] != schema('site-set'):
            require(after.get(id_) == before[id_], 'Publication evidence and releases are immutable')
