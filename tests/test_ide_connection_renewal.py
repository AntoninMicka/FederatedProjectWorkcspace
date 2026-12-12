# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Lease recovery retains identities and never revives revoked access."""
import http.client
from contextlib import nullcontext
import json
import shutil
import sqlite3
import subprocess
import unittest
from unittest.mock import patch
from uuid import uuid4

from spikes.desktop_ui import DesktopHandler
from spikes.ide_bridge import CONNECTION_PERIOD, IdeBridge, canonical, desktop_bridge
from spikes.local_api import running_api
from spikes.projects import Projects
from tests import test_ide_bridge as fixtures


class ConnectionRenewalTests(unittest.TestCase):
    setUp = fixtures.IdeBridgeTests.setUp
    save = fixtures.IdeBridgeTests.save
    parent = fixtures.IdeBridgeTests.parent
    mapping = fixtures.IdeBridgeTests.mapping

    def expire(self, created):
        identifier = created['connection_id']
        with self.service.database() as db:
            for table, field in [('connections', 'connection_id'), ('sessions', 'connection_id')]:
                for row in list(db.execute(f'SELECT id,record FROM {table}')):
                    record = json.loads(row['record'])
                    if record.get(field) == identifier:
                        record['expires_at'] = 100
                        db.execute(f'UPDATE {table} SET record=? WHERE id=?', (canonical(record), row['id']))
        created['pairing']['expires_at'] = 100

    def test_expired_parent_and_children_renew_atomically_without_replacing_content(self):
        created, parent = self.parent()
        mapping = self.service.configure_mapping(None, self.mapping(parent))
        self.expire(created)
        request = dict(connection_id=parent['connection_id'], expected_expires_at=100)
        with self.service.database() as db:
            before = dict(db.execute('SELECT * FROM sessions WHERE id=?', (mapping['session_id'],)).fetchone())
        with patch('spikes.ide_bridge.time.time', return_value=200):
            result = self.service.connection_renew(None, request)
        self.assertEqual(result['expires_at'], 200 + CONNECTION_PERIOD)
        restarted = IdeBridge(self.node)
        self.assertEqual(result, restarted.connection_renew(None, request))
        with self.service.database() as db:
            after = dict(db.execute('SELECT * FROM sessions WHERE id=?', (mapping['session_id'],)).fetchone())
        old, new = json.loads(before.pop('record')), json.loads(after.pop('record'))
        self.assertEqual(before, after)
        self.assertEqual(new.pop('expires_at'), result['expires_at'])
        old.pop('expires_at')
        self.assertEqual(old, new)
        self.assertEqual(Projects(self.node).open(self.project)['commit_id'], self.head)

    def test_active_renewal_adds_one_month_and_stale_retry_does_not_stack(self):
        created, parent = self.parent()
        request = dict(connection_id=parent['connection_id'], expected_expires_at=parent['expires_at'])
        result = self.service.connection_renew(None, request)
        self.assertEqual(result['expires_at'], parent['expires_at'] + CONNECTION_PERIOD)
        self.assertEqual(result, self.service.connection_renew(None, request))
        with self.assertRaisesRegex(ValueError, 'expiry changed'):
            self.service.connection_renew(None, dict(request, expected_expires_at=result['expires_at'] + 1))
        with self.assertRaisesRegex(ValueError, 'expected expiry'):
            self.service.connection_renew(None, dict(request, expected_expires_at=True))

    def test_failure_during_child_write_rolls_back_parent_and_retry_recovers(self):
        created, parent = self.parent()
        self.service.configure_mapping(None, self.mapping(parent))
        with self.service.database() as db:
            db.execute("CREATE TRIGGER fail_renewal BEFORE UPDATE ON sessions BEGIN SELECT RAISE(ABORT, 'interrupted'); END")
        request = dict(connection_id=parent['connection_id'], expected_expires_at=parent['expires_at'])
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'interrupted'):
            self.service.connection_renew(None, request)
        self.assertEqual(self.service.connection(created['pairing']['token'])['expires_at'], parent['expires_at'])
        with self.service.database() as db:
            db.execute('DROP TRIGGER fail_renewal')
        result = self.service.connection_renew(None, request)
        self.assertGreater(result['expires_at'], parent['expires_at'])

    def test_publication_failure_after_commit_is_recovered_without_second_extension(self):
        created, parent = self.parent()
        request = dict(connection_id=parent['connection_id'], expected_expires_at=parent['expires_at'])
        with patch.object(self.service, 'publish_endpoints', side_effect=OSError('interrupted publication')):
            with self.assertRaises(OSError):
                self.service.connection_renew(None, request)
        result = IdeBridge(self.node).connection_renew(None, request)
        self.assertEqual(result['expires_at'], parent['expires_at'] + CONNECTION_PERIOD)

    def test_wrong_owner_and_revocation_cannot_renew_or_revive_disabled_mapping(self):
        created, parent = self.parent()
        mapping = self.service.configure_mapping(None, self.mapping(parent))
        self.service.configure_mapping(None, self.mapping(parent, enabled=False, expected_mapping=mapping['session_id']))
        stranger = {'id': str(uuid4()), 'node_role': 'member'}
        request = dict(connection_id=parent['connection_id'], expected_expires_at=parent['expires_at'])
        with self.assertRaisesRegex(ValueError, 'another account'):
            self.service.connection_renew(stranger, request)
        self.service.connection_renew(None, request)
        with self.service.database() as db:
            self.assertTrue(db.execute('SELECT revoked FROM sessions WHERE id=?', (mapping['session_id'],)).fetchone()[0])
        self.service.connection_revoke(None, parent['connection_id'])
        with self.assertRaisesRegex(ValueError, 'revoked'):
            self.service.connection_renew(None, request)
        with self.assertRaisesRegex(ValueError, 'revoked'):
            self.service.connection(created['pairing']['token'], allow_expired=True)

    def test_expired_network_connection_revalidates_account_and_credential_reference(self):
        actor = dict(id=str(uuid4()), credential_ref='original', active=True, node_role='member')
        created = self.service.connection_create({'name': 'Network editor'}, actor, 'https://example.test:443')
        self.expire(created)
        self.service.network = True
        request = dict(connection_id=created['connection_id'], expected_expires_at=100)
        for changed in [dict(actor, active=False), dict(actor, credential_ref='replacement')]:
            with patch('spikes.ide_bridge.Administration.read_locked', return_value=nullcontext({'users': [changed]})):
                with self.assertRaisesRegex(ValueError, 'account access revoked'):
                    self.service.connection_renew(actor, request)
                with self.assertRaisesRegex(ValueError, 'account access revoked'):
                    self.service.connection(created['pairing']['token'], allow_expired=True)

    @staticmethod
    def post(server, path, body, token):
        connection = http.client.HTTPConnection(*server.server_address)
        try:
            connection.request('POST', path, body=json.dumps(body), headers={
                'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def test_expired_http_credential_only_reads_lease_or_renews_and_web_can_renew(self):
        created, parent = self.parent()
        self.expire(created)
        token = created['pairing']['token']
        status = dict(connection_id=parent['connection_id'], action='status')
        renewal = '/v1/ide-bridge/connection/renewal'
        with running_api('http', handler=DesktopHandler, projects=Projects(self.node)) as server:
            self.assertEqual(self.post(server, '/v1/ide-bridge/connection/exchange', status, token)[0], 401)
            code, body = self.post(server, renewal, status, token)
            self.assertEqual(code, 200, body)
            self.assertEqual(json.loads(body), dict(connection_id=parent['connection_id'], expires_at=100))
            for action in ['exchange', 'map', 'document', 'extension-update']:
                self.assertEqual(self.post(server, renewal, dict(status, action=action), token)[0], 422)
            self.assertEqual(self.post(server, renewal, dict(status, connection_id=str(uuid4())), token)[0], 422)
            request = dict(connection_id=parent['connection_id'], expected_expires_at=100)
            self.assertEqual(self.post(server, '/v1/ide-bridge/connection/renew', request, token)[0], 401)
            code, body = self.post(server, '/v1/ide-bridge/connection/renew', request, server.token)
            self.assertEqual(code, 200, body)
            expiry = json.loads(body)['expires_at']
            code, body = self.post(server, renewal, dict(status, action='renew', expected_expires_at=expiry), token)
            self.assertEqual(code, 200, body)
            self.assertEqual(json.loads(body)['expires_at'], expiry + CONNECTION_PERIOD)
            self.service.connection_revoke(None, parent['connection_id'])
            self.assertEqual(self.post(server, renewal, status, token)[0], 401)

    @unittest.skipUnless(shutil.which('node'), 'Node.js required for extension integration')
    def test_installed_extension_renews_and_adopts_web_renewal_with_same_mailbox(self):
        for mode in ['ide', 'workspace']:
            with self.subTest(mode=mode):
                created, parent = self.parent(mode)
                repository = str(self.root / 'project')
                mapping = self.service.configure_mapping(None, self.mapping(parent,
                    repository=repository, editor_workspace=repository))
                self.service.connection_exchange(parent, dict(connection_id=parent['connection_id'], action='bind',
                    session_id=mapping['session_id'], repository=repository, editor_workspace=repository))
                self.expire(created)
                home = self.root / ('home-' + mode)
                discovery = home / '.local/state/federated-workspace/ide-discovery'
                with running_api('http', handler=DesktopHandler, projects=Projects(self.node)) as server:
                    with desktop_bridge(self.node, server, discovery_root=discovery) as service:
                        if mode == 'workspace':
                            service.connection_renew(None, dict(connection_id=parent['connection_id'], expected_expires_at=100))
                        fixture = self.root / ('fixture-' + mode + '.json')
                        fixture.write_text(json.dumps(dict(mode=mode, pairing=created['pairing'], session=mapping['session_id'],
                            snapshot=self.service.snapshot(self.project, self.head),
                            repository=repository, home=str(home), storage=str(self.root / ('storage-' + mode)))))
                        result = subprocess.run(['node', 'tests/ide_connection_renewal.cjs', str(fixture)],
                            capture_output=True, text=True, timeout=30)
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                with self.service.database() as db:
                    self.assertFalse(db.execute('SELECT revoked FROM sessions WHERE id=?', (mapping['session_id'],)).fetchone()[0])
                self.assertEqual(Projects(self.node).open(self.project)['commit_id'], self.head)
