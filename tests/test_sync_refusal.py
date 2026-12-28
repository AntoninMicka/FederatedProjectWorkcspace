# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""AUDIT-B11: every sync failure waits or stops, and a refusal has a reason."""
import json
from pathlib import Path
import shutil
import sqlite3
import ssl
import subprocess
from types import SimpleNamespace
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from uuid import uuid4

from tests import test_federation_sync as fixtures
from tests import test_sync_fingerprint as fingerprint
from spikes.administration import AccessDenied
from spikes.content_receive_jobs import error_frame
from spikes.federation_sync import (
    ContentSyncControl, PeerTimeout, SyncBusy, SyncRejected, _database, _prepare, SyncReceiver)
from spikes.project_chat_sync import _mapping_rows
from spikes.sync_refusal import CODES, REJECTED, TOO_LARGE, peer_code, refusing, stored_reason
from spikes.sync_retry import AutomaticRetry
from spikes.web_administration import ADMIN_JS

LOCAL = {'fingerprint': 'a' * 64, 'policy': 'b' * 64}
REMOTE = {'fingerprint': 'c' * 64, 'policy': 'd' * 64}


class PacingTests(unittest.TestCase):
    """Scheduler decisions only; no network, Git or stored state."""
    def setUp(self):
        self.retry, self.clock = AutomaticRetry(), [1000.0]
        self.control = ContentSyncControl.__new__(ContentSyncControl)
        self.control.node, self.control.service = Path('/tmp/pacing-node'), object()
        self.local, self.remote = dict(LOCAL), dict(REMOTE)
        self.calls = []
        self.error = None

        def synchronize(peer, project, **_):
            self.calls.append(project)
            if project == 'broken' and self.error is not None: raise self.error

        @contextmanager
        def database(_node):
            db = sqlite3.connect(':memory:')
            db.execute('CREATE TABLE confirmed_states(peer_id,project_id,local_state,remote_state)')
            db.execute('CREATE TABLE outbound(peer_id,project_id)')
            yield db
            db.close()
        rows = [dict(peer_id='peer', project_id=p, eligible=True) for p in ('broken', 'healthy')]
        for item in (
                patch('spikes.federation_sync.automatic_retry', self.retry),
                patch('spikes.sync_retry.time.monotonic', side_effect=lambda: self.clock[0]),
                patch('spikes.federation_sync._database', database),
                patch('spikes.sync_fingerprint.probe', side_effect=lambda *a, **k: {
                    'broken': dict(self.remote), 'healthy': dict(REMOTE)}),
                patch('spikes.sync_fingerprint.collect', side_effect=lambda s, peer, project: dict(self.local)),
                patch.object(self.control, 'settings', return_value={'automatic_enabled': True}),
                patch.object(self.control, 'candidates', return_value=rows),
                patch.object(self.control, 'synchronize', side_effect=synchronize)):
            item.start(); self.addCleanup(item.stop)
        self.key = (str(self.control.node), 'peer', 'broken')

    def round(self):
        before = len(self.calls)
        self.control.run_automatic()
        done = self.calls[before:]
        self.assertIn('healthy', done, 'One failing project must not stop the others')
        return 'broken' in done

    def test_transient_classes_wait_with_growing_delay(self):
        for error in (TimeoutError(), PeerTimeout('late'), ConnectionRefusedError(), OSError('disk'),
                      ssl.SSLCertVerificationError('certificate'), SyncBusy(), RuntimeError('unknown'),
                      sqlite3.OperationalError('locked'), subprocess.CalledProcessError(1, 'git')):
            with self.subTest(error=type(error).__name__):
                self.retry.succeeded(self.key); self.error = error
                self.assertTrue(self.round())
                self.assertIsNone(self.retry.fence(self.key))
                self.assertEqual(self.retry.remaining(self.key), 60)
                self.assertFalse(self.round())
                self.clock[0] += 60
                self.assertTrue(self.round())
                self.assertEqual(self.retry.remaining(self.key), 120)

    def test_definite_classes_stop_until_content_policy_or_peer_changes(self):
        changes = (lambda: self.local.update(fingerprint='1' * 64),
                   lambda: self.local.update(policy='2' * 64),
                   lambda: self.remote.update(fingerprint='3' * 64),
                   lambda: self.remote.update(policy='4' * 64))
        for error in (ValueError(TOO_LARGE), SyncRejected(REJECTED), AccessDenied('no longer shared')):
            for change in changes:
                with self.subTest(error=str(error)):
                    self.local.update(LOCAL); self.remote.update(REMOTE)
                    self.retry.succeeded(self.key); self.error = error
                    self.assertTrue(self.round())
                    for _ in range(5):
                        self.clock[0] += 900
                        self.assertFalse(self.round())
                    self.assertEqual(self.retry.remaining(self.key), 0)
                    change()
                    self.assertTrue(self.round())
                    self.assertFalse(self.round())
                    change(); self.local['fingerprint'] = '9' * 64; self.error = None
                    self.assertTrue(self.round())
                    self.assertIsNone(self.retry.fence(self.key))

    def test_transfer_limit_change_releases_an_oversized_project(self):
        self.error = ValueError(TOO_LARGE)
        self.assertTrue(self.round()); self.assertFalse(self.round())
        with patch('spikes.federation_sync.MAX_BUNDLE', 128 * 1024 * 1024):
            self.assertTrue(self.round())

    def test_only_a_refusal_is_rechecked_without_a_visible_change(self):
        for error, expected in ((SyncRejected(REJECTED), True), (ValueError(TOO_LARGE), False)):
            self.retry.succeeded(self.key); self.error = error
            self.assertTrue(self.round())
            self.clock[0] += 6 * 3600
            self.assertEqual(self.round(), expected)

    def test_unreadable_local_state_never_becomes_a_permanent_stop(self):
        self.error = SyncRejected(REJECTED)
        with patch('spikes.sync_fingerprint.probe', return_value=None), \
                patch('spikes.sync_fingerprint.collect', side_effect=OSError('unreadable')):
            self.assertTrue(self.round())
        self.assertIsNone(self.retry.fence(self.key))
        self.assertEqual(self.retry.remaining(self.key), 60)


