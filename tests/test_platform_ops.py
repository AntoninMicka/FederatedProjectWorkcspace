# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Platform boundary and native Linux guarantees."""
from contextlib import redirect_stderr
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from spikes import platform_ops
from spikes.journal import Journal
from spikes.metadata import ValidationError
from spikes.project_creation import default_node_path, rename_exchange, rename_new
from spikes.request_ownership import ProjectBusy, bounded_flock, bounded_project_requests
from spikes.working_file import read_working_file


class PlatformTests(unittest.TestCase):
    def test_import_desktop_without_unix_services(self):
        script = """
import sys, socketserver
for module in ('fcntl', 'resource', 'pwd', 'spikes.platform_linux'):
    sys.modules[module] = None
if hasattr(socketserver, 'UnixStreamServer'):
    del socketserver.UnixStreamServer
import spikes.desktop
"""
        subprocess.run([sys.executable, '-c', script], check=True,
                       cwd=Path(__file__).resolve().parents[1], timeout=30)

    def test_unsupported_host_refuses_before_creating_state(self):
        from spikes import desktop
        with tempfile.TemporaryDirectory() as tmp, patch.object(sys, 'platform', 'unsupported'):
            root = Path(tmp) / 'project'
            root.mkdir()
            state = root.parent / 'state'
            with self.assertRaises(platform_ops.UnsupportedPlatform):
                Journal(root, state)
            with self.assertRaises(platform_ops.UnsupportedPlatform):
                Journal.attach(root, state)
            with self.assertRaises(platform_ops.UnsupportedPlatform):
                platform_ops.lock(0)
            with patch.object(sys, 'argv', ['desktop', '--node', str(state / 'node.json')]), \
                    redirect_stderr(io.StringIO()) as error:
                self.assertEqual(desktop.main(), 1)
            self.assertIn('unsupported', error.getvalue().lower())
            self.assertFalse(state.exists())

    def test_http_contention_is_distinct_from_permission_failure(self):
        with patch.object(platform_ops, '_backend') as backend:
            acquire = backend.return_value.lock
            bounded_flock(7, shared=True, resource='Node registry')
            acquire.assert_called_once_with(7, shared=True, blocking=True)
            acquire.side_effect = BlockingIOError
            with bounded_project_requests():
                with self.assertRaises(ProjectBusy) as caught:
                    bounded_flock(7, resource='Node registry')
                self.assertEqual(caught.exception.busy_resource, 'node-registry')
                acquire.assert_called_with(7, shared=False, blocking=False)
                acquire.side_effect = PermissionError
                with self.assertRaises(PermissionError):
                    bounded_flock(7, resource='Node registry')
            acquire.side_effect = BlockingIOError
            with self.assertRaises(BlockingIOError):
                bounded_flock(7, blocking=False, resource='Node registry')
            acquire.assert_called_with(7, shared=False, blocking=False)

    def test_paths_validated_before_native_read(self):
        with patch.object(platform_ops, 'read_owned_file', return_value=b'ok') as read:
            with self.assertRaises(ValidationError):
                read_working_file('root', '../outside')
            read.assert_not_called()
            self.assertEqual(read_working_file('root', 'dir/name', 5), b'ok')
            read.assert_called_once_with('root', ['dir', 'name'], 5)

    def test_journal_preserves_modes_and_releases_after_failure(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(platform_ops, '_backend') as backend:
            journal = Journal.__new__(Journal)
            journal.state = Path(tmp)
            journal.blocking = True
            native = backend.return_value
            with self.assertRaisesRegex(ValueError, 'interrupted'):
                with journal.lock(shared=True):
                    handle = native.lock.call_args.args[0]
                    native.lock.assert_called_once_with(handle, shared=True, blocking=True)
                    raise ValueError('interrupted')
            native.unlock.assert_called_once_with(handle)
            self.assertTrue(handle.closed)
            native.lock.side_effect = BlockingIOError
            with bounded_project_requests(), self.assertRaises(ProjectBusy) as caught:
                with journal.lock():
                    self.fail('unexpected lock grant')
            self.assertEqual(caught.exception.busy_resource, 'project-journal')
            self.assertEqual(native.lock.call_args.kwargs, dict(shared=False, blocking=False))
            journal.blocking = False
            with self.assertRaises(BlockingIOError):
                with journal.lock():
                    self.fail('unexpected lock grant')
            self.assertFalse(native.lock.call_args.kwargs['blocking'])
            native.unlock.assert_called_once()

    def test_directory_sync_follows_successful_publication_only(self):
        source, target = Path('a/source'), Path('b/target')
        with patch.object(platform_ops, '_backend') as backend:
            native = backend.return_value
            native.publish_directory.side_effect = FileExistsError
            with self.assertRaises(FileExistsError):
                rename_new(source, target)
            native.sync_dir.assert_not_called()
            native.publish_directory.side_effect = None
            rename_new(source, target)
            self.assertEqual([args[0] for args, _ in native.sync_dir.call_args_list],
                             [target.parent, source.parent])


@unittest.skipUnless(sys.platform == 'linux', 'Linux kernel primitives')
class LinuxPlatformTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_shared_readers_exclude_writer_until_unlock(self):
        path = self.root / 'lock'
        with path.open('a+b') as a, path.open('a+b') as b, path.open('a+b') as writer:
            platform_ops.lock(a, shared=True)
            platform_ops.lock(b.fileno(), shared=True, blocking=False)
            platform_ops.unlock(a)
            with self.assertRaises(BlockingIOError):
                platform_ops.lock(writer, blocking=False)
            platform_ops.unlock(b.fileno())
            platform_ops.lock(writer, blocking=False)
            platform_ops.unlock(writer)

    def test_publish_exchange_and_replace(self):
        a, b = self.root / 'a', self.root / 'b'
        a.mkdir()
        (a / 'data').write_bytes(b'old')
        rename_new(a, b)
        a.mkdir()
        with self.assertRaises(FileExistsError):
            rename_new(b, a)
        rename_exchange(a, b)
        self.assertEqual((a / 'data').read_bytes(), b'old')
        (b / 'new').write_bytes(b'new')
        platform_ops.replace_file(b / 'new', a / 'data')
        self.assertEqual((a / 'data').read_bytes(), b'new')

    def test_read_refuses_links_and_oversize(self):
        folder = self.root / 'dir'
        folder.mkdir()
        path = folder / 'data'
        path.write_bytes(b'abc')
        self.assertEqual(read_working_file(self.root, 'dir/data', 3), b'abc')
        with self.assertRaises(ValidationError):
            read_working_file(self.root, 'dir/data', 2)
        (self.root / 'alias').symlink_to(folder)
        with self.assertRaises(OSError):
            read_working_file(self.root, 'alias/data')
        os.link(path, self.root / 'hardlink')
        with self.assertRaises(ValidationError):
            read_working_file(self.root, 'dir/data')

    def test_absolute_state_home_only(self):
        with patch.dict(os.environ, XDG_STATE_HOME=str(self.root)):
            self.assertEqual(default_node_path(), self.root / 'federated-workspace/node.json')
        with patch.dict(os.environ, XDG_STATE_HOME='relative'):
            self.assertEqual(platform_ops.state_home(), Path.home() / '.local/state')
