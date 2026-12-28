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

    def test_stale_editor_preparation_explains_reload_without_disclosing_head(self):
        from spikes.publication_workflow import publication_error
        self.cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='a'*32,worker_name='publication',api_token='x'*32))
        old=self.head();self.save(title='Changed in another window')
        request=dict(project_id=self.pid,site_set_id=self.sid,operation_id=str(uuid4()),expected_head=old,hostname='proofofidea.cz')
        with self.assertRaises(ValidationError) as error:PublicationWorkflow(self.service).prepare(request)
        message=publication_error(error.exception)
        self.assertEqual(message['diagnostic'],'draft-changed');self.assertIn('načtěte',message['error']);self.assertNotIn(old,message['error'])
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

    def test_unknown_observation_survives_changed_draft_without_materializing_or_dispatching(self):
        from unittest.mock import patch
        _,_,confirm=self.prepare();self.transport.fail=True
        with self.assertRaises(CloudflareUnknown):self.flow.confirm(confirm)
        self.save(title='Changed after dispatch')
        with patch.object(self.service,'_materialize_release',side_effect=AssertionError('Status must not read assets')):
            result=self.flow.status(confirm)
        self.assertEqual(result['state'],'completed');self.assertTrue(result['content_observed_current'])
        self.assertFalse(result['operation_effect_proven'])
        self.assertEqual(self.flow.confirm(confirm),result)
        self.assertEqual(sum(c[0]=='deploy' for c in self.transport.calls),1)

    def test_unobserved_unknown_stays_unknown_after_draft_changes(self):
        _,_,confirm=self.prepare()
        def uncertain(*args):raise TimeoutError('No response')
        self.transport.deploy=uncertain
        with self.assertRaises(CloudflareUnknown):self.flow.confirm(confirm)
        self.save(title='Changed after unsuccessful observation')
        result=self.flow.status(confirm)
        self.assertEqual(result['state'],'unknown')
        self.assertTrue(any(c[0]=='status' for c in self.transport.calls))
        with self.assertRaises(ValidationError):self.flow.cancel(confirm)
        with self.assertRaises(ValidationError):self.flow.confirm(confirm)

    def test_unknown_observation_requires_the_original_native_release_identity(self):
        _,_,confirm=self.prepare();self.transport.fail=True
        with self.assertRaises(CloudflareUnknown):self.flow.confirm(confirm)
        path=self.flow._directory(confirm['operation_id'])/'intent.json'
        intent=json.loads(path.read_text());intent['provider']['plan']['release_sha256']='0'*64
        path.write_text(json.dumps(intent))
        self.assertEqual(self.flow.status(confirm)['state'],'unknown')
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

    def unknown_attempt(self):
        _,_,baseline=self.generate()
        self.transport.provider.update(version_id='previous-version',release_sha256=baseline['release_id'],deployment_id='previous-deployment')
        _,_,request=self.prepare()
        def uncertain(*args):
            self.transport.calls.append(('deploy',))
            raise TimeoutError('No response')
        self.transport.deploy=uncertain
        with self.assertRaises(CloudflareUnknown):self.flow.confirm(request)
        return request

    def test_manual_unknown_closure_preserves_audit_and_requires_new_confirmation(self):
        request=self.unknown_attempt();preview=self.flow.close_preview(request)
        self.assertEqual(preview['state'],'unknown')
        confirm=dict(request,resolution_sha256=preview['resolution_sha256'],acknowledge_unknown=True)
        with self.assertRaises(ValidationError):self.flow.close_confirm(dict(confirm,acknowledge_unknown=False))
        receipt=self.flow.close_confirm(confirm)
        self.assertEqual(receipt['state'],'closed-unverified');self.assertEqual(receipt['outcome'],'unknown')
        self.assertEqual(receipt['previous_state'],'unknown');self.assertFalse(receipt['redispatched'])
        self.assertFalse(receipt['operation_effect_proven']);self.assertEqual(receipt['closed_by'],self.service.user_id)
        self.assertEqual(self.flow.close_confirm(confirm),receipt)
        self.assertEqual(self.flow.confirm(request),receipt)
        self.assertIsNone(self.flow.pending(dict(project_id=self.pid,site_set_id=self.sid))['attempt'])
        with self.cms.deployment._database() as db:
            row=db.execute('SELECT state,error FROM operations WHERE operation_id=?',(request['operation_id'],)).fetchone()
        self.assertEqual(row,('closed-unverified','Cloudflare mutation outcome is unknown'))
        fresh=self.flow.prepare(dict(project_id=self.pid,site_set_id=self.sid,operation_id=str(uuid4()),expected_head=self.head(),hostname='proofofidea.cz'))
        self.assertIn('plan',fresh)
        self.assertEqual(sum(c[0]=='deploy' for c in self.transport.calls),1)
        from tests.test_publication_cms import FakeCloudflare
        self.transport.deploy=FakeCloudflare.deploy.__get__(self.transport)
        new_request=dict(project_id=self.pid,site_set_id=self.sid,operation_id=fresh['plan']['operation_id'],preview_sha256=fresh['preview_sha256'],approved=True)
        self.assertEqual(self.flow.confirm(new_request)['state'],'completed')
        self.assertEqual(sum(c[0]=='deploy' for c in self.transport.calls),2)

    def test_manual_closure_requires_fresh_observation_and_matching_scope(self):
        request=self.unknown_attempt();preview=self.flow.close_preview(request)
        confirm=dict(request,resolution_sha256=preview['resolution_sha256'],acknowledge_unknown=True)
        with self.assertRaises(ValidationError):self.flow.close_confirm(dict(confirm,site_set_id=str(uuid4())))
        self.transport.provider['version_id']='another-version'
        with self.assertRaisesRegex(ValidationError,'Provider changed'):self.flow.close_confirm(confirm)
        self.assertEqual(self.flow.status(request)['state'],'unknown')

    def test_manual_closure_crash_after_sql_commit_recovers_same_receipt(self):
        request=self.unknown_attempt();preview=self.flow.close_preview(request)
        confirm=dict(request,resolution_sha256=preview['resolution_sha256'],acknowledge_unknown=True)
        def checkpoint(stage):
            if stage=='publication-unknown-closed':raise Crash(stage)
        self.service.checkpoint=checkpoint
        with self.assertRaises(Crash):self.flow.close_confirm(confirm)
        path=self.flow._directory(request['operation_id'])/'intent.json'
        self.assertNotIn('receipt',json.loads(path.read_text()))
        self.service.checkpoint=lambda stage:None
        receipt=self.flow.status(request)
        self.assertEqual(receipt['state'],'closed-unverified')
        self.assertEqual(self.flow.close_confirm(confirm),receipt)
        self.assertEqual(json.loads(path.read_text())['receipt'],receipt)
        self.assertEqual(sum(c[0]=='deploy' for c in self.transport.calls),1)

    def test_observed_success_takes_precedence_over_manual_unknown_closure(self):
        request=self.unknown_attempt();preview=self.flow.close_preview(request)
        intent=json.loads((self.flow._directory(request['operation_id'])/'intent.json').read_text())
        self.transport.provider.update(version_id='observed-version',release_sha256=intent['provider']['plan']['release_sha256'])
        receipt=self.flow.close_confirm(dict(request,resolution_sha256=preview['resolution_sha256'],acknowledge_unknown=True))
        self.assertEqual(receipt['state'],'completed');self.assertTrue(receipt['content_observed_current'])
        self.assertEqual(sum(c[0]=='deploy' for c in self.transport.calls),1)

    def test_unavailable_provider_does_not_close_unknown_operation(self):
        from spikes.publication_cloudflare import CloudflareUnavailable
        request=self.unknown_attempt()
        def unavailable(*args):raise CloudflareUnavailable('Unavailable')
        self.transport.status=unavailable
        with self.assertRaises(CloudflareUnavailable):self.flow.close_preview(request)
        with self.cms.deployment._database() as db:
            self.assertEqual(db.execute('SELECT state FROM operations WHERE operation_id=?',(request['operation_id'],)).fetchone()[0],'unknown')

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
        error=publication_error(ValidationError('Editorial pages, images or list rules changed after generation'))
        self.assertEqual(error['diagnostic'],'draft-changed')
        error=publication_error(CloudflareUnknown('/private/provider/response'))
        self.assertEqual(error['diagnostic'],'publication-outcome-unknown')
        self.assertNotIn('/private',error['error'])

    def test_project_http_unknown_response_requires_refresh_and_hides_provider_details(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from spikes.desktop_ui import DesktopHandler
        handler=SimpleNamespace(path='/v1/project-publication/publish/confirm',server=SimpleNamespace(projects=object()),reply=lambda status,payload:(status,payload))
        with patch('spikes.project_publication_api.dispatch',side_effect=CloudflareUnknown('/private/provider/response')):
            status,payload=DesktopHandler.dispatch_workspace(handler,{})
        self.assertEqual(status,409)
        self.assertEqual(payload['outcome'],'unknown')
        self.assertEqual(payload['retry'],'refresh-state')
        self.assertEqual(payload['diagnostic'],'publication-outcome-unknown')
        self.assertNotIn('/private',json.dumps(payload))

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
