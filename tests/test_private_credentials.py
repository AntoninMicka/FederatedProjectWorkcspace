# SPDX-FileCopyrightText: 2027 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Disposable local credential stores and client token publication (ADR 0039)."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from spikes import platform_ops
from spikes.administration import Administration
from spikes.network_backend import NetworkBackend, private_root, publish


@unittest.skipUnless(sys.platform in ('linux', 'win32'), 'Native credential files')
class PrivateCredentialTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.node = Path(tmp.name).resolve() / 'uzel.json'
        self.config = dict(schema_version=1, id=str(uuid4()), name='Test', projects=[])
        self.node.write_text(json.dumps(self.config), encoding='utf-8')
        self.admin = Administration(self.node)
        platform_ops.private_directory(self.admin.root, create=True)
        self.network = private_root(self.node)
        self.peer, self.local, self.remote = (str(uuid4()) for _ in range(3))
        self.token = self.network / (self.peer + '-enrollment.token')
        self.database = self.admin.root / 'node-credentials.sqlite'

    def issue(self):
        return self.admin.issue_node_credential(self.peer, self.local, self.remote)

    def test_existing_node_blocks_overlap_before_creation(self):
        project = dict(project_id=str(uuid4()), root=str(self.network),
                       state_dir=str(self.node.parent / 'state'))
        self.node.write_text(json.dumps(dict(self.config, projects=[project])), encoding='utf-8')
        self.network.rmdir()
        with self.assertRaisesRegex(ValueError, 'outside projects'):
            private_root(self.node)
        self.assertFalse(self.network.exists())

    def test_settings_are_read_from_the_checked_file(self):
        settings = dict(bind='192.168.10.2', port=9000, lan='192.168.10.0/24',
                        cert='test.crt', key='test.key', ca='test.ca', enabled=False)
        path = self.network / 'settings.json'
        publish(self.network, path, json.dumps(settings).encode())
        backend = NetworkBackend(self.node)
        self.assertEqual(backend.load(), settings)
        os.link(path, self.network / 'alias')
        with self.assertRaises(ValueError):
            backend.load()

    def test_rotation_stores_only_digests_and_revocation_removes_both_copies(self):
        ref, key = self.admin.issue(self.local)
        accounts = self.admin.root / 'credentials.sqlite'
        with closing(sqlite3.connect(accounts)) as db:
            self.assertEqual(db.execute('SELECT ref, digest FROM credentials').fetchone(),
                             (ref, hashlib.sha256(key.encode()).hexdigest()))
        self.assertNotIn(key.encode(), accounts.read_bytes())
        for expected in (1, 2):
            token, revision = self.issue()
            self.assertEqual(revision, expected)
            publish(self.network, self.token, token.encode())
            with platform_ops.private_file(self.token) as handle:
                self.assertEqual(handle.read(), token.encode())
            with closing(sqlite3.connect(self.database)) as db:
                self.assertEqual(db.execute('SELECT revision, digest FROM node_credentials').fetchall(),
                                 [(expected, hashlib.sha256(token.encode()).hexdigest())])
            self.assertNotIn(token.encode(), self.database.read_bytes())
        self.admin.revoke_node_credential(self.peer)
        self.assertFalse(self.token.exists())
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM node_credentials').fetchone(), (0,))

    def test_failure_before_replace_preserves_old_file_and_cleans_temporary(self):
        publish(self.network, self.token, b'old')
        for operation in ('os.fsync', 'spikes.platform_ops.replace_file'):
            with self.subTest(operation=operation), patch(operation, side_effect=OSError):
                with self.assertRaises(OSError):
                    publish(self.network, self.token, b'new')
                self.assertEqual(self.token.read_bytes(), b'old')
                self.assertEqual(list(self.network.iterdir()), [self.token])

    def test_denied_temporary_file_never_receives_the_token(self):
        sizes = []

        def refuse(fd):
            sizes.append(os.fstat(fd).st_size)
            raise ValueError('Unsafe temporary file')

        with patch.object(platform_ops, 'check_private_fd', side_effect=refuse):
            with self.assertRaisesRegex(ValueError, 'Unsafe temporary file'):
                publish(self.network, self.token, b'new')
        self.assertEqual(sizes, [0])
        self.assertEqual(list(self.network.iterdir()), [])

    def test_directory_flush_failure_is_reported_and_retry_rotates_forward(self):
        with patch('spikes.network_backend.sync_dir', side_effect=OSError):
            with self.assertRaises(OSError):
                publish(self.network, self.token, b'first')
        self.assertEqual(self.token.read_bytes(), b'first')
        publish(self.network, self.token, b'retry')
        self.assertEqual(self.token.read_bytes(), b'retry')

    def test_hard_links_block_replace_revocation_and_database_open(self):
        publish(self.network, self.token, b'old')
        os.link(self.token, self.network / 'alias')
        with self.assertRaises(ValueError):
            publish(self.network, self.token, b'new')
        with self.assertRaises(ValueError):
            self.admin.revoke_node_credential(self.peer)
        self.assertEqual(self.token.read_bytes(), b'old')
        for suffix in ('', '-journal', '-wal', '-shm'):
            path = self.database.with_name(self.database.name + suffix)
            os.link(self.token, path)
            with self.subTest(suffix=suffix), patch('spikes.administration.bounded_connect') as connect:
                with self.assertRaises(ValueError):
                    self.issue()
                connect.assert_not_called()
            path.unlink()
        self.assertFalse(self.database.exists())

    def test_rejects_destination_outside_network_directory(self):
        outside = self.network.parent / 'other'
        with self.assertRaises(ValueError):
            publish(self.network, outside, b'test')
        self.assertFalse(outside.exists())

    def test_rejects_wider_permissions_without_repair(self):
        publish(self.network, self.token, b'old')
        if sys.platform == 'win32':
            import ntsecuritycon
            import win32security as security
            flags = security.DACL_SECURITY_INFORMATION
            acl = security.GetNamedSecurityInfo(
                str(self.token), security.SE_FILE_OBJECT, flags).GetSecurityDescriptorDacl()
            acl.AddAccessAllowedAceEx(security.ACL_REVISION, 0, ntsecuritycon.FILE_GENERIC_READ,
                                      security.CreateWellKnownSid(security.WinWorldSid))
            security.SetNamedSecurityInfo(str(self.token), security.SE_FILE_OBJECT,
                                          flags | security.PROTECTED_DACL_SECURITY_INFORMATION,
                                          None, None, acl, None)
        else:
            self.token.chmod(0o644)
        with self.assertRaises(ValueError):
            publish(self.network, self.token, b'new')
        with self.assertRaises(ValueError):
            platform_ops.check_private_file(self.token)
        self.assertEqual(self.token.read_bytes(), b'old')

    @unittest.skipUnless(sys.platform == 'win32', 'NTFS sharing semantics')
    def test_open_target_blocks_rotation_until_closed(self):
        publish(self.network, self.token, b'old')
        with self.token.open('rb'), self.assertRaises(OSError) as caught:
            publish(self.network, self.token, b'new')
        self.assertIn(caught.exception.winerror, (5, 32))
        self.assertEqual(self.token.read_bytes(), b'old')
        publish(self.network, self.token, b'new')
        self.assertEqual(self.token.read_bytes(), b'new')