class ReasonTests(unittest.TestCase):
    def test_only_closed_codes_cross_the_boundary(self):
        for code in CODES:
            with self.assertRaises(ValueError) as caught, refusing(code):
                raise ValueError('/private/path secret')
            frame = error_frame(caught.exception)
            self.assertEqual((frame['status'], frame['reason']), (422, code))
            self.assertNotIn('secret', json.dumps(frame))
            self.assertEqual(peer_code(json.dumps(frame).encode()), code)
            self.assertEqual(stored_reason('rejected', f'{REJECTED}: {code}'), code)
        self.assertNotIn('reason', error_frame(ValueError('unverified sender')))
        for body in (b'', b'[]', b'{"reason":"secret"}', b'{"reason":["content-invalid"]}',
                     b'{"error":"Content sync request rejected"}', b' ' * 5000):
            self.assertIsNone(peer_code(body))
        self.assertEqual(stored_reason('error', TOO_LARGE), 'bundle-too-large')
        self.assertIsNone(stored_reason('rejected', REJECTED + ': <img>'))
        for privacy, reason in (('local-only', 'privacy-local-only'), ('confidential', 'privacy-not-shared')):
            self.assertEqual(stored_reason('error', f'Transfer grant does not allow {privacy} entity x in commit y'), reason)

    def test_first_phase_wins(self):
        with self.assertRaises(ValueError) as caught:
            with refusing('content-invalid'), refusing('chat-recipient-missing'):
                raise ValueError('x')
        self.assertEqual(caught.exception.sync_refusal, 'chat-recipient-missing')

    def test_automatic_account_binding_needs_membership_only_on_a_server(self):
        """The asymmetry behind a refused new project: the client maps its
        account to every project, the server only to projects of the account."""
        account = {'memberships': {'old': 'editor'}}
        peer = dict(id='peer', trust='approved', relationship_type='client-server',
                    sharing_level='same-team', account_binding=dict(local_user_id='l', remote_user_id='r'))
        def rows(deployment, project):
            @contextmanager
            def read():
                yield None, dict(node_id='node', mappings=[], peers=[peer]), None, None
            return _mapping_rows(SimpleNamespace(deployment=deployment, read_current=read,
                local_account=lambda state, user: account), 'peer', project)[1]
        self.assertEqual([len(rows('desktop', p)) for p in ('old', 'new')], [1, 1])
        self.assertEqual([len(rows('web', p)) for p in ('old', 'new')], [1, 0])

    @unittest.skipUnless(shutil.which('node'), 'Node.js is unavailable')
    def test_ui_explains_the_reason_and_the_next_attempt(self):
        source = ADMIN_JS[ADMIN_JS.index('function contentSyncReasonText('):
                          ADMIN_JS.index('function contentSyncBusyText(')]
        program = source + '''
const codes=JSON.parse(process.argv[1]);
console.log(JSON.stringify({codes:codes.map(reason=>contentSyncReasonText({state:'rejected',reason})),
 none:contentSyncReasonText({state:'rejected'}),proto:contentSyncReasonText({state:'rejected',reason:'__proto__'}),
 stopped:contentSyncRetryText({automatic_stopped:true}),waiting:contentSyncRetryText({automatic_retry_after:42}),
 idle:contentSyncRetryText({automatic_retry_after:0})}));'''
        result = json.loads(subprocess.run(
            ['node', '-e', program, json.dumps(sorted(CODES) + ['bundle-too-large', 'privacy-local-only', 'privacy-not-shared'])],
            capture_output=True, text=True, check=True).stdout)
        self.assertNotIn(result['none'], result['codes'])
        self.assertEqual(len(set(result['codes'])), len(CODES) + 3)
        self.assertEqual(result['proto'], result['none'])
        self.assertIn('zkusit znovu', result['stopped']); self.assertIn('42 s', result['waiting'])
        self.assertIsNone(result['idle'])


