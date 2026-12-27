# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Resumable transfer of a project history above one bundle (AUDIT-B12).

History is cut into slices of whole commits. Each slice is a native Git bundle
relative to commits the other node already holds. The receiver validates it and
keeps it in a private quarantine repository, never in the project. The ordinary
signed content exchange then carries only the remaining difference and remains
the single step that publishes anything.

Nothing about the progress is stored besides the quarantine itself: its refs
name the validated commits, so an interrupted transfer continues from them.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import ssl
import subprocess
import tempfile
import time
from uuid import uuid4

from spikes.administration import AccessDenied, identifier
from spikes.git_transfer import MAX_BUNDLE, git_run
from spikes.metadata import ValidationError, require, require_version
from spikes.network_backend import private_root
from spikes.request_ownership import bounded_project_requests
from spikes.storage import Git
from spikes.sync_refusal import REJECTED, refusal_fields, refusing

PATH = '/v1/federation/content-part'
CONTENT_TYPE = 'application/vnd.federated-workspace.content-part-v1'
PART_VERSIONS = frozenset({1})
MAX_PART = 16 * 1024 * 1024        # target size; one larger commit still fits MAX_BUNDLE
MAX_PART_COMMITS = 25              # keeps validation of a slice within one request
MAX_QUARANTINE = 2 * 1024 * 1024 * 1024
MIN_FREE = 256 * 1024 * 1024
ABANDONED_AFTER = 7 * 24 * 3600
MAX_COMMITS = 64
_EMPTY = hashlib.sha256(b'').hexdigest()
_COMMON = {'schema_version', 'project_id', 'source_node_id', 'recipient_node_id',
           'have', 'base', 'tips', 'size', 'sha256'}


def commit_list(value):
    from spikes.federation_sync import HASH
    require(isinstance(value, list) and len(value) <= MAX_COMMITS
            and all(isinstance(item, str) and HASH.fullmatch(item) for item in value)
            and value == sorted(set(value)), 'Invalid commit inventory')
    return value


def validate_message(value, *, response):
    fields = _COMMON | ({'request_sha256', 'pull'} if response else {'action', 'nonce', 'sharing_level'})
    require(isinstance(value, dict), 'Invalid content part message')
    require_version(value.get('schema_version'), PART_VERSIONS, 'content-part')
    require(set(value) == fields, 'Invalid content part message')
    for name in ('project_id', 'source_node_id', 'recipient_node_id'): identifier(value[name])
    for name in ('have', 'base', 'tips'): commit_list(value[name])
    require(type(value['size']) is int and 0 <= value['size'] <= MAX_BUNDLE
            and isinstance(value['sha256'], str) and len(value['sha256']) == 64
            and (value['size'] == 0) == (not value['tips']), 'Invalid content part size')
    if response:
        require(type(value['pull']) is bool and isinstance(value['request_sha256'], str), 'Invalid content part answer')
    else:
        identifier(value['nonce'])
        require(value['action'] in {'state', 'push', 'pull'}
                and (value['action'] == 'push') == bool(value['tips']), 'Invalid content part action')
    return value


# --- quarantine -----------------------------------------------------------

def _directory(node, peer_id, project_id):
    return private_root(node) / 'content-parts' / (identifier(peer_id) + '-' + identifier(project_id))


def quarantine(node, peer_id, project_id, *, create=False):
    """The private bare repository of one peer and project, or None."""
    directory = _directory(node, peer_id, project_id)
    if not create and not directory.exists(): return None
    for path in (directory.parent, directory):
        path.mkdir(mode=0o700, exist_ok=True); info = path.lstat()
        require(path == path.resolve() and info.st_uid == os.getuid() and not info.st_mode & 0o077,
                'Unsafe content part quarantine')
    git = Git(directory)
    if not (directory / 'HEAD').exists():
        git_run(git, 'init', '--bare', '--template=')
        git_run(git, 'config', 'gc.auto', '0'); git_run(git, 'config', 'maintenance.auto', 'false')
    return git


def _held(git):
    if git is None: return []
    return git_run(git, 'for-each-ref', '--format=%(objectname)', 'refs/seed/', 'refs/parts/').stdout.split()


def _project(node, project_id, scope):
    """The registered local project and its branches permitted for the peer."""
    from spikes.federation_sync import _binding, _inventory
    binding = _binding(node, project_id)
    if binding is None or scope is None: return None, []
    source = Git(Path(binding['root']))
    return source, _inventory(source, scope)


