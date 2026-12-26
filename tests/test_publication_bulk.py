# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import copy
import unittest
from uuid import uuid4
from spikes.metadata import ValidationError
from spikes.publication_bulk import PublicationBulk
from spikes.publication_workflow import PublicationWorkflow
from spikes.publication_cloudflare import CloudflareUnknown,CloudflareUnavailable
from tests import test_publication_shared as shared_fixtures


class PublicationBulkTests(unittest.TestCase):
    def setUp(self):
        self.f=shared_fixtures.SharedContentTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.page,_=self.f.page();self.f.configure(layout='generic')
        self.f.cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='a'*32,worker_name='publication',api_token='x'*32))
        self.service=self.f.service;self.bulk=PublicationBulk(self.service);self.flow=PublicationWorkflow(self.service)
        self.scope=dict(project_id=self.f.pid,site_set_id=self.f.sid)
        _,_,self.baseline=self.f.generate()
        self.old=dict(self.service._materialize_release(self.service._snapshot(self.f.pid),self.baseline)[2].contents)
        self.f.transport.provider.update(version_id='live-baseline',release_sha256=self.baseline['release_id'],deployment_id='live-deployment')

    def check(self,hosts=None):
        return self.bulk.check(dict(self.scope,expected_head=self.f.head(),hostnames=hosts or [d['hostname'] for d in self.bulk.list(self.scope)['domains']]))

    def edit(self):
        self.f.pages.save(dict(self.page,markdown='Updated bulk content',expected_head=self.f.head(),operation_id=str(uuid4())))

    def prepare(self,hosts):
        request=dict(self.scope,operation_id=str(uuid4()),expected_head=self.f.head(),hostnames=hosts)
        preview=self.flow.prepare(request)
        return preview,dict(self.scope,operation_id=request['operation_id'],preview_sha256=preview['preview_sha256'],approved=True)

    def test_check_is_read_only_and_detects_page_and_shared_changes(self):
        head=self.f.head();result=self.check();self.assertTrue(all(d['state']=='current' for d in result['domains']))
        self.assertEqual(self.f.head(),head);self.assertFalse(any(c[0]=='deploy' for c in self.f.transport.calls))
        self.edit();result=self.check();states={r['hostname']:r['state'] for r in result['domains']}
        self.assertEqual(states[self.page['hostname']],'outdated');self.assertEqual(states['content.example.cz'],'outdated');self.assertEqual(states['proofofidea.cz'],'current')

    def test_one_combined_update_preserves_every_unselected_byte_and_replays_once(self):
        self.edit();selected=[self.page['hostname'],'content.example.cz'];preview,confirm=self.prepare(selected)
        self.assertEqual(preview['plan']['selected_hostnames'],sorted(selected));self.assertFalse(any(c[0]=='deploy' for c in self.f.transport.calls))
        state=self.service._snapshot(self.f.pid);release=state[4][preview['plan']['release_artifact_id']]
        files=dict(self.service._materialize_release(state,release)[2].contents)
        for path,raw in self.old.items():
            if path.split('/')[0] not in selected:self.assertEqual(files[path],raw,path)
        self.assertIn(b'Updated bulk content',files[self.page['hostname']+'/index.html'])
        receipt=self.flow.confirm(confirm);self.assertEqual(receipt['state'],'completed');self.assertEqual(self.flow.confirm(confirm),receipt)
        self.assertEqual(sum(c[0]=='deploy' for c in self.f.transport.calls),1)
        self.assertTrue(all(r['state']=='current' for r in self.check(selected)['domains']))

    def test_invalid_or_held_selection_and_forged_preserved_manifest_are_rejected(self):
        held,_=self.f.page(True)
        for hosts in ([],['foreign.example'],[held['hostname']],['proofofidea.cz','proofofidea.cz']):
            with self.assertRaises(ValidationError):self.bulk.check(dict(self.scope,expected_head=self.f.head(),hostnames=hosts))
            with self.assertRaises(ValidationError):self.prepare(hosts)
        preview,_=self.prepare([self.page['hostname'],'content.example.cz'])
        state=self.service._snapshot(self.f.pid);release=copy.deepcopy(state[4][preview['plan']['release_artifact_id']])
        next(a for a in release['manifest']['assets'] if a['path']=='proofofidea.cz/index.html')['size']+=1
        with self.assertRaises(ValidationError):self.service._current(state,release)

    def test_stale_preview_and_cancel_do_not_dispatch(self):
        preview,confirm=self.prepare([self.page['hostname'],'content.example.cz']);self.edit()
        with self.assertRaises(ValidationError):self.flow.confirm(confirm)
        self.flow.cancel(confirm);self.assertFalse(any(c[0]=='deploy' for c in self.f.transport.calls))

    def test_unknown_update_is_not_replayed_and_pending_keeps_original_selection(self):
        selected=[self.page['hostname'],'content.example.cz'];preview,confirm=self.prepare(selected)
        self.f.transport.fail=True
        with self.assertRaises(CloudflareUnknown):self.flow.confirm(confirm)
        calls=sum(c[0]=='deploy' for c in self.f.transport.calls)
        with self.assertRaises(CloudflareUnknown):self.flow.confirm(confirm)
        self.assertEqual(sum(c[0]=='deploy' for c in self.f.transport.calls),calls)
        inventory=self.bulk.list(self.scope);self.assertEqual(inventory['pending']['operation_id'],confirm['operation_id']);self.assertEqual(inventory['pending_selection'],sorted(selected))
        self.assertEqual(self.flow.status(confirm)['state'],'completed')
        self.assertIsNone(self.bulk.list(self.scope)['pending'])

    def test_provider_unavailable_or_changed_during_check_is_not_current(self):
        original=self.f.transport.status
        self.f.transport.status=lambda *a,**kw:(_ for _ in ()).throw(CloudflareUnavailable('offline'))
        result=self.check();self.assertTrue(all(r['state']=='unavailable' for r in result['domains']))
        count=0
        def changed(*args):
            nonlocal count
            count+=1;value=original(*args)
            if count>1:value['version_id']='changed-live'
            return value
        self.f.transport.status=changed
        self.assertTrue(all(r['state']=='unknown' for r in self.check()['domains']))

    def test_batch_generation_survives_real_process_death_with_identical_selection(self):
        from tests import test_publication_process_recovery as recovery
        self.edit();selected=[self.page['hostname'],'content.example.cz']
        scope=dict(hostnames=selected,baseline_release_id=self.baseline['release_id'])
        identities=[]
        for stage in ('project-release-materialized','before-ref','ref-updated'):
            state,_,_,identity,_=self.service._inputs(self.f.pid,self.f.sid,scope)
            request=dict(self.scope,operation_id=str(uuid4()),expected_head=state[1],input_digest=identity,publication_scope=scope,approved=True)
            recovery.PublicationProcessRecoveryTests.kill_at(self.f,stage,'generate',request)
            result=self.service.generate(request);self.assertEqual(self.service.generate(request),result)
            release=next(v for v in result['records'] if v['schema']=='fpw-publication-release-v1');identities.append(release['release_id'])
            files=dict(self.service._materialize_release(self.service._snapshot(self.f.pid),release)[2].contents)
            for path,raw in self.old.items():
                if path.split('/')[0] not in selected:self.assertEqual(files[path],raw)
        self.assertEqual(len(set(identities)),1)
