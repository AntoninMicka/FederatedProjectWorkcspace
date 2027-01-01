# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Win32 locks, same-volume moves and directory flushing."""
from contextlib import contextmanager
import ctypes
from ctypes.wintypes import BOOL, DWORD, HANDLE, LPCWSTR, LPVOID
import errno
import msvcrt
import os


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


@contextmanager
def _checked_handle(path, *, directory, create=False):
    flags = _FILE_FLAG_OPEN_REPARSE_POINT
    access = _GENERIC_WRITE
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
