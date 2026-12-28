# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Only unnamed, old and confirmed local releases are removed (AUDIT-B13-T2)."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from uuid import uuid4

from spikes import publication_release as releases
from spikes.metadata import ValidationError
from spikes.publication_cleanup import KEEP_DAYS, KEEP_NEWEST, PublicationCleanup
from spikes.publication_cloudflare import CloudflareUnavailable
from spikes.publication_workflow import PublicationWorkflow
from tests import test_project_publication as fixtures
from tests.test_publication_cms import Crash


class PublicationCleanupTests(unittest.TestCase):
    head = fixtures.ProjectPublicationTests.head
    save = fixtures.ProjectPublicationTests.save

    def setUp(self):
        fixtures.ProjectPublicationTests.setUp(self)
        self.cms.deployment_configure(dict(portal_id='main', provider='cloudflare', account_id='a'*32,
            worker_name='publication', api_token='x'*32))
        self.flow = PublicationWorkflow(self.service)
        self.store = self.cms._root()/'publication-releases'
        # Everything below is judged from a day when each release is old.
        self.later = time.time()+(KEEP_DAYS+1)*86400
        self.cleanup = PublicationCleanup(self.service, clock=lambda: self.later)
        self.request = dict(project_id=self.pid)

    def release(self, text, store='publication-releases', age=0):
        with tempfile.TemporaryDirectory() as temporary:
            page = Path(temporary)/'sites/host.example.test/index.html'; page.parent.mkdir(parents=True)
            page.write_text(text)
            value = releases.publish(self.cms._root()/store, 'a'*64, page.parents[1], ['host.example.test'], 'b'*64)
        path = self.cms._root()/store/value.release_id; os.utime(path, (time.time()-age,)*2)
        return value.release_id

    def publish(self):
        request = dict(project_id=self.pid, site_set_id=self.sid, operation_id=str(uuid4()),
                       expected_head=self.head(), hostname='proofofidea.cz')
        preview = self.flow.prepare(request)
        confirm = dict({k: request[k] for k in ('project_id', 'site_set_id', 'operation_id')},
                       preview_sha256=preview['preview_sha256'], approved=True)
        return preview['plan']['release_id'], confirm

    def offered(self): return {i['release_id'] for i in self.cleanup.preview(self.request)['plan']['items']}

    def confirm(self):
        preview = self.cleanup.preview(self.request)
        return self.cleanup.confirm(dict(self.request, preview_sha256=preview['preview_sha256'], approved=True))

    def test_every_protected_group_stays_and_only_unused_releases_go(self):
        first, confirm = self.publish(); self.flow.confirm(confirm)            # deployed, now a return point
        self.save(title='Second'); second, confirm = self.publish(); self.flow.confirm(confirm)  # live
        self.save(title='Third'); third, _ = self.publish()                    # recent preparation
        self.later = time.time()+60
        old = [self.release(f'old {n}', age=(KEEP_DAYS+1+n)*86400) for n in range(4)]
        live = self.release('deployed elsewhere', age=(KEEP_DAYS+9)*86400)
        preview = self.release('preview', store='publication-graph-previews', age=2*86400)
        fresh = self.release('fresh preview', store='publication-graph-previews')
        self.transport.provider['release_sha256'] = live
        self.assertEqual(self.offered(), {*old, preview})
        result = self.confirm()
        self.assertEqual(result['removed'], 5); self.assertGreater(result['freed_bytes'], 0)
        left = {path.name for path in self.store.iterdir()}
        self.assertEqual(left, {first, second, third, live})
        for release in left: releases.verify(self.store/release, release)
        self.assertTrue((self.cms._root()/'publication-graph-previews'/fresh).exists())
        self.assertEqual(list((self.cms._root()/'publication-removing').iterdir()), [])

    def test_unfinished_publication_and_newest_releases_are_kept(self):
        release, confirm = self.publish()
        self.service.checkpoint = lambda stage: (_ for _ in ()).throw(Crash()) if stage == 'deployment-prepared' else None
        with self.assertRaises(Crash): self.flow.confirm(confirm)
        self.service.checkpoint = lambda stage: None
        others = [self.release(f'old {n}', age=n*60) for n in range(KEEP_NEWEST+2)]
        offered = self.offered()
        self.assertNotIn(release, offered); self.assertTrue(offered); self.assertLess(len(offered), len(others))
        self.confirm(); self.assertEqual(self.flow.confirm(confirm)['state'], 'completed')

    def test_nothing_is_removed_without_consent_live_identity_or_a_current_preview(self):
        for number in range(5): self.release(f'old {number}', age=number*60)
        before = {path.name for path in self.store.iterdir()}
        preview = self.cleanup.preview(self.request)
        request = dict(self.request, preview_sha256=preview['preview_sha256'], approved=True)
        with self.assertRaises(ValidationError): self.cleanup.confirm(dict(request, approved=False))
        with self.assertRaises(ValidationError): self.cleanup.confirm(dict(request, preview_sha256='0'*64))
        self.release('appeared meanwhile', age=9999); before.add(max({p.name for p in self.store.iterdir()}-before))
        with self.assertRaisesRegex(ValidationError, 'preview changed'): self.cleanup.confirm(request)
        def unavailable(*args): raise CloudflareUnavailable('Offline')
        self.transport.status = unavailable
        with self.assertRaisesRegex(ValueError, 'live release'): self.cleanup.preview(self.request)
        self.assertEqual({path.name for path in self.store.iterdir()}, before)

    def test_interrupted_cleanup_leaves_only_complete_releases_and_finishes_later(self):
        for number in range(6): self.release(f'old {number}', age=number*60)
        def crash(stage):
            if stage == 'publication-cleanup-detached': raise Crash()
        self.service.checkpoint = crash
        with self.assertRaises(Crash): self.confirm()
        self.service.checkpoint = lambda stage: None
        for path in self.store.iterdir(): releases.verify(path, path.name)
        self.assertEqual(len(list((self.cms._root()/'publication-removing').iterdir())), 1)
        self.confirm()
        self.assertEqual(list((self.cms._root()/'publication-removing').iterdir()), [])
        self.assertEqual(len(list(self.store.iterdir())), KEEP_NEWEST)


if __name__ == '__main__':
    unittest.main()
