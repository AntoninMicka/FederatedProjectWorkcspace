# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Publication outlives its request and a lost answer is found again (AUDIT-B10)."""
import unittest
from unittest.mock import patch
from uuid import uuid4

from spikes import publication_jobs as jobs
from spikes.content_receive_jobs import ReceiveJobs
from spikes.publication_workflow import PublicationWorkflow
from spikes.request_ownership import ProjectBusy
from tests import test_project_publication as fixtures
from tests.test_publication_cancellation import Stalled


class PublicationJobTests(unittest.TestCase):
    head = fixtures.ProjectPublicationTests.head
    save = fixtures.ProjectPublicationTests.save

    def setUp(self):
        fixtures.ProjectPublicationTests.setUp(self)
        self.cms.deployment_configure(dict(portal_id='main', provider='cloudflare', account_id='a'*32,
            worker_name='publication', api_token='x'*32))
        self.flow = PublicationWorkflow(self.service)
        self.scope = dict(project_id=self.pid, site_set_id=self.sid)
        self.request = dict(self.scope, operation_id=str(uuid4()), expected_head=self.head(),
                            hostname='proofofidea.cz')
        self.restart()

    def restart(self):
        """The registry dies with its process; durable state does not."""
        registry = patch.object(jobs, 'JOBS', ReceiveJobs(describe_error=jobs.failure))
        registry.start(); self.addCleanup(registry.stop)

    def run_job(self, action, request, *, wait=20):
        with patch.object(jobs, 'ANSWER_WITHIN', wait):
            return jobs.run(self.service, 'publish/'+action, request,
                            getattr(PublicationWorkflow(self.service), action))

    def confirmation(self, preview):
        return dict({k: self.request[k] for k in ('project_id', 'site_set_id', 'operation_id')},
                    preview_sha256=preview['preview_sha256'], approved=True)

    def finish(self, handle):
        key = jobs._key(self.service, self.request, handle)
        self.assertTrue(jobs.JOBS.find(self.cms.state_dir, key).done.wait(20))
        return jobs.progress(self.service, dict(project_id=self.pid, job=handle))

    def stalled(self, name):
        stalled = Stalled(self.transport, name); self.addCleanup(stalled.release.set); return stalled

    def test_long_preparation_answers_early_and_finishes_without_its_request(self):
        stalled = self.stalled('status')
        running = self.run_job('prepare', self.request, wait=.05)
        self.assertEqual(running['state'], 'running')
        self.assertTrue(stalled.entered.wait(5))
        joined = self.run_job('prepare', self.request, wait=.05)
        self.assertEqual(joined['job'], running['job'])
        with self.assertRaises(ProjectBusy) as busy:
            self.run_job('prepare', dict(self.request, operation_id=str(uuid4())), wait=.05)
        self.assertEqual(busy.exception.outcome, 'not-started')
        stalled.release.set(); preview = self.finish(running['job'])
        self.assertEqual(preview, self.flow.prepare(self.request))
        self.assertEqual(sum(call[0] == 'deploy' for call in self.transport.calls), 0)

    def test_lost_answer_offers_the_same_preparation_without_consent_or_second_build(self):
        preview = self.run_job('prepare', self.request); self.restart()
        found = self.flow.pending(self.scope)
        self.assertIsNone(found['attempt'])
        self.assertEqual(found['preparation'], dict(request=self.request, state='awaiting-confirmation',
                                                    preview_sha256=preview['preview_sha256']))
        head = self.head()
        with patch.object(self.service, 'generate', side_effect=AssertionError('second build')):
            self.assertEqual(self.run_job('prepare', found['preparation']['request']), preview)
        self.assertEqual(self.head(), head)
        self.assertFalse(self.service.status(self.pid)['releases'][0]['approved'])

    def test_changed_cancelled_or_confirmed_preparation_is_not_offered(self):
        preview = self.run_job('prepare', self.request)
        self.save(title='Changed after preparation')
        self.assertIsNone(self.flow.pending(self.scope)['preparation'])
        self.request.update(operation_id=str(uuid4()), expected_head=self.head())
        preview = self.run_job('prepare', self.request)
        self.assertIsNotNone(self.flow.pending(self.scope)['preparation'])
        self.flow.cancel(self.confirmation(preview))
        self.assertEqual(self.flow.pending(self.scope), dict(attempt=None, preparation=None))

    def test_lost_process_leaves_a_truthful_state_and_a_single_effect(self):
        confirm = self.confirmation(self.run_job('prepare', self.request))
        stalled = self.stalled('deploy')
        running = self.run_job('confirm', confirm, wait=.05)
        self.assertEqual(running['state'], 'running'); self.assertTrue(stalled.entered.wait(20))
        previous = jobs.JOBS; self.restart()
        self.assertEqual(jobs.progress(self.service, dict(project_id=self.pid, job=running['job']))['state'], 'absent')
        self.assertEqual(self.flow.status(confirm)['state'], 'dispatching')
        self.assertIsNotNone(self.flow.pending(self.scope)['attempt'])
        stalled.release.set(); self.assertTrue(previous.drain(20))
        self.assertEqual(self.run_job('confirm', confirm)['state'], 'completed')
        self.assertEqual(sum(call[0] == 'deploy' for call in self.transport.calls), 1)

    def test_failure_is_typed_and_a_new_request_runs_again(self):
        stale = dict(self.request, expected_head='0'*40)
        for _ in range(2):
            with self.assertRaises(jobs.PublicationJobFailed) as failed: self.run_job('prepare', stale)
            status, answer = failed.exception.answer
            self.assertEqual((status, answer['diagnostic']), (422, 'draft-changed'))

    def test_job_of_another_user_is_not_observable(self):
        self.run_job('prepare', self.request)
        handle = 'prepare:'+self.request['operation_id']
        self.assertNotEqual(jobs.progress(self.service, dict(project_id=self.pid, job=handle)).get('state'), 'absent')
        original, self.service.user_id = self.service.user_id, str(uuid4())
        self.addCleanup(setattr, self.service, 'user_id', original)
        with patch.object(self.service, '_authorize'), patch.object(self.service, '_admin'):
            self.assertEqual(jobs.progress(self.service, dict(project_id=self.pid, job=handle))['state'], 'absent')


if __name__ == '__main__':
    unittest.main()
