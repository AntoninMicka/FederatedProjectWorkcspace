# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Project-owned publication model A. No implicit public grant or direct Git writer."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
import re
from pathlib import Path
import sqlite3
import stat
import tempfile
from uuid import UUID, uuid5

from spikes.administration import Administration, AccessDenied
from spikes.configuration import committed_project, parse_node, read_config
from spikes.cross_references import CrossReferences
from spikes.metadata import MAX_FILE, ValidationError, require, uuid
from spikes.project_creation import ProjectCreation
from spikes.project_relations import ProjectRelations
from spikes.project_relation_resolver import ProjectRelationResolver
from spikes.project_output_publication import publications, model_ready
from spikes.publication_cms import _atomic_write
from spikes.publication_cloudflare import PublicationDeployment, read_project_target
from spikes import publication_schema as schema
from spikes import publication_release as releases
from spikes.sqlite_ownership import bounded_connect
from spikes.storage import StaleIndex
from spikes.validated_commits import publication_records, snapshot as validated_snapshot


def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds').replace('+00:00', 'Z')


def identifier(namespace, name):
    return str(uuid5(UUID(namespace), name))


class ProjectPublications:
    def __init__(self, node, cms, *, user_id=None, allowed_projects=None, writable_projects=None,
                 checkpoint=lambda stage: None, boundary='same-node'):
        self.node, self.cms = Path(node), cms
        self.references = CrossReferences(node, user_id=user_id, allowed_projects=allowed_projects,
                                          writable_projects=writable_projects)
        self.lifecycle = ProjectRelations(node, user_id=self.references.user_id,
            allowed_projects=allowed_projects, writable_projects=writable_projects)
        self.resolver = ProjectRelationResolver(node, user_id=self.references.user_id, allowed_projects=allowed_projects)
        self.artifacts = self.references.artifacts
        self.user_id = self.references.user_id
        self.checkpoint = checkpoint
        require(boundary in {'same-node','private-network'}, 'Publication supports only local or authenticated web access')
        self.boundary = boundary

    def _authorize(self, pid, *, write=False, manage=False):
        return self.lifecycle._authorize(pid, manage=True) if manage else self.references.authorize(pid, write=write)

    def _module(self):
        try: return self.cms._enabled_module()
        except (ValueError,OSError):
            raise ValueError('Publication module is not enabled or requires compatibility review') from None

    def _admin(self):
        if self.user_id == ProjectCreation(self.node).author_id(): return
        with Administration(self.node).read_locked() as state:
            actor = next((u for u in state['users'] if u['id'] == self.user_id and u['active']), None)
            if not actor or not Administration.is_admin(actor):
                raise AccessDenied('External publication requires a node administrator')

    @staticmethod
    def _known(ws, db, head):
        known = {}
        ancestors = None
        for op, raw in db.execute("SELECT id,record FROM operations WHERE done=1 AND record LIKE '%publication_lifecycle%'"):
            record = json.loads(raw)
            if not record.get('publication_lifecycle'):
                continue
            commit = record['commit_id']
            if ancestors is None:
                ancestors = set(ws.git.run('rev-list', head).stdout.split())
            require(commit in ancestors, 'Known publication history is missing; restore project history')
            known[op] = record
        return known

    @staticmethod
    def _trusted_ids(ws, records, known):
        """Match every record with the exact bytes its own native write committed.

        Inspect only the attested path of each native receipt: historical images
        are no evidence for the record. Two Git processes serve all records.
        """
        def batch(names):
            raw = ws.git.run('cat-file', '--batch', binary=True,
                             input=''.join(name + '\n' for name in names).encode('ascii')).stdout
            offset, found = 0, []
            for name in names:
                end = raw.find(b'\n', offset)
                require(end >= 0, 'Invalid publication evidence header')
                header = raw[offset:end]; offset = end + 1
                if header == name.encode('ascii') + b' missing':
                    found.append(None)
                    continue
                oid, kind, size = header.decode('ascii').split()
                size = int(size)
                require(raw[offset + size:offset + size + 1] == b'\n', 'Truncated publication evidence')
                found.append((oid, kind, raw[offset:offset + size])); offset += size + 1
            require(offset == len(raw), 'Unexpected publication evidence data')
            return found

        claimed = []
        for id_, value in records.items():
            record = known.get(value.get('operation_id'))
            if record is not None and f'artifacts/{id_}/publication.json' in record['paths']:
                claimed.append((id_, value, record['commit_id'] + ':artifacts/' + id_))
        if not claimed:
            return set()
        blobs = {}
        for (id_, value, _), tree in zip(claimed, batch([name for _, _, name in claimed])):
            if tree is None or tree[1] != 'tree':
                continue
            width, data, offset = len(tree[0]) // 2, tree[2], 0
            while offset < len(data):
                space = data.index(b' ', offset); end = data.index(b'\0', space)
                mode, name = data[offset:space], data[space + 1:end]
                oid = data[end + 1:end + 1 + width].hex(); offset = end + 1 + width
                if name != b'publication.json':
                    continue
                require(mode in {b'100644', b'100755'}, 'Invalid publication evidence entry')
                expected = releases.encoded(value)
                # The object ID filters by content before any blob is requested.
                algorithm = hashlib.sha1 if width == 20 else hashlib.sha256
                if (len(expected) <= MAX_FILE
                        and algorithm(b'blob %d\0' % len(expected) + expected).hexdigest() == oid):
                    blobs[id_] = oid, expected
        if not blobs:
            return set()
        found = batch([oid for oid, _ in blobs.values()])
        return {id_ for (id_, (_, expected)), blob in zip(blobs.items(), found)
                if blob is not None and blob[1:] == ('blob', expected)}

    def _snapshot(self, pid, *, public_pin=None):
        def authorize():
            if public_pin is None:
                return self._authorize(pid)
            require(public_pin.get('source',{}).get('project_id') == pid, 'Public source scope differs')
            read = self.resolver.read(public_pin, boundary=self.boundary)
            require(read['privacy'] == 'public' and read.get('newer') is None, 'Public source is unavailable')
        authorize()
        ws = self.artifacts.workspace(pid); ws.repair_index()
        # Own the journal only to pin HEAD with its native evidence. Reading and
        # validating the immutable commit must not hold back a project writer.
        with ws.journal.lock(shared=True), ws.journal.connect() as db:
            ws._read_shared(db); head = ws.git.head(); committed_project(ws.git, head, pid)
            known = self._known(ws, db, head)
        files, entities = validated_snapshot(ws.git, head)
        records = publication_records(ws.git, head, files, entities)
        require(all(v.get('project_id', v.get('source_project_id')) == pid for v in records.values()),
                'Publication record belongs to another project')
        trusted = self._trusted_ids(ws, records, known)
        try: ws.snapshot_checkpoint(head)
        except StaleIndex: raise ValidationError('Publication project changed') from None
        authorize()
        return ws, head, files, entities, records, trusted

    def _metadata(self, id_, filename, title, *, privacy='project', tags=()):
        return dict(schema_version=1, id=id_, title=title[:200], kind='document',
                    created_at=now(), author_id=self.user_id, privacy=privacy, provenance='user',
                    file=filename, tags=list(tags))

    def _readable(self, meta):
        return self.boundary == 'same-node' or meta['privacy'] != 'local-only'

    def _record_changes(self, value, *, title=None, privacy='project'):
        schema.record(value); id_ = value['id']; prefix = f'artifacts/{id_}/'
        return {prefix+'publication.json': releases.encoded(value),
                prefix+'metadata.json': releases.encoded(self._metadata(id_, 'publication.json', title or value['schema'],
                                                                      tags=[value['schema']], privacy=privacy))}

    def _intent(self, action, request):
        return dict(action='project-publication-'+action, actor_id=self.user_id, request=request)

    def _replay(self, action, request):
        pid = request['project_id']; self._authorize(pid, write=True); uuid(request['operation_id'])
        ws = self.artifacts.workspace(pid)
        with ws.journal.lock(shared=True), ws.journal.connect() as db:
            known = db.execute('SELECT 1 FROM operations WHERE id=?', (request['operation_id'],)).fetchone()
        if not known: return None
        def never(_): raise ValueError('Publication intent is missing')
        r = ws.transact(request['operation_id'], self._intent(action, request), never,
                        expected_head=request['expected_head'], _publication_write=schema._WRITE)
        return self._result(pid, r)

    def _result(self, pid, receipt):
        ws = self.artifacts.workspace(pid)
        files, entities = validated_snapshot(ws.git, receipt['commit_id'])
        records = publication_records(ws.git, receipt['commit_id'], files, entities)
        made = [v for i, v in records.items() if f'artifacts/{i}/publication.json' in receipt['paths']]
        require(all(self._readable(entities[v['id']]) for v in made), 'Publication result is unavailable at this boundary')
        for build in list(made):
            if build['schema'] == schema.schema('build'):
                release = records[build['release_artifact_id']]
                for value in (release, records[release['input_id']]):
                    if not any(v['id'] == value['id'] for v in made): made.append(value)
        current=self._snapshot(pid)[3]
        require(all(v['id'] in current and self._readable(entities[v['id']]) and self._readable(current[v['id']]) for v in made),
                'Publication result is unavailable at this boundary')
        return dict(project_id=pid, commit_id=receipt['commit_id'], operation_id=receipt['operation_id'], records=made)

    def _write(self, action, request, changes, *, source_heads=None, relax=False):
        manage = action in {'approve','public-selection','revoke','migrate-origin'}
        pid = request['project_id']; self._authorize(pid, write=True, manage=manage)
        ws = self.artifacts.workspace(pid)
        def prepare(workspace):
            self._authorize(pid, write=True, manage=manage)
            if action.startswith('migrate'): self._admin()
            require(workspace.git.head() == request['expected_head'], 'Project changed; request a fresh publication preview')
            for source, head in (source_heads or {}).items():
                require(self.artifacts.workspace(source).git.head() == head, 'Publication source changed')
            return changes, 'Local workspace author', self.user_id+'@local.invalid', 'Project publication: '+action
        r = ws.transact(request['operation_id'], self._intent(action, request), prepare,
            expected_head=request['expected_head'], allow_privacy_relaxation=relax,
            checkpoint=self.checkpoint, _publication_write=schema._WRITE)
        return self._result(pid, r)

    def _site(self, pid, site_id):
        state = self._snapshot(pid); site = state[4].get(site_id)
        require(site and site['schema'] == schema.schema('site-set') and self._readable(state[3][site_id])
                and site.get('template',{}).get('artifact_id') in state[3]
                and self._readable(state[3][site['template']['artifact_id']]), 'Publication site set is unavailable')
        return state, site

    def status(self, project_id):
        _, head, _, entities, records, trusted = self._snapshot(project_id)
        visible_sites={v['id'] for v in records.values() if v['schema']==schema.schema('site-set')
            and self._readable(entities[v['id']]) and self._readable(entities[v['template']['artifact_id']])}
        return dict(project_id=project_id, expected_head=head,
                    site_sets=[v for v in records.values() if v['schema'] == schema.schema('site-set') and v['id'] in visible_sites],
                    releases=[dict(v, approved=any(a['schema'] == schema.schema('release-approval')
                        and a['release_id'] == v['release_id'] and a['id'] in trusted and entities[a['id']]['privacy'] in {'project','public'}
                        and not any(r['schema'] == schema.schema('release-revocation') and r['approval_id'] == a['id']
                                    and r['id'] in trusted for r in records.values()) for a in records.values()))
                        for v in sorted(records.values(),key=lambda value:entities[value['id']]['created_at'],reverse=True) if v['schema'] == schema.schema('release')
                        and v['site_set_id'] in visible_sites and self._readable(entities[v['id']])
                        and self._readable(entities[v['input_id']]) and all(self._readable(entities[a]) for a in v['asset_ids'].values())])

    def save(self, request):
        require(set(request) == {'project_id','site_set_id','expected_head','operation_id','title','config','catalog'},
                'Invalid publication site-set request')
        self._authorize(request['project_id'], write=True)
        replay = self._replay('save', request)
        if replay: return replay
        _, _, root, version, runtime = self._module()
        uuid(request['site_set_id'])
        _, head, files, entities, records, _ = self._snapshot(request['project_id'])
        require(head == request['expected_head'], 'Publication project changed')
        # A project may declare proposed domains; this grants no provider authority.
        # External routing remains constrained by the explicit node-admin target.
        template_raw = releases.read_file(root/'templates/site.html', 1024*1024)
        template_id = identifier(request['site_set_id'], 'template:'+releases.digest(template_raw))
        template = dict(artifact_id=template_id, sha256=releases.digest(template_raw), size=len(template_raw))
        renderer = dict(module_id='cz.proofofidea.publication-experiment-registry', module_version=version, runtime_revision=runtime)
        old = records.get(request['site_set_id'])
        value = dict(schema=schema.schema('site-set'), id=request['site_set_id'], project_id=request['project_id'],
            title=request['title'], portal_id='main', config=request['config'], renderer=renderer,
            template=template, catalog=request['catalog'], origin=old['origin'] if old else None)
        snapshot, _ = self.cms._inputs(root, value['config'], version, runtime, registry=b'{}')
        snapshot['catalog_projection'] = []
        with tempfile.TemporaryDirectory(prefix='publication-validate-', dir=self.cms._root()) as t:
            self.cms._run(root, releases.encoded(value['config']), Path(t)/'sites', inputs=snapshot)
        changes = self._record_changes(value, title=value['title'])
        if old: changes[f"artifacts/{value['id']}/metadata.json"] = files[f"artifacts/{value['id']}/metadata.json"]
        if template_id not in entities:
            changes[f'artifacts/{template_id}/template.html'] = template_raw
            changes[f'artifacts/{template_id}/metadata.json'] = releases.encoded(self._metadata(template_id, 'template.html', 'Reviewed publication template'))
        return self._write('save', request, changes)

    def public_selection(self, request):
        require(set(request) == {'project_id','expected_head','operation_id','source_artifact_id',
                                 'recipient_project_id','site_set_id','projection'}, 'Invalid public selection request')
        pid = request['project_id']; self._authorize(pid, manage=True)
        replay = self._replay('public-selection', request)
        if replay: return replay
        ws, head, files, entities, _, _ = self._snapshot(pid)
        require(head == request['expected_head'], 'Public source changed')
        path, raw, meta = self.references.content(files, entities, request['source_artifact_id'])
        require(meta['privacy'] == 'public' and model_ready(meta, raw), 'Source is not an approved public output')
        with ws.journal.lock(shared=True), ws.journal.connect() as db:
            proofs = publications(ws, db, pid, head, files, entities).get(meta['id'], [])
        require(proofs, 'Internet approval requires a native output publication proof')
        value = dict(schema=schema.schema('public-selection'), id=identifier(request['operation_id'], 'selection'),
            source_project_id=pid, recipient_project_id=request['recipient_project_id'], site_set_id=request['site_set_id'],
            source=self.references.pinned(pid, head, path, raw, meta), range=dict(start=0,end=len(raw)), projection=request['projection'], scope='catalog-projection-only',
            output_proof=proofs[0], approved_by=self.user_id, approved_at=now(), operation_id=request['operation_id'])
        return self._write('public-selection', request, self._record_changes(value))

    def _catalog(self, pid, site):
        projected, pins, heads = [], [], {}
        for selected in site['catalog']:
            require(isinstance(selected, dict) and set(selected) == {'source_project_id','selection_id','authorization','hostnames'},
                    'Invalid explicit catalog selection')
            authorization = selected['authorization']
            require(authorization.get('recipient_project_id') == pid
                    and authorization.get('source',{}).get('project_id') == selected['source_project_id'],
                    'Catalog input belongs to another project')
            read = self.resolver.read(authorization, boundary=self.boundary)
            require(read['privacy'] == 'public' and read.get('newer') is None, 'Selected public output changed')
            ws, head, files, entities, records, trusted = self._snapshot(selected['source_project_id'], public_pin=authorization)
            value = records.get(selected['selection_id'])
            require(value and value['schema'] == schema.schema('public-selection')
                    and value['id'] in trusted and value['recipient_project_id'] == pid
                    and value['site_set_id'] == site['id'], 'Internet source approval is unavailable')
            require(not any(v['schema'] == schema.schema('selection-revocation') and v['selection_id'] == value['id']
                            and v['id'] in trusted for v in records.values()), 'Public selection was revoked')
            require(entities[value['id']]['privacy'] in {'project','public'}, 'Source approval requires privacy review')
            source = value['source']; pinned = authorization['source']
            require(all(source[k] == pinned[k] for k in ('project_id','artifact_id','path','sha256','metadata_sha256')),
                    'Public approval is for another source revision')
            path, raw, meta = self.references.content(files, entities, source['artifact_id'])
            require(meta['privacy'] == 'public' and len(raw) == value['range']['end'] and releases.digest(raw) == source['sha256']
                    and releases.digest(releases.encoded(meta)) == source['metadata_sha256'], 'Public source changed')
            with ws.journal.lock(shared=True), ws.journal.connect() as db:
                require(value['output_proof'] in publications(ws,db,selected['source_project_id'],head,files,entities).get(source['artifact_id'],()),
                        'Source output publication was revoked')
            require(isinstance(selected['hostnames'], list) and set(selected['hostnames']) <= {s['hostname'] for s in site['config']['sites']},
                    'Catalog targets an unconfigured hostname')
            projected.append(dict(value['projection'], hostnames=selected['hostnames']))
            pins.append(dict(selection=dict(id=value['id'],source_project_id=value['source_project_id'],source=value['source'],
                scope=value['scope'],range=value['range'],projection=value['projection']),
                authorization=authorization,sha256=releases.digest(releases.encoded(value))))
            heads[selected['source_project_id']] = head
        return projected, pins, heads

    def _domains(self, state, site):
        """Name the library and every publishable host without building render inputs."""
        from spikes.publication_routing import projection as route_projection, hosts as route_hosts
        from spikes.publication_shared import SharedContent
        candidates=[p for p in state[4].values() if p['schema']==schema.schema('page') and p['site_set_id']==site['id'] and p['disclosure']=='candidate']
        require(all(self._readable(state[3][p['id']]) for p in candidates), 'Page is unavailable at this boundary')
        hosts={s['hostname'] for s in site['config']['sites']}|{p['hostname'] for p in candidates}|route_hosts(route_projection(candidates))
        library=SharedContent(self).library(state,site)
        if library:hosts.add(library['hostname'])
        require(len(hosts)<=32,'A release supports at most 32 domains')
        return library and library['hostname'], sorted(hosts)

    def _inputs(self, pid, site_id, publication_scope=None):
        state, site = self._site(pid, site_id); _, head, files, entities, _, _ = state
        _, _, root, version, runtime = self._module()
        require(site['renderer']['module_version'] == version and site['renderer']['runtime_revision'] == runtime,
                'Review the site-set renderer version before generating')
        template_id = site['template']['artifact_id']; require(template_id in entities, 'Project template is missing')
        require(self._readable(entities[template_id]), 'Template is unavailable at this boundary')
        template_raw = files[f"artifacts/{template_id}/{entities[template_id]['file']}"]
        require(releases.digest(template_raw) == site['template']['sha256']
                and template_raw == releases.read_file(root/'templates/site.html'), 'Project template requires runtime review')
        projection, pins, heads = self._catalog(pid, site)
        # No implicit module registry authority; explicit public projections only.
        registry_raw = b'{}'  # Explicit projection mode never reads the module's experiment registry.
        config_path = f'artifacts/{site_id}/publication.json'
        from spikes.reporting_schema import PRIVACY
        privacy=max(('project',entities[site_id]['privacy'],entities[template_id]['privacy']),key=PRIVACY.get)
        context = dict(project_id=pid, site_set_id=site_id,input_privacy=privacy,
            configuration_pin=self.references.pinned(pid, state[0].git.run('log','-1','--format=%H',head,'--',config_path,f'artifacts/{site_id}/metadata.json').stdout.strip(), config_path, files[config_path], entities[site_id]),
            public_selections=pins, template_sha256=releases.digest(template_raw))
        snapshot, _ = self.cms._inputs(root, site['config'], version, runtime,
            registry=registry_raw, template=template_raw, context=context)
        require(len(releases.encoded(projection)) <= 256*1024, 'Public catalog projection exceeds module limits')
        snapshot['catalog_projection'] = projection
        candidates=[p for p in state[4].values() if p['schema']==schema.schema('page') and p['site_set_id']==site_id and p['disclosure']=='candidate']
        if candidates:
            from spikes.publication_pages import PublicationPages
            pages,_,asset_pins,proof=PublicationPages(self).projection(state,site,'candidate')
            snapshot['portfolio_projection']=dict(mode='candidate',pages=pages,entry_host=next((p['hostname'] for p in pages if p['placement']=='home'),site['config']['sites'][0]['hostname']),publishing=True)
            from spikes.publication_routing import projection as route_projection
            routes=route_projection(candidates)
            if routes:
                from spikes.publication_routing import revision
                snapshot.update(page_routes=routes,page_routing_revision=revision())
            snapshot['portfolio_asset_pins']=asset_pins
            snapshot['context']['editorial_pages']=proof
            snapshot['context']['input_privacy']=max([snapshot['context']['input_privacy']]+[entities[p['id']]['privacy'] for p in candidates],key=PRIVACY.get)
            snapshot['routing_hostnames']=sorted({s['hostname'] for s in site['config']['sites']}|{p['hostname'] for p in pages})
            from spikes.publication_routing import hosts as route_hosts
            snapshot['routing_hostnames']=sorted(set(snapshot['routing_hostnames'])|route_hosts(snapshot.get('page_routes',[])))
            require(len(snapshot['routing_hostnames'])<=32,'A release supports at most 32 domains')
            snapshot['routing_sha256']=self.cms._routing_inputs(snapshot)
        from spikes.publication_shared import SharedContent
        shared=SharedContent(self).projection(state,site)
        if shared:
            snapshot['shared_content']=shared
            snapshot['routing_hostnames']=sorted(set(self.cms._hostnames(snapshot))|{shared['hostname']})
            require(len(snapshot['routing_hostnames'])<=32,'A release supports at most 32 domains')
            snapshot['routing_sha256']=self.cms._routing_inputs(snapshot)
        if publication_scope is not None:
            require(isinstance(publication_scope,dict) and set(publication_scope) in ({'hostname','baseline_release_id'},{'hostnames','baseline_release_id'}),
                    'Invalid publication scope')
            selected=publication_scope.get('hostnames',[publication_scope.get('hostname')])
            require(isinstance(selected,list) and 0<len(selected)<=32 and all(isinstance(h,str) and h in self.cms._hostnames(snapshot) for h in selected)
                    and len(selected)==len(set(selected)), 'Selected publication domain is unavailable')
            selected=set(selected)
            snapshot['draft_routing_hostnames']=self.cms._hostnames(snapshot)
            baseline=publication_scope['baseline_release_id']
            old=releases.verify(self.cms._root()/'publication-releases'/baseline,baseline) if baseline else None
            from spikes.publication_routing import scope_hosts
            selected=set(scope_hosts(selected,snapshot.get('page_routes',[]),old))
            require(selected<=set(snapshot['draft_routing_hostnames']), 'A moved page still needs its previous host declared as an alias')
            from spikes.publication_routing import changed as routes_changed
            if shared and routes_changed(selected,snapshot.get('page_routes',[]),old):selected.add(shared['hostname'])
            publication_scope=dict(hostnames=sorted(selected),baseline_release_id=baseline) if selected!=set(publication_scope.get('hostnames',[publication_scope.get('hostname')])) or snapshot.get('page_routes') or 'hostnames' in publication_scope else publication_scope
            if shared and shared['hostname'] not in selected:
                required={shared['hostname']+'/artifacts/'+aid+'/latest.json' for host in selected for ids in shared['bindings'].get(host,{}).values() for aid in ids}
                if selected.intersection(shared['bindings']):
                    required.update(shared['hostname']+'/'+name for name in ('runtime.js','bindings.json','layout.css'))
                available={asset['path'] for asset in old.manifest['assets']} if old else set()
                require(required<=available,'Publish the shared library before pages that depend on it')
            snapshot['publication_scope']=dict(publication_scope,baseline_manifest=old.manifest if old else None)
            snapshot['routing_hostnames']=sorted(selected|(set(old.manifest['hostnames']) if old else set()))
            snapshot['routing_sha256']=self.cms._routing_inputs(snapshot)
        require(len(releases.encoded(snapshot)) <= MAX_FILE, 'Publication input snapshot exceeds project limits')
        return state, site, snapshot, releases.digest(releases.encoded(snapshot)), heads

    def _render_inputs(self,snapshot):
        if 'portfolio_asset_pins' not in snapshot:return snapshot
        from spikes.publication_pages import PublicationPages
        import base64
        state=self._snapshot(snapshot['context']['project_id']);pages=PublicationPages(self)
        return dict(snapshot,portfolio_assets={name:base64.b64encode(pages._raw(state,pin)).decode() for name,pin in snapshot['portfolio_asset_pins'].items()})

    def preview(self, project_id, site_set_id, hostname, path='/'):
        self._authorize(project_id, write=True)
        state, site, snapshot, input_digest, _ = self._inputs(project_id, site_set_id)
        _, _, root, _, _ = self._module()
        with tempfile.TemporaryDirectory(prefix='publication-project-preview-', dir=self.cms._root()) as t:
            output = Path(t)/'sites'; self.cms._run(root, releases.encoded(site['config']), output, inputs=self._render_inputs(snapshot))
            from spikes.publication_shared import SharedContent
            SharedContent(self).render(output,snapshot,preview=True)
            require(hostname in self.cms._hostnames(snapshot), 'Unknown publication hostname')
            html = releases.read_file(output/hostname/'index.html', 1024*1024).decode('utf-8')
            contents=releases.files(output,self.cms._hostnames(snapshot))
            extra=dict(mode='candidate',preview_only=True,pages=[dict(hostname=h,title=h) for h in self.cms._hostnames(snapshot)],files=[dict(path=p,size=len(v),sha256=releases.digest(v)) for p,v in sorted(contents.items())])
            if 'portfolio_projection' in snapshot:
                from spikes.publication_pages import PublicationPages
                contents=releases.files(output,self.cms._hostnames(snapshot));html=PublicationPages._combined(contents,'candidate',hostname,path)
                extra=dict(mode='candidate',preview_only=True,pages=[dict(hostname=h,title=h) for h in self.cms._hostnames(snapshot)],files=[dict(path=p,size=len(v),sha256=releases.digest(v)) for p,v in sorted(contents.items())])
        if 'portfolio_projection' not in snapshot:
            from spikes.publication_background import inert
            html=inert(html,contents,hostname)
        require(len(html.encode())<=24*1024*1024,'Publication preview exceeds output limits')
        return dict(project_id=project_id, site_set_id=site_set_id, expected_head=state[1], hostname=hostname,
                    html=html, preview_sha256=input_digest, input_digest=input_digest, module_version=snapshot['module_version'],**extra)

    def _build_db(self):
        path = self.cms._root()/'publication-project-builds.sqlite'
        fd = os.open(path, os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW, 0o600)
        info = os.fstat(fd); os.close(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1 and not info.st_mode & 0o077,
                'Unsafe publication build journal')
        db = bounded_connect(path, timeout=30); db.execute('PRAGMA synchronous=FULL')
        db.execute('CREATE TABLE IF NOT EXISTS builds (operation_id TEXT PRIMARY KEY, actor TEXT NOT NULL, '
                   'request_hash TEXT NOT NULL, snapshot TEXT NOT NULL, receipt TEXT)'); db.commit()
        return db

    def generate(self, request):
        require({'project_id','site_set_id','expected_head','operation_id','input_digest','approved'} <= set(request)
                <= {'project_id','site_set_id','expected_head','operation_id','input_digest','approved','publication_scope'}
                and request['approved'] is True, 'Exact publication generation must be confirmed')
        self._authorize(request['project_id'], write=True)
        replay = self._replay('generate', request)
        if replay:
            with closing(self._build_db()) as db:
                db.execute('UPDATE builds SET receipt=? WHERE operation_id=?', (json.dumps(replay),request['operation_id'])); db.commit()
            return replay
        request_hash = releases.digest(releases.encoded(self._intent('generate', request)))
        with self.cms._writer(), closing(self._build_db()) as db:
            row = db.execute('SELECT actor,request_hash,snapshot FROM builds WHERE operation_id=?', (request['operation_id'],)).fetchone()
            if row:
                require(row[0] == self.user_id and row[1] == request_hash, 'Build operation belongs to another request')
                snapshot = json.loads(row[2]); heads = {}
            else:
                state, _, snapshot, input_digest, heads = self._inputs(request['project_id'], request['site_set_id'],request.get('publication_scope'))
                require(state[1] == request['expected_head'] and input_digest == request['input_digest'], 'Publication preview is stale')
                db.execute('INSERT INTO builds VALUES(?,?,?,?,NULL)', (request['operation_id'],self.user_id,request_hash,json.dumps(snapshot)))
                db.commit(); self.checkpoint('project-input-prepared')
            require(releases.digest(releases.encoded(snapshot)) == request['input_digest'], 'Build input snapshot changed')
            _, _, root, version, runtime = self._module()
            require(snapshot['module_version'] == version and snapshot['runtime_revision'] == runtime,
                    'Prepared publication renderer changed')
            with tempfile.TemporaryDirectory(prefix='publication-project-build-', dir=self.cms._root()) as t:
                output = Path(t)/'sites'
                self.cms._run(root, releases.encoded(snapshot['config']), output, inputs=self._render_inputs(snapshot))
                from spikes.publication_shared import SharedContent
                SharedContent(self).render(output,snapshot)
                if 'publication_scope' in snapshot:
                    import shutil
                    scope=snapshot['publication_scope']; selected=set(scope.get('hostnames',[scope.get('hostname')]))
                    require(all((output/host/'index.html').is_file() for host in selected), 'Selected domain was not rendered')
                    dependencies={}
                    shared=snapshot.get('shared_content')
                    if shared and shared.get('layout')=='generic' and shared['hostname'] not in selected and selected.intersection(shared['bindings']):
                        from spikes.publication_shared import layout_asset
                        path=shared['hostname']+'/'+layout_asset()
                        dependencies[path]=(output/path).read_bytes()
                    for entry in output.iterdir():
                        if entry.name not in selected:
                            require(entry.is_dir() and not entry.is_symlink(),'Unsafe generated domain')
                            shutil.rmtree(entry)
                    if scope['baseline_release_id']:
                        old=releases.verify(self.cms._root()/'publication-releases'/scope['baseline_release_id'],scope['baseline_release_id'])
                        require(old.manifest==scope['baseline_manifest'],'Published baseline changed')
                        for path,raw in old.contents:
                            if path.split('/')[0] in selected:
                                # Other published pages can still depend on an
                                # older immutable stylesheet from this library.
                                if shared and path.split('/')[0]==shared['hostname'] and re.fullmatch(re.escape(shared['hostname'])+r'/styles/[0-9a-f]{64}\.css',path):
                                    require(path.rsplit('/',1)[1]==releases.digest(raw)+'.css','Invalid shared stylesheet identity')
                                else:continue
                            destination=output/path;destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(raw)
                    for path,raw in dependencies.items():
                        destination=output/path
                        require(not destination.exists() or destination.read_bytes()==raw,'Shared stylesheet identity changed')
                        destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(raw)
                materialized = self.cms._publish_build(snapshot, request['input_digest'], output)
            self.checkpoint('project-release-materialized')
            _, _, files, entities, records, _ = self._snapshot(request['project_id'])
            pid, site_id = request['project_id'], request['site_set_id']
            input_id = identifier(site_id, 'input:'+request['input_digest'])
            inputs = dict(schema=schema.schema('input'), id=input_id, project_id=pid, site_set_id=site_id,
                          snapshot=snapshot, input_digest=request['input_digest'])
            privacy=snapshot['context']['input_privacy']
            changes = {} if records.get(input_id) == inputs else self._record_changes(inputs,privacy=privacy)
            # A route change must not copy large PNGs into the bounded project
            # snapshot. Reuse only existing derived release assets, never source
            # artifacts: public approval must not reclassify an original source.
            reusable_images = {}
            if privacy in {'project','public'}:
                for previous in records.values():
                    if previous['schema']!=schema.schema('release') or previous['site_set_id']!=site_id:continue
                    for asset in previous['manifest']['assets']:
                        if not asset['path'].endswith('.png'):continue
                        old_id=previous['asset_ids'][asset['path']];meta=entities[old_id]
                        if meta['kind']=='document' and meta['privacy'] in {privacy,'public'} and self._readable(meta):
                            reusable_images[asset['sha256']]=min(old_id,reusable_images.get(asset['sha256'],old_id))
            frozen_release=records.get(identifier(site_id,'release:'+materialized.release_id))
            if frozen_release:
                require(frozen_release['schema']==schema.schema('release') and frozen_release['manifest']==materialized.manifest,
                        'Existing release identity collision')
            asset_ids = {}
            for path, raw in materialized.contents:
                raw_digest=releases.digest(raw)
                aid = identifier(site_id, 'asset:'+privacy+':'+path+':'+raw_digest)
                if frozen_release:
                    # A second generation records a build, never rewrites an
                    # immutable release's original asset references.
                    aid=frozen_release['asset_ids'][path]
                elif aid not in entities and path.endswith('.png'):
                    old_id=reusable_images.get(raw_digest)
                    if old_id and files[f"artifacts/{old_id}/{entities[old_id]['file']}"]==raw:aid=old_id
                asset_ids[path] = aid
                filename = 'content'+(Path(path).suffix or '.bin')
                if aid not in entities:
                    changes[f'artifacts/{aid}/{filename}'] = raw
                    changes[f'artifacts/{aid}/metadata.json'] = releases.encoded(self._metadata(aid, filename, path,privacy=privacy))
                else:
                    require(files[f"artifacts/{aid}/{entities[aid]['file']}"] == raw, 'Release artifact identity collision')
            release_id = identifier(site_id, 'release:'+materialized.release_id)
            value = dict(schema=schema.schema('release'), id=release_id, project_id=pid, site_set_id=site_id,
                         input_id=input_id, input_digest=request['input_digest'], release_id=materialized.release_id,
                         manifest=materialized.manifest, asset_ids=asset_ids)
            if records.get(release_id) != value: changes.update(self._record_changes(value,privacy=privacy))
            build = dict(schema=schema.schema('build'),id=identifier(request['operation_id'],'build'),
                project_id=pid,site_set_id=site_id,release_artifact_id=release_id,release_id=materialized.release_id,
                input_digest=request['input_digest'],generated_by=self.user_id,generated_at=now(),operation_id=request['operation_id'])
            changes.update(self._record_changes(build,privacy=privacy))
            result = self._write('generate', request, changes, source_heads=heads)
            db.execute('UPDATE builds SET receipt=? WHERE operation_id=?', (json.dumps(result),request['operation_id'])); db.commit()
            return result

    def _current(self, state, release):
        _, _, files, entities, records, _ = state
        require(self._readable(entities[release['id']]) and self._readable(entities[release['input_id']]),
                'Release is unavailable at this boundary')
        inputs = records[release['input_id']]['snapshot']; context = inputs['context']
        require(inputs.get('routing_sha256') == release['manifest']['routing_sha256']
                == self.cms._routing_inputs(inputs), 'Publication routing changed')
        require(context['input_privacy'] in {'project','public'}, 'Protected inputs require explicit privacy review before public publication')
        pin = context['configuration_pin']; path = pin['path']
        require(path in files and releases.digest(files[path]) == pin['sha256']
                and releases.digest(releases.encoded(entities[pin['artifact_id']])) == pin['metadata_sha256'],
                'Publication configuration changed after generation')
        site = records[release['site_set_id']]
        template_id = site['template']['artifact_id']
        require(all(entities[i]['privacy'] in {'project','public'} for i in
                    (release['id'],release['input_id'],template_id)),
                'Protected publication metadata requires explicit privacy review')
        require(releases.digest(files[f"artifacts/{template_id}/{entities[template_id]['file']}"]) == context['template_sha256'],
                'Publication template changed after generation')
        projected, pins, _ = self._catalog(release['project_id'], site)
        require(projected == inputs['catalog_projection'] and pins == context['public_selections'],
                'Public catalog permissions or inputs changed')
        current=self._inputs(release['project_id'],release['site_set_id'])[2]
        require(current.get('page_routes')==inputs.get('page_routes') and current.get('page_routing_revision')==inputs.get('page_routing_revision'),'Page routing changed after generation')
        require(current.get('portfolio_projection')==inputs.get('portfolio_projection') and current.get('portfolio_asset_pins')==inputs.get('portfolio_asset_pins') and current['context'].get('editorial_pages')==context.get('editorial_pages') and self.cms._hostnames(current)==inputs.get('draft_routing_hostnames',self.cms._hostnames(inputs)),'Editorial pages, images or list rules changed after generation')
        require(current.get('shared_content')==inputs.get('shared_content'),'Shared library changed after generation')
        if 'publication_scope' in inputs:
            scope=inputs['publication_scope'];baseline=scope['baseline_manifest'];selected=set(scope.get('hostnames',[scope.get('hostname')]))
            preserved=[a for a in release['manifest']['assets'] if a['path'].split('/')[0] not in selected]
            expected=[] if baseline is None else [a for a in baseline['assets'] if a['path'].split('/')[0] not in selected]
            shared=inputs.get('shared_content')
            if shared and shared.get('layout')=='generic' and shared['hostname'] not in selected and selected.intersection(shared['bindings']):
                from spikes.publication_shared import LAYOUT_CSS,layout_asset
                dependency=shared['hostname']+'/'+layout_asset()
                if not any(a['path']==dependency for a in expected):
                    raw=LAYOUT_CSS.encode()
                    expected=sorted(expected+[dict(path=dependency,size=len(raw),sha256=releases.digest(raw),content_type='text/css')],key=lambda a:a['path'])
            require(preserved==expected, 'Single-domain publication changed another website')
        _, _, _, version, runtime = self._module()
        require(version == inputs['module_version'] and runtime == inputs['runtime_revision'], 'Publication renderer changed')

    def approve(self, request):
        require(set(request) == {'project_id','site_set_id','expected_head','operation_id','release_artifact_id','release_id','approved'}
                and request['approved'] is True, 'Exact public release approval is required')
        pid = request['project_id']; self._authorize(pid, manage=True)
        replay = self._replay('approve', request)
        if replay: return replay
        state = self._snapshot(pid); _, head, files, entities, records, trusted = state
        value = records.get(request['release_artifact_id'])
        require(value and value['schema'] == schema.schema('release') and value['site_set_id'] == request['site_set_id']
                and value['release_id'] == request['release_id'] and head == request['expected_head'], 'Release approval is stale')
        require(any(v['schema'] == schema.schema('build') and v['release_artifact_id'] == value['id']
                    and v['release_id'] == value['release_id'] and v['input_digest'] == value['input_digest']
                    and v['id'] in trusted for v in records.values()), 'Generate and verify this release natively before approving it')
        require(all(entities[aid]['privacy'] in {'project','public'} for aid in value['asset_ids'].values()),
                'Use the explicit privacy review before publishing protected assets')
        self._current(state, value)
        approval = dict(schema=schema.schema('release-approval'), id=identifier(request['operation_id'], 'approval'),
            project_id=pid, site_set_id=value['site_set_id'], release_artifact_id=value['id'], release_id=value['release_id'],
            input_digest=value['input_digest'], approved_by=self.user_id, approved_at=now(), operation_id=request['operation_id'])
        changes = self._record_changes(approval)
        # Explicit approval reclassifies only the exact rendered assets, never private source data.
        for aid in value['asset_ids'].values():
            meta = dict(entities[aid], privacy='public'); changes[f'artifacts/{aid}/metadata.json'] = releases.encoded(meta)
        return self._write('approve', request, changes, relax=True)

    def revoke(self, request):
        require(set(request) == {'project_id','expected_head','operation_id','artifact_id','reason'}, 'Invalid publication revocation')
        pid = request['project_id']; self._authorize(pid, manage=True)
        replay = self._replay('revoke', request)
        if replay: return replay
        _, _, _, _, records, trusted = self._snapshot(pid); original = records.get(request['artifact_id'])
        require(original and original['id'] in trusted, 'Native publication approval is unavailable')
        kind = 'release-revocation' if original['schema'] == schema.schema('release-approval') else 'selection-revocation'
        require(original['schema'] in {schema.schema('release-approval'),schema.schema('public-selection')}, 'Not a revocable approval')
        value = dict(schema=schema.schema(kind), id=identifier(request['operation_id'], 'revocation'),
                     revoked_by=self.user_id, revoked_at=now(), reason=request['reason'], operation_id=request['operation_id'])
        value.update({'project_id':pid,'approval_id':original['id']} if kind == 'release-revocation' else
                     {'source_project_id':pid,'selection_id':original['id']})
        return self._write('revoke', request, self._record_changes(value))

    def _read_target(self):
        return read_project_target(self.cms._root())

    def target_configure(self, request):
        require(set(request) == {'project_id','site_set_id','allowed_hostnames','confirmed'} and request['confirmed'] is True,
                'Target configuration needs explicit administrator confirmation')
        self._admin(); self._authorize(request['project_id'], manage=True)
        state, site = self._site(request['project_id'], request['site_set_id'])
        hosts={s['hostname'] for s in site['config']['sites']}|{p['hostname'] for p in state[4].values() if p['schema']==schema.schema('page') and p['site_set_id']==site['id'] and p['disclosure']=='candidate'}
        hosts.update(a['hostname'] for p in state[4].values() if p['schema']==schema.schema('page') and p['site_set_id']==site['id'] and p['disclosure']=='candidate' for a in p.get('aliases',[]))
        from spikes.publication_shared import SharedContent
        shared=SharedContent(self).projection(state,site)
        if shared:hosts.add(shared['hostname'])
        require(sorted(set(request['allowed_hostnames'])) == sorted(hosts),
                'Target hosts must match the complete site set')
        with self.cms.deployment._writer(), self.cms._writer():
            require(not self.cms.deployment._has_pending(), 'Reconcile pending external operations first')
            binding = self.cms.deployment._binding()
            node = parse_node(read_config(self.node), location=self.node)
            previous = self._read_target() or {}
            require(previous.get('mode') != 'project' or (previous['project_id'] == request['project_id'] and previous['site_set_id'] == request['site_set_id']),
                    'Changing the active publication owner requires a separate migration')
            value = dict(schema='fpw-publication-project-target-v1',project_id=request['project_id'],site_set_id=request['site_set_id'],
                         allowed_hostnames=sorted(request['allowed_hostnames']),deployer_node_id=node['id'],
                         binding_sha256=releases.digest(releases.encoded(binding)),revision=previous.get('revision',0)+1,
                         mode=previous.get('mode', 'legacy' if self.cms.config_path.exists() else 'project'))
            value.update({k:previous[k] for k in ('migration_id','cutover_sha256') if k in previous})
            if previous and all(previous.get(k)==v for k,v in value.items() if k!='revision'):
                value=previous
            else:
                self.cms.deployment._put_project_target(value)
        return dict(configured=True, target=value)

    def _target(self, pid, site_id, *, external=False):
        target = self._read_target()
        require(target is not None, 'Configure the project publication target in node administration')
        require(target.get('schema') == 'fpw-publication-project-target-v1'
                and target['project_id'] == pid and target['site_set_id'] == site_id,
                'This project is not assigned to the publication target')
        node = parse_node(read_config(self.node), location=self.node)
        require(target['deployer_node_id'] == node['id'], 'This node is not the assigned publication deployer')
        require(target['binding_sha256'] == releases.digest(releases.encoded(self.cms.deployment._binding())),
                'Provider connection changed; explicitly review the project target binding')
        if external:
            require(target['mode'] == 'project' and self.cms._project_mode(), 'Complete the separately confirmed migration cutover first')
        return target

    def _release(self, pid, site_id, release_artifact_id, *, approval_required=True):
        target = self._target(pid, site_id, external=approval_required)
        state = self._snapshot(pid); _, _, files, entities, records, trusted = state
        release = records.get(release_artifact_id)
        require(release and release['schema'] == schema.schema('release') and release['site_set_id'] == site_id,
                'Project release is unavailable')
        self._current(state, release)
        require(set(release['manifest']['hostnames']) <= set(target['allowed_hostnames']), 'Release exceeds target host policy')
        if approval_required:
            approvals = [v for v in records.values() if v['schema'] == schema.schema('release-approval')
                         and v['release_artifact_id'] == release_artifact_id and v['release_id'] == release['release_id'] and v['id'] in trusted
                         and entities[v['id']]['privacy'] in {'project','public'}
                         and not any(r['schema'] == schema.schema('release-revocation') and r['approval_id'] == v['id']
                                     and r['id'] in trusted for r in records.values())]
            require(approvals, 'Release needs an active native public approval')
            require(all(entities[aid]['privacy'] == 'public' for aid in release['asset_ids'].values()), 'Release asset privacy changed')
        return self._materialize_release(state, release)

    def _materialize_release(self, state, release):
        _, _, files, entities, _, _ = state
        # Reconstruct a lost cache only from project-owned exact asset bytes, never by rerendering live sources.
        with tempfile.TemporaryDirectory(prefix='publication-project-materialize-', dir=self.cms._root()) as t:
            output = Path(t)/'sites'; output.mkdir()
            for asset in release['manifest']['assets']:
                aid = release['asset_ids'][asset['path']]; raw = files[f"artifacts/{aid}/{entities[aid]['file']}"]
                path = output/asset['path']; path.parent.mkdir(parents=True,exist_ok=True); path.write_bytes(raw)
            materialized = releases.publish(self.cms._root()/'publication-releases', release['input_digest'], output,
                                            release['manifest']['hostnames'], release['manifest']['routing_sha256'])
        require(materialized.release_id == release['release_id'], 'Project release identity differs from materialization')
        return release['release_id'], release['manifest']['hostnames'], materialized

    def _plan_context(self, pid, sid, rid):
        self._admin()
        target = self._target(pid, sid, external=True)
        state = self._snapshot(pid); records, trusted, entities = state[4], state[5], state[3]
        approvals = [dict(id=v['id'],sha256=releases.digest(releases.encoded(v))) for v in records.values()
                     if v['schema'] == schema.schema('release-approval') and v['release_artifact_id'] == rid and v['id'] in trusted
                     and entities[v['id']]['privacy'] in {'project','public'}
                     and not any(r['schema'] == schema.schema('release-revocation') and r['approval_id'] == v['id']
                                 and r['id'] in trusted for r in records.values())]
        require(approvals, 'Public release approval is unavailable')
        return dict(project_id=pid,site_set_id=sid,release_artifact_id=rid,
                    approvals=sorted(approvals,key=lambda x:x['id']),target_sha256=releases.digest(releases.encoded(target)),
                    access_revision=self._authorize(pid,manage=True),actor_id=self.user_id)

    def deployment(self, action, request):
        require({'project_id','site_set_id','release_artifact_id'} <= set(request), 'Project release scope is required')
        pid, sid, rid = (request[k] for k in ('project_id','site_set_id','release_artifact_id'))
        self._authorize(pid)
        require(action in {'status','preview','confirm','cancel'}, 'Unknown publication deployment action')
        if action != 'status': self._admin(); self._authorize(pid, manage=True)
        service = PublicationDeployment(self.cms.state_dir,
            lambda:self._release(pid,sid,rid,approval_required=action!='status'), self.cms.deployment.transport,
            checkpoint=self.checkpoint,
            plan_context=(lambda:self._plan_context(pid,sid,rid)) if action!='status' else None)
        if action == 'cancel':
            require(set(request)=={'project_id','site_set_id','release_artifact_id','operation_id','confirmed'}
                    and request['confirmed'] is True,'Prepared cancellation requires explicit confirmation')
            return service.cancel_prepared(request['operation_id'],
                dict(project_id=pid,site_set_id=sid,release_artifact_id=rid),self.user_id)
        if action == 'status':
            result = service.status()
            result.pop('binding',None)
            try:
                self._admin()
                result['pending_operation']=service.pending(dict(project_id=pid,site_set_id=sid,release_artifact_id=rid))
            except AccessDenied: pass
            return result
        if action == 'preview': return service.preview({})
        return service.deploy({k:v for k,v in request.items() if k not in {'project_id','site_set_id','release_artifact_id'}})

    def candidates(self, project_id, site_set_id):
        self._authorize(project_id, write=True)
        self._site(project_id,site_set_id)
        result=[]
        for item in self.resolver.catalog(project_id,boundary=self.boundary)['items']:
            if item['privacy']!='public' or not item['available']: continue
            pid, aid = item['source_project_id'],item['artifact_id']
            pin=self.resolver.pin(project_id,pid,aid,boundary=self.boundary)
            ws,head,files,entities,records,trusted=self._snapshot(pid,public_pin=pin)
            with ws.journal.lock(shared=True),ws.journal.connect() as db:
                proof=publications(ws,db,pid,head,files,entities).get(aid)
            if not proof: continue
            approvals=[v for v in records.values() if v['schema']==schema.schema('public-selection')
                and v['source']['artifact_id']==aid and v['id'] in trusted
                and v['recipient_project_id']==project_id and v['site_set_id']==site_set_id
                and entities[v['id']]['privacy'] in {'project','public'}
                and not any(r['schema']==schema.schema('selection-revocation') and r['selection_id']==v['id']
                            and r['id'] in trusted for r in records.values())]
            result.append(dict(source_project_id=pid,source_artifact_id=aid,source_head=head,
                title=item['title'],source=pin['source'],authorization=pin,
                approvals=[dict(id=v['id'],projection=v['projection'],scope=v['scope'],sha256=releases.digest(releases.encoded(v))) for v in approvals]))
        require(len(result)<=1000 and len(releases.encoded(result))<=1024*1024,'Public candidate coverage exceeds limits')
        return dict(project_id=project_id,site_set_id=site_set_id,items=result)

    def release_preview(self,project_id,site_set_id,release_artifact_id,hostname,path='/'):
        _,_,files,entities,records,_=self._snapshot(project_id)
        release=records.get(release_artifact_id)
        require(release and release['schema']==schema.schema('release') and release['site_set_id']==site_set_id
                and self._readable(entities[release['id']]) and self._readable(entities[release['input_id']])
                and hostname in release['manifest']['hostnames'],'Release preview is outside this project/site set')
        selected_path=path
        path=hostname+'/index.html';aid=release['asset_ids'][path]
        require(self._readable(entities[aid]), 'Asset is unavailable at this boundary')
        raw=files[f"artifacts/{aid}/{entities[aid]['file']}"]
        require(len(raw)<=1024*1024,'Release preview exceeds size limit')
        html=raw.decode('utf-8')
        if {'portfolio_projection','shared_content'} & records[release['input_id']]['snapshot'].keys():
            from spikes.publication_pages import PublicationPages
            contents={}
            for path,asset_id in release['asset_ids'].items():
                require(self._readable(entities[asset_id]),'Release asset is unavailable at this boundary')
                contents[path]=files[f"artifacts/{asset_id}/{entities[asset_id]['file']}"]
            html=PublicationPages._combined(contents,'candidate',hostname,selected_path)
        require(len(html.encode())<=24*1024*1024,'Exact release preview exceeds output limits')
        return dict(project_id=project_id,site_set_id=site_set_id,release_artifact_id=release_artifact_id,
                    release_id=release['release_id'],hostname=hostname,html=html,assets=release['manifest']['assets'])
