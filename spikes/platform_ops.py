# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Native operations. Callers own handles, authorization and recovery order."""
import sys


class UnsupportedPlatform(RuntimeError):
    """No verified native implementation is available for this host."""


def require_supported():
    if sys.platform != 'linux':
        raise UnsupportedPlatform(f'Unsupported workspace platform: {sys.platform}')


def _backend(*, windows=False):
    if windows and sys.platform == 'win32':
        from spikes import platform_windows
        return platform_windows
    require_supported()
    from spikes import platform_linux
    return platform_linux


def lock(handle, *, shared=False, blocking=True):
    """Accept an fd or open file. Nonblocking contention raises BlockingIOError."""
    _backend(windows=True).lock(handle, shared=shared, blocking=blocking)


def unlock(handle):
    _backend(windows=True).unlock(handle)


def sync_dir(path):
    _backend(windows=True).sync_dir(path)


def prepare_index_file(path, *, create):
    """Check the final component before SQLite opens the local projection."""
    _backend(windows=True).prepare_index_file(path, create=create)


def replace_file(source, target):
    """Replace atomically. The caller synchronizes the affected directories."""
    _backend(windows=True).replace_file(source, target)


def publish_directory(source, target):
    """Atomically publish only if the destination does not exist."""
    _backend(windows=True).publish_directory(source, target)


def exchange_directories(source, target):
    """Exchange existing directories in one operation."""
    _backend().exchange_directories(source, target)


def state_home():
    return _backend(windows=True).state_home()


def private_directory(path, *, create=False):
    """Check a private runtime directory, optionally creating its last component."""
    return _backend(windows=True).private_directory(path, create=create)


def owned_by_user(info):
    return _backend().owned_by_user(info)


def is_elevated():
    return _backend().is_elevated()


def profile_names():
    """Display names only. Never use these values to authorize access."""
    return _backend().profile_names()


def read_owned_file(root, parts, limit):
    """Read validated relative path components without following links."""
    return _backend().read_owned_file(root, parts, limit)
