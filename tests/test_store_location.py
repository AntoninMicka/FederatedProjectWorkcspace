# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from spikes import store_location
from spikes.metadata import ValidationError


class StoreLocationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.parent = Path(temporary.name).resolve(); self.root = self.parent/'store'; self.root.mkdir()

    def calls(self, *, refused=False):
        with patch.object(store_location.subprocess, 'run', wraps=subprocess.run) as run:
            if refused:
                with self.assertRaisesRegex(ValidationError, 'outside'): store_location.outside_git(self.root, 'outside')
            else: store_location.outside_git(self.root, 'outside')
            return run.call_count

    def test_repeated_access_asks_git_once_and_a_replaced_directory_again(self):
        self.assertEqual([self.calls() for _ in range(3)], [1, 0, 0])
        os.rename(self.root, self.parent/'old'); self.root.mkdir()
        self.assertEqual([self.calls(), self.calls()], [1, 0])

    def test_repository_created_later_around_the_store_is_refused(self):
        self.calls(); subprocess.run(['git', 'init', '-q', str(self.parent)], check=True)
        self.assertEqual(self.calls(refused=True), 1); self.assertEqual(self.calls(refused=True), 1)


if __name__ == '__main__':
    unittest.main()
