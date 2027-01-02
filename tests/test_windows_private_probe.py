# SPDX-FileCopyrightText: 2027 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Check the documented probe without claiming a second Windows login."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.windows_private_probe import fixture


@unittest.skipUnless(sys.platform == 'win32', 'Windows NTFS and PowerShell')
class WindowsProbeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.public = Path(temp.name).resolve()
        self.docs = self.public / 'Documents'
        self.docs.mkdir()

    def probe(self, run):
        guide = Path(__file__).resolve().parents[1] / 'docs/windows-native.md'
        section = guide.read_text('utf-8').split('<!-- WIN04-PROBE -->')[1]
        command = section.split('```powershell')[1].split('```')[0]
        command = command.replace("Read-Host 'WIN-04 run'", f"'{run}'")
        return subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive',
                               '-Command', command], capture_output=True,
                              env=dict(os.environ, PUBLIC=str(self.public)), timeout=20)

    def test_owner_cannot_report_success_and_cleanup_runs(self):
        with fixture(self.docs) as run:
            result = self.probe(run)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b'Same account', result.stderr)
            self.assertNotIn(b'PASS WIN-04', result.stdout)
        self.assertEqual(list(self.docs.iterdir()), [])
        result = self.probe(run)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(b'PASS WIN-04', result.stdout)

    def test_control_tampering_does_not_hide_readable_sample(self):
        with self.assertRaisesRegex(ValueError, 'Probe files changed'):
            with fixture(self.docs) as run:
                control = self.docs / f'fpw-{run}.txt'
                control.write_text(run + ' S-1-0-0', encoding='ascii')
                result = self.probe(run)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(b'PASS WIN-04', result.stdout)
                self.assertTrue(b'Unexpected access Read' in result.stderr or
                                b'Use a non-elevated session' in result.stderr, result.stderr)
        self.assertEqual(list(self.docs.iterdir()), [])

    def test_denial_reporting_with_simulated_foreign_sid(self):
        import ctypes
        import win32security as security

        if ctypes.windll.shell32.IsUserAnAdmin():
            self.skipTest('Probe rejects elevated sessions')
        with fixture(self.docs) as run:
            control = self.docs / f'fpw-{run}.txt'
            original = control.read_bytes()
            sample = str(self.docs / f'fpw-{run}' / 'sample.txt')
            # Only the disposable sample gets an empty DACL. Restore inheritance
            # before the owner validates the fixture.
            flags = security.DACL_SECURITY_INFORMATION
            try:
                control.write_text(run + ' S-1-0-0', encoding='ascii')
                security.SetNamedSecurityInfo(
                    sample, security.SE_FILE_OBJECT, flags | security.PROTECTED_DACL_SECURITY_INFORMATION,
                    None, None, security.ACL(), None)
                result = self.probe(run)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.decode().splitlines(),
                                 ['DENIED Read', 'DENIED Write', 'PASS WIN-04 ' + run])
            finally:
                security.SetNamedSecurityInfo(
                    sample, security.SE_FILE_OBJECT, flags | security.UNPROTECTED_DACL_SECURITY_INFORMATION,
                    None, None, security.ACL(), None)
                control.write_bytes(original)
