# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Explicit, recoverable legacy-to-project migration. Import never switches authority."""
from contextlib import contextmanager
import fcntl
import json
import mimetypes
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import tempfile

from spikes.metadata import require, uuid
from spikes.publication_cms import _atomic_write
from spikes.project_publication import identifier
from spikes import publication_release as releases
from spikes.publication_schema import schema
from spikes.request_ownership import bounded_flock


class PublicationMigration:
    def __init__(self, service, *, reference_output=None):
        self.service=service;self.cms=service.cms
        self.reference_output=Path(reference_output).absolute() if reference_output else None

    @contextmanager
    def _lock(self):
        path=self.cms._root()/'publication-migration.lock'
        fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            info=os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid() and info.st_nlink==1 and not info.st_mode&0o077,
                    'Unsafe migration lock')
            bounded_flock(fd,fcntl.LOCK_EX,resource='publication migration');yield
        finally: fcntl.flock(fd,fcntl.LOCK_UN);os.close(fd)

    def _allowed(self,pid):
        self.service._admin();self.service._authorize(pid,manage=True)

    def _pending(self):
        for name in ('publication-cms-operations.sqlite','publication-deployments.sqlite'):
            path=self.cms._root()/name
            if not path.exists():continue
            with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
                rows=db.execute("SELECT state FROM operations WHERE state NOT IN ('completed','abandoned','failed','closed-unverified')").fetchall()
            require(not rows,'Finish or reconcile legacy publication operations before migration')

    def _source(self):
        self._pending();_,_,root,version,runtime=self.cms._enabled_module()
        require(self.cms.config_path.is_file(),'No saved legacy publication configuration is available')
        raw=releases.read_file(self.cms.config_path,256*1024)
        config=self.cms._config(root)
        registry=releases.read_file(root/'data/registry.json',1024*1024)
        template=releases.read_file(root/'templates/site.html',1024*1024)
        parsed=json.loads(registry)
        require(not parsed.get('experiments'),
                'Legacy registry entries require individual native public approval; automatic migration is blocked')
        modes={name:stat.S_IMODE((self.cms._root()/name).stat().st_mode) for name in
               ('publication-sites.json','publication-cms-binding.json','publication-deployment-binding.json')
               if (self.cms._root()/name).exists()}
        signature=dict(config_sha256=releases.digest(raw),registry_sha256=releases.digest(registry),
                       template_sha256=releases.digest(template),module_version=version,runtime_revision=runtime,modes=modes)
        return dict(signature=signature,source_sha256=releases.digest(releases.encoded(signature)),config=config,
                    registry=registry.decode('utf-8'),template=template.decode('utf-8'))

    def preview(self,request):
        require(set(request)=={'project_id','site_set_id','expected_head'},'Invalid migration preview')
        self._allowed(request['project_id']);uuid(request['site_set_id'])
        state=self.service._snapshot(request['project_id'])
        require(state[1]==request['expected_head'],'Migration target project changed')
        source=self._source();_,_,root,version,runtime=self.cms._enabled_module()
        legacy,_=self.cms._inputs(root,source['config'],version,runtime,
            registry=source['registry'].encode(),template=source['template'].encode())
        project=dict(legacy,catalog_projection=[])
        hosts=sorted(s['hostname'] for s in source['config']['sites'])
        with tempfile.TemporaryDirectory(prefix='publication-migration-preview-',dir=self.cms._root()) as t:
            before,after=Path(t)/'before',Path(t)/'after'
            self.cms._run(root,releases.encoded(source['config']),before,inputs=legacy)
            self.cms._run(root,releases.encoded(source['config']),after,inputs=project)
            old=releases.files(self.reference_output if self.reference_output else before,hosts)
            new=releases.files(after,hosts)
        hashes=lambda values:[dict(path=p,size=len(b),sha256=releases.digest(b),content_type=mimetypes.guess_type(p)[0] or 'application/octet-stream') for p,b in sorted(values.items())]
        plan=dict(schema='fpw-publication-migration-plan-v1',**request,source=source['signature'],
                  source_sha256=source['source_sha256'],reference='explicit-local-build' if self.reference_output else 'legacy-render',
                  before=hashes(old),after=hashes(new),byte_identical=old==new,
                  effects=['backup-node-local-state','native-project-import'],deployment='not-authorized',cutover='not-authorized')
        return dict(plan=plan,migration_sha256=releases.digest(releases.encoded(plan)))

    def _directory(self,op):
        uuid(op);parent=self.cms._root()/'publication-migrations';parent.mkdir(mode=0o700,exist_ok=True)
        require(parent.absolute()==parent.resolve() and stat.S_IMODE(parent.stat().st_mode)==0o700,'Unsafe migration journal directory')
        path=parent/op;path.mkdir(mode=0o700,exist_ok=True)
        require(path.resolve()==path and stat.S_IMODE(path.stat().st_mode)==0o700,'Unsafe migration intent directory')
        return path

    def _load(self,op):
        directory=self._directory(op)
        require((directory/'intent.json').exists(),'Publication migration intent is unavailable')
        return directory,json.loads(releases.read_file(directory/'intent.json',4*1024*1024))

    def _save(self,directory,value): _atomic_write(directory/'intent.json',releases.encoded(value))

    def _backup(self,directory,source):
        backup=directory/'backup';backup.mkdir(mode=0o700,exist_ok=True)
        manifest_path=backup/'manifest.json'
        if manifest_path.exists():
            manifest=json.loads(releases.read_file(manifest_path))
            require(manifest['source_sha256']==source['source_sha256'],'Migration backup belongs to another source')
            for item in manifest['files']:
                p=backup/item['name']
                require(releases.digest(releases.read_file(p,64*1024*1024))==item['sha256']
                        and stat.S_IMODE(p.stat().st_mode)==item['mode'],'Migration backup changed')
            return
        manifest=dict(source_sha256=source['source_sha256'],files=[])
        for name in ('publication-sites.json','publication-cms-binding.json','publication-deployment-binding.json',
                     'publication-cms-operations.sqlite','publication-deployments.sqlite'):
            original=self.cms._root()/name
            if not original.exists():continue
            require(original.resolve()==original and original.is_file(),'Unsafe migration backup source')
            target=backup/name
            if name.endswith('.sqlite'):
                fd=os.open(target,os.O_CREAT|os.O_TRUNC|os.O_WRONLY|os.O_NOFOLLOW,0o600);os.close(fd)
                with sqlite3.connect(original.as_uri()+'?mode=ro',uri=True) as a,sqlite3.connect(target) as b:a.backup(b)
            else:shutil.copy2(original,target)
            mode=stat.S_IMODE(original.stat().st_mode);target.chmod(mode)
            fd=os.open(target,os.O_RDONLY|os.O_NOFOLLOW)
            try:os.fsync(fd)
            finally:os.close(fd)
            manifest['files'].append(dict(name=name,mode=mode,sha256=releases.digest(releases.read_file(target,64*1024*1024))))
        _atomic_write(manifest_path,releases.encoded(manifest))

    def import_config(self,request):
        require(set(request)=={'project_id','site_set_id','expected_head','operation_id','migration_sha256','confirmed'}
                and request['confirmed'] is True,'Migration import needs its exact confirmed preview')
        self._allowed(request['project_id'])
        with self._lock():
            directory=self._directory(request['operation_id']);path=directory/'intent.json'
            if path.exists():
                intent=json.loads(releases.read_file(path,4*1024*1024))
                require(intent['request']==request and intent['actor']==self.service.user_id,'Migration operation belongs to another request')
                if 'receipt' in intent:return intent['receipt']
            else:
                preview=self.preview({k:request[k] for k in ('project_id','site_set_id','expected_head')})
                require(preview['migration_sha256']==request['migration_sha256'] and preview['plan']['byte_identical'],
                        'Migration preview is stale or generated content differs')
                require(request['site_set_id'] not in self.service._snapshot(request['project_id'])[4],
                        'Migration must not overwrite an existing site set')
                intent=dict(schema='fpw-publication-migration-intent-v1',request=request,actor=self.service.user_id,
                            source=self._source(),plan=preview['plan'],steps={})
                self._save(directory,intent);self.service.checkpoint('migration-prepared')
            require(self._source()['source_sha256']==intent['source']['source_sha256'],'Legacy source changed during migration')
            self._backup(directory,intent['source']);self.service.checkpoint('migration-backed-up')
            steps=intent['steps']
            if 'save_request' not in steps:
                steps['save_request']=dict(project_id=request['project_id'],site_set_id=request['site_set_id'],
                    expected_head=request['expected_head'],operation_id=identifier(request['operation_id'],'site'),
                    title='Proof of Idea',config=intent['source']['config'],catalog=[]);self._save(directory,intent)
            saved=self.service.save(steps['save_request']);self.service.checkpoint('migration-site-saved')
            if 'origin_request' not in steps:
                steps['origin_request']=dict(project_id=request['project_id'],expected_head=saved['commit_id'],
                    operation_id=identifier(request['operation_id'],'origin'),migration_sha256=request['migration_sha256']);self._save(directory,intent)
            origin_request=steps['origin_request'];origin=self.service._replay('migrate-origin',origin_request)
            if not origin:
                state,site=self.service._site(request['project_id'],request['site_set_id'])
                value=dict(site,origin=dict(kind='legacy-node-import',migration_id=request['operation_id'],
                    source=intent['source']['signature'],legacy_release='historical-observation-not-a-new-deployment'))
                changes=self.service._record_changes(value,title=value['title'])
                changes[f"artifacts/{value['id']}/metadata.json"]=state[2][f"artifacts/{value['id']}/metadata.json"]
                origin=self.service._write('migrate-origin',origin_request,changes)
            self.service.checkpoint('migration-origin-saved')
            if 'generate_request' not in steps:
                preview=self.service.preview(request['project_id'],request['site_set_id'],intent['source']['config']['sites'][0]['hostname'])
                steps['generate_request']=dict(project_id=request['project_id'],site_set_id=request['site_set_id'],
                    expected_head=preview['expected_head'],operation_id=identifier(request['operation_id'],'release'),
                    input_digest=preview['input_digest'],approved=True);self._save(directory,intent)
            generated=self.service.generate(steps['generate_request'])
            release=next(v for v in generated['records'] if v['schema']==schema('release'))
            require(release['manifest']['assets']==intent['plan']['after'],'Migrated release content differs from preview')
            receipt=dict(project_id=request['project_id'],site_set_id=request['site_set_id'],operation_id=request['operation_id'],
                commit_id=generated['commit_id'],release_artifact_id=release['id'],release_id=release['release_id'],
                byte_identical=True,authority='legacy',approved=False,deployment='not-performed',backup=str(directory/'backup'))
            intent['receipt']=receipt;self._save(directory,intent);return receipt

    def cutover_preview(self,request):
        require(set(request)=={'project_id','site_set_id','migration_operation_id'},'Invalid cutover preview')
        self._allowed(request['project_id']);_,intent=self._load(request['migration_operation_id'])
        receipt=intent.get('receipt');require(receipt and receipt['project_id']==request['project_id']
            and receipt['site_set_id']==request['site_set_id'],'Migration is not complete for this project')
        source=self._source();require(source['source_sha256']==intent['source']['source_sha256'],'Legacy data changed after import')
        self._backup(self._directory(request['migration_operation_id']),intent['source'])
        state,site=self.service._site(request['project_id'],request['site_set_id']);release=state[4][receipt['release_artifact_id']]
        self.service._current(state,release)
        require(any(r['id']==receipt['release_artifact_id'] and r['approved'] for r in self.service.status(request['project_id'])['releases']),
                'Approve the exact migrated release before switching authority')
        binding=self.cms.deployment._binding()
        target=self.service._read_target()
        plan=dict(schema='fpw-publication-cutover-v1',**request,project_head=state[1],source_sha256=source['source_sha256'],
            release_id=release['release_id'],release_artifact_id=release['id'],hostnames=release['manifest']['hostnames'],
            binding_sha256=releases.digest(releases.encoded(binding)),previous_target=target,
            changes='single-local-content-writer',deployment='not-authorized')
        return dict(plan=plan,cutover_sha256=releases.digest(releases.encoded(plan)))

    def cutover(self,request):
        require(set(request)=={'project_id','site_set_id','migration_operation_id','cutover_sha256','confirmed'}
                and request['confirmed'] is True,'Cutover requires separate exact confirmation')
        self._allowed(request['project_id'])
        with self._lock(),self.cms.deployment._writer(),self.cms._writer():
            directory,intent=self._load(request['migration_operation_id'])
            require(intent['request']['project_id']==request['project_id'] and intent['request']['site_set_id']==request['site_set_id'],
                    'Cutover project scope differs')
            if intent.get('cutover_receipt'):
                require(intent['cutover_request']==request,'Cutover request changed');return intent['cutover_receipt']
            existing=self.service._read_target()
            if existing is not None:
                if existing.get('migration_id')==request['migration_operation_id'] and existing.get('cutover_sha256')==request['cutover_sha256']:
                    require(existing['mode']=='project','Cutover has already been rolled back')
                    result=dict(mode='project',project_id=request['project_id'],site_set_id=request['site_set_id'],deployment='not-performed')
                    intent.update(cutover_request=request,cutover_receipt=result);self._save(directory,intent);return result
            preview=self.cutover_preview({k:request[k] for k in ('project_id','site_set_id','migration_operation_id')})
            require(preview['cutover_sha256']==request['cutover_sha256'],'Cutover preview is stale')
            intent['cutover_request']=request;intent['cutover_plan']=preview['plan'];self._save(directory,intent)
            self.service.checkpoint('migration-cutover-prepared')
            from spikes.configuration import parse_node,read_config
            node=parse_node(read_config(self.service.node),location=self.service.node)
            plan=preview['plan'];previous=plan['previous_target'] or {}
            marker=dict(schema='fpw-publication-project-target-v1',project_id=request['project_id'],site_set_id=request['site_set_id'],
                allowed_hostnames=plan['hostnames'],deployer_node_id=node['id'],binding_sha256=plan['binding_sha256'],
                revision=previous.get('revision',0)+1,mode='project',migration_id=request['migration_operation_id'],cutover_sha256=request['cutover_sha256'])
            self.cms.deployment._put_project_target(marker);self.service.checkpoint('migration-authority-switched')
            result=dict(mode='project',project_id=request['project_id'],site_set_id=request['site_set_id'],deployment='not-performed')
            intent['cutover_receipt']=result;self._save(directory,intent);return result

    def rollback(self,request):
        require(set(request)=={'project_id','site_set_id','migration_operation_id','confirmed'} and request['confirmed'] is True,
                'Rollback requires separate confirmation')
        self._allowed(request['project_id'])
        with self._lock(),self.cms.deployment._writer(),self.cms._writer():
            directory,intent=self._load(request['migration_operation_id'])
            require(intent.get('receipt') and intent['receipt']['project_id']==request['project_id']
                    and intent['receipt']['site_set_id']==request['site_set_id'],'Rollback project scope differs')
            require(self._source()['source_sha256']==intent['source']['source_sha256'],'Legacy source changed; manual recovery review required')
            self._backup(directory,intent['source']);marker=self.service._read_target()
            require(marker is not None,'Authority is missing; recover the prepared transition first')
            require(marker.get('migration_id')==request['migration_operation_id'],'Another authority transition superseded this migration')
            state,_=self.service._site(request['project_id'],request['site_set_id'])
            self.service._current(state,state[4][intent['receipt']['release_artifact_id']])
            marker=dict(marker,mode='legacy',revision=marker['revision']+1)
            self.cms.deployment._put_project_target(marker)
            intent['rollback']=dict(mode='legacy',deployment='not-performed');self._save(directory,intent)
            return intent['rollback']

    def dispatch(self,action,request):
        methods={'preview':self.preview,'import':self.import_config,'cutover-preview':self.cutover_preview,
                 'cutover':self.cutover,'rollback':self.rollback}
        require(action in methods,'Unknown migration action');return methods[action](request)