def known(git, refs):
    """Commits validated here: permitted project branches and accepted slices."""
    return sorted({row['head'] for row in refs} | set(_held(git)))[:MAX_COMMITS]


def _seed(git, source, refs):
    """Copy the project branches a slice builds on; objects are then complete here."""
    if source is not None and refs:
        git_run(git, '-c', 'protocol.file.allow=always', 'fetch', '--no-tags', '--force', str(source.root),
                *[row['head'] + ':refs/seed/' + row['head'] for row in refs])


def _room(node, size):
    root = private_root(node) / 'content-parts'
    used = sum(path.lstat().st_size for path in root.rglob('*')) if root.exists() else 0
    require(used + size <= MAX_QUARANTINE and shutil.disk_usage(private_root(node)).free >= size * 2 + MIN_FREE,
            'Content part storage limit reached')


def store(node, git, payload, base, tips, project_id, scope):
    """Validate one slice and only then name its commits as held."""
    from spikes.federation_sync import PRIVACY, validate_histories
    _room(node, len(payload))
    if not _reachable(git, base, _held(git)): _seed(git, *_project(node, project_id, scope))
    trusted = sorted(set(_held(git)))
    require(_reachable(git, base, trusted), 'Content part base is not available')
    try:
        with tempfile.NamedTemporaryFile(dir=git.root, prefix='part-') as bundle:
            bundle.write(payload); bundle.flush()
            listed = git_run(git, 'bundle', 'list-heads', bundle.name).stdout.splitlines()
            require(sorted(line.split() for line in listed) == [[tip, 'refs/parts/' + tip] for tip in tips],
                    'Content part differs from its signed inventory')
            git_run(git, '-c', 'core.fsync=committed', 'fetch', '--no-tags', bundle.name,
                    *['refs/parts/' + tip + ':refs/incoming/' + tip for tip in tips])
        validate_histories(git, tips, project_id, PRIVACY, trusted=trusted)
        for tip in tips: git_run(git, 'update-ref', 'refs/parts/' + tip, tip)
        for old in git_run(git, 'for-each-ref', '--format=%(objectname)', 'refs/parts/').stdout.split():
            if old not in tips and any(_ancestor(git, old, tip) for tip in tips):
                git_run(git, 'update-ref', '-d', 'refs/parts/' + old)
        os.utime(git.root)
    finally:
        for ref in git_run(git, 'for-each-ref', '--format=%(refname)', 'refs/incoming/').stdout.split():
            git_run(git, 'update-ref', '-d', ref, check=False)


def clear(node, peer_id, project_id):
    """Drop the quarantine after its exchange finished; the project has it all."""
    directory = _directory(node, peer_id, project_id)
    if directory.exists(): shutil.rmtree(directory, ignore_errors=True)


def sweep(node, *, now=None):
    """Remove abandoned quarantines; an unfinished exchange keeps its own."""
    from spikes.federation_sync import _database
    root = private_root(node) / 'content-parts'
    if not root.exists(): return
    with _database(node) as db:
        used = {peer + '-' + project for peer, project in db.execute('SELECT peer_id,project_id FROM outbound')}
        for raw, in db.execute('SELECT envelope FROM inbound WHERE response_envelope IS NULL'):
            exchange = json.loads(raw)['exchange']
            used.add(exchange['source_node_id'] + '-' + exchange['project_id'])
    for path in root.iterdir():
        if path.name not in used and path.lstat().st_mtime < (now or time.time()) - ABANDONED_AFTER:
            shutil.rmtree(path, ignore_errors=True)


# --- history slices -------------------------------------------------------

def _present(git, commits):
    return [item for item in commits
            if git_run(git, 'cat-file', '-e', item + '^{commit}', check=False).returncode == 0]


def _ancestor(git, old, new):
    return git_run(git, 'merge-base', '--is-ancestor', old, new, check=False).returncode == 0


def _reachable(git, commits, tips):
    return (len(_present(git, commits)) == len(commits)
            and all(item in tips or any(_ancestor(git, item, tip) for tip in tips) for item in commits))


def _usage(git, tips, base):
    return int(git_run(git, 'rev-list', '--objects', '--disk-usage', *tips, '--not', *base).stdout or 0)


