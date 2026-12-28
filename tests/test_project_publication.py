# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

from spikes.artifacts import Artifacts
from spikes.metadata import ValidationError
from spikes.project_creation import ProjectCreation
from spikes.project_publication import ProjectPublications, now
from spikes.publication_cms import PublicationCms
from spikes.publication_schema import schema
from tests.test_publication_cms import cms_module, FakeCloudflare, Crash


class ProjectPublicationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='publication project '); self.addCleanup(temp.cleanup)
        self.base = Path(temp.name); self.node = self.base/'node.json'
        self.pid = ProjectCreation(self.node).create('Publication', str(self.base/'project'), str(uuid4()))['id']
        self.module, reviewed, self.config = cms_module(self.base)
        state = self.base/'cms'; state.mkdir(mode=0o700)
        self.transport = FakeCloudflare()
        self.cms = PublicationCms(state,reviewed_sources=reviewed,module_roots=(self.base,),deployment_transport=self.transport)
        self.cms.configure(dict(module_id='cz.proofofidea.publication-experiment-registry',enabled=True))
        self.service = ProjectPublications(self.node,self.cms)
        self.sid = str(uuid4()); self.save()

    def head(self, pid=None):
        return Artifacts(self.node).workspace(pid or self.pid).git.head()

    def save(self, **kw):
        request = dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),
                       title='Websites',config=self.config,catalog=[])
        request.update(kw); return self.service.save(request)

    def generate(self):
        preview = self.service.preview(self.pid,self.sid,'proofofidea.cz')
        req = dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),
                   input_digest=preview['input_digest'],approved=True)
        result = self.service.generate(req)
        release = next(v for v in result['records'] if v['schema']==schema('release'))
        return req, result, release

    def approve(self, release):
        return self.service.approve(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),
            operation_id=str(uuid4()),release_artifact_id=release['id'],release_id=release['release_id'],approved=True))

    def target(self):
        self.cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='a'*32,
                                          worker_name='publication',api_token='x'*32))
        return self.service.target_configure(dict(project_id=self.pid,site_set_id=self.sid,
            allowed_hostnames=sorted(s['hostname'] for s in self.config['sites']),confirmed=True))

    def scope(self, release):
        return dict(project_id=self.pid,site_set_id=self.sid,release_artifact_id=release['id'])

    def public_source(self):
        from spikes.reporting_schema import digest,encoded
        source=ProjectCreation(self.node).create('Source',str(self.base/'source'),str(uuid4()))['id']
        aid=str(uuid4());Artifacts(self.node).save(dict(project_id=source,artifact_id=aid,base_head=self.head(source),
            title='Public source',body='Exact public document',new=True,privacy='public'),str(uuid4()))
        refs=self.service.references
        preview=refs.share_preview(source,str(uuid4()),aid,[self.pid],'Approved project output',purpose='output')
        refs.share_write(preview,str(uuid4()),digest(encoded(preview)),confirm=True)
        lifecycle=self.service.lifecycle;proposal=lifecycle.proposal_preview(self.pid,source,'depends_on','Publication source')
        lifecycle.confirm(proposal['preview'],proposal['sha256'],str(uuid4()),confirm=True)
        rid=proposal['preview']['record']['id']
        for pid in (self.pid,source):
            op=str(uuid4());proof=lifecycle.evidence_preview(min(self.pid,source),rid,pid,op)
            lifecycle.confirm(proof['preview'],proof['sha256'],op,confirm=True)
        approval=self.service.public_selection(dict(project_id=source,expected_head=self.head(source),operation_id=str(uuid4()),
            source_artifact_id=aid,recipient_project_id=self.pid,site_set_id=self.sid,
            projection=dict(name='Explicit public project',description='Reviewed public fields',url='https://outside.example.test/project',
                            kind='realized',updated=now())))['records'][0]
        pin=self.service.resolver.pin(self.pid,source,aid)
        selected=dict(source_project_id=source,selection_id=approval['id'],authorization=pin,hostnames=['antoninmicka.cz'])
        self.save(catalog=[selected])
        return source,aid,approval,selected

    def test_explicit_native_public_source_is_pinned_and_revocation_blocks_future_use(self):
        source,aid,approval,selected=self.public_source()
        req,result,release=self.generate()
        inputs=next(r for r in result['records'] if r['schema']==schema('input'))
        self.assertEqual(inputs['snapshot']['catalog_projection'][0]['name'],'Explicit public project')
        self.service.revoke(dict(project_id=source,expected_head=self.head(source),operation_id=str(uuid4()),artifact_id=approval['id'],reason='Withdraw internet use'))
        with self.assertRaises(ValueError):self.service.preview(self.pid,self.sid,'antoninmicka.cz')
        self.assertEqual(self.service.generate(req),result,'Historical native receipt is not a new content read or deployment')

    def test_project_editor_cannot_approve_source_or_release_or_use_provider_credentials(self):
        from tests import test_project_relation_resolver as fixtures
        from spikes.administration import AccessDenied
        _,change,uid=fixtures.HierarchyResolverTests.member(self,{self.pid:'editor'})
        editor=ProjectPublications(self.node,self.cms,user_id=uid)
        _,_,release=self.generate()
        with self.assertRaises(AccessDenied):
            editor.approve(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),
                release_artifact_id=release['id'],release_id=release['release_id'],approved=True))
        with self.assertRaises(AccessDenied):editor.target_configure(dict(project_id=self.pid,site_set_id=self.sid,allowed_hostnames=[],confirmed=True))
        with self.assertRaises(AccessDenied):editor.deployment('preview',self.scope(release))
        change(action='update-user',user_id=uid,active=True,node_role='member',memberships={self.pid:'reader'})
        with self.assertRaises(AccessDenied):editor.preview(self.pid,self.sid,'proofofidea.cz')
        self.assertEqual(editor.status(self.pid)['project_id'],self.pid)

    def test_derived_public_reader_does_not_need_source_membership_or_gain_source_write(self):
        source,aid,approval,selected=self.public_source()
        from tests import test_project_relation_resolver as fixtures
        from spikes.administration import AccessDenied
        _,_,uid=fixtures.HierarchyResolverTests.member(self,{self.pid:'editor'})
        editor=ProjectPublications(self.node,self.cms,user_id=uid)
        pin=editor.resolver.pin(self.pid,source,aid)
        # Re-select with this account's exact authorization path, not another actor's old pin.
        editor.save(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),
            title='Websites',config=self.config,catalog=[dict(selected,authorization=pin)]))
        self.assertIn('input_digest',editor.preview(self.pid,self.sid,'antoninmicka.cz'))
        with self.assertRaises(AccessDenied):editor._authorize(source,write=True)

    def test_project_owns_configuration_and_exact_assets_and_node_owns_effect(self):
        self.assertFalse(self.cms.config_path.exists())
        req,result,release = self.generate()
        self.assertEqual(self.service.generate(req),result)
        self.assertNotEqual(release['release_id'],req['input_digest'])
        self.target()
        with self.assertRaises(ValidationError): self.service.deployment('preview',self.scope(release))
        self.approve(release)
        plan=self.service.deployment('preview',self.scope(release))
        self.assertEqual(plan['plan']['context']['project_id'],self.pid)
        receipt=self.service.deployment('confirm',dict(self.scope(release),operation_id=str(uuid4()),
            preview_sha256=plan['preview_sha256'],approved=True))
        self.assertEqual(receipt['release_sha256'],release['release_id'])
        ws=Artifacts(self.node).workspace(self.pid)
        self.assertFalse(any('sqlite' in p or 'binding' in p for p in ws.git.snapshot(ws.git.head())))
        self.assertTrue(self.service.status(self.pid)['releases'][0]['approved'])

    def test_new_build_operation_reuses_exact_release_without_duplicate_assets(self):
        _,_,first=self.generate();_,_,second=self.generate()
        self.assertEqual(first['release_id'],second['release_id'])
        self.assertEqual(first['asset_ids'],second['asset_ids'])
        self.assertEqual(len(self.service.status(self.pid)['releases']),1)

    def test_project_snapshot_reconstructs_release_cache_without_generator(self):
        _,_,release=self.generate();self.approve(release);self.target()
        import shutil
        shutil.rmtree(self.cms.state_dir/'publication-releases')
        self.cms._run=lambda *args,**kwargs: (_ for _ in ()).throw(AssertionError('must not rerender'))
        result=self.service.deployment('preview',self.scope(release))
        self.assertEqual(result['plan']['release_sha256'],release['release_id'])

    def test_generic_writer_cannot_forge_public_approval_or_modify_exact_assets(self):
        _,_,release=self.generate();approved=self.approve(release)
        original=next(v for v in approved['records'] if v['schema']==schema('release-approval'))
        fake=dict(original,id=str(uuid4()),operation_id=str(uuid4()))
        changes=self.service._record_changes(fake)
        ws=Artifacts(self.node).workspace(self.pid)
        with self.assertRaises(ValidationError):
            ws.apply(changes,author_name='forged',author_email='test@example.test',message='not approved')
        aid=next(iter(release['asset_ids'].values()))
        with self.assertRaises(ValidationError):
            ws.apply({f'artifacts/{aid}/content.html':b'changed'},author_name='forged',author_email='test@example.test',message='tamper')

    def test_configuration_change_invalidates_approval_and_deployment_plan(self):
        _,_,release=self.generate();self.approve(release);self.target()
        plan=self.service.deployment('preview',self.scope(release))
        config=json.loads(json.dumps(self.config));config['sites'][0]['title']='Changed';self.save(config=config)
        with self.assertRaises(ValidationError): self.approve(release)
        with self.assertRaises(ValidationError):
            self.service.deployment('confirm',dict(self.scope(release),operation_id=str(uuid4()),
                preview_sha256=plan['preview_sha256'],approved=True))
        self.assertFalse(any(c[0]=='deploy' for c in self.transport.calls))

    def test_release_revocation_blocks_a_prepared_provider_plan(self):
        _,_,release=self.generate();approval=self.approve(release)['records'][0];self.target()
        plan=self.service.deployment('preview',self.scope(release))
        self.service.revoke(dict(project_id=self.pid,expected_head=self.head(),operation_id=str(uuid4()),
                                 artifact_id=approval['id'],reason='Withdraw'))
        with self.assertRaises(ValidationError):
            self.service.deployment('confirm',dict(self.scope(release),operation_id=str(uuid4()),
                preview_sha256=plan['preview_sha256'],approved=True))

    def test_public_metadata_without_output_proof_is_not_internet_approval(self):
        id_=str(uuid4()); Artifacts(self.node).save(dict(project_id=self.pid,artifact_id=id_,base_head=self.head(),
            title='Public',body='Public source',new=True,privacy='public'),str(uuid4()))
        with self.assertRaises(ValidationError):
            self.service.public_selection(dict(project_id=self.pid,expected_head=self.head(),operation_id=str(uuid4()),
                source_artifact_id=id_,recipient_project_id=self.pid,site_set_id=self.sid,
                projection=dict(name='Public',description='Approved range',url='https://example.test/',kind='realized',updated=now())))

    def test_crash_after_project_ref_recovers_original_release_once(self):
        preview=self.service.preview(self.pid,self.sid,'proofofidea.cz')
        req=dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),input_digest=preview['input_digest'],approved=True)
        fired=[]
        def checkpoint(stage):
            if stage=='ref-updated' and not fired:
                fired.append(True);raise Crash()
        self.service.checkpoint=checkpoint
        with self.assertRaises(Crash): self.service.generate(req)
        self.service.checkpoint=lambda stage:None
        result=self.service.generate(req)
        self.assertEqual(result,self.service.generate(req))
        self.assertEqual(len(self.service.status(self.pid)['releases']),1)

    def test_local_only_inputs_stay_local_and_cannot_be_approved_public(self):
        ws=Artifacts(self.node).workspace(self.pid)
        path=f'artifacts/{self.sid}/metadata.json'
        meta=json.loads(ws.git.snapshot(ws.git.head())[path]);meta['privacy']='local-only'
        ws.apply({path:json.dumps(meta).encode()},author_name='owner',author_email='owner@example.test',message='Restrict privacy')
        request,result,release=self.generate()
        _,_,_,entities,_,_=self.service._snapshot(self.pid)
        self.assertTrue(all(entities[aid]['privacy']=='local-only' for aid in release['asset_ids'].values()))
        web=ProjectPublications(self.node,self.cms,boundary='private-network')
        self.assertEqual(web.status(self.pid)['site_sets'],[])
        self.assertEqual(web.status(self.pid)['releases'],[])
        with self.assertRaises(ValidationError):web.generate(request)
        with self.assertRaises(ValidationError):web.release_preview(self.pid,self.sid,release['id'],'proofofidea.cz')
        with self.assertRaises(ValidationError):self.approve(release)

    def test_prepared_operation_can_be_cancelled_after_approval_is_revoked(self):
        _,_,release=self.generate();approval=self.approve(release)['records'][0];self.target()
        plan=self.service.deployment('preview',self.scope(release));op=str(uuid4())
        self.service.checkpoint=lambda stage:(_ for _ in ()).throw(Crash()) if stage=='deployment-prepared' else None
        request=dict(self.scope(release),operation_id=op,preview_sha256=plan['preview_sha256'],approved=True)
        with self.assertRaises(Crash):self.service.deployment('confirm',request)
        self.service.revoke(dict(project_id=self.pid,expected_head=self.head(),operation_id=str(uuid4()),artifact_id=approval['id'],reason='Withdraw'))
        with self.assertRaises(ValidationError):self.service.deployment('confirm',request)
        self.service.deployment('cancel',dict(self.scope(release),operation_id=op,confirmed=True))
        self.assertFalse(any(c[0]=='deploy' for c in self.transport.calls))
        self.assertFalse(self.cms.deployment._has_pending())

    def test_template_privacy_restriction_after_build_blocks_approval(self):
        _,_,release=self.generate()
        ws,head,files,entities,records,_=self.service._snapshot(self.pid)
        tid=records[self.sid]['template']['artifact_id'];meta=dict(entities[tid],privacy='confidential')
        ws.apply({f'artifacts/{tid}/metadata.json':json.dumps(meta).encode()},author_name='owner',author_email='owner@example.test',message='Restrict template')
        with self.assertRaises(ValidationError):self.approve(release)

    def test_routing_change_invalidates_preview_recovery_and_public_release(self):
        from unittest.mock import patch
        import spikes.publication_cms as cms_module
        preview=self.service.preview(self.pid,self.sid,'proofofidea.cz')
        request=dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),input_digest=preview['input_digest'],approved=True)
        self.service.checkpoint=lambda stage:(_ for _ in ()).throw(Crash()) if stage=='project-input-prepared' else None
        with self.assertRaises(Crash):self.service.generate(request)
        self.service.checkpoint=lambda stage:None
        with patch.object(cms_module,'WORKER_SCRIPT',cms_module.WORKER_SCRIPT+'\n// changed routing'):
            self.assertNotEqual(self.service.preview(self.pid,self.sid,'proofofidea.cz')['input_digest'],preview['input_digest'])
            with self.assertRaises(ValidationError):self.service.generate(request)
        result=self.service.generate(request);release=next(r for r in result['records'] if r['schema']==schema('release'))
        with patch.object(cms_module,'WORKER_SCRIPT',cms_module.WORKER_SCRIPT+'\n// changed routing'):
            with self.assertRaises(ValidationError):self.approve(release)

    def test_initial_target_assignment_waits_for_an_inflight_legacy_generation(self):
        import threading
        frozen=threading.Event();resume=threading.Event();assigned=threading.Event();errors=[];results=[]
        preview=self.cms.preview(dict(config=self.config,hostname='proofofidea.cz'))
        self.cms.checkpoint=lambda stage:(frozen.set(),resume.wait(10)) if stage=='release-published' else None
        def generate():
            try:self.cms.generate(dict(operation_id=str(uuid4()),preview_sha256=preview['preview_sha256'],approved=True,config=self.config))
            except BaseException as exc:errors.append(exc)
        def assign():
            try:results.append(self.target())
            except BaseException as exc:errors.append(exc)
            finally:assigned.set()
        worker=threading.Thread(target=generate);worker.start()
        try:
            self.assertTrue(frozen.wait(10));other=threading.Thread(target=assign);other.start()
            self.assertFalse(assigned.wait(.1),'Target assignment must share the CMS writer boundary')
        finally:resume.set();worker.join(15)
        other.join(15);self.assertFalse(worker.is_alive() or other.is_alive());self.assertEqual(errors,[])
        self.assertEqual(results[0]['target']['mode'],'legacy')

    def test_trust_checks_do_not_load_complete_historical_asset_snapshots(self):
        from unittest.mock import patch
        from spikes import validated_commits
        from spikes.storage import Git
        self.generate();_,_,release=self.generate();self.approve(release)
        head=self.head();original=Git.snapshot;reads=[]
        def snapshot(git,commit,**kwargs):
            reads.append(commit)
            return original(git,commit,**kwargs)
        validated_commits.clear()
        with patch.object(Git,'snapshot',snapshot):
            result=self.service.status(self.pid)
        self.assertTrue(any(r['approved'] for r in result['releases']))
        self.assertTrue(reads)
        self.assertTrue(all(commit==head for commit in reads),reads)

    def test_sparse_evidence_still_requires_exact_native_bytes_and_history(self):
        _,_,release=self.generate();approval=self.approve(release)['records'][0]
        state=self.service._snapshot(self.pid);ws=state[0]
        with ws.journal.lock(shared=True),ws.journal.connect() as db:
            known=self.service._known(ws,db,state[1]);id_=approval['id']
            self.assertEqual(self.service._trusted_ids(ws,{id_:approval},known),{id_})
            self.assertEqual(self.service._trusted_ids(ws,{id_:dict(approval,approved_by=str(uuid4()))},known),set())
            self.assertEqual(self.service._trusted_ids(ws,{id_:approval},{}),set())
        # Isolated fixture only: a text-clean rollback must not hide native evidence.
        ws.git.run('reset','--hard',self.head()+'~1')
        with self.assertRaisesRegex(ValidationError,'Known publication history is missing'):
            self.service.status(self.pid)
