# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Exact publication inputs and validated immutable materializations (ADR 0091)."""
from dataclasses import dataclass
import hashlib
import json
import mimetypes
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tempfile

from spikes.metadata import parse_json, require
from spikes.resource_limits import LIMITS

MAX_RELEASE = LIMITS.publication_release_bytes
MAX_ASSET_BYTES = 25 * 1024 * 1024
MAX_FILES = 1000


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read_file(path, maximum=MAX_ASSET_BYTES):
    path = Path(path)
    require(path.absolute() == path.resolve(), 'Publication path contains symlinks')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_size <= maximum,
                'Invalid or oversized publication file')
        raw = b''
        while len(raw) <= maximum:
            part = os.read(fd, min(65536, maximum + 1 - len(raw)))
            if not part:
                break
            raw += part
        require(len(raw) <= maximum, 'Publication file exceeds limit')
        return raw
    finally:
        os.close(fd)


def freeze(config, registry, template, module_version, runtime_revision, *, context=None):
    require(len(encoded(config)) <= 256 * 1024, 'CMS config exceeds size limit')
    parse_json(registry, 1024 * 1024)
    require(len(template) <= 1024 * 1024, 'Publication template exceeds limit')
    value = dict(schema='fpw-publication-input-snapshot-v1', config=config,
                 registry=registry.decode('utf-8'), template=template.decode('utf-8'),
                 module_version=module_version, runtime_revision=runtime_revision,
                 context=context or {})
    return value, digest(encoded(value))


def files(root, hostnames):
    root = Path(root).absolute()
    require(root.resolve() == root and root.is_dir(), 'Unsafe publication output')
    require(isinstance(hostnames, list) and hostnames == sorted(set(hostnames))
            and 0 < len(hostnames) <= 32
            and all(isinstance(h, str) and re.fullmatch(r'[a-z0-9][a-z0-9.-]{0,251}[a-z0-9]', h)
                    and '..' not in h for h in hostnames), 'Invalid release hostnames')
    result = {}
    for path in sorted(root.rglob('*')):
        require(not path.is_symlink(), 'Publication output contains a symlink')
        if path.is_dir():
            continue
        relative = path.relative_to(root).as_posix()
        require(PurePosixPath(relative).parts[0] in hostnames, 'Unexpected publication host')
        result[relative] = read_file(path)
        require(len(result) <= MAX_FILES and sum(map(len, result.values())) <= MAX_RELEASE,
                f'Publication release exceeds limits ({MAX_RELEASE // (1024 * 1024)} MiB or {MAX_FILES} files)')
    require(all(h + '/index.html' in result for h in hostnames), 'Missing publication index')
    return result


@dataclass(frozen=True)
class VerifiedRelease:
    root: Path
    manifest: dict
    contents: tuple

    def __fspath__(self):
        return str(self.root)

    @property
    def release_id(self):
        return digest(encoded(self.manifest))


def build_manifest(input_digest, contents, hostnames, routing_sha256):
    require(isinstance(hostnames, list) and hostnames == sorted(set(hostnames))
            and 0 < len(hostnames) <= 32, 'Invalid manifest hostnames')
    require(isinstance(contents, dict) and 0 < len(contents) <= MAX_FILES
            and sum(len(v) for v in contents.values()) <= MAX_RELEASE, 'Invalid manifest size')
    for path in contents:
        require(isinstance(path, str) and path == PurePosixPath(path).as_posix()
                and not path.startswith('/') and '\\' not in path
                and '..' not in PurePosixPath(path).parts and '.' not in PurePosixPath(path).parts
                and len(PurePosixPath(path).parts) >= 2 and PurePosixPath(path).parts[0] in hostnames,
                'Unsafe publication manifest path')
    require(all(h+'/index.html' in contents for h in hostnames), 'Missing manifest index')
    return dict(schema='fpw-publication-materialized-release-v1', input_digest=input_digest,
                hostnames=hostnames, routing_sha256=routing_sha256,
                assets=[dict(path=p, size=len(raw), sha256=digest(raw),
                             content_type=mimetypes.guess_type(p)[0] or 'application/octet-stream')
                        for p, raw in sorted(contents.items())])


def verify(root, expected_id):
    require(isinstance(expected_id, str) and re.fullmatch(r'[0-9a-f]{64}', expected_id),
            'Invalid publication release identity')
    root = Path(root).absolute()
    manifest = parse_json(read_file(root / 'release.json', 1024 * 1024), 1024 * 1024)
    require(isinstance(manifest, dict) and set(manifest) == {
        'schema', 'input_digest', 'hostnames', 'routing_sha256', 'assets'}
        and manifest['schema'] == 'fpw-publication-materialized-release-v1'
        and digest(encoded(manifest)) == expected_id, 'Publication release manifest changed')
    contents = files(root / 'files', manifest['hostnames'])
    require(build_manifest(manifest['input_digest'], contents, manifest['hostnames'],
                           manifest['routing_sha256']) == manifest, 'Publication release assets changed')
    require({p.name for p in root.iterdir()} == {'release.json', 'files'},
            'Unexpected publication release entry')
    return VerifiedRelease(root / 'files', manifest, tuple(sorted(contents.items())))


def publish(parent, input_digest, output, hostnames, routing_sha256):
    parent = Path(parent)
    parent.mkdir(mode=0o700, exist_ok=True)
    require(parent.absolute() == parent.resolve() and stat.S_IMODE(parent.stat().st_mode) == 0o700,
            'Unsafe publication release directory')
    contents = files(output, hostnames)
    manifest = build_manifest(input_digest, contents, hostnames, routing_sha256)
    release_id = digest(encoded(manifest)); target = parent / release_id
    if target.exists():
        return verify(target, release_id)
    temp = Path(tempfile.mkdtemp(prefix='.release-', dir=parent))
    try:
        (temp / 'files').mkdir(mode=0o700)
        for path, raw in contents.items():
            destination = temp / 'files' / path
            destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with destination.open('xb') as stream:
                stream.write(raw); stream.flush(); os.fsync(stream.fileno())
            destination.chmod(0o400)
        with (temp / 'release.json').open('xb') as stream:
            stream.write(encoded(manifest)); stream.flush(); os.fsync(stream.fileno())
        (temp / 'release.json').chmod(0o400)
        for directory in sorted([p for p in temp.rglob('*') if p.is_dir()], reverse=True) + [temp]:
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        os.rename(temp, target)
        fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        if temp.exists():
            shutil.rmtree(temp)
    return verify(target, release_id)


def atomic_write(path, data):
    path = Path(path)
    require(path.parent.absolute() == path.parent.resolve(), 'Unsafe publication write directory')
    fd, name = tempfile.mkstemp(prefix='.'+path.name+'-', dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data); stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(directory)
        finally: os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)