def main(argv=None):
    import argparse
    from spikes.publication_cms import PublicationCms
    from spikes.project_publication import ProjectPublications
    parser=argparse.ArgumentParser(description='Explicit publication model A migration; no deployment')
    parser.add_argument('--node',required=True,type=Path)
    parser.add_argument('--state',required=True,type=Path)
    parser.add_argument('--project',required=True)
    parser.add_argument('--site-set',required=True)
    parser.add_argument('--action',required=True,choices=('preview','import','cutover-preview','cutover','rollback'))
    parser.add_argument('--operation-id')
    parser.add_argument('--migration-operation-id')
    parser.add_argument('--expected-head')
    parser.add_argument('--digest')
    parser.add_argument('--reference-output',type=Path)
    parser.add_argument('--confirm',action='store_true')
    args=parser.parse_args(argv)
    service=ProjectPublications(args.node,PublicationCms(args.state))
    migration=PublicationMigration(service,reference_output=args.reference_output)
    request=dict(project_id=args.project,site_set_id=args.site_set)
    if args.action in {'preview','import'}:
        if not args.expected_head:parser.error('--expected-head is required')
        request['expected_head']=args.expected_head
    if args.action=='import':
        if not args.operation_id or not args.digest or not args.confirm:parser.error('import requires --operation-id, --digest and --confirm')
        request.update(operation_id=args.operation_id,migration_sha256=args.digest,confirmed=True)
    if args.action in {'cutover-preview','cutover','rollback'}:
        if not args.migration_operation_id:parser.error('--migration-operation-id is required')
        request['migration_operation_id']=args.migration_operation_id
    if args.action in {'cutover','rollback'}:
        if not args.confirm:parser.error('this action requires separate --confirm')
        request['confirmed']=True
    if args.action=='cutover':
        if not args.digest:parser.error('cutover requires --digest')
        request['cutover_sha256']=args.digest
    result=migration.dispatch(args.action,request)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
