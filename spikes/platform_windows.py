# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Win32 locks on synchronous CRT descriptors and same-volume moves."""
import ctypes
from ctypes.wintypes import BOOL, DWORD, HANDLE, LPCWSTR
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


def _rename(source, target, flags):
    source, target = os.fsdecode(source), os.fsdecode(target)
    if '\0' in source or '\0' in target:
        raise ValueError('embedded null character')
    # Never allow COPY_ALLOWED. Write-through does not replace directory sync.
    if not _move(source, target, flags | _MOVEFILE_WRITE_THROUGH):
        raise ctypes.WinError(ctypes.get_last_error())


def replace_file(source, target):
    _rename(source, target, _MOVEFILE_REPLACE_EXISTING)


def publish_directory(source, target):
    _rename(source, target, 0)
