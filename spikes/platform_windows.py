# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Win32 locks, same-volume moves and node storage."""
from contextlib import closing, contextmanager
import ctypes
from ctypes.wintypes import BOOL, DWORD, HANDLE, LPCWSTR, LPVOID
import errno
import msvcrt
import os
from pathlib import Path
import stat

import ntsecuritycon
import pywintypes
import win32api
import win32con
import win32file
import win32security
import winerror
from win32com.shell import shell


class _Overlapped(ctypes.Structure):
    _fields_ = [('Internal', ctypes.c_size_t), ('InternalHigh', ctypes.c_size_t),
                ('Offset', DWORD), ('OffsetHigh', DWORD), ('hEvent', HANDLE)]


_kernel = ctypes.WinDLL('kernel32', use_last_error=True)
_lock = _kernel.LockFileEx
_lock.argtypes = [HANDLE, DWORD, DWORD, DWORD, DWORD, ctypes.POINTER(_Overlapped)]
_lock.restype = BOOL
_unlock = _kernel.UnlockFileEx
_unlock.argtypes = [HANDLE, DWORD, DWORD, DWORD, ctypes.POINTER(_Overlapped)]
_unlock.restype = BOOL
_LOCKFILE_FAIL_IMMEDIATELY = 1
_LOCKFILE_EXCLUSIVE_LOCK = 2
_ERROR_LOCK_VIOLATION = 33


def _handle(file):
    return msvcrt.get_osfhandle(file if isinstance(file, int) else file.fileno())


def lock(handle, *, shared, blocking):
    # All participants reserve the same byte, even on an empty lock file.
    flags = 0 if shared else _LOCKFILE_EXCLUSIVE_LOCK
    if not blocking:
        flags |= _LOCKFILE_FAIL_IMMEDIATELY
    if not _lock(_handle(handle), flags, 0, 1, 0, ctypes.byref(_Overlapped())):
        error = ctypes.get_last_error()
        if not blocking and error == _ERROR_LOCK_VIOLATION:
            raise BlockingIOError(errno.EAGAIN, 'File lock is busy') from ctypes.WinError(error)
        raise ctypes.WinError(error)


def unlock(handle):
    if not _unlock(_handle(handle), 0, 1, 0, ctypes.byref(_Overlapped())):
        raise ctypes.WinError(ctypes.get_last_error())


_move = _kernel.MoveFileExW
_move.argtypes = [LPCWSTR, LPCWSTR, DWORD]
_move.restype = BOOL
_MOVEFILE_REPLACE_EXISTING = 1
_MOVEFILE_WRITE_THROUGH = 8


def _path(path):
    value = os.fsdecode(path)
    if '\0' in value:
        raise ValueError('embedded null character')
    return value


def _rename(source, target, flags):
    # Never allow COPY_ALLOWED. Write-through does not replace directory sync.
    if not _move(_path(source), _path(target), flags | _MOVEFILE_WRITE_THROUGH):
        raise ctypes.WinError(ctypes.get_last_error())


def replace_file(source, target):
    _rename(source, target, _MOVEFILE_REPLACE_EXISTING)


def publish_directory(source, target):
    _rename(source, target, 0)


class _AttributeTagInfo(ctypes.Structure):
    _fields_ = [('FileAttributes', DWORD), ('ReparseTag', DWORD)]


_create = _kernel.CreateFileW
_create.argtypes = [LPCWSTR, DWORD, DWORD, LPVOID, DWORD, DWORD, HANDLE]
_create.restype = HANDLE
_info = _kernel.GetFileInformationByHandleEx
_info.argtypes = [HANDLE, ctypes.c_int, LPVOID, DWORD]
_info.restype = BOOL
_flush = _kernel.FlushFileBuffers
_flush.argtypes = [HANDLE]
_flush.restype = BOOL
_close = _kernel.CloseHandle
_close.argtypes = [HANDLE]
_close.restype = BOOL
_GENERIC_READ = 0x80000000
_GENERIC_WRITE = 0x40000000
_SHARE_READ_WRITE_DELETE = 7
_OPEN_EXISTING = 3
_OPEN_ALWAYS = 4
_FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
_FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
_FILE_ATTRIBUTE_TAG_INFO = 9
_FILE_ATTRIBUTE_DIRECTORY = 0x10
_FILE_ATTRIBUTE_REPARSE_POINT = 0x400


