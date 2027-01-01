# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Registry integration on an existing node without project creation."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from spikes import platform_ops
from spikes.administration import Administration
from spikes.federation_accounts import MappingSignatures
from spikes.request_ownership import bounded_project_requests, ProjectBusy


class NodeAdministrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.node = Path(temp.name).resolve() / 'node.json'
        self.node.write_text(json.dumps(dict(schema_version=1, id=str(uuid4()),
                                             name='Test', projects=[])), encoding='utf-8')
        self.admin = Administration(self.node)
        self.signatures = MappingSignatures(self.admin.root)
        self.actor = dict(id=None, node_role='federation-admin', memberships={})

    def test_registry_and_identity_survive_restart(self):
        self.admin.bootstrap()
        identity = self.signatures.identity(initialize=False)
        state = self.admin.request(self.actor, dict(action='list'))
        created = self.admin.request(self.actor, dict(
            action='create-user', name='Jiří', node_role='member',
            expected_commit=state['commit_id']))
        restarted = Administration(self.node)
        restarted.bootstrap()
        with bounded_project_requests():
            current = restarted.request(self.actor, dict(action='list'))
            user = restarted.authenticate_readonly('Bearer ' + created['access_key'])
        self.assertEqual(current['commit_id'], created['commit_id'])
        self.assertEqual(current['users'][0]['name'], 'Jiří')
        self.assertEqual(user['id'], current['users'][0]['id'])
        self.assertEqual(self.signatures.identity(initialize=False), identity)
        with restarted.read_locked(snapshot=True) as (git, _, head, _):
            self.assertEqual(git.run('ls-tree', '--name-only', head).stdout, 'registry.json\n')
            blob = git.run('show', head + ':registry.json', binary=True).stdout
            self.assertNotIn(created['access_key'].encode(), blob)
            self.assertIn('Jiří'.encode(), blob)

    def test_bounded_read_never_initializes_or_waits_for_writer(self):
        with bounded_project_requests():
            with self.assertRaises((FileNotFoundError, ValueError)):
                self.admin.request(self.actor, dict(action='list'))
            self.assertFalse(self.admin.root.exists())
            with self.admin.locked(), self.assertRaises(ProjectBusy):
                self.admin.request(self.actor, dict(action='list'))
        self.assertFalse(self.signatures.key.exists())

    def test_interrupted_identity_reuses_key_only_at_startup(self):
        marker = self.admin.root / 'federation-key.identity'
        publish = platform_ops.publish_new_file

        def interrupt(source, target):
            if target == marker:
                raise OSError('interrupted')
            publish(source, target)

        with patch.object(platform_ops, 'publish_new_file', side_effect=interrupt):
            with self.assertRaisesRegex(OSError, 'interrupted'):
                self.admin.bootstrap()
        key = self.signatures.key.read_bytes()
        with self.assertRaisesRegex(ValueError, 'startup initialization'):
            self.signatures.identity(initialize=False)
        self.assertFalse(marker.exists())
        self.admin.bootstrap()
        self.assertEqual(key, self.signatures.key.read_bytes())
        self.assertEqual(marker.read_bytes(), self.signatures.public_key(initialize=False))
        marker.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'identity changed'):
            self.admin.bootstrap()
        self.signatures.key.unlink()
        with self.assertRaisesRegex(ValueError, 'private key is missing'):
            self.admin.bootstrap()
        self.assertFalse(self.signatures.key.exists())

    def test_recovery_on_both_sides_of_ref_update(self):
        self.admin.bootstrap()
        initial = self.admin.request(self.actor, dict(action='list'))['commit_id']
        request = dict(action='create-user', name='Test', node_role='member',
                       expected_commit=initial)
        for after in (False, True):
            flushed_repo = False

            def interrupt(directory):
                nonlocal flushed_repo
                if Path(directory) == self.admin.repo:
                    flushed_repo = True
                if flushed_repo and (not after or Path(directory) == self.admin.root):
                    raise OSError('interrupted')
                platform_ops.sync_dir(directory)

            with patch('spikes.administration.sync_dir', side_effect=interrupt):
                with self.assertRaisesRegex(OSError, 'interrupted'):
                    self.admin.request(self.actor, request)
            restarted = Administration(self.node)
            restarted.bootstrap()
            with restarted.read_locked(snapshot=True) as (_, state, head, _):
                self.assertEqual(head != initial, after)
                self.assertEqual(len(state['users']), int(after))

    def test_hard_links_rejected_before_use(self):
        self.admin.bootstrap()
        for path in (self.signatures.key, self.admin.root / 'federation-key.identity',
                     self.admin.root / 'lock'):
            with self.subTest(path=path.name):
                alias = self.admin.root / 'alias'
                alias.hardlink_to(path)
                try:
                    with self.assertRaises(ValueError):
                        self.admin.bootstrap()
                finally:
                    alias.unlink()