def next_slice(git, heads, have, *, limit=None):
    """The next (base, tips) to transfer, or None when the rest fits one exchange."""
    limit = MAX_PART if limit is None else limit
    base = _present(git, have)
    if not heads: return None
    rows = [line.split() for line in git_run(git, 'rev-list', '--topo-order', '--reverse', '--parents',
                                             *heads, '--not', *base).stdout.splitlines()]
    # The last commit always travels in the exchange that publishes it.
    if len(rows) < 2 or (len(rows) <= MAX_PART_COMMITS and _usage(git, heads, base) <= limit): return None
    def tips(count):
        parents = {parent for row in rows[:count] for parent in row[1:]}
        return sorted(row[0] for row in rows[:count] if row[0] not in parents)
    low, high = 1, min(len(rows) - 1, MAX_PART_COMMITS)
    while low < high:
        middle = (low + high + 1) // 2
        if _usage(git, tips(middle), base) <= limit: low = middle
        else: high = middle - 1
    return base, tips(low)


def pack_slice(git, base, tips):
    """Bundle the slice of an isolated repository that may receive helper refs."""
    from spikes.sync_refusal import TOO_LARGE
    for tip in tips: git_run(git, 'update-ref', 'refs/parts/' + tip, tip)
    with tempfile.NamedTemporaryFile(dir=git.root, prefix='slice-') as bundle:
        git_run(git, 'bundle', 'create', bundle.name, *['refs/parts/' + tip for tip in tips], '--not', *base)
        require(Path(bundle.name).stat().st_size <= MAX_BUNDLE, TOO_LARGE)
        return Path(bundle.name).read_bytes()


def exchange_base(git, heads, have):
    """Commits to leave out of the final bundle while every head stays named.

    Git drops a ref that its exclusions cover. A covered head is therefore
    replaced by its parents, which the other node necessarily holds too.
    """
    base = _present(git, have)
    covered = [head for head in heads if any(_ancestor(git, head, item) for item in base)]
    result = {item for item in base if not any(_ancestor(git, head, item) for head in covered)}
    for head in covered:
        result.update(parent for parent in git_run(git, 'show', '-s', '--format=%P', head).stdout.split()
                      if not any(_ancestor(git, other, parent) for other in heads))
    return sorted(result)[:MAX_COMMITS]


@contextmanager
def exported(source, refs, directory, *, isolated=True):
    """Copy of exactly the shared branches; local objects cannot mask gaps.

    ``isolated=False`` borrows the project's objects to pack one slice. Its
    commits are still validated and the receiving node checks completeness.
    """
    with tempfile.TemporaryDirectory(prefix='sharing-parts-', dir=directory) as temporary:
        git = Git(Path(temporary)); git_run(git, 'init', '--bare', '--template=')
        if isolated:
            git_run(git, '-c', 'protocol.file.allow=always', 'fetch', '--no-tags', str(source.root),
                    *[row['head'] + ':' + row['ref'] for row in refs])
        else:
            objects = Path(git_run(source, 'rev-parse', '--git-path', 'objects').stdout.strip())
            (git.root / 'objects/info/alternates').write_text(str((source.root / objects).resolve()) + '\n')
        yield git


def staged_base(node, exchange, service):
    """Where the declared base of a received exchange is held.

    Returns (repository, commits) pairs and every commit validated here. A
    commit outside both the permitted branches and the quarantine is refused:
    a peer must not attach its history to one it was never given.
    """
    from spikes.federation_sync import _authority, _policy
    peer_id, project_id = exchange['source_node_id'], exchange['project_id']
    _, peer, shares, _ = _authority(service, peer_id)
    source, refs = _project(node, project_id, _policy(peer, shares, project_id))
    git = quarantine(node, peer_id, project_id)
    rest, places = list(exchange['bundle_base']), []
    for place, tips in ((source, [row['head'] for row in refs]), (git, _held(git))):
        here = [item for item in rest if place is not None and _reachable(place, [item], tips)]
        if here: places.append((place, here))
        rest = [item for item in rest if item not in here]
    with refusing('content-base-missing'):
        require(not rest, 'Content sync base is not available')
    return places, known(git, refs)


# --- receiver -------------------------------------------------------------

def _message(source, recipient, project_id, *, have, base=(), tips=(), payload=b'', **fields):
    return dict(schema_version=1, project_id=project_id, source_node_id=source, recipient_node_id=recipient,
                have=sorted(have)[:MAX_COMMITS], base=sorted(base), tips=sorted(tips), size=len(payload),
                sha256=hashlib.sha256(payload).hexdigest(), **fields)


