# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Cancellation and status stay available while a publication runs (AUDIT-B9-T2)."""
import threading
import time
import unittest
from uuid import uuid4

from spikes.metadata import ValidationError
from spikes.publication_cloudflare import CloudflareUnknown
from spikes.publication_workflow import PublicationWorkflow, publication_error
from spikes.request_ownership import bounded_project_requests
from tests import test_project_publication as fixtures
from tests import test_publication_domains as domain_fixtures
from tests.test_publication_cms import Crash


class Stalled:
    """Block one provider call until released; every other call is unchanged."""
    def __init__(self, transport, name):
        self.entered, self.release = threading.Event(), threading.Event()
        original = getattr(transport, name)
        def call(*args, **kwargs):
            if not self.entered.is_set():
                self.entered.set()
                if not self.release.wait(20): raise AssertionError('Provider was not released')
            return original(*args, **kwargs)
        setattr(transport, name, call)


class PublicationCancellationTests(unittest.TestCase):
    setUp = fixtures.ProjectPublicationTests.setUp
    head = fixtures.ProjectPublicationTests.head
    save = fixtures.ProjectPublicationTests.save
    generate = fixtures.ProjectPublicationTests.generate

    def prepare(self):
        self.cms.deployment_configure(dict(portal_id='main', provider='cloudflare', account_id='a'*32,
            worker_name='publication', api_token='x'*32))
        self.flow = PublicationWorkflow(self.service)
        request = dict(project_id=self.pid, site_set_id=self.sid, operation_id=str(uuid4()),
                       expected_head=self.head(), hostname='proofofidea.cz')
        preview = self.flow.prepare(request)
        return dict({k: request[k] for k in ('project_id', 'site_set_id', 'operation_id')},
                    preview_sha256=preview['preview_sha256'], approved=True)

    def deploys(self):
        return sum(call[0] == 'deploy' for call in self.transport.calls)

    def background(self, call, *args):
        result = []
        def run():
            try: result.append(call(*args))
            except BaseException as exc: result.append(exc)
        thread = threading.Thread(target=run); thread.start()
        self.addCleanup(thread.join, 25)
        return thread, result

    def timed(self, call, *args):
        started = time.monotonic()
        with bounded_project_requests(): value = call(*args)
        return value, time.monotonic() - started

    def pending(self):
        return self.flow.pending({k: self.confirm[k] for k in ('project_id', 'site_set_id')})['attempt']

    def test_cancel_and_status_answer_while_the_provider_is_stalled(self):
        self.confirm = confirm = self.prepare()
        stalled = Stalled(self.transport, 'status')
        thread, result = self.background(self.flow.confirm, confirm)
        try:
            self.assertTrue(stalled.entered.wait(15))
            status, waited = self.timed(self.flow.status, confirm)
            self.assertEqual(status['state'], 'prepared'); self.assertLess(waited, 1)
            cancelled, waited = self.timed(self.flow.cancel, confirm)
            self.assertEqual(cancelled['state'], 'abandoned'); self.assertFalse(cancelled['dispatched'])
            self.assertLess(waited, 1)
            self.assertEqual(self.timed(self.flow.status, confirm)[0]['state'], 'abandoned')
        finally:
            stalled.release.set(); thread.join(20)
        self.assertIsInstance(result[0], ValidationError)
        self.assertEqual(publication_error(result[0])['diagnostic'], 'publication-cancelled')
        self.assertEqual(self.deploys(), 0)
        self.assertIsNone(self.pending())
        with self.assertRaises(ValidationError): self.flow.confirm(confirm)
        self.assertEqual(self.deploys(), 0)

    def test_running_dispatch_reports_its_phase_and_refuses_cancellation(self):
        confirm = self.prepare()
        stalled = Stalled(self.transport, 'deploy')
        thread, result = self.background(self.flow.confirm, confirm)
        try:
            self.assertTrue(stalled.entered.wait(20))
            observations = sum(call[0] == 'status' for call in self.transport.calls)
            status, waited = self.timed(self.flow.status, confirm)
            self.assertEqual(status['state'], 'dispatching'); self.assertLess(waited, 1)
            self.assertEqual(sum(call[0] == 'status' for call in self.transport.calls), observations)
            with self.assertRaisesRegex(ValidationError, 'reconciliation'):
                self.timed(self.flow.cancel, confirm)
        finally:
            stalled.release.set(); thread.join(20)
        self.assertEqual(result[0]['state'], 'completed')
        self.assertEqual(self.flow.status(confirm), result[0])

    def test_two_confirmations_have_a_single_effect(self):
        confirm = self.prepare()
        runs = [self.background(self.flow.confirm, confirm) for _ in range(2)]
        for thread, _ in runs: thread.join(20)
        self.assertEqual(runs[0][1], runs[1][1]); self.assertEqual(runs[0][1][0]['state'], 'completed')
        self.assertEqual(self.deploys(), 1)

    def test_cancellation_at_every_boundary_before_dispatch_prevents_the_effect(self):
        for stage in ('publication-workflow-approved', 'publication-workflow-before-activation',
                      'publication-workflow-activated', 'deployment-plan-ready',
                      'deployment-snapshot-ready', 'deployment-prepared'):
            with self.subTest(stage=stage):
                self.setUp(); confirm = self.prepare(); reached = []
                def checkpoint(name):
                    if name == stage and not reached:
                        reached.append(name); self.timed(self.flow.cancel, confirm)
                self.service.checkpoint = checkpoint
                with self.assertRaises(ValidationError) as error: self.flow.confirm(confirm)
                self.assertEqual(reached, [stage])
                self.assertEqual(publication_error(error.exception)['diagnostic'], 'publication-cancelled')
                self.assertEqual(self.deploys(), 0)
                self.assertFalse(self.cms.deployment._has_pending())

    def test_crash_at_every_boundary_keeps_cancellation_or_resumes_once(self):
        for stage in ('publication-workflow-approved', 'publication-workflow-before-activation',
                      'publication-workflow-activated', 'deployment-snapshot-ready', 'deployment-prepared'):
            for cancel in (True, False):
                with self.subTest(stage=stage, cancel=cancel):
                    self.setUp(); confirm = self.prepare()
                    def checkpoint(name):
                        if name == stage: raise Crash()
                    self.service.checkpoint = checkpoint
                    with self.assertRaises(Crash): self.flow.confirm(confirm)
                    self.service.checkpoint = lambda name: None
                    self.flow = PublicationWorkflow(self.service)
                    if cancel:
                        self.flow.cancel(confirm)
                        with self.assertRaises(ValidationError): self.flow.confirm(confirm)
                    else:
                        self.assertEqual(self.flow.confirm(confirm)['state'], 'completed')
                    self.assertEqual(self.deploys(), 0 if cancel else 1)

    def test_crash_after_the_recorded_cancellation_never_dispatches(self):
        self.confirm = confirm = self.prepare()
        def checkpoint(name):
            if name == 'publication-cancel-recorded': raise Crash()
        self.service.checkpoint = checkpoint
        with self.assertRaises(Crash): self.flow.cancel(confirm)
        self.service.checkpoint = lambda name: None
        self.flow = PublicationWorkflow(self.service)
        self.assertIsNone(self.pending())
        self.assertEqual(self.flow.status(confirm)['state'], 'abandoned')
        with self.assertRaises(ValidationError): self.flow.confirm(confirm)
        self.assertEqual(self.deploys(), 0)
        self.assertEqual(self.flow.cancel(confirm)['state'], 'abandoned')

    def test_observation_records_only_operations_dispatched_before_it(self):
        confirm = self.prepare(); self.transport.fail = True
        with self.assertRaises(CloudflareUnknown): self.flow.confirm(confirm)
        deployment = self.cms.deployment
        with deployment._writer(): deployment._reconcile(self.transport.provider, observed=frozenset())
        self.assertEqual(deployment._unsettled(), {confirm['operation_id']})
        self.assertEqual(self.flow.status(confirm)['state'], 'completed')
        self.assertFalse(deployment._unsettled()); self.assertEqual(self.deploys(), 1)


class DomainCancellationTests(unittest.TestCase):
    setUp = domain_fixtures.DomainTests.setUp
    head = domain_fixtures.DomainTests.head
    save = domain_fixtures.DomainTests.save
    change = domain_fixtures.DomainTests.change
    request = domain_fixtures.DomainTests.request

    def test_cancelled_domain_change_loses_the_dispatch_claim(self):
        request = self.request(self.change()); reached = []
        cancel = dict(self.scope, operation_id=request['operation_id'], confirmed=True)
        def checkpoint(stage):
            if stage == 'domain-prepared' and not reached:
                reached.append(stage)
                with bounded_project_requests(): self.domains.cancel(cancel)
        self.cms.deployment.checkpoint = checkpoint
        with self.assertRaisesRegex(ValidationError, 'cancelled'): self.domains.confirm(request)
        self.assertEqual(reached, ['domain-prepared']); self.assertFalse(self.transport.records)
        with self.assertRaises(ValidationError): self.domains.confirm(request)
        self.assertFalse(self.transport.records)


if __name__ == '__main__':
    unittest.main()
