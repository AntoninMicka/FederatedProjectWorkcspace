# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Bounded process-local results derived from immutable Git commits (AUDIT-B8).

An entry is a pure function of one exact commit and the validators loaded in
this process. It is never authority: roles, privacy boundaries, HEAD, branch,
working files and pending operations stay live checks of the caller. Failures
are not stored and a restart rebuilds everything from Git.
"""
from collections import OrderedDict
from collections.abc import Mapping
from pathlib import Path
import pickle
import re
import threading

from spikes.git_budget import check_deadline

MAX_ENTRIES = 128
MAX_BYTES = 64 * 1024 * 1024
SINGLE_READS = 8
SMALL_FILE = 64 * 1024

_LOCK = threading.Lock()
_ENTRIES = OrderedDict()
_FLIGHTS = {}
_size = 0


def clear():
    """Drop every entry, as a restart would."""
    global _size
    with _LOCK:
        _ENTRIES.clear(); _size = 0


def _history(git):
    """Identify a repository whose object IDs alone determine content and ancestry.

    Replacement refs, grafts, shallow boundaries and unknown ref storage can
    change what one commit ID means, so such repositories are never cached.
    """
    root = Path(git.root); directory = root / '.git'
    try:
        info = directory.lstat()
        if not directory.is_dir() or directory.is_symlink():
            return None
        if any((directory / name).exists() for name in ('shallow', 'info/grafts', 'reftable')):
            return None
        replaced = directory / 'refs/replace'
        if replaced.exists() and any(replaced.iterdir()):
            return None
        packed = directory / 'packed-refs'
        if packed.exists() and b' refs/replace/' in packed.read_bytes():
            return None
    except OSError:
        return None
    return str(root), info.st_dev, info.st_ino


def _store(key, raw):
    global _size
    if len(raw) > MAX_BYTES // 2:
        return
    with _LOCK:
        previous = _ENTRIES.pop(key, None)
        if previous is not None:
            _size -= len(previous)
        _ENTRIES[key] = raw; _size += len(raw)
        while len(_ENTRIES) > MAX_ENTRIES or _size > MAX_BYTES:
            _, old = _ENTRIES.popitem(last=False); _size -= len(old)


def derived(git, commit, kind, compute):
    """Return a private copy of compute()'s plain data for one exact commit.

    Concurrent readers wait for a single computation within their own Git
    deadline. A failed owner leaves nothing behind; the next reader retries.
    """
    history = _history(git) if re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', commit or '') else None
    if history is None:
        return compute()
    key = (*history, commit, kind)
    while True:
        with _LOCK:
            raw = _ENTRIES.get(key)
            if raw is not None:
                _ENTRIES.move_to_end(key)
                break
            flight = _FLIGHTS.get(key)
            if flight is None:
                flight = _FLIGHTS[key] = (threading.Event(), threading.get_ident())
                break
        if flight[1] == threading.get_ident():
            return compute()
        while not flight[0].wait(0.05):
            check_deadline(git.deadline)
        check_deadline(git.deadline)
    if raw is not None:
        return pickle.loads(raw)
    try:
        value = compute()
        _store(key, pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL))
        return value
    finally:
        with _LOCK:
            _FLIGHTS.pop(key, None)
        flight[0].set()


class CommitFiles(Mapping):
    """Read-only committed files; bytes are read from exact blob IDs on demand.

    The table was validated with the commit. Loaded bytes belong to this one
    reader and are released with it, so large projects do not stay in memory.
    """
    def __init__(self, git, table, loaded=None):
        # A fresh reader keeps the ambient budget, not an expired open deadline.
        self._git = type(git)(git.root)
        self._table = {path: (oid, size) for path, oid, size in table}
        self._loaded = dict(loaded or {})
        self._misses = 0

    def load(self, paths=None):
        """Read many files with one Git process.

        A reader that keeps asking gets the small files at once and, if it still
        asks, the rest. Process count therefore never follows the project size.
        """
        wanted = self._table if paths is None else list(paths)
        missing = [path for path in wanted if path not in self._loaded]
        if missing:
            self._misses += 1
            if self._misses > 2 * SINGLE_READS:
                missing = [path for path in self._table if path not in self._loaded]
            elif self._misses > SINGLE_READS:
                wanted = set(missing)
                missing = [path for path, (_, size) in self._table.items() if path not in self._loaded
                           and (size <= SMALL_FILE or path in wanted)]
            self._loaded.update(self._git.blobs([(path, *self._table[path]) for path in missing]))
        return self

    def __getitem__(self, path):
        if path not in self._loaded:
            self._table[path]  # KeyError for an unknown path
            self.load((path,))
        return self._loaded[path]

    def __contains__(self, path):
        return path in self._table

    def __iter__(self):
        return iter(self._table)

    def __len__(self):
        return len(self._table)

    def under(self, prefix):
        """Files below one directory, without reading any other content."""
        paths = [path for path in self._table if path.startswith(prefix)]
        self.load(paths)
        return {path: self._loaded[path] for path in paths}

    def items(self):
        self.load()
        return {path: self._loaded[path] for path in self._table}.items()

    def values(self):
        return dict(self.items()).values()


def under(files, prefix):
    """Select one artifact directory from a snapshot dict or lazy commit files."""
    if isinstance(files, CommitFiles):
        return files.under(prefix)
    return {path: raw for path, raw in files.items() if path.startswith(prefix)}


def load(files, paths):
    """Read a known set of paths together when the snapshot is lazy."""
    if isinstance(files, CommitFiles):
        files.load([path for path in paths if path in files])
    return files


def snapshot(git, commit, validate=None):
    """Return (files, entities) of one fully validated commit."""
    fresh = {}

    def compute():
        nonlocal validate
        if validate is None:
            from spikes.metadata import validate_snapshot as validate
        files = git.snapshot(commit)
        results = {}
        entities = validate(files, results=results)
        table = git.entries(commit)
        fresh['files'] = files
        if 'publication' in results:
            publication = results['publication']
            derived(git, commit, 'publication', lambda: publication)
        return table, entities

    table, entities = derived(git, commit, 'snapshot', compute)
    return CommitFiles(git, table, fresh.get('files')), entities


def publication_records(git, commit, files, entities):
    """Publication records of a commit already validated through snapshot()."""
    from spikes.publication_schema import records
    return derived(git, commit, 'publication', lambda: records(files, entities))
