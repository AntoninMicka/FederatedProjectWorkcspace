# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Private stores must stay outside Git; ask Git once per directory (AUDIT-B13-T3)."""
import os
from pathlib import Path
import subprocess
import threading

from spikes.metadata import require

_verified = {}
_guard = threading.Lock()
LIMIT = 256


def outside_git(root, message):
    """Refuse a store inside a repository.

    The answer is reused only for the same directory (device and inode) while
    no ancestor has a ``.git`` entry, so a replaced directory or a repository
    created around the store is asked about again. Owner, mode and symlink
    checks stay with the caller and run on every access.
    """
    root = Path(root).absolute(); info = os.lstat(root)
    identity = info.st_dev, info.st_ino
    if (_verified.get(str(root)) == identity
            and not any(os.path.lexists(parent / '.git') for parent in (root, *root.parents))):
        return
    with _guard: _verified.pop(str(root), None)
    result = subprocess.run(['git', '-C', str(root), 'rev-parse', '--show-toplevel'],
                            capture_output=True, timeout=5)
    require(result.returncode == 128, message)
    with _guard:
        if len(_verified) >= LIMIT: _verified.clear()
        _verified[str(root)] = identity
