# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
import unittest
from uuid import uuid4
from spikes.metadata import ValidationError
from spikes.publication_workflow import PublicationWorkflow
from spikes.publication_cloudflare import CloudflareUnknown
from tests import test_project_publication as fixtures
from tests.test_publication_cms import Crash


class PublicationWorkflowTests(unittest.TestCase):
    setUp = fixtures.ProjectPublicationTests.setUp
    head = fixtures.ProjectPublicationTests.head
    save = fixtures.ProjectPublicationTests.save
    generate = fixtures.ProjectPublicationTests.generate

    def prepare(self):
        self.cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='a'*32,
            worker_name='publication',api_token='x'*32))
        self.flow=PublicationWorkflow(self.service)
        request=dict(project_id=self.pid,site_set_id=self.sid,operation_id=str(uuid4()),expected_head=self.head(),hostname='proofofidea.cz')
        preview=self.flow.prepare(request)
        confirm={k:request[k] for k in ('project_id','site_set_id','operation_id')}
        confirm.update(preview_sha256=preview['preview_sha256'],approved=True)
        return request,preview,confirm

    def test_prepare_is_local_and_single_confirmation_publishes_with_idempotent_replay(self):
        request,preview,confirm=self.prepare()
        self.assertEqual(preview,self.flow.prepare(request))
        self.assertFalse(any(c[0]=='deploy' for c in self.transport.calls))
        self.assertFalse(self.service.status(self.pid)['releases'][0]['approved'])
        self.assertIsNone(self.service._read_target())
        receipt=self.flow.confirm(confirm)
        self.assertEqual(receipt['state'],'completed')
        self.assertEqual(receipt,self.flow.confirm(confirm))
        self.assertEqual(sum(c[0]=='deploy' for c in self.transport.calls),1)
        self.assertTrue(self.service.status(self.pid)['releases'][0]['approved'])
        self.assertEqual(self.service._read_target()['mode'],'project')
        self.assertEqual(self.flow.status(confirm),receipt)

    def test_legacy_activation_keeps_backup_and_preserves_existing_domains(self):
        self.cms.config_path.write_text(json.dumps(self.config))
        _,_,baseline=self.generate()
        self.transport.provider.update(version_id='legacy-version',release_sha256=baseline['release_id'],deployment_id='legacy-deployment')
        _,_,confirm=self.prepare();self.flow.confirm(confirm)
        path=self.flow._directory(confirm['operation_id'])/'backup'
        self.assertEqual(json.loads((path/'publication-sites.json').read_text()),self.config)
        self.assertTrue((path/'manifest.json').is_file())

    def test_changed_project_or_provider_does_not_dispatch(self):
        _,_,confirm=self.prepare();self.save(title='Changed after preparation')
        with self.assertRaises(ValidationError):self.flow.confirm(confirm)
        self.assertFalse(any(c[0]=='deploy' for c in self.transport.calls))

    def test_changed_provider_does_not_grant_public_approval(self):
        _,_,confirm=self.prepare();self.transport.provider['version_id']='some-other-version'
        with self.assertRaises(ValidationError):self.flow.confirm(confirm)
        self.assertFalse(self.service.status(self.pid)['releases'][0]['approved'])
        self.assertIsNone(self.service._read_target())

    def test_unknown_result_is_reconciled_without_second_dispatch(self):
        _,_,confirm=self.prepare();self.transport.fail=True
        with self.assertRaises(CloudflareUnknown):self.flow.confirm(confirm)
        result=self.flow.status(confirm)
        self.assertEqual(result['state'],'completed');self.assertTrue(result['reconciled'])
        self.assertEqual(self.flow.confirm(confirm),result)
        self.assertEqual(sum(c[0]=='deploy' for c in self.transport.calls),1)

    def test_crash_after_authority_transition_resumes_same_operation(self):
        _,_,confirm=self.prepare()
        def checkpoint(stage):
            if stage=='publication-workflow-activated':raise Crash(stage)
        self.service.checkpoint=checkpoint
        with self.assertRaises(Crash):self.flow.confirm(confirm)
        self.assertEqual(self.service._read_target()['mode'],'project')
        self.assertFalse(any(c[0]=='deploy' for c in self.transport.calls))
        self.service.checkpoint=lambda stage:None
        self.assertEqual(self.flow.confirm(confirm)['state'],'completed')
        self.assertEqual(sum(c[0]=='deploy' for c in self.transport.calls),1)

    def test_confirmation_must_match_exact_scope(self):
        _,_,confirm=self.prepare()
        with self.assertRaises(ValidationError):self.flow.confirm(dict(confirm,preview_sha256='0'*64))
        with self.assertRaises(ValidationError):self.flow.confirm(dict(confirm,approved=False))
        self.assertFalse(any(c[0]=='deploy' for c in self.transport.calls))

    def test_crash_before_dispatch_can_be_cancelled_without_undoing_local_records(self):
        _,_,confirm=self.prepare()
        def checkpoint(stage):
            if stage=='publication-workflow-approved':raise Crash(stage)
        self.service.checkpoint=checkpoint
        with self.assertRaises(Crash):self.flow.confirm(confirm)
        self.assertEqual(self.flow.pending(dict(project_id=self.pid,site_set_id=self.sid))['attempt'],confirm)
        self.assertEqual(self.flow.cancel(confirm)['state'],'abandoned')
        self.assertIsNone(self.flow.pending(dict(project_id=self.pid,site_set_id=self.sid))['attempt'])
        self.assertTrue(self.service.status(self.pid)['releases'][0]['approved'])
        with self.assertRaises(ValidationError):self.flow.confirm(confirm)
        self.assertFalse(any(c[0]=='deploy' for c in self.transport.calls))

    def test_unknown_unobserved_result_cannot_be_cancelled_or_repeated(self):
        _,_,confirm=self.prepare()
        def uncertain(*args):raise TimeoutError('No response')
        self.transport.deploy=uncertain
        with self.assertRaises(CloudflareUnknown):self.flow.confirm(confirm)
        self.assertEqual(self.flow.status(confirm)['state'],'unknown')
        with self.assertRaises(ValidationError):self.flow.cancel(confirm)
        with self.assertRaises(CloudflareUnknown):self.flow.confirm(confirm)

    def test_selected_domain_preserves_other_domains_and_subdomains_byte_for_byte(self):
        import copy
        from spikes import publication_release as releases
        config=copy.deepcopy(self.config)
        child=copy.deepcopy(config['sites'][0]);child['hostname']='child.proofofidea.cz';child['presentation']='standard';child['title']='Published child';config['sites'].append(child)
        self.save(config=config);self.config=config
        _,_,baseline=self.generate()
        original=releases.verify(self.cms._root()/'publication-releases'/baseline['release_id'],baseline['release_id'])
        for site in config['sites']:site['title']='UNPUBLISHED DRAFT '+site['hostname']
        self.save(config=config)
        self.transport.provider.update(version_id='old-version',release_sha256=baseline['release_id'],deployment_id='old-deployment')
        _,preview,confirm=self.prepare()
        self.assertEqual(preview['plan']['hostname'],'proofofidea.cz')
        receipt=self.flow.confirm(confirm)
        result=releases.verify(self.cms._root()/'publication-releases'/receipt['release_sha256'],receipt['release_sha256'])
        previous=dict(original.contents);current=dict(result.contents)
        for path,raw in previous.items():
            if path.split('/')[0]=='proofofidea.cz':
                self.assertIn(b'UNPUBLISHED DRAFT proofofidea.cz',current[path])
            else:self.assertEqual(current[path],raw,path)
        self.assertIn('child.proofofidea.cz/index.html',current)

    def test_unidentified_live_content_blocks_preparation_without_replacing_other_websites(self):
        self.transport.provider.update(version_id='unrecognized-version',release_sha256=None)
        with self.assertRaises(ValidationError):self.prepare()
        self.assertFalse(any(c[0]=='deploy' for c in self.transport.calls))

    def test_legacy_preview_tag_is_mapped_only_after_exact_live_byte_verification(self):
        from spikes import publication_release as releases
        _,_,baseline=self.generate()
        original=releases.verify(self.cms._root()/'publication-releases'/baseline['release_id'],baseline['release_id'])
        self.transport.provider.update(version_id='legacy-version',release_sha256='0'*64,deployment_id='legacy-deployment')
        self.transport._request=lambda *args:[dict(hostname=h,service='publication',enabled=True) for h in original.manifest['hostnames']]
        content=dict(original.contents)
        self.transport.published_asset=lambda host,path:content[host+path]
        _,preview,confirm=self.prepare()
        self.assertEqual(preview['plan']['hostname'],'proofofidea.cz')
        self.assertEqual(self.flow.confirm(confirm)['state'],'completed')

    def test_error_message_does_not_claim_project_corruption_or_expose_paths(self):
        from spikes.publication_workflow import publication_error
        error=publication_error(FileNotFoundError('/private/path/secret'))
        self.assertEqual(error['diagnostic'],'publication-state-missing')
        self.assertNotIn('/private',error['error'])
        self.assertNotIn('Projekt nelze otevřít',error['error'])

    def test_project_editor_cannot_prepare_publication_or_read_pending_admin_work(self):
        from spikes.administration import AccessDenied
        from spikes.project_publication import ProjectPublications
        from tests import test_project_relation_resolver as members
        _,_,uid=members.HierarchyResolverTests.member(self,{self.pid:'editor'})
        flow=PublicationWorkflow(ProjectPublications(self.node,self.cms,user_id=uid))
        with self.assertRaises(AccessDenied):
            flow.pending(dict(project_id=self.pid,site_set_id=self.sid))
        with self.assertRaises(AccessDenied):
            flow.prepare(dict(project_id=self.pid,site_set_id=self.sid,operation_id=str(uuid4()),expected_head=self.head(),hostname='proofofidea.cz'))
