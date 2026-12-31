# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""NTFS process interruption tests, without a directory durability guarantee."""
from contextlib import closing, contextmanager
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from spikes import platform_ops
from spikes.journal import Journal, RecoveryConflict, snapshot
from spikes.project_creation import rename_new
from tests.fixtures import ENTITY, source


@contextmanager
def _file_journal(base):
    # Isolate the file phase. Keep real SQLite, locks, payload fsync and rename.
    with patch.object(platform_ops, 'require_supported'), patch('spikes.journal.sync_dir'):
        yield Journal(base / 'project', base / 'state')


def _exit_at_replace(base, after):
    replace = platform_ops.replace_file

    def interrupt(temporary, target):
        if after:
            replace(temporary, target)
        os._exit(73)

    with _file_journal(base) as journal, patch.object(platform_ops, 'replace_file', interrupt):
        journal.apply(source(b'new'))


@unittest.skipUnless(sys.platform == 'win32', 'Native Windows storage')
class WindowsStorageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / 'project'
        self.root.mkdir()
        self.target = self.root / 'artifacts' / ENTITY / 'source.pdf'

    def test_publication_refuses_existing_directory_and_unsupported_workflow(self):
        stage, target = self.base / 'příprava', self.base / 'cíl'
        stage.mkdir()
        (stage / 'data').write_bytes(b'new')
        with self.assertRaises(platform_ops.UnsupportedPlatform):
            rename_new(stage, target)
        self.assertFalse(target.exists())
        target.mkdir()
        with self.assertRaises(FileExistsError):
            platform_ops.publish_directory(stage, target)
        self.assertEqual(list(target.iterdir()), [])
        with self.assertRaises(platform_ops.UnsupportedPlatform):
            platform_ops.exchange_directories(stage, target)
        target.rmdir()
        platform_ops.publish_directory(stage, target)
        self.assertFalse(stage.exists())
        self.assertEqual((target / 'data').read_bytes(), b'new')

    def test_embedded_null_cannot_truncate_target(self):
        temporary = self.base / 'payload.tmp'
        temporary.write_bytes(b'new')
        with self.assertRaises(ValueError):
            platform_ops.replace_file(temporary, str(self.base / 'victim') + '\0suffix')
        self.assertEqual(temporary.read_bytes(), b'new')

    def test_open_target_preserves_intent_and_allows_retry(self):
        with _file_journal(self.base) as journal:
            journal.apply(source(b'old'))
            with self.target.open('rb'), self.assertRaises(OSError) as caught:
                journal.apply(source(b'new'))
            self.assertIn(caught.exception.winerror, (5, 32))
            self.assertEqual(self.target.read_bytes(), b'old')
            self.assertEqual((journal.state / 'payload.tmp').read_bytes(), b'new')
        self._recover()

    def _interrupt(self, after):
        with _file_journal(self.base) as journal:
            journal.apply(source(b'old'))
        with closing(multiprocessing.get_context('spawn').Process(
                target=_exit_at_replace, args=(self.base, after))) as child:
            child.start()
            child.join(20)
            if child.is_alive():
                child.kill()
                child.join()
                self.fail('Writer timed out')
            self.assertEqual(child.exitcode, 73)
        self.assertEqual(self.target.read_bytes(), b'new' if after else b'old')

    def _recover(self):
        with _file_journal(self.base) as journal:
            self.assertTrue(journal.recover())
            self.assertEqual(snapshot(self.root), source(b'new'))
            self.assertFalse(journal.recover())

    def test_exit_before_replace(self):
        self._interrupt(False)
        self._recover()

    def test_exit_after_replace_before_directory_sync(self):
        self._interrupt(True)
        self._recover()

    def test_intervening_edit_is_preserved_after_exit(self):
        self._interrupt(True)
        self.target.write_bytes(b'external')
        with _file_journal(self.base) as journal:
            with self.assertRaises(RecoveryConflict):
                journal.recover()
            self.assertEqual(self.target.read_bytes(), b'external')
        self.target.write_bytes(b'new')
        self._recover()
