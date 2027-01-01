# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Linux primitives used by platform_ops."""
import ctypes
import fcntl
import getpass
import os
from pathlib import Path
import pwd
import stat


def lock(handle, *, shared, blocking):
    mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
    fcntl.flock(handle, mode if blocking else mode | fcntl.LOCK_NB)


def unlock(handle):
    fcntl.flock(handle, fcntl.LOCK_UN)


def prepare_index_file(path, *, create):
    flags = os.O_RDWR | os.O_NOFOLLOW
    fd = os.open(path, flags | os.O_CREAT if create else flags, 0o600)
    os.close(fd)


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace_file(source, target):
    os.replace(source, target)


def _renameat2(source, target, flags):
    at_fdcwd = -100
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(at_fdcwd, os.fsencode(source), at_fdcwd, os.fsencode(target), flags):
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))


def publish_directory(source, target):
    _renameat2(source, target, 1)  # RENAME_NOREPLACE


def exchange_directories(source, target):
    _renameat2(source, target, 2)  # RENAME_EXCHANGE


def state_home():
    base = os.environ.get('XDG_STATE_HOME')
    return Path(base) if base and Path(base).is_absolute() else Path.home() / '.local' / 'state'


def private_directory(path, *, create):
    path = Path(path)
    if create:
        if path.parent.absolute() != path.parent.resolve(strict=True):
            raise ValueError('runtime directory must not contain symlinks')
        path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or not owned_by_user(info) or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError('runtime directory must be owned by this user with mode 0700')
    if path.absolute() != path.resolve(strict=True):
        raise ValueError('runtime directory must not contain symlinks')
    return path


def open_nofollow_fd(path, *, create):
    flags = os.O_RDWR | os.O_CREAT if create else os.O_RDONLY
    return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)


def check_private_fd(fd):
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or not owned_by_user(info) or info.st_mode & 0o077):
        raise ValueError('Unsafe private file')


def owned_by_user(info):
    return info.st_uid == os.getuid()


def is_elevated():
    return os.geteuid() == 0


def profile_names():
    try:
        account = pwd.getpwuid(os.getuid())
        return account.pw_gecos.split(',', 1)[0].strip(), account.pw_name
    except (KeyError, OSError):
        return (getpass.getuser(),)


def _identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def read_owned_file(root, parts, limit):
    from spikes.metadata import require
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, flags)
    try:
        for part in parts[:-1]:
            next_fd = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        content_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(content_fd, 'rb') as handle:
            before = os.fstat(handle.fileno())
            require(stat.S_ISREG(before.st_mode) and owned_by_user(before) and before.st_nlink == 1,
                    'Expected owned regular working file')
            require(before.st_size <= limit, 'Working file exceeds limit')
            raw = handle.read(limit + 1)
            after = os.fstat(handle.fileno())
            current = os.stat(parts[-1], dir_fd=fd, follow_symlinks=False)
            require(_identity(before) == _identity(after) == _identity(current),
                    'Working file changed while reading; refresh')
    finally:
        os.close(fd)
    require(len(raw) <= limit, 'Working file exceeds limit')
    return raw
