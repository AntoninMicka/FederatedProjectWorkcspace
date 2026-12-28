# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""One user confirmation, native build/approval and durable provider dispatch."""
import json
from spikes.metadata import ValidationError, require, uuid
from spikes.configuration import parse_node, read_config
from spikes.project_publication import identifier,now
from spikes.publication_cloudflare import PublicationDeployment,CloudflareUnknown
from spikes.publication_migration import PublicationMigration
from spikes import publication_release as releases
from spikes.request_ownership import ProjectBusy, bounded_project_requests


class PublicationWorkflow:
    def __init__(self, service):
        self.service = service
        self.cms = service.cms
        self.migration = PublicationMigration(service)

    def _allowed(self, request):
        self.service._admin()
        self.service._authorize(request['project_id'], manage=True)
        uuid(request['operation_id'])

    def _directory(self, op):
        uuid(op)
        root = self.cms._root()/'publication-workflows'
        root.mkdir(mode=0o700, exist_ok=True)
        require(root.resolve() == root and root.stat().st_mode & 0o777 == 0o700,
                'Unsafe publication workflow directory')
        directory = root/op
        directory.mkdir(mode=0o700, exist_ok=True)
        require(directory.resolve() == directory and directory.stat().st_mode & 0o777 == 0o700,
                'Unsafe publication workflow intent')
        return directory

    def _save(self, directory, intent):
        releases.atomic_write(directory/'intent.json', releases.encoded(intent))

    def _source(self):
        raw = releases.read_file(self.cms.config_path, 256*1024) if self.cms.config_path.exists() else None
        return dict(target=self.service._read_target(), binding=self.cms.deployment._binding(),
                    legacy_sha256=releases.digest(raw) if raw is not None else None)

    def _release(self, intent, *, approved=False):
        service = self.service
        service._admin(); service._authorize(intent['request']['project_id'], manage=True)
        state = service._snapshot(intent['request']['project_id'])
        release = state[4].get(intent['release_artifact_id'])
        require(release and release['site_set_id'] == intent['request']['site_set_id'], 'Publication release is unavailable')
        service._current(state, release)
        require(any(v['schema'] == 'fpw-publication-build-v1' and v['id'] in state[5]
                    and v['release_artifact_id'] == release['id'] and v['release_id'] == release['release_id']
                    for v in state[4].values()), 'Publication needs a native build')
        if approved:
            service._release(release['project_id'], release['site_set_id'], release['id'])
        return service._materialize_release(state, release)

    def _status_release(self, intent):
        """Authorize observation of native evidence without using a mutable draft."""
        service=self.service;request=intent['request']
        service._admin();service._authorize(request['project_id'],manage=True)
        service._target(request['project_id'],request['site_set_id'],external=True)
        state=service._snapshot(request['project_id']);records,trusted,entities=state[4],state[5],state[3]
        release=records.get(intent['release_artifact_id'])
        require(release and release['schema']=='fpw-publication-release-v1'
                and release['project_id']==request['project_id'] and release['site_set_id']==request['site_set_id']
                and release['release_id']==intent['provider']['plan']['release_sha256'],
                'Native publication release is unavailable for observation')
        require(service._readable(entities[release['id']]) and
                any(v['schema']=='fpw-publication-build-v1' and v['id'] in trusted
                    and v['release_artifact_id']==release['id'] and v['release_id']==release['release_id']
                    for v in records.values()),'Publication needs a native build')
        # Status sends only the pinned identity to the existing reconciliation
        # code. It never renders, materializes assets or grants a new dispatch.
        return release['release_id'],release['manifest']['hostnames'],None

    def _provider(self, intent, *, approved=False, observing=False):
        def context():
            self.service._admin(); self.service._authorize(intent['request']['project_id'], manage=True)
            if approved:
                self._release(intent, approved=True)
            return dict(project_id=intent['request']['project_id'], site_set_id=intent['request']['site_set_id'],
                        release_artifact_id=intent['release_artifact_id'], actor_id=intent['actor_id'],
                        workflow_id=intent['request']['operation_id'])
        return PublicationDeployment(self.cms.state_dir, lambda:self._status_release(intent) if observing else self._release(intent, approved=approved),
            self.cms.deployment.transport, checkpoint=self.service.checkpoint, plan_context=context)

    def _unfinished(self, request):
        require(set(request) == {'project_id','site_set_id'}, 'Invalid publication pending scope')
        self.service._admin(); self.service._authorize(request['project_id'],manage=True)
        root=self.cms._root()/'publication-workflows'
        if root.exists():
            require(root.resolve()==root, 'Unsafe publication workflow directory')
            for path in sorted(root.glob('*/intent.json')):
                intent=json.loads(releases.read_file(path))
                if intent.get('confirmed') and not intent.get('receipt') and not intent.get('abandoned') and all(
                        intent['request'][k]==request[k] for k in ('project_id','site_set_id')) and not (
                        self.cms.deployment.cancelled(intent['request']['operation_id'])):
                    require(intent['actor_id']==self.service.user_id, 'Another administrator has an unfinished publication')
                    return dict(attempt=dict(**request,operation_id=intent['request']['operation_id'],
                        preview_sha256=intent['preview']['preview_sha256'],approved=True))
        return dict(attempt=None)

    def pending(self, request):
        """The confirmed attempt, or else a preparation whose answer was lost."""
        found=self._unfinished(request)
        return dict(found,preparation=None if found['attempt'] else self._preparation(request))

    def _preparation(self, request):
        """Newest unconfirmed preparation that still matches the project.

        Finding it grants nothing: the caller repeats the stored request to get
        the same preview and the user must still confirm that exact plan.
        """
        root=self.cms._root()/'publication-workflows'
        if not root.exists():return None
        head=self.service._snapshot(request['project_id'])[1]
        for path in sorted(root.glob('*/intent.json'),key=lambda item:item.stat().st_mtime_ns,reverse=True):
            intent=json.loads(releases.read_file(path))
            if intent['actor_id']!=self.service.user_id or not all(
                    intent['request'][k]==request[k] for k in ('project_id','site_set_id')):continue
            if any(intent.get(k) for k in ('confirmed','receipt','abandoned')) or self.cms.deployment.cancelled(
                    intent['request']['operation_id']):return None
            preview=intent.get('preview')
            try:current=(preview or intent['request'])['expected_head']==head and self._source()==intent['source']
            except (OSError,ValueError):current=False
            if not current:return None
            return dict(request=intent['request'],state='awaiting-confirmation' if preview else 'preparing',
                        preview_sha256=preview['preview_sha256'] if preview else None)
        return None

    def _baseline(self, binding, provider):
        tag=provider.get('release_sha256')
        if not tag:
            require(not provider.get('version_id'), 'Published content cannot be identified safely')
            return None
        root=self.cms._root()/'publication-releases'
        try:
            return releases.verify(root/tag,tag).release_id
        except FileNotFoundError:
            pass
        # PoC tags identified a preview rather than an immutable materialized release.
        # Match exact live bytes on domains demonstrably assigned to this Worker.
        transport=self.cms.deployment.transport;secret=self.cms.deployment._credential(binding)
        domains=transport._request('GET','/accounts/'+binding['account_id']+'/workers/domains',secret)
        require(isinstance(domains,list), 'Published legacy domains cannot be verified')
        hosts={d['hostname'] for d in domains if d.get('service')==binding['worker_name'] and d.get('enabled',True)}
        observed={}
        candidates=sorted(root.glob('*/release.json')) if root.exists() else []
        require(len(candidates)<=1000, 'Legacy release inventory is too large')
        for path in candidates:
            old=releases.verify(path.parent,path.parent.name)
            if not set(old.manifest['hostnames'])<=hosts:continue
            matched=True
            for name,raw in old.contents:
                host,relative=name.split('/',1)
                if name not in observed:observed[name]=transport.published_asset(host,'/'+relative)
                if observed[name]!=raw:matched=False;break
            if matched:
                current=transport.status(binding,secret)
                require(all(current.get(k)==provider.get(k) for k in ('version_id','deployment_id','release_sha256')),
                        'Published baseline changed during preparation')
                return old.release_id
        require(False, 'Published legacy bytes do not match an available immutable release')

    def prepare(self, request):
        require(set(request) in ({'project_id','site_set_id','operation_id','expected_head','hostname'},{'project_id','site_set_id','operation_id','expected_head','hostnames'}),
                'Invalid publication preparation')
        self._allowed(request)
        with self.migration._lock():
            directory = self._directory(request['operation_id']); path = directory/'intent.json'
            if path.exists():
                intent = json.loads(releases.read_file(path))
                require(intent['request'] == request and intent['actor_id'] == self.service.user_id,
                        'Publication operation belongs to another request')
                if 'preview' in intent: return intent['preview']
            else:
                pending=self._unfinished({k:request[k] for k in ('project_id','site_set_id')})
                require(not pending['attempt'], 'Resume the unfinished publication before starting another')
                require(self.service._snapshot(request['project_id'])[1] == request['expected_head'],
                        'Project changed before publication')
                binding=self.cms.deployment._binding()
                provider=self.cms.deployment.transport.status(binding,self.cms.deployment._credential(binding))
                require(provider.get('exists') and not provider.get('drifted'), 'Worker is missing or traffic is split')
                baseline=self._baseline(binding,provider)
                scope=dict(baseline_release_id=baseline,**({'hostnames':request['hostnames']} if 'hostnames' in request else {'hostname':request['hostname']}))
                state,_,_,input_digest,_=self.service._inputs(request['project_id'],request['site_set_id'],scope)
                intent = dict(request=request, actor_id=self.service.user_id, source=self._source(),
                    baseline_provider_tag=provider.get('release_sha256'),
                    generate=dict(project_id=request['project_id'],site_set_id=request['site_set_id'],
                        operation_id=identifier(request['operation_id'],'build'),expected_head=state[1],
                        input_digest=input_digest,publication_scope=scope,approved=True))
                target = intent['source']['target']
                require(not target or (target['project_id'],target['site_set_id']) ==
                        (request['project_id'],request['site_set_id']), 'Another project owns this publication target')
                self._save(directory, intent)
            result = self.service.generate(intent['generate'])
            release = next(r for r in result['records'] if r['schema'] == 'fpw-publication-release-v1')
            intent['release_artifact_id'] = release['id']
            hosts = release['manifest']['hostnames']
            if intent['source']['legacy_sha256'] and not (intent['source']['target'] or {}).get('mode') == 'project':
                legacy = json.loads(releases.read_file(self.cms.config_path,256*1024))
                require({s['hostname'] for s in legacy['sites']} <= set(hosts),
                        'Publication would remove existing portal domains')
            provider = self._provider(intent).preview({})
            require(provider['current'].get('provider_release_sha256')==intent.get('baseline_provider_tag',intent['generate'].get('publication_scope',{}).get('baseline_release_id')), 'Published baseline changed during preparation')
            intent['provider'] = provider
            built_input=next(r for r in result['records'] if r['schema']=='fpw-publication-input-v1')
            selected=built_input['snapshot']['publication_scope'].get('hostnames',request.get('hostnames',[request.get('hostname')]))
            plan = dict(project_id=request['project_id'],site_set_id=request['site_set_id'],
                operation_id=request['operation_id'],release_artifact_id=release['id'],release_id=release['release_id'],
                hostname=request.get('hostname'),selected_hostnames=sorted(selected),hostnames=hosts,files=len([a for a in release['manifest']['assets'] if a['path'].split('/')[0] in selected]),worker_name=provider['plan']['worker_name'],
                account_id=provider['plan']['account_id'],source=intent['source'],
                activate_project=(intent['source']['target'] or {}).get('mode') != 'project',
                provider_preview_sha256=provider['preview_sha256'],dns='unchanged')
            digest = releases.digest(releases.encoded(plan))
            intent['preview'] = dict(plan=plan,preview_sha256=digest,expected_head=result['commit_id'])
            self._save(directory, intent)
            return intent['preview']

    def _activate(self, directory, intent):
        request = intent['request']; service = self.service
        with self.cms.deployment._writer(), self.cms._writer():
            current = service._read_target()
            if 'target' in intent and current == intent['target']: return
            require(self._source() == intent['source'], 'Publication target or legacy configuration changed')
            require(not self.cms.deployment._has_pending(), 'Resolve an unfinished external operation first')
            # Back up before the single authority transition; SQLite backups use its online API.
            self.migration._pending()
            self.migration._backup(directory,dict(source_sha256=releases.digest(releases.encoded(intent['source']))))
            previous = current or {}
            node = parse_node(read_config(service.node),location=service.node)
            target = dict(schema='fpw-publication-project-target-v1',project_id=request['project_id'],
                site_set_id=request['site_set_id'],allowed_hostnames=intent['preview']['plan']['hostnames'],
                deployer_node_id=node['id'],binding_sha256=releases.digest(releases.encoded(intent['source']['binding'])),
                revision=previous.get('revision',0)+1,mode='project',publication_operation_id=request['operation_id'])
            # Intent precedes SQLite: replay recognizes the exact marker after a crash.
            intent['target'] = target; self._save(directory,intent)
            service.checkpoint('publication-workflow-before-activation')
            self.cms.deployment._put_project_target(target)
            service.checkpoint('publication-workflow-activated')

    def status(self, request):
        require(set(request) == {'project_id','site_set_id','operation_id','preview_sha256','approved'}
                and request['approved'] is True, 'Invalid publication status')
        self._allowed(request)
        directory = self._directory(request['operation_id'])
        # The intent is replaced atomically, so reading it needs no lock: status
        # must stay available while a confirmation waits for the provider.
        intent = json.loads(releases.read_file(directory/'intent.json'))
        require(intent['actor_id'] == self.service.user_id and
                all(intent['request'][k] == request[k] for k in ('project_id','site_set_id','operation_id'))
                and intent['preview']['preview_sha256'] == request['preview_sha256'], 'Publication status scope changed')
        if intent.get('receipt'): return intent['receipt']
        provider = self._provider(intent,observing=True)
        state, receipt = self._recorded(provider, request['operation_id'])
        if state in {'dispatching','unknown'} and self._writer_free(provider):
            provider.status()  # Read-only reconciliation; never redispatch an unknown mutation.
            state, receipt = self._recorded(provider, request['operation_id'])
        if state in {'completed','closed-unverified'}:
            self._record(directory, receipt=receipt)
            return receipt
        return dict(state=state,operation_id=request['operation_id'])

    @staticmethod
    def _recorded(provider, operation_id):
        """Last durable phase of one operation, without any wait for its owner."""
        with provider._database() as db:
            row = db.execute('SELECT state,receipt_json FROM operations WHERE operation_id=?',
                             (operation_id,)).fetchone()
        if row: return row[0], json.loads(row[1]) if row[1] else None
        return 'abandoned' if provider.cancelled(operation_id) else 'prepared', None

    @staticmethod
    def _writer_free(provider):
        """A busy writer is a running dispatch; it records its own outcome."""
        try:
            with bounded_project_requests(), provider._writer(): return True
        except ProjectBusy: return False

    def _record(self, directory, **fields):
        """Copy an outcome already durable in SQLite into the intent if it is free.

        Losing this copy is harmless: every reader consults the operation row.
        """
        try:
            with bounded_project_requests(), self.migration._lock():
                intent = json.loads(releases.read_file(directory/'intent.json'))
                intent.update(fields); self._save(directory,intent)
        except ProjectBusy: pass

    def _not_cancelled(self, directory, intent):
        if self.cms.deployment.cancelled(intent['request']['operation_id']):
            intent['abandoned']=True; self._save(directory,intent)
        require(not intent.get('abandoned'), 'Publication was cancelled before dispatch')

    def close_preview(self,request):
        return self._close_unknown(request,confirm=False)

    def close_confirm(self,request):
        return self._close_unknown(request,confirm=True)

    def _close_unknown(self,request,*,confirm):
        scope={'project_id','site_set_id','operation_id','preview_sha256','approved'}
        require(set(request)==scope|({'resolution_sha256','acknowledge_unknown'} if confirm else set())
                and request['approved'] is True and (not confirm or request['acknowledge_unknown'] is True),
                'Explicit acknowledgement is required to close an unknown publication')
        self._allowed(request)
        with self.migration._lock():
            directory=self._directory(request['operation_id'])
            intent=json.loads(releases.read_file(directory/'intent.json'))
            require(intent['actor_id']==self.service.user_id and
                    all(intent['request'][k]==request[k] for k in ('project_id','site_set_id','operation_id'))
                    and intent['preview']['preview_sha256']==request['preview_sha256'],
                    'Publication resolution scope changed')
            provider=self._provider(intent,observing=True)
            with provider._writer(),provider._database() as db:
                row=db.execute('SELECT request_json,state,receipt_json FROM operations WHERE operation_id=?',
                               (request['operation_id'],)).fetchone()
                require(row is not None,'Publication operation is unavailable')
                original=json.loads(row[0]);context=original['plan'].get('context',{})
                require(all(context.get(k)==v for k,v in dict(project_id=request['project_id'],
                    site_set_id=request['site_set_id'],release_artifact_id=intent['release_artifact_id'],
                    actor_id=intent['actor_id'],workflow_id=request['operation_id']).items()) and
                    original['release_sha256']==intent['provider']['plan']['release_sha256'],
                    'Publication resolution scope changed')
                if row[1] in {'completed','closed-unverified'}:
                    receipt=json.loads(row[2])
                    if confirm and row[1]=='closed-unverified':
                        require(receipt['resolution_sha256']==request['resolution_sha256'],'Publication resolution changed')
                else:
                    require(row[1]=='unknown','Only an unknown finished request can be closed manually')
                    self._status_release(intent)
                    binding=provider._binding()
                    observed=provider.transport.status(binding,provider._credential(binding))
                    require(observed.get('exists') and observed.get('version_id') and not observed.get('drifted'),
                            'A stable provider observation is required for manual closure')
                    if observed.get('release_sha256')==original['release_sha256']:
                        provider._reconcile(observed)
                        receipt=json.loads(db.execute('SELECT receipt_json FROM operations WHERE operation_id=?',
                                                      (request['operation_id'],)).fetchone()[0])
                    else:
                        plan=dict(operation_id=request['operation_id'],project_id=request['project_id'],
                            site_set_id=request['site_set_id'],actor_id=self.service.user_id,
                            original_request_sha256=releases.digest(row[0].encode()),
                            target_sha256=releases.digest(releases.encoded(self.service._target(request['project_id'],request['site_set_id'],external=True))),
                            binding_sha256=releases.digest(releases.encoded(binding)),
                            expected_release_sha256=original['release_sha256'],
                            observed_provider={k:observed.get(k) for k in ('version_id','deployment_id','release_sha256')})
                        digest=releases.digest(releases.encoded(plan))
                        if not confirm:return dict(state='unknown',resolution_sha256=digest,plan=plan)
                        require(request['resolution_sha256']==digest,'Provider changed during manual resolution; review again')
                        receipt=dict(state='closed-unverified',operation_id=request['operation_id'],outcome='unknown',
                            previous_state='unknown',closed_by=self.service.user_id,closed_at=now(),
                            resolution_sha256=digest,plan=plan,redispatched=False,operation_effect_proven=False)
                        changed=db.execute("UPDATE operations SET state='closed-unverified',receipt_json=? "
                            "WHERE operation_id=? AND state='unknown'",(json.dumps(receipt,sort_keys=True),request['operation_id']))
                        require(changed.rowcount==1,'Publication state changed during manual resolution');db.commit()
                        self.service.checkpoint('publication-unknown-closed')
            intent['receipt']=receipt;self._save(directory,intent)
            return receipt

    def cancel(self, request):
        require(set(request)=={'project_id','site_set_id','operation_id','preview_sha256','approved'}
                and request['approved'] is True, 'Invalid publication cancellation')
        self._allowed(request)
        directory=self._directory(request['operation_id'])
        intent=json.loads(releases.read_file(directory/'intent.json'))
        require(intent['actor_id']==self.service.user_id and all(intent['request'][k]==request[k]
            for k in ('project_id','site_set_id','operation_id')) and
            intent['preview']['preview_sha256']==request['preview_sha256'], 'Publication cancellation scope changed')
        require(not intent.get('receipt'), 'Completed publication cannot be cancelled')
        # The decision is one SQLite transition against the dispatch claim. A
        # confirmation waiting for the provider therefore cannot delay it.
        self._provider(intent).request_cancel(request['operation_id'],self.service.user_id)
        self.service.checkpoint('publication-cancel-recorded')
        self._record(directory,abandoned=True)
        return dict(state='abandoned',dispatched=False,local_approval_and_authority='preserved')

    def confirm(self, request):
        require(set(request) == {'project_id','site_set_id','operation_id','preview_sha256','approved'}
                and request['approved'] is True, 'Publication needs one exact confirmation')
        self._allowed(request)
        with self.migration._lock():
            directory = self._directory(request['operation_id'])
            intent = json.loads(releases.read_file(directory/'intent.json'))
            require(intent['actor_id'] == self.service.user_id and
                    all(intent['request'][k] == request[k] for k in ('project_id','site_set_id','operation_id')),
                    'Publication confirmation scope changed')
            require(intent.get('preview',{}).get('preview_sha256') == request['preview_sha256'], 'Publication confirmation changed')
            if intent.get('receipt'): return intent['receipt']
            self._not_cancelled(directory,intent)
            require('publication_scope' in intent['generate'], 'Legacy publication preparation must be renewed')
            if not intent.get('confirmed'):
                require(self._source() == intent['source'], 'Publication target changed; prepare again')
                require(self._provider(intent).preview({})['preview_sha256'] == intent['provider']['preview_sha256'],
                        'Cloudflare changed; prepare publication again')
                self._not_cancelled(directory,intent)
                intent['confirmed'] = True; self._save(directory,intent)
            self._release(intent)
            if 'approval' not in intent:
                state = self.service._snapshot(request['project_id']); release = state[4][intent['release_artifact_id']]
                intent['approval'] = dict(project_id=request['project_id'],site_set_id=request['site_set_id'],
                    operation_id=identifier(request['operation_id'],'approval'),expected_head=state[1],
                    release_artifact_id=release['id'],release_id=release['release_id'],approved=True)
                self._save(directory,intent)
            self.service.approve(intent['approval'])
            self.service.checkpoint('publication-workflow-approved')
            self._not_cancelled(directory,intent)
            self._activate(directory,intent)
            try:
                result = self._provider(intent,approved=True).deploy(dict(operation_id=request['operation_id'],
                    preview_sha256=intent['provider']['preview_sha256'],approved=True))
            except ValidationError:
                self._not_cancelled(directory,intent)
                raise
            intent['receipt'] = result; self._save(directory,intent)
            return result