def receive(service, envelope, payload):
    from spikes.federation_accounts import canonical
    from spikes.federation_sync import (PRIVACY, _authority, _inbound_lock, _policy, validate_histories)
    from spikes.project_replication import _signature, _verify
    require(isinstance(envelope, dict) and isinstance(envelope.get('content_part'), dict),
            'Missing content part request')
    request = validate_message(envelope['content_part'], response=False)
    peer_id, project_id = request['source_node_id'], request['project_id']
    authority = local_id, peer, shares, _ = _authority(service, peer_id)
    require(request['recipient_node_id'] == local_id and envelope.get('signer_node_id') == peer_id
            and request['sharing_level'] == peer['sharing_level'], 'Content part does not match relationship')
    _verify(envelope, peer['fingerprint'], 'content_part')
    require(len(payload) == request['size'] and hashlib.sha256(payload).hexdigest() == request['sha256'],
            'Content part differs from signed request')
    scope = _policy(peer, shares, project_id)
    with _inbound_lock(service.node):
        if request['action'] == 'state': sweep(service.node)
        git = quarantine(service.node, peer_id, project_id, create=True)
        source, refs = _project(service.node, project_id, scope)
        if payload:
            with refusing('content-invalid'):
                store(service.node, git, payload, request['base'], request['tips'], project_id, scope)
        # Offer back only what the policy shares with this peer.
        heads, have = [row['head'] for row in refs], list(request['have'])
        base, tips, answer = [], [], b''
        if request['action'] == 'pull':
            require(heads, 'Project is not shared with this peer')
            piece = next_slice(source, heads, have)
            if piece is not None:
                with exported(source, refs, private_root(service.node), isolated=False) as export:
                    base, tips = piece
                    validate_histories(export, tips, project_id, PRIVACY, trusted=base)
                    answer = pack_slice(export, base, tips)
                have += tips
        more = bool(heads) and next_slice(source, heads, have) is not None
        result = _message(local_id, peer_id, project_id, have=known(git, refs), base=base, tips=tips, payload=answer,
                          request_sha256=hashlib.sha256(canonical(request)).hexdigest(), pull=more)
    require(_authority(service, peer_id) == authority, 'Content part authority changed')
    return _signature(service.root, validate_message(result, response=True), local_id, 'content_part_answer'), answer


