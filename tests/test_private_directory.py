# SPDX-FileCopyrightText: 2027 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Private node storage on Linux and local Windows NTFS."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from spikes import platform_ops
from spikes.local_api import private_directory
from spikes.project_creation import default_node_path


@unittest.skipUnless(sys.platform in ('linux', 'win32'), 'Native runtime directories')
class PrivateDirectoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.parent = Path(temporary.name).resolve()
        self.path = self.parent / 'soukromý uzel'

    def test_check_does_not_create_and_initialization_preserves_contents(self):
        with self.assertRaises(FileNotFoundError):
            private_directory(self.path)
        self.assertFalse(self.path.exists())
        self.assertEqual(platform_ops.private_directory(self.path, create=True), self.path)
        marker = self.path / 'marker'
        marker.write_bytes(b'keep')
        platform_ops.private_directory(self.path, create=True)
        self.assertEqual(private_directory(self.path), self.path)
        self.assertEqual(marker.read_bytes(), b'keep')

    def test_linked_parent_cannot_redirect_creation(self):
        actual = self.parent / 'actual'
        actual.mkdir()
        if sys.platform == 'win32':
            import _winapi
            _winapi.CreateJunction(str(actual), str(self.path))
        else:
            self.path.symlink_to(actual, target_is_directory=True)
        with self.assertRaises((ValueError, OSError)):
            platform_ops.private_directory(self.path / 'new', create=True)
        with self.assertRaises((ValueError, OSError)):
            private_directory(self.path)
        self.assertEqual(list(actual.iterdir()), [])

    @unittest.skipUnless(sys.platform == 'linux', 'Linux permissions')
    def test_insecure_mode_is_not_repaired(self):
        self.path.mkdir()
        self.path.chmod(0o755)
        with self.assertRaises(ValueError):
            platform_ops.private_directory(self.path, create=True)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o755)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows known folder')
    def test_default_node_location_is_lazy(self):
        from win32com.shell import shell

        with patch.dict(os.environ, XDG_STATE_HOME='ignored', LOCALAPPDATA='ignored'), \
                patch.object(shell, 'SHGetKnownFolderPath', return_value=str(self.path)) as folder:
            self.assertEqual(default_node_path(), self.path / 'federated-workspace' / 'node.json')
            folder.assert_called_once_with(shell.FOLDERID_LocalAppData, 0, None)
        self.assertFalse(self.path.exists())

    @unittest.skipUnless(sys.platform == 'win32', 'Windows security descriptors')
    def test_inherited_acl_is_not_a_protected_directory(self):
        platform_ops.private_directory(self.path, create=True)
        child = self.path / 'inherited'
        child.mkdir()
        with self.assertRaises(ValueError):
            platform_ops.private_directory(child, create=True)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows path syntax')
    def test_invalid_paths_fail_before_creation(self):
        for path in (str(self.path) + '\0suffix', str(self.path) + ':stream',
                     str(self.path) + '.', self.parent / '..' / self.parent.name / 'other'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                platform_ops.private_directory(path, create=True)
        self.assertEqual(list(self.parent.iterdir()), [])

    @unittest.skipUnless(sys.platform == 'win32', 'Windows security descriptors')
    def test_owner_only_acl_is_inherited_and_foreign_identity_is_refused(self):
        import ntsecuritycon
        import win32security as security
        from spikes import platform_windows

        platform_ops.private_directory(self.path, create=True)
        marker = self.path / 'marker'
        marker.write_bytes(b'keep')
        owner = platform_windows._user_sid()
        for path, flags in ((self.path, security.SUB_CONTAINERS_AND_OBJECTS_INHERIT),
                            (marker, security.INHERITED_ACE)):
            descriptor = security.GetNamedSecurityInfo(
                str(path), security.SE_FILE_OBJECT,
                security.OWNER_SECURITY_INFORMATION | security.DACL_SECURITY_INFORMATION)
            self.assertEqual(descriptor.GetSecurityDescriptorOwner(), owner)
            acl = descriptor.GetSecurityDescriptorDacl()
            self.assertEqual(acl.GetAceCount(), 1)
            self.assertEqual(acl.GetAce(0), ((security.ACCESS_ALLOWED_ACE_TYPE, flags),
                                             ntsecuritycon.FILE_ALL_ACCESS, owner))
        # A mismatched SID exercises application validation, not a second login.
        foreign = security.CreateWellKnownSid(security.WinAnonymousSid)
        with patch.object(platform_windows, '_user_sid', return_value=foreign):
            with self.assertRaises(ValueError):
                private_directory(self.path)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows security descriptors')
    def test_extra_access_is_rejected_without_rewriting_acl(self):
        import ntsecuritycon
        import win32security as security

        platform_ops.private_directory(self.path, create=True)
        flags = security.DACL_SECURITY_INFORMATION

        def read_acl():
            return security.GetNamedSecurityInfo(
                str(self.path), security.SE_FILE_OBJECT, flags).GetSecurityDescriptorDacl()

        acl = read_acl()
        acl.AddAccessAllowedAceEx(security.ACL_REVISION, 0, ntsecuritycon.FILE_GENERIC_READ,
                                  security.CreateWellKnownSid(security.WinWorldSid))
        security.SetNamedSecurityInfo(str(self.path), security.SE_FILE_OBJECT,
                                      flags | security.PROTECTED_DACL_SECURITY_INFORMATION,
                                      None, None, acl, None)
        for create in (False, True):
            with self.assertRaises(ValueError):
                platform_ops.private_directory(self.path, create=create)
        self.assertEqual(read_acl().GetAceCount(), 2)
        self.assertEqual(list(self.path.iterdir()), [])