def publication_error(error):
    from spikes.publication_analytics import AnalyticsConnectionError
    if isinstance(error,AnalyticsConnectionError):
        return dict(diagnostic='analytics-connection-unavailable',error='Připojení měření se neuložilo. Ověřte D1 database ID, schéma návštěvnosti a oprávnění tokenu D1 Read.')
    messages={
        'Publication cleanup needs the live release identity':('cleanup-live-unknown','Nelze ověřit, které vydání je na webu. Nic nebylo odstraněno; ověřte připojení Cloudflare.'),
        'Publication cleanup preview changed; review it again':('cleanup-stale','Seznam vydání se mezitím změnil. Nic nebylo odstraněno; zkontrolujte jej znovu.'),
        'Publication was cancelled before dispatch':('publication-cancelled','Publikování bylo zrušeno před odesláním. Web se nezměnil.'),
        'Page address collides with another page or root presentation':('page-address-collision','Adresu už používá jiná stránka nebo úvodní prezentace domény. Zvolte jinou cestu nebo doménu.'),
        'Duplicate page address':('page-address-duplicate','Stejná adresa je uvedená vícekrát. Hlavní adresu neopakujte mezi přesměrováními.'),
        'Invalid page address hostname':('page-hostname-invalid','Zadejte platnou doménu malými písmeny, bez https://, portu a cesty.'),
        'Page paths must use lowercase segments and a trailing slash':('page-path-invalid','Cestu pište malými písmeny, číslicemi a pomlčkami, například /dashboard/ nebo /dum/panely/.'),
        'Reserved page path':('page-path-reserved','Tato cesta je vyhrazená pro soubory webu. Zvolte jiný název stránky.'),
        'A nested page needs a domain root presentation or root alias':('page-root-missing','Doména potřebuje úvodní stránku nebo přesměrování kořenové adresy /. Nejprve je doplňte.'),
        'A moved page still needs its previous host declared as an alias':('page-old-host-missing','Původní publikovaná doména musí zůstat deklarovaná. Zachovejte ji jako přesměrování nebo úvodní stránku.'),
        'Page project changed':('draft-changed','Projekt se od načtení změnil. Uchovejte rozepsaný text a znovu načtěte stránky.'),
        'Page move preview changed':('page-move-stale','Náhled přesunu se změnil. Znovu zkontrolujte adresy a potvrďte aktuální návrh.'),
        'Page routing changed after generation':('draft-changed','Adresy stránek se od přípravy změnily. Připravte nové vydání.'),
        'Prepared page routing renderer changed':('preparation-outdated','Příprava stránek se změnila. Vytvořte nový náhled.'),
        'Use the confirmed page move to change an existing address':('page-move-required','Adresu uložené stránky změňte přes Přesunout stránku a spravovat další adresy.'),
        'Project changed before publication':('draft-changed','Projekt se od načtení editoru změnil. Znovu načtěte webový celek a připravte publikování znovu. Rozpracované změny nejprve uchovejte.'),
        'Publish the shared library before pages that depend on it':('shared-library-unpublished','Nejprve publikujte sdílenou knihovnu. Vybraná stránka odkazuje na dosud nevydané společné prvky.'),
        'Legacy publication preparation must be renewed':('preparation-outdated','Příprava vznikla pro starý společný postup. Spusťte Publikovat znovu pro vybranou doménu.'),
        'Published content cannot be identified safely':('baseline-unidentified','Živou verzi webu nelze spolehlivě určit. Publikování neproběhlo.'),
        'Published legacy bytes do not match an available immutable release':('legacy-baseline-unavailable','Živé weby se liší od uloženého vydání. Jejich obsah nebyl přepsán.'),
        'Published legacy domains cannot be verified':('legacy-domains-unavailable','Nelze ověřit domény původního portálu. Ověřte připojení Cloudflare.'),
        'Published baseline changed during preparation':('baseline-changed','Živý web se během přípravy změnil. Připravte publikování znovu.'),
        'Publication target changed; prepare again':('target-changed','Změnilo se připojení portálu. Připravte publikování znovu.'),
        'Cloudflare changed; prepare publication again':('provider-changed','Živá verze Cloudflare se změnila. Připravte publikování znovu.'),
        'Publication preview is stale':('draft-changed','Obsah projektu se změnil. Uložte jej a připravte nový náhled.'),
        'Publication configuration changed after generation':('draft-changed','Obsah projektu se změnil. Zrušte neodeslané publikování a připravte nové.'),
        'Editorial pages, images or list rules changed after generation':('draft-changed','Redakční obsah se od přípravy změnil. Obnovte stav původního publikování; nové vydání připravte až po jeho uzavření.'),
        'Shared library changed after generation':('draft-changed','Sdílený obsah se od přípravy změnil. Obnovte stav původního publikování; nové vydání připravte až po jeho uzavření.'),
        'Resume the unfinished publication before starting another':('publication-pending','Předchozí publikování ještě není uzavřené. Použijte znovu Publikovat pro ověření jeho stavu.'),
        'Publication confirmation scope changed':('scope-changed','Potvrzení patří jinému projektu nebo webu. Publikování nebylo spuštěno.'),
        'Invalid publication pending scope':('client-outdated','Editor používá starší publikační rozhraní. Znovu otevřete aplikaci.'),
        'Provider changed during manual resolution; review again':('resolution-stale','Stav Cloudflare se změnil. Znovu zkontrolujte uzavření původního pokusu.'),
        'A stable provider observation is required for manual closure':('resolution-unavailable','Stav Cloudflare nyní nelze spolehlivě ověřit. Pokus zůstává otevřený.'),
    }
    code,message=messages.get(str(error),('publication-invalid','Publikační operaci nelze dokončit. Uložený projekt zůstal zachovaný; obnovte stav publikování.'))
    if isinstance(error,CloudflareUnknown):
        code,message='publication-outcome-unknown','Výsledek nasazení zatím není ověřený. Obnovte stav publikování; aplikace jej automaticky neodešle znovu.'
    if isinstance(error,FileNotFoundError):
        code,message='publication-state-missing','Chybí uložený podklad publikování. Projekt nebyl odstraněn; obnovte stav publikování.'
    return dict(error=message,diagnostic=code)