class RefusedProjectTests(unittest.TestCase):
    """Two isolated nodes over real HTTPS."""
    setUp = fingerprint.SyncFingerprintTests.setUp
    change = fingerprint.SyncFingerprintTests.change
    state = fingerprint.SyncFingerprintTests.state
    exchange = fingerprint.SyncFingerprintTests.exchange
    map_users = fingerprint.SyncFingerprintTests.map_users
    chat_turn = fingerprint.SyncFingerprintTests.chat_turn
    commit_marker = fingerprint.SyncFingerprintTests.commit_marker
    server = fingerprint.SyncFingerprintTests.server

    def outbound(self):
        with _database(self.nodes[0]) as db:
            return db.execute('SELECT operation_id,envelope,bundle FROM outbound').fetchall()

    def account(self, active):
        self.change(1, action='update-user', user_id=self.user_ids[1], active=active,
                    node_role='member', memberships={self.project_id: 'editor'} if active else {})

    def test_missing_recipient_is_explained_stops_and_resumes_the_same_operation(self):
        self.server(); self.map_users(); self.chat_turn(0); self.commit_marker(0, 'New content')
        self.account(False)
        control = ContentSyncControl(self.nodes[0], deployment='web')
        self.assertEqual(control.run_automatic()['attempted'], 1)
        saved = self.outbound(); self.assertEqual(len(saved), 1)
        status = control.statuses()[self.node_ids[1] + ':' + self.project_id]
        self.assertEqual((status['state'], status['reason'], status['automatic_stopped']),
                         ('rejected', 'chat-recipient-missing', True))
        with patch('spikes.federation_sync.synchronize', side_effect=AssertionError('repeated')):
            self.assertEqual(control.run_automatic()['attempted'], 0)
        # A manual attempt is not paced and keeps the very same operation.
        with self.assertRaises(SyncRejected):
            control.synchronize(self.node_ids[1], self.project_id)
        self.assertEqual(self.outbound(), saved)
        # The peer's administrator restores access: its signed state changes.
        self.account(True)
        self.assertEqual(control.run_automatic()['attempted'], 1)
        with _database(self.nodes[1]) as db:
            self.assertIsNotNone(db.execute('SELECT response_envelope FROM inbound WHERE operation_id=?',
                                            (saved[0][0],)).fetchone()[0])
        self.assertEqual(self.outbound(), [])
        status = control.statuses()[self.node_ids[1] + ':' + self.project_id]
        self.assertEqual((status['state'], status['reason'], status['automatic_stopped']), ('idle', None, False))

    def test_oversized_project_is_built_once_until_it_changes(self):
        self.server(); self.commit_marker(0, 'Content')
        control = ContentSyncControl(self.nodes[0], deployment='web')
        with patch('spikes.federation_sync.MAX_BUNDLE', 100):
            self.assertEqual(control.run_automatic()['attempted'], 1)
            status = control.statuses()[self.node_ids[1] + ':' + self.project_id]
            self.assertEqual((status['reason'], status['automatic_stopped']), ('bundle-too-large', True))
            with patch('spikes.federation_sync._build_bundle', side_effect=AssertionError('rebuilt')):
                self.assertEqual(control.run_automatic()['attempted'], 0)
            self.commit_marker(0, 'Another change')
            self.assertEqual(control.run_automatic()['attempted'], 1)
        self.assertEqual(self.outbound(), [])

    def test_receiver_marks_the_failed_phase_after_signature_check(self):
        self.exchange(0, 1); self.commit_marker(0, 'Next')
        envelope, payload, _, _, _ = _prepare(self.services[0], self.node_ids[1], self.project_id,
                                              str(uuid4()), [], force_bundle=True)
        receiver = SyncReceiver(self.nodes[1], self.services[1])
        for target, code in (('_validate_git_bundle', 'content-invalid'),
                             ('_apply_verified_history', 'publication-failed'),
                             ('_prepare', 'response-failed')):
            with self.subTest(target=target), \
                    patch('spikes.federation_sync.' + target, side_effect=ValueError('private')):
                with self.assertRaises(ValueError) as caught: receiver.receive(envelope, payload)
                self.assertEqual(caught.exception.sync_refusal, code)
        with self.assertRaises(ValueError) as caught:
            receiver.receive(dict(envelope, signature='x'), payload)
        self.assertFalse(hasattr(caught.exception, 'sync_refusal'))


if __name__ == '__main__':
    unittest.main()