def _open_checked_handle(path, *, directory, create=False, readonly=False):
    flags = _FILE_FLAG_OPEN_REPARSE_POINT
    access = 0 if readonly else _GENERIC_WRITE
    if directory:
        flags |= _FILE_FLAG_BACKUP_SEMANTICS
    else:
        access |= _GENERIC_READ
    handle = _create(_path(path), access, _SHARE_READ_WRITE_DELETE,
                     None, _OPEN_ALWAYS if create else _OPEN_EXISTING, flags, None)
    if handle == HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        info = _AttributeTagInfo()
        if not _info(handle, _FILE_ATTRIBUTE_TAG_INFO, ctypes.byref(info), ctypes.sizeof(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        if info.FileAttributes & _FILE_ATTRIBUTE_REPARSE_POINT:
            raise OSError(errno.ELOOP, 'Refusing reparse point', path)
        if directory and not info.FileAttributes & _FILE_ATTRIBUTE_DIRECTORY:
            raise NotADirectoryError(errno.ENOTDIR, 'Expected a directory', path)
        if not directory and info.FileAttributes & _FILE_ATTRIBUTE_DIRECTORY:
            raise IsADirectoryError(errno.EISDIR, 'Expected a file', path)
        return handle
    except BaseException:
        _close(handle)
        raise


@contextmanager
def _checked_handle(path, *, directory, create=False):
    handle = _open_checked_handle(path, directory=directory, create=create)
    try:
        yield handle
    finally:
        if not _close(handle):
            raise ctypes.WinError(ctypes.get_last_error())


def prepare_index_file(path, *, create):
    with _checked_handle(path, directory=False, create=create):
        pass


def sync_dir(path):
    """Request a flush on the directory itself. Never follow a final junction."""
    with _checked_handle(path, directory=True) as handle:
        if not _flush(handle):
            raise ctypes.WinError(ctypes.get_last_error())


def state_home():
    """Resolve the current user's local known folder without creating it."""
    location = shell.SHGetKnownFolderPath(shell.FOLDERID_LocalAppData, 0, None)
    if not Path(location).is_absolute():
        raise ValueError('LocalAppData must be an absolute path')
    return Path(location)


def _user_sid():
    with closing(win32security.OpenProcessToken(win32api.GetCurrentProcess(),
                                               win32con.TOKEN_QUERY)) as token:
        return win32security.GetTokenInformation(token, win32security.TokenUser)[0]


_INHERIT = win32security.SUB_CONTAINERS_AND_OBJECTS_INHERIT


def _private_attributes(owner):
    # Supply the protected DACL at creation, before any file can be written.
    acl = win32security.ACL()
    acl.AddAccessAllowedAceEx(win32security.ACL_REVISION, _INHERIT,
                              ntsecuritycon.FILE_ALL_ACCESS, owner)
    attributes = pywintypes.SECURITY_ATTRIBUTES()
    descriptor = attributes.SECURITY_DESCRIPTOR
    descriptor.SetSecurityDescriptorOwner(owner, False)
    descriptor.SetSecurityDescriptorDacl(True, acl, False)
    protected = win32security.SE_DACL_PROTECTED
    descriptor.SetSecurityDescriptorControl(protected, protected)
    attributes.SECURITY_DESCRIPTOR = descriptor
    return attributes


def _check_private_acl(handle, owner, *, directory):
    descriptor = win32security.GetSecurityInfo(
        handle, win32security.SE_FILE_OBJECT,
        win32security.OWNER_SECURITY_INFORMATION | win32security.DACL_SECURITY_INFORMATION)
    control, _ = descriptor.GetSecurityDescriptorControl()
    acl = descriptor.GetSecurityDescriptorDacl()
    protected = bool(control & win32security.SE_DACL_PROTECTED)
    flags = _INHERIT if directory else (0 if protected else win32security.INHERITED_ACE)
    expected = ((win32security.ACCESS_ALLOWED_ACE_TYPE, flags),
                ntsecuritycon.FILE_ALL_ACCESS, owner)
    if (descriptor.GetSecurityDescriptorOwner() != owner
            or (directory and not protected)
            or acl is None or acl.GetAceCount() != 1 or acl.GetAce(0) != expected):
        raise ValueError('Expected private storage restricted to this user')


def open_nofollow_fd(path, *, create):
    path = path.absolute()
    reserved = os.path.isreserved(path.name) if hasattr(os.path, 'isreserved') else path.is_reserved()
    if (len(path.drive) != 2 or not path.name or ':' in path.name
            or path.name.endswith((' ', '.')) or reserved):
        raise ValueError('Invalid local file name')
    handle = _open_checked_handle(path, directory=False, create=create, readonly=not create)
    try:
        # Ownership transfers to the CRT only on success.
        return msvcrt.open_osfhandle(handle, os.O_BINARY | (os.O_RDWR if create else os.O_RDONLY))
    except BaseException:
        _close(handle)
        raise


def check_private_fd(fd):
    handle = msvcrt.get_osfhandle(fd)
    try:
        info = win32file.GetFileInformationByHandle(handle)
        attributes, links = info[0], info[7]
        if (win32file.GetFileType(handle) != win32file.FILE_TYPE_DISK or links != 1
                or attributes & (_FILE_ATTRIBUTE_REPARSE_POINT | _FILE_ATTRIBUTE_DIRECTORY)):
            raise ValueError('Unsafe private file')
        _check_private_acl(handle, _user_sid(), directory=False)
    except pywintypes.error as exc:
        raise ctypes.WinError(exc.winerror) from exc


def private_directory(path, *, create):
    """Create or validate a private leaf in an existing local NTFS hierarchy."""
    path = Path(_path(path))
    absolute = path.absolute()
    if (len(absolute.drive) != 2 or not absolute.name
            or any(part == '..' or ':' in part or part.endswith((' ', '.'))
                   for part in absolute.parts[1:])):
        raise ValueError('Expected a local runtime directory')
    try:
        if (win32file.GetDriveType(absolute.anchor) != win32file.DRIVE_FIXED
                or win32api.GetVolumeInformation(absolute.anchor)[-1] != 'NTFS'):
            raise ValueError('Expected a fixed NTFS volume')
        for parent in reversed(absolute.parents):
            if parent.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError('Runtime directory must not traverse a reparse point')
        owner = _user_sid()
        if create:
            try:
                win32file.CreateDirectory(str(absolute), _private_attributes(owner))
            except pywintypes.error as exc:
                if exc.winerror != winerror.ERROR_ALREADY_EXISTS:
                    raise
        with _checked_handle(absolute, directory=True) as handle:
            _check_private_acl(handle, owner, directory=True)
    except pywintypes.error as exc:
        raise ctypes.WinError(exc.winerror) from exc
    return path
