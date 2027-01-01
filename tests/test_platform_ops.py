# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Platform boundary and native guarantees."""
from contextlib import redirect_stderr
import io
import multiprocessing
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from spikes import platform_ops
from spikes.journal import Journal
from spikes.metadata import ValidationError
from spikes.project_creation import default_node_path, rename_exchange, rename_new
from spikes.request_ownership import ProjectBusy, bounded_flock, bounded_project_requests
from spikes.storage import Index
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
        with patch.object(platform_ops, 'require_supported'), patch.object(platform_ops, '_backend') as backend:
            native = backend.return_value
            native.publish_directory.side_effect = FileExistsError
            with self.assertRaises(FileExistsError):
                rename_new(source, target)
            native.sync_dir.assert_not_called()
            native.publish_directory.side_effect = None
            rename_new(source, target)
            self.assertEqual([args[0] for args, _ in native.sync_dir.call_args_list],
                             [target.parent, source.parent])


def _hold_writer(path, ready):
    with path.open('a+b') as handle:
        platform_ops.lock(handle)
        ready.set()
        time.sleep(60)


def _waiting_writer(path, busy, acquired):
    with path.open('a+b') as handle:
        try:
            platform_ops.lock(handle, blocking=False)
        except BlockingIOError:
            busy.set()
        else:
            raise AssertionError('writer bypassed owner')
        platform_ops.lock(handle)
        acquired.set()
        platform_ops.unlock(handle)


@unittest.skipUnless(sys.platform in ('linux', 'win32'), 'Native index file checks')
class IndexFileTests(unittest.TestCase):
    def test_attach_does_not_create_and_links_are_refused_before_sqlite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'index.sqlite'
            with self.assertRaises(FileNotFoundError):
                Index.attach(path)
            self.assertFalse(path.exists())
            target = Path(tmp) / 'target'
            if sys.platform == 'win32':
                import _winapi
                target.mkdir()
                _winapi.CreateJunction(str(target), str(path))
            else:
                target.write_bytes(b'untouched')
                path.symlink_to(target)
            with patch('spikes.storage.sqlite_connection') as connect:
                for open_index in (Index, Index.attach):
                    with self.assertRaises(OSError):
                        open_index(path)
                connect.assert_not_called()


@unittest.skipUnless(sys.platform in ('linux', 'win32'), 'Native file locks')
class NativeLockTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_shared_readers_exclude_writer_until_unlock(self):
        path = self.root / 'lock'
        with path.open('a+b') as a, path.open('rb') as b, path.open('a+b') as writer:
            platform_ops.lock(a, shared=True)
            platform_ops.lock(b.fileno(), shared=True, blocking=False)
            platform_ops.unlock(a)
            with self.assertRaises(BlockingIOError):
                platform_ops.lock(writer, blocking=False)
            platform_ops.unlock(b.fileno())
            platform_ops.lock(writer, blocking=False)
            platform_ops.unlock(writer)

    def test_close_releases_lock_without_explicit_unlock(self):
        path = self.root / 'lock'
        with path.open('a+b') as writer:
            platform_ops.lock(writer)
        with path.open('rb') as reader:
            platform_ops.lock(reader, shared=True, blocking=False)

    @unittest.skipUnless(sys.platform == 'win32', 'Win32 error mapping')
    def test_access_denied_is_not_lock_contention(self):
        import ctypes
        from spikes import platform_windows

        def denied(*args):
            ctypes.set_last_error(5)  # ERROR_ACCESS_DENIED
            return False

        with (self.root / 'lock').open('a+b') as handle, bounded_project_requests(), \
                patch.object(platform_windows, '_lock', denied):
            with self.assertRaises(PermissionError):
                bounded_flock(handle, resource='Node registry')

    def test_writer_death_releases_waiter_and_busy_codes_are_preserved(self):
        ctx = multiprocessing.get_context('spawn')
        path = self.root / 'writer.lock'
        ready, busy, acquired = ctx.Event(), ctx.Event(), ctx.Event()
        owner = ctx.Process(target=_hold_writer, args=(path, ready))
        waiter = ctx.Process(target=_waiting_writer, args=(path, busy, acquired))
        owner.start()
        try:
            self.assertTrue(ready.wait(15))
            journal = Journal.__new__(Journal)
            journal.state, journal.blocking = self.root, True
            with bounded_project_requests(), path.open('a+b') as handle:
                with self.assertRaises(ProjectBusy) as caught:
                    with journal.lock(shared=True):
                        self.fail('reader bypassed writer')
                self.assertEqual(caught.exception.busy_resource, 'project-journal')
                with self.assertRaises(ProjectBusy) as caught:
                    bounded_flock(handle, resource='Node registry')
                self.assertEqual(caught.exception.busy_resource, 'node-registry')
            waiter.start()
            self.assertTrue(busy.wait(15))
            self.assertFalse(acquired.wait(0.2))
            owner.kill()
            owner.join(10)
            self.assertNotEqual(owner.exitcode, 0)
            self.assertTrue(acquired.wait(15))
            waiter.join(10)
            self.assertEqual(waiter.exitcode, 0)
        finally:
            for process in (owner, waiter):
                if process.is_alive():
                    process.kill()
                if process.pid is not None:
                    process.join(10)
                process.close()

    @unittest.skipUnless(sys.platform == 'win32', 'Windows storage remains gated')
    def test_locks_do_not_enable_unverified_storage(self):
        state = self.root / 'state'
        with self.assertRaises(platform_ops.UnsupportedPlatform):
            Journal(self.root, state)
        self.assertFalse(state.exists())
        with self.assertRaises(platform_ops.UnsupportedPlatform):
            Journal.attach(self.root, state)


@unittest.skipUnless(sys.platform == 'linux', 'Linux kernel primitives')
class LinuxPlatformTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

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
