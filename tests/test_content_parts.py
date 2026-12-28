# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Projects above one bundle travel in validated slices (AUDIT-B12)."""
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
from uuid import uuid4

from spikes import content_parts as parts
from spikes import federation_sync as sync
from spikes.network_backend import ProbeHandler
from spikes.projects import Projects
from spikes.sync_refusal import stored_reason
from tests import test_federation_sync as fixtures
from tests.fixtures import encoded, markdown, metadata

LIMIT, PART, SIZE = 200_000, 90_000, 30_000


class ContentPartTests(unittest.TestCase):
    state = fixtures.FederationSyncTests.state
    change = fixtures.FederationSyncTests.change
    serve_peer_over_tls = fixtures.FederationSyncTests.serve_peer_over_tls

    def setUp(self):
        fixtures.FederationSyncTests.setUp(self)
        self.serve_peer_over_tls()
        for target, value in ((sync, LIMIT), (parts, LIMIT)):
            limit = patch.object(target, 'MAX_BUNDLE', value); limit.start(); self.addCleanup(limit.stop)
        limit = patch.object(parts, 'MAX_PART', PART); limit.start(); self.addCleanup(limit.stop)
        self.posts = []
        original = parts._post
        def record(service, peer, ca, local_id, project_id, action, **fields):
            self.posts.append((action, tuple(fields.get('tips', ()))))
            return original(service, peer, ca, local_id, project_id, action, **fields)
        spy = patch.object(parts, '_post', record); spy.start(); self.addCleanup(spy.stop)

    def grow(self, index, commits=12, size=SIZE):
        workspace = Projects(self.nodes[index]).workspace(self.project_id)
        for number in range(commits):
            entity = str(uuid4())
            meta = metadata(title=f'Source {number}', entity_id=entity, file='source.pdf')
            meta.update(kind='source', provenance='external')
            workspace.apply({f'artifacts/{entity}/source.pdf': os.urandom(size),
                             f'artifacts/{entity}/metadata.json': encoded(meta)},
                            author_name='Tester', author_email='test@example.invalid', message='Source')
        return workspace.git.head()

    def run_sync(self, **options):
        return sync.synchronize(self.nodes[0], self.node_ids[1], self.project_id, deployment='web', **options)

    def head(self, index):
        return Projects(self.nodes[index]).workspace(self.project_id).git.head()

    def quarantines(self, index):
        root = sync.private_root(self.nodes[index]) / 'content-parts'
        return list(root.iterdir()) if root.exists() else []

    def pushed(self):
        return [tips for action, tips in self.posts if action == 'push']

    def lose_exchange(self):
        """Every part arrives, only the publishing exchange is lost."""
        original = sync.encode_body
        def lost(envelope, payload):
            if 'exchange' in envelope: raise ConnectionResetError('Lost before upload')
            return original(envelope, payload)
        with patch.object(sync, 'encode_body', lost), self.assertRaises(ConnectionResetError): self.run_sync()
        self.assertGreater(len(self.pushed()), 2)

    def assertConverged(self, head):
        self.assertEqual([self.head(0), self.head(1)], [head, head])
        self.assertEqual([self.quarantines(0), self.quarantines(1)], [[], []])
        with sync._database(self.nodes[0]) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM outbound').fetchone()[0], 0)

    def test_large_project_reaches_a_node_without_it_and_then_only_differences_travel(self):
        head = self.grow(0)
        self.assertEqual(self.run_sync()['state'], 'idle')
        self.assertConverged(head); self.assertGreater(len(self.pushed()), 2)
        self.posts.clear(); head = self.grow(0, commits=1)
        self.assertEqual(self.run_sync()['state'], 'idle')
        self.assertConverged(head); self.assertEqual(self.pushed(), [])
        self.posts.clear()
        self.assertEqual(self.run_sync()['state'], 'idle'); self.assertEqual(self.posts, [])

    def test_large_answer_is_pulled_in_parts(self):
        self.assertEqual(self.run_sync()['state'], 'idle'); self.assertEqual(self.posts, [])
        head = self.grow(1)
        self.assertEqual(self.run_sync()['state'], 'idle')
        self.assertConverged(head)
        self.assertGreater(sum(action == 'pull' for action, _ in self.posts), 2)

    def test_divergence_of_large_histories_keeps_both_heads(self):
        self.run_sync()
        heads = self.grow(0), self.grow(1)
        self.assertEqual(self.run_sync()['state'], 'conflict')
        self.assertEqual((self.head(0), self.head(1)), heads)
        for index in range(2):
            git = Projects(self.nodes[index]).workspace(self.project_id).git
            incoming = git.run('for-each-ref', '--format=%(objectname)', 'refs/federation/incoming/').stdout.split()
            self.assertEqual(incoming, [heads[1 - index]])

    def test_interruption_and_cancellation_continue_without_repeating_parts(self):
        head = self.grow(0); allowed = [2]
        original = parts._post
        def failing(service, peer, ca, local_id, project_id, action, **fields):
            result = original(service, peer, ca, local_id, project_id, action, **fields)
            if action == 'push':
                allowed[0] -= 1
                if allowed[0] == 0: raise ConnectionResetError('Lost answer after the part was stored')
            return result
        with patch.object(parts, '_post', failing), self.assertRaises(ConnectionResetError): self.run_sync()
        self.assertIsNone(sync._binding(self.nodes[1], self.project_id), 'No partial project')
        with self.assertRaises(sync.SyncCancelled):
            self.run_sync(cancelled=lambda: len(self.pushed()) >= 3)
        self.assertIsNone(sync._binding(self.nodes[1], self.project_id))
        self.assertEqual(self.run_sync()['state'], 'idle')
        self.assertConverged(head)
        self.assertEqual(len(self.pushed()), len(set(self.pushed())), 'A stored part is never sent again')

    def test_failure_after_publication_replays_the_same_exchange(self):
        head = self.grow(0); original, failures = sync._apply_verified_history, []
        def crash(node, *args, **kwargs):
            result = original(node, *args, **kwargs)
            if Path(node) == self.nodes[1] and not failures:
                failures.append(1); raise OSError('Interrupted before the answer')
            return result
        with patch.object(sync, '_apply_verified_history', crash):
            with self.assertRaises(sync.SyncRejected): self.run_sync()
            with sync._database(self.nodes[0]) as db:
                operation = db.execute('SELECT operation_id FROM outbound').fetchone()
            sent = len(self.posts)
            self.assertEqual(self.run_sync()['state'], 'idle')
        self.assertEqual(len(self.posts), sent, 'Recovery needs no further part')
        with sync._database(self.nodes[1]) as db:
            self.assertEqual(db.execute('SELECT operation_id FROM inbound').fetchall(), [operation])
        self.assertConverged(head)

    def test_lost_quarantine_restarts_with_a_new_exchange(self):
        head = self.grow(0)
        self.lose_exchange()
        self.posts.clear()
        parts.clear(self.nodes[1], self.node_ids[0], self.project_id)
        self.assertEqual(self.run_sync()['state'], 'idle'); self.assertConverged(head)
        self.assertGreater(len(self.pushed()), 2)

    def test_damaged_part_is_refused_and_stores_nothing(self):
        self.grow(0); original = parts.pack_slice
        def damaged(*args):
            raw = bytearray(original(*args)); raw[-40] ^= 1; return bytes(raw)
        with patch.object(parts, 'pack_slice', damaged), self.assertRaisesRegex(sync.SyncRejected, 'content-invalid'):
            self.run_sync()
        git = parts.quarantine(self.nodes[1], self.node_ids[0], self.project_id)
        self.assertEqual(parts.known(git, []), [])
        self.assertEqual(git.run('for-each-ref').stdout, '')

    def test_older_peer_is_named_and_nothing_is_sent(self):
        self.grow(0); original = ProbeHandler.do_POST
        def older(handler):
            return handler.send_error(404) if handler.path == parts.PATH else original(handler)
        with patch.object(ProbeHandler, 'do_POST', older), \
                self.assertRaisesRegex(sync.SyncRejected, 'peer-parts-unsupported'):
            self.run_sync()
        self.assertEqual(self.pushed(), [])

    def test_local_only_history_never_leaves_in_a_part(self):
        self.grow(0)
        workspace = Projects(self.nodes[0]).workspace(self.project_id); entity = str(uuid4())
        meta = dict(metadata(title='Private', entity_id=entity), privacy='local-only')
        workspace.apply({f'artifacts/{entity}/document.md': markdown(meta)}, author_name='Tester',
                        author_email='test@example.invalid', message='Private')
        with self.assertRaises(ValueError) as caught: self.run_sync()
        self.assertEqual(stored_reason('error', str(caught.exception)), 'privacy-local-only')
        self.assertEqual(self.pushed(), [])

    def test_storage_limit_and_foreign_or_changed_requests_are_refused(self):
        self.grow(0)
        with patch.object(parts, 'MAX_QUARANTINE', 1000), self.assertRaises(sync.SyncRejected): self.run_sync()
        service = self.services[0]; peer = next(p for p in self.state(0)['peers'] if p['id'] == self.node_ids[1])
        request = dict(parts._message(self.node_ids[0], peer['id'], self.project_id, have=[], action='state',
                                      nonce=str(uuid4()), sharing_level='same-team'))
        envelope = sync._signature(service.root, request, self.node_ids[0], 'content_part')
        self.assertEqual(parts.receive(self.services[1], envelope, b'')[1], b'')
        changed = json.loads(json.dumps(envelope)); changed['content_part']['project_id'] = str(uuid4())
        for bad, payload in ((changed, b''), (envelope, b'extra')):
            with self.assertRaises((ValueError, subprocess.SubprocessError)): parts.receive(self.services[1], bad, payload)

    def test_abandoned_quarantine_is_swept_but_an_unfinished_exchange_keeps_it(self):
        self.grow(0)
        self.lose_exchange()
        later = parts.time.time() + parts.ABANDONED_AFTER + 60
        for index in range(2): parts.sweep(self.nodes[index], now=later)
        self.assertEqual((len(self.quarantines(0)), len(self.quarantines(1))), (1, 0))


if __name__ == '__main__':
    unittest.main()