def reply(handler):
    from spikes.federation_sync import MAX_BODY, SyncBusy, decode_body, encode_body
    from spikes.git_budget import GitDeadlineExceeded
    from spikes.request_ownership import ProjectBusy
    if (handler.single('Host') != handler.local_authority or handler.headers.get_all('Origin', [])
            or handler.headers.get_all('Authorization', []) or handler.headers.get_all('Transfer-Encoding')
            or handler.headers.get_all('Expect') or handler.single('Content-Type') != CONTENT_TYPE):
        return handler.send_error(403)
    length = handler.single('Content-Length')
    if (length is None or not length.isascii() or not length.isdecimal()
            or len(length) > len(str(MAX_BODY)) or not 4 < int(length) <= MAX_BODY):
        return handler.send_error(413)
    try:
        with bounded_project_requests():
            body = handler.rfile.read(int(length))
            require(len(body) == int(length), 'Incomplete content part')
            raw = encode_body(*receive(handler.server.administration, *decode_body(body)))
        handler.send_response(200); handler.send_header('Content-Type', CONTENT_TYPE)
        handler.send_header('Content-Length', str(len(raw))); handler.end_headers()
        handler.wfile.write(raw)
    except (SyncBusy, ProjectBusy, GitDeadlineExceeded):
        return handler.reply(503, {'error': 'Content part receiver is busy'})
    except TimeoutError:
        raise
    except (ValueError, AccessDenied, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        return handler.reply(422, {'error': 'Content part rejected', **refusal_fields(exc)})


# --- sender ---------------------------------------------------------------

def _post(service, peer, ca, local_id, project_id, action, **fields):
    from spikes.federation_accounts import canonical
    from spikes.federation_sync import (CONTENT_SYNC_TIMEOUT, MAX_BODY, SyncBusy, SyncRejected,
                                        decode_body, encode_body)
    from spikes.http_deadline import DeadlineHTTPSConnection
    from spikes.peer_transport import private_peer_endpoint
    from spikes.project_replication import _signature, _verify
    from spikes.sync_refusal import peer_code
    payload = fields.pop('payload', b'')
    request = validate_message(_message(local_id, peer['id'], project_id, payload=payload, action=action,
        nonce=str(uuid4()), sharing_level=peer['sharing_level'], **fields), response=False)
    parsed, address = private_peer_endpoint(peer['endpoint'], invalid='Invalid content sync peer endpoint',
                                            private='Content sync peer must use a private IP address')
    context = ssl.create_default_context(
        cafile=str(ca or private_root(service.node) / (peer['id'] + '-ca.pem')))
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    connection = DeadlineHTTPSConnection(str(address), parsed.port or 443, context=context,
                                         timeout=CONTENT_SYNC_TIMEOUT)
    response = None
    try:
        connection.request('POST', PATH, body=encode_body(
            _signature(service.root, request, local_id, 'content_part'), payload),
            headers={'Content-Type': CONTENT_TYPE, 'Host': parsed.netloc})
        response = connection.getresponse(); body = response.read(MAX_BODY + 1)
        connection.check_deadline(); status = response.status
    finally:
        if response is not None: response.close()
        connection.close()
    if status == 503: raise SyncBusy('Peer is temporarily busy; received parts are kept', resource='incoming-capacity')
    if status in {401, 404, 405}: raise SyncRejected(REJECTED + ': peer-parts-unsupported')
    if status != 200:
        reason = peer_code(body)
        raise SyncRejected(REJECTED + (': ' + reason if reason else ''))
    envelope, answer = decode_body(body)
    result = validate_message(_verify(envelope, peer['fingerprint'], 'content_part_answer')['content_part_answer'],
                              response=True)
    require(envelope['signer_node_id'] == peer['id'] == result['source_node_id']
            and result['recipient_node_id'] == local_id and result['project_id'] == project_id
            and result['request_sha256'] == hashlib.sha256(canonical(request)).hexdigest()
            and len(answer) == result['size'] and hashlib.sha256(answer).hexdigest() == result['sha256'],
            'Content part answer does not match request')
    return result, answer


def exchange_objects(service, peer_id, project_id, *, ca=None, cancelled=lambda: False):
    """Bring both quarantines close enough for one ordinary exchange.

    Returns the commits the peer holds and those held here. Every step can be
    interrupted; the next call continues from what each side already validated.
    """
    from spikes.federation_sync import (PRIVACY, SyncCancelled, _authority, _bundle_snapshot, _inbound_lock,
                                        _policy, validate_histories)
    from spikes.projects import Projects
    node = service.node
    authority = local_id, peer, shares, _ = _authority(service, peer_id)
    require(peer.get('endpoint'), 'Peer can synchronize content only when it connects')
    scope = _policy(peer, shares, project_id)
    def post(action, **fields):
        if cancelled(): raise SyncCancelled('Content sync cancelled between parts')
        require(_authority(service, peer_id) == authority, 'Sharing policy changed during transfer')
        return _post(service, peer, ca, local_id, project_id, action, **fields)
    with _inbound_lock(node):
        git = quarantine(node, peer_id, project_id, create=True)
        project, refs = _project(node, project_id, scope); mine = known(git, refs)
    result, _ = post('state', have=mine)
    heads = [row['head'] for row in refs]
    if heads and next_slice(project, heads, result['have']) is not None:
        # Committed heads are immutable; the exchange checks the snapshot again.
        require(_bundle_snapshot(Projects(node).workspace(project_id, blocking=False, for_read=True), scope),
                'Sharing scope selects no local branch')
        with exported(project, refs, private_root(node)) as source:
            # Nothing leaves this node before the whole export is valid.
            validate_histories(source, heads, project_id, PRIVACY, trusted=_present(source, result['have']))
            while (piece := next_slice(source, heads, result['have'])) is not None:
                base, tips = piece
                result, _ = post('push', have=mine, base=base, tips=tips, payload=pack_slice(source, base, tips))
                require(_reachable(source, tips, _present(source, result['have'])), 'Peer did not keep the content part')
    while result['pull']:
        result, answer = post('pull', have=mine)
        require(answer, 'Peer offered no content part')
        with _inbound_lock(node):
            store(node, git, answer, result['base'], result['tips'], project_id, scope)
            before, mine = mine, known(git, refs)
        require(mine != before, 'Content part brought no progress')
    return result['have'], mine
