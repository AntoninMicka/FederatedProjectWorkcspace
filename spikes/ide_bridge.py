# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Node-local IDE mailboxes; only explicit human review invokes the native project writer."""
import base64
from contextlib import contextmanager
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import subprocess
import time
from urllib.parse import urlsplit
from uuid import uuid4
import zipfile

from spikes.administration import Administration
from spikes.artifact_actions import ArtifactActions
from spikes.metadata import require, uuid
from spikes.projects import Projects
from spikes.sqlite_ownership import sqlite_connection

MAX_MESSAGE = 16384
CONNECTION_PERIOD = 30 * 86400
# Match the IDE file reader's budget and leave room in its 4 MiB HTTP response.
MAX_SNAPSHOT_BYTES = 2 * 1024 * 1024
EXTENSION = Path(__file__).resolve().parent.parent / 'extensions' / 'workspace-bridge'
EXTENSION_SUFFIXES = frozenset({'.js', '.json', '.svg', '.md'})


def extension_files(root=EXTENSION):
    """Every shipped extension file, never a hand-kept list (ADR 0090).

    A VSIX whose module requires a sibling it does not contain fails to activate
    in the IDE; refuse to build such a package instead."""
    names = sorted(p.name for p in Path(root).iterdir() if p.is_file() and not p.is_symlink()
                   and p.name != 'pairing.json' and (p.suffix in EXTENSION_SUFFIXES or p.name == 'LICENSE'))
    for name in names:
        if name.endswith('.js'):
            for module in re.findall(r"""require\(\s*['"]\./([^'"]+)['"]\s*\)""", (Path(root) / name).read_text()):
                require((module if Path(module).suffix else module + '.js') in names,
                        'Extension module missing from package: ' + module)
    return names


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def endpoint(value):
    require(isinstance(value, str), 'Invalid endpoint')
    parsed = urlsplit(value)
    require(not parsed.username and not parsed.password and not parsed.query
            and not parsed.fragment and parsed.path in {'', '/'}
            and parsed.hostname and parsed.port, 'Expected exact endpoint origin')
    require(parsed.scheme == 'https' or (parsed.scheme == 'http'
            and parsed.hostname in {'127.0.0.1', 'localhost', '::1'}), 'HTTPS required')
    return value.rstrip('/')


class IdeBridge:
    def __init__(self, node, *, network=False):
        self.node = Path(node).absolute()
        self.network = network
        self.desktop_origin = None
        self.discovery_root = None
        self.root = self.node.parent / ('.' + self.node.name + '.ide-bridge')
        # Export never silently moves local-only content to another client.
        self.projects = Projects(node, network=True)

    @contextmanager
    def database(self):
        require(self.node.parent.resolve() == self.node.parent, 'Unsafe node path')
        self.root.mkdir(mode=0o700, exist_ok=True)
        info = self.root.lstat()
        require(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700
                and info.st_uid == os.getuid() and self.root.resolve() == self.root,
                'Unsafe bridge state directory')
        result = subprocess.run(['git', '-C', str(self.root), 'rev-parse', '--show-toplevel'],
                                capture_output=True, timeout=5)
        require(result.returncode != 0, 'Bridge state must be outside Git')
        path = self.root / 'bridge.sqlite'
        fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                    and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o600,
                    'Unsafe bridge database')
        finally:
            os.close(fd)
        with sqlite_connection(path, timeout=5, resource='IDE bridge journal') as db:
            db.row_factory = sqlite3.Row
            db.execute('CREATE TABLE IF NOT EXISTS sessions '
                       '(id TEXT PRIMARY KEY, digest TEXT UNIQUE, record TEXT NOT NULL, revoked INTEGER DEFAULT 0)')
            db.execute('CREATE TABLE IF NOT EXISTS messages '
                       '(session TEXT, id TEXT, digest TEXT, record TEXT, receipt TEXT, PRIMARY KEY(session,id))')
            db.execute('CREATE TABLE IF NOT EXISTS connections '
                       '(id TEXT PRIMARY KEY, digest TEXT UNIQUE, record TEXT NOT NULL, revoked INTEGER DEFAULT 0)')
            db.execute('CREATE TABLE IF NOT EXISTS reviews '
                       '(session TEXT, id TEXT, record TEXT NOT NULL, PRIMARY KEY(session,id))')
            db.execute('CREATE TABLE IF NOT EXISTS queue_packets (id TEXT PRIMARY KEY, session TEXT NOT NULL, record TEXT NOT NULL)')
            yield db

    def publish_endpoints(self):
        """Rebuild signed, credential-free desktop discovery from durable records."""
        if not self.desktop_origin or not (self.root / 'bridge.sqlite').exists():
            return
        origin = endpoint(self.desktop_origin)
        require(urlsplit(origin).scheme == 'http' and urlsplit(origin).hostname == '127.0.0.1',
                'Discovery requires desktop loopback')
        root = self.discovery_root or Path.home() / '.local/state/federated-workspace/ide-discovery'
        root.mkdir(parents=True, mode=0o700, exist_ok=True)
        from spikes.local_api import private_directory
        private_directory(root)
        result = subprocess.run(['git', '-C', str(root), 'rev-parse', '--show-toplevel'],
                                capture_output=True, timeout=5)
        require(result.returncode == 128, 'Discovery must be outside Git')
        with self.database() as db:
            rows = list(db.execute('SELECT id,digest,record FROM connections WHERE revoked=0'))
            connection_ids = {row['id'] for row in rows}
            rows += list(db.execute('SELECT id,digest,record FROM sessions WHERE revoked=0 AND digest IS NOT NULL'))
        for row in rows:
            # Expired connections still need to find the desktop for renewal.
            # Discovery grants no access; every API route authenticates again.
            if json.loads(row['record'])['expires_at'] <= time.time() and row['id'] not in connection_ids:
                continue
            identifier = row['id']
            uuid(identifier)
            signature = hmac.new(bytes.fromhex(row['digest']),
                                 (identifier + '\n' + origin).encode(), hashlib.sha256).hexdigest()
            data = canonical(dict(id=identifier, endpoint=origin, signature=signature))
            temporary = root / ('.' + str(uuid4()) + '.tmp')
            try:
                fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, 'w') as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, root / (identifier + '.json'))
            finally:
                temporary.unlink(missing_ok=True)
        directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)

    def snapshot(self, project_id, expected_head, *, writable=False):
        uuid(project_id)
        view = self.projects.plan_view(project_id)
        require(not writable or not view['read_only'], 'Project is read-only')
        require(view['commit_id'] == expected_head, 'Project changed; reopen project')
        require(view['plan']['status'] == 'ready', 'TODO requires stable task IDs and a valid plan')
        opened = ArtifactActions(self.node, network=True).open(
            project_id, view['main_todo_id'], expected_head)
        plan = view['plan']
        # Flatten included definition documents into one read-only human snapshot.
        lines = [f'# {view["title"]} — TODO', f'\nProject: {project_id}',
                 f'Commit: {expected_head}', f'Plan revision: {plan["revision"]}\n']
        for task in plan['nodes']:
            lines.append(f'{"  " * task["hierarchy_depth"]}- [{"x" if task["checked"] else " "}] [{task["id"]}] {task["title"]}')
            if task['description']:
                lines.extend('    ' + line for line in task['description'].splitlines())
        require(self.projects.repository(project_id).head() == expected_head, 'Project changed during export')
        result = dict(project_id=project_id, project_title=view['title'], commit_id=expected_head,
                    revision=plan['revision'], tasks=plan['nodes'], todo='\n'.join(lines) + '\n',
                    source_todo=opened['document']['body'])
        # Handler.reply escapes non-ASCII text. Budget the actual wire encoding,
        # not just compact UTF-8, so Czech plans cannot pass here and fail in IDE.
        require(len(json.dumps(result).encode()) <= MAX_SNAPSHOT_BYTES,
                'Bridge export exceeds 2 MiB wire budget')
        return result

    def create(self, request, actor, origin):
        require(isinstance(request, dict) and set(request) == {
            'project_id', 'expected_head', 'repository', 'instructions'}, 'Invalid pairing request')
        repository, instructions = request['repository'], request['instructions']
        require(isinstance(repository, str) and 1 <= len(repository) <= 1024
                and not any(ord(c) < 32 for c in repository), 'Repository identity required')
        require(isinstance(instructions, str) and len(instructions.encode()) <= MAX_MESSAGE
                and '\0' not in instructions, 'Invalid instructions')
        snapshot = self.snapshot(request['project_id'], request['expected_head'])
        session_id, token = str(uuid4()), secrets.token_urlsafe(32)
        record = dict(session_id=session_id, project_id=request['project_id'],
                      owner=(actor or {}).get('id'), credential_ref=(actor or {}).get('credential_ref'),
                      origin=endpoint(origin), repository=repository, instructions=instructions,
                      snapshot=snapshot, expires_at=int(time.time()) + 30 * 86400)
        with self.database() as db:
            db.execute('INSERT INTO sessions(id,digest,record) VALUES (?,?,?)',
                       (session_id, hashlib.sha256(token.encode()).hexdigest(), canonical(record)))
        self.publish_endpoints()
        pairing = dict(schema_version=1, session_id=session_id, token=token,
                       endpoint=record['origin'], repository=repository,
                       project_id=request['project_id'], expires_at=record['expires_at'])
        return dict(session_id=session_id, pairing=pairing,
                    package_base64=base64.b64encode(self.package(pairing)).decode(),
                    filename='workspace-bridge.vsix', revision=snapshot['revision'])

    def package(self, pairing=None):
        """Small dependency-free VSIX; session secret exists only in generated bytes."""
        manifest = json.loads((EXTENSION / 'package.json').read_text())
        output = io.BytesIO()
        with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name in extension_files():
                archive.writestr('extension/' + name, (EXTENSION / name).read_bytes())
            if pairing is not None:
                archive.writestr('extension/pairing.json', canonical(pairing))
            archive.writestr('[Content_Types].xml', '''<?xml version="1.0"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="json" ContentType="application/json"/><Default Extension="js" ContentType="application/javascript"/><Default Extension="svg" ContentType="image/svg+xml"/><Default Extension="md" ContentType="text/markdown"/><Default Extension="vsixmanifest" ContentType="text/xml"/><Default Extension="" ContentType="text/plain"/></Types>''')
            archive.writestr('extension.vsixmanifest', f'''<?xml version="1.0" encoding="utf-8"?>
<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011"><Metadata><Identity Language="en-US" Id="{manifest['name']}" Version="{manifest['version']}" Publisher="{manifest['publisher']}"/><DisplayName>Workspace file bridge</DisplayName><Description xml:space="preserve">Local TODO and message bridge</Description><Tags>workspace</Tags><Categories>Other</Categories><GalleryFlags>Public</GalleryFlags><Properties><Property Id="Microsoft.VisualStudio.Code.Engine" Value="{manifest['engines']['vscode']}"/><Property Id="Microsoft.VisualStudio.Code.ExtensionDependencies" Value=""/><Property Id="Microsoft.VisualStudio.Code.ExtensionPack" Value=""/><Property Id="Microsoft.VisualStudio.Code.ExtensionKind" Value="workspace"/></Properties><License>extension/LICENSE</License></Metadata><Installation><InstallationTarget Id="Microsoft.VisualStudio.Code"/></Installation><Dependencies/><Assets><Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/></Assets></PackageManifest>''')
        return output.getvalue()

    def session(self, token):
        require(isinstance(token, str) and re.fullmatch(r'[A-Za-z0-9_-]{43}', token), 'Invalid bridge credential')
        with self.database() as db:
            row = db.execute('SELECT record,revoked FROM sessions WHERE digest=?',
                             (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
        require(row and not row['revoked'], 'Bridge revoked or unavailable')
        record = json.loads(row['record'])
        require(record['expires_at'] > time.time(), 'Bridge expired; pair again')
        actor = self.connection_actor(record)
        self.require_editor(actor, record['project_id'])
        return record

    def exchange(self, record, request):
        require(isinstance(request, dict) and set(request) == {'session_id', 'messages'}
                and request['session_id'] == record['session_id'], 'Wrong bridge session')
        messages = request['messages']
        require(isinstance(messages, list) and len(messages) <= 20, 'Too many messages')
        from spikes.ide_bridge_panel import authorize
        authorize(self, record)
        # An interrupted automatic start holds the project journal; finish it
        # first, otherwise opening the project reports the pending operation.
        from spikes.ide_bridge_panel import resume_auto_starts
        resume_auto_starts(self, record)
        # Revalidate privacy/current HEAD even for credential-only polls and retries.
        view = self.projects.open(record['project_id'])
        require(not record.get('connection_id') or not view['read_only'], 'Project is read-only')
        stale = view['commit_id'] != record['snapshot']['commit_id']
        receipts = []
        for message in messages:
            require(isinstance(message, dict) and {'message_id', 'task_id', 'kind', 'body',
                'revision', 'repository_commit'} <= set(message)
                and set(message) <= {'message_id', 'task_id', 'kind', 'body', 'revision',
                                     'repository_commit', 'checklist', 'queue_packet_id', 'reported_by', 'evidence'}, 'Invalid message')
            uuid(message['message_id'])
            require(isinstance(message['kind'], str) and message['kind'] in {'completed', 'progress', 'clarification', 'message'}, 'Invalid message kind')
            require(isinstance(message['body'], str) and 0 < len(message['body'].encode()) <= MAX_MESSAGE
                    and '\0' not in message['body'], 'Invalid message body')
            # A refresh must not invalidate an already durable receipt after a lost reply.
            with self.database() as db:
                prior = db.execute('SELECT digest,receipt FROM messages WHERE session=? AND id=?',
                                   (record['session_id'], message['message_id'])).fetchone()
            if prior:
                require(prior['digest'] == hashlib.sha256(canonical(message).encode()).hexdigest(),
                        'Message ID reused with different content')
                receipt = json.loads(prior['receipt'])
                if receipt.get('acceptance') == 'automatic-start':
                    from spikes.ide_bridge_panel import auto_start
                    auto_start(self, record, json.loads(canonical(message)))
                receipts.append(receipt)
                continue
            require((message['task_id'] is None and message['kind'] == 'message')
                    or isinstance(message['task_id'], str) and message['task_id'] in {
                        t['id'] for t in record['snapshot']['tasks']}, 'Unknown task')
            from spikes.ide_bridge_panel import validate_checklist
            validate_checklist(message, record['snapshot']['tasks'])
            if message['revision'] != record['snapshot']['revision']:
                from spikes.ide_queue import StaleReport
                raise StaleReport('Wrong source revision')
            require(isinstance(message['repository_commit'], str) and re.fullmatch(
                r'[0-9a-f]{40}|[0-9a-f]{64}', message['repository_commit']), 'Invalid repository commit')
            from spikes.ide_queue import validate_completion
            with self.database() as db:
                existing = db.execute('SELECT digest FROM messages WHERE session=? AND id=?', (record['session_id'], message['message_id'])).fetchone()
            if not existing and (message['kind'] in {'completed', 'progress'} or any(k in message for k in ('queue_packet_id', 'reported_by', 'evidence'))):
                validate_completion(self, record, message)
            digest = hashlib.sha256(canonical(message).encode()).hexdigest()
            from spikes.ide_bridge_panel import automatic_start
            delivered = 'received' if message.get('queue_packet_id') else 'stale' if stale else 'received'
            # Policy, not outcome: the review record says whether the start was applied.
            receipt = dict(message_id=message['message_id'], status=delivered,
                           project_id=record['project_id'], revision=message['revision'],
                           acceptance='automatic-start' if delivered == 'received' and automatic_start(message) else 'pending-human-review')
            with self.database() as db:
                # Writer lock coordinates revoke and receipt publication.
                db.execute('BEGIN IMMEDIATE')
                active = db.execute('SELECT revoked FROM sessions WHERE id=?', (record['session_id'],)).fetchone()
                require(active and not active['revoked'], 'Bridge revoked')
                if record.get('connection_id'):
                    parent = db.execute('SELECT revoked FROM connections WHERE id=?', (record['connection_id'],)).fetchone()
                    require(parent and not parent['revoked'], 'Workspace connection revoked')
                prior = db.execute('SELECT digest,receipt FROM messages WHERE session=? AND id=?',
                                   (record['session_id'], message['message_id'])).fetchone()
                if prior:
                    require(prior['digest'] == digest, 'Message ID reused with different content')
                    receipt = json.loads(prior['receipt'])
                else:
                    db.execute('INSERT INTO messages VALUES (?,?,?,?,?)',
                               (record['session_id'], message['message_id'], digest,
                                canonical(message), canonical(receipt)))
            receipts.append(receipt)
            if receipt['acceptance'] == 'automatic-start':
                from spikes.ide_bridge_panel import auto_start
                auto_start(self, record, json.loads(canonical(message)))
        from spikes.ide_queue import load, refresh
        queue_refresh_error = None
        if not messages:
            record, queue_refresh_error = refresh(self, record)
            stale = self.projects.repository(record['project_id']).head() != record['snapshot']['commit_id']
        return dict(session_id=record['session_id'], has_queue=load(self, record['session_id']) is not None, stale=stale, receipts=receipts,
                    queue_refresh_error=queue_refresh_error,
                    # Typed state (K6); the error text remains for older extensions.
                    queue_refresh_state=(getattr(queue_refresh_error, 'state', 'blocked')
                                         if queue_refresh_error else None),
                    snapshot=record['snapshot'], repository=record['repository'],
                    instructions=record['instructions'])

    def status(self, project_id):
        uuid(project_id)
        from spikes.workspace import PendingOperation
        pending = False
        try:
            view = self.projects.plan_view(project_id)
        except PendingOperation:
            from spikes.metadata import validate_snapshot
            git = self.projects.repository(project_id)
            head = git.head()
            entities = validate_snapshot(git.snapshot(head))
            require(all(m['privacy'] != 'local-only' for m in entities.values()), 'Project contains local-only data')
            require(git.head() == head, 'Project changed during review recovery read')
            view = {'commit_id': head}; pending = True
        with self.database() as db:
            sessions = []; records = {}; remaining = 100
            for row in db.execute('SELECT id,record,revoked FROM sessions ORDER BY rowid DESC LIMIT 200'):
                record = json.loads(row['record'])
                records[row['id']] = record
                if record['project_id'] != project_id:
                    continue
                messages = [dict(message=json.loads(m['record']), receipt=json.loads(m['receipt']),
                                 task_preview=next((t for t in record['snapshot']['tasks']
                                     if t['id'] == json.loads(m['record'])['task_id']), None),
                                 review=next((json.loads(r['record']) for r in db.execute(
                                     'SELECT record FROM reviews WHERE session=? AND id=?', (row['id'], m['id']))), None))
                            for m in db.execute('SELECT id,record,receipt FROM messages WHERE session=? ORDER BY rowid DESC LIMIT ?', (row['id'], remaining))]
                remaining -= len(messages)
                sessions.append(dict(session_id=row['id'], connection_id=record.get('connection_id'), repository=record['repository'],
                                     revision=record['snapshot']['revision'], revoked=bool(row['revoked']),
                                     bound=bool(record.get('bound')), export_documents=bool(record.get('export_documents')),
                                     commit_id=record['snapshot']['commit_id'],
                                     expires_at=record['expires_at'], messages=messages))
        from spikes.ide_queue import status as queue_status
        for session in sessions:
            queued = [e for e in session['messages'] if e['message'].get('queue_packet_id')]
            if not queued: continue
            value = None
            if not pending and not session['revoked']:
                try: value = queue_status(self, records[session['session_id']], view=view, check_queue=False)
                except (ValueError, OSError, sqlite3.Error, PendingOperation): pass
            for entry in queued:
                entry['queue_reviewable'] = bool(value and not value['blockers'] and
                    entry['message']['queue_packet_id'] == value['packet_id'] and any(
                        i['id'] == entry['message']['task_id'] and i['eligible']
                        for i in value['items'] + value['linked_items']))
        from spikes.ide_bridge_panel import bounded_history
        return bounded_history(dict(sessions=sessions, current_head=view['commit_id'], pending_operation=pending), sessions=True)

    def revoke(self, project_id, session_id, *, actor=None):
        uuid(project_id); uuid(session_id)
        with self.database() as db:
            row = db.execute('SELECT record FROM sessions WHERE id=?', (session_id,)).fetchone()
            require(row and json.loads(row['record'])['project_id'] == project_id, 'Wrong project')
            record = json.loads(row['record'])
            if record.get('connection_id') and actor is not None:
                require(Administration.is_admin(actor) or record['owner'] == actor.get('id'), 'Mapping belongs to another account')
            db.execute('UPDATE sessions SET revoked=1 WHERE id=?', (session_id,))
        return dict(session_id=session_id, revoked=True)

    def review(self, actor, request, *, checkpoint=lambda stage: None):
        from spikes.ide_bridge_panel import review
        return review(self, actor, request, checkpoint=checkpoint)

    def connection_actor(self, record):
        if not self.network or record['owner'] is None:
            return {'id': None, 'node_role': 'federation-admin', 'memberships': {}}
        with Administration(self.node).read_locked() as state:
            actor = next((u for u in state['users'] if u['id'] == record['owner']
                          and u['active'] and u['credential_ref'] == record['credential_ref']), None)
            require(actor is not None, 'Workspace account access revoked')
            return actor

    def owner_queue(self, parent, actor):
        """Owner working order limited to this connection's bound projects (ADR 0090).

        Only the owner bundle order is read under its shared lock; item state,
        eligibility and actions stay in the pinned per-project packets. Unmapped
        projects are not propagated to the IDE. Nothing is written."""
        from spikes.ide_queue import owner
        from spikes.owner_task_queue import OwnerTaskQueue
        sessions = {}
        with self.database() as db:
            live = db.execute('SELECT revoked FROM connections WHERE id=?', (parent['connection_id'],)).fetchone()
            require(live and not live['revoked'], 'Workspace connection revoked')
            for row in db.execute('SELECT id,record FROM sessions WHERE revoked=0 ORDER BY rowid'):
                record = json.loads(row['record'])
                if record.get('connection_id') == parent['connection_id'] and record.get('bound'):
                    sessions[record['project_id']] = row['id']
        visible = {pid: sid for pid, sid in sessions.items() if Administration.is_admin(actor)
                   or (actor or {}).get('memberships', {}).get(pid) in {'editor', 'project-admin'}}
        queue = OwnerTaskQueue(self.node, network=self.network)
        owner_id = owner(parent, self.node)
        with queue._lock(None, owner_id, shared=True) as path:
            bundle = queue._bundle(path, owner_id)
        registered = {b['project_id'] for b in queue.projects._bindings()}
        order = [[pid, task] for pid, task in bundle['order'] if pid in visible and pid in registered]
        return dict(revision=bundle['revision'], order=order,
                    sessions={pid: sid for pid, sid in visible.items() if pid in registered})

    @staticmethod
    def require_editor(actor, project_id):
        require(Administration.is_admin(actor) or bool(actor and actor.get('memberships', {}).get(
            project_id) in {'editor', 'project-admin'}), 'Project write access revoked')

    def connection_create(self, request, actor, origin):
        require(isinstance(request, dict) and set(request) == {'name'}, 'Invalid connection request')
        name = request['name']
        require(isinstance(name, str) and 0 < len(name.strip()) <= 120
                and not any(ord(c) < 32 for c in name), 'Connection name required')
        connection_id, token = str(uuid4()), secrets.token_urlsafe(32)
        record = dict(connection_id=connection_id, name=name.strip(), origin=endpoint(origin),
                      owner=(actor or {}).get('id'), credential_ref=(actor or {}).get('credential_ref'),
                      expires_at=int(time.time()) + CONNECTION_PERIOD)
        with self.database() as db:
            db.execute('INSERT INTO connections(id,digest,record) VALUES (?,?,?)',
                       (connection_id, hashlib.sha256(token.encode()).hexdigest(), canonical(record)))
        self.publish_endpoints()
        pairing = dict(schema_version=2, connection_id=connection_id, token=token,
                       endpoint=record['origin'], name=record['name'], expires_at=record['expires_at'])
        return dict(connection_id=connection_id, pairing=pairing,
                    package_base64=base64.b64encode(self.package(pairing)).decode(), filename='workspace-bridge.vsix')

    def connection(self, token, *, allow_expired=False):
        require(isinstance(token, str) and re.fullmatch(r'[A-Za-z0-9_-]{43}', token), 'Invalid connection credential')
        with self.database() as db:
            row = db.execute('SELECT record,revoked FROM connections WHERE digest=?',
                             (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
        require(row and not row['revoked'], 'Workspace connection revoked or unavailable')
        record = json.loads(row['record'])
        require(allow_expired or record['expires_at'] > time.time(), 'Workspace connection expired')
        self.connection_actor(record)
        return record

    def managed_connection(self, actor, connection_id):
        uuid(connection_id)
        with self.database() as db:
            row = db.execute('SELECT record,revoked FROM connections WHERE id=?', (connection_id,)).fetchone()
        require(row, 'Unknown Workspace connection')
        record = json.loads(row['record'])
        require(Administration.is_admin(actor) or (actor and record['owner'] == actor.get('id')),
                'Connection belongs to another account')
        return dict(record, revoked=bool(row['revoked']))

    def connection_renew(self, actor, request):
        """Explicit lease extension, also after expiry; revocation is permanent.

        The expected expiry is a compare-and-swap value. A lost response or a
        concurrent renewal returns the already extended lease without adding
        another month. Parent and active children commit together.
        """
        require(isinstance(request, dict) and set(request) == {'connection_id', 'expected_expires_at'},
                'Invalid connection renewal')
        expected = request['expected_expires_at']
        require(type(expected) is int and expected > 0, 'Invalid expected expiry')
        actor = actor or {'id': None, 'node_role': 'federation-admin'}
        parent = self.managed_connection(actor, request['connection_id'])
        self.connection_actor(parent)
        with self.database() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT record,revoked FROM connections WHERE id=?',
                             (parent['connection_id'],)).fetchone()
            require(row and not row['revoked'], 'Workspace connection revoked')
            record = json.loads(row['record'])
            require(expected <= record['expires_at'], 'Connection expiry changed; refresh connection')
            if expected == record['expires_at']:
                record['expires_at'] = max(int(time.time()), expected) + CONNECTION_PERIOD
                db.execute('UPDATE connections SET record=? WHERE id=?',
                           (canonical(record), parent['connection_id']))
                for child in list(db.execute('SELECT id,record FROM sessions WHERE revoked=0')):
                    mapping = json.loads(child['record'])
                    if mapping.get('connection_id') == parent['connection_id']:
                        mapping['expires_at'] = record['expires_at']
                        db.execute('UPDATE sessions SET record=? WHERE id=?', (canonical(mapping), child['id']))
        # A failed publication is repairable by retry or desktop restart.
        self.publish_endpoints()
        return dict(connection_id=parent['connection_id'], expires_at=record['expires_at'])

    def connection_renewal(self, parent, request):
        """Expired bearer scope: lease metadata and explicit renewal only."""
        require(isinstance(request, dict) and request.get('connection_id') == parent['connection_id'],
                'Wrong Workspace connection')
        actor = self.connection_actor(parent)
        if request == {'connection_id': parent['connection_id'], 'action': 'status'}:
            return dict(connection_id=parent['connection_id'], expires_at=parent['expires_at'])
        require(set(request) == {'connection_id', 'action', 'expected_expires_at'}
                and request['action'] == 'renew', 'Invalid connection renewal action')
        return self.connection_renew(actor, {k: request[k] for k in ('connection_id', 'expected_expires_at')})

    def eligible_projects(self, actor):
        from spikes.workspace import PendingOperation
        result = []
        for row in self.projects.catalog():
            if not row['available']:
                continue
            if not Administration.is_admin(actor) and (actor or {}).get('memberships', {}).get(row['id']) not in {'editor', 'project-admin'}:
                continue
            try:
                workspace = self.projects.workspace(row['id'], for_snapshot=True,
                    deadline=time.monotonic() + 30)
                head, _, _ = workspace.committed_snapshot(row['id'], network=True)
            except PendingOperation:
                # A human must still be able to reach the durable review intent.
                # This is only a label/HEAD, never an old index projection.
                replica = self.projects.replication(row['id'])
                if replica and replica['role'] == 'read-only-replica':
                    continue
                result.append(dict(project_id=row['id'], title=row['title'],
                    expected_head=self.projects.repository(row['id']).head(), pending_operation=True))
                continue
            replica = self.projects.replication(row['id'])
            if replica and replica['role'] == 'read-only-replica':
                continue
            result.append(dict(project_id=row['id'], title=row['title'], expected_head=head))
        return result

    def connection_mappings(self, connection_id, actor, *, eligible=None):
        if eligible is None:
            eligible = {p['project_id'] for p in self.eligible_projects(actor)}
        with self.database() as db:
            result = []
            for row in db.execute('SELECT id,record FROM sessions WHERE revoked=0 ORDER BY rowid'):
                record = json.loads(row['record'])
                if record.get('connection_id') != connection_id or record['project_id'] not in eligible:
                    continue
                result.append(dict(session_id=row['id'], project_id=record['project_id'],
                    title=record['snapshot']['project_title'], repository=record['repository'],
                    editor_workspace=record.get('editor_workspace', ''), instructions=record['instructions'],
                    export_documents=record.get('export_documents', False),
                    expires_at=record['expires_at'],
                    revision=record['snapshot']['revision'], expected_head=record['snapshot']['commit_id'],
                    bound=record.get('bound', False)))
        return result

    def connections_status(self, actor):
        # Native process token and server bootstrap are node-local admins.
        actor = actor or {'id': None, 'node_role': 'federation-admin', 'memberships': {}}
        with self.database() as db:
            rows = list(db.execute('SELECT record,revoked FROM connections ORDER BY rowid DESC LIMIT 200'))
        connections = []
        projects = self.eligible_projects(actor)
        eligible = {p['project_id'] for p in projects}
        for row in rows:
            record = json.loads(row['record'])
            if not Administration.is_admin(actor) and record['owner'] != actor.get('id'):
                continue
            connections.append(dict(connection_id=record['connection_id'], name=record['name'],
                revoked=bool(row['revoked']), expires_at=record['expires_at'],
                mappings=self.connection_mappings(record['connection_id'], actor, eligible=eligible)))
        return dict(connections=connections, projects=projects)

    def configure_mapping(self, actor, request, *, allow_document_export=True):
        fields = {'connection_id', 'project_id', 'enabled', 'expected_head',
                  'repository', 'editor_workspace', 'instructions', 'expected_mapping'}
        require(isinstance(request, dict) and fields <= set(request) <= fields | {'export_documents'}, 'Invalid project mapping')
        require('export_documents' not in request or type(request['export_documents']) is bool, 'Invalid document export scope')
        actor = actor or {'id': None, 'node_role': 'federation-admin', 'memberships': {}}
        parent = self.managed_connection(actor, request['connection_id'])
        require(not parent['revoked'] and parent['expires_at'] > time.time(), 'Workspace connection unavailable')
        uuid(request['project_id']); self.require_editor(actor, request['project_id'])
        if request['expected_mapping'] is not None:
            uuid(request['expected_mapping'])
        require(type(request['enabled']) is bool, 'Invalid propagation switch')
        for key in ('repository', 'editor_workspace', 'instructions'):
            value = request[key]
            require(isinstance(value, str) and len(value.encode()) <= (MAX_MESSAGE if key == 'instructions' else 2048)
                    and '\0' not in value and (key == 'instructions' or not any(ord(c) < 32 for c in value)), 'Invalid mapping field')
        snapshot = self.snapshot(request['project_id'], request['expected_head'], writable=True) if request['enabled'] else None
        session_id = str(uuid4())
        record = dict(session_id=session_id, connection_id=parent['connection_id'], project_id=request['project_id'],
            owner=parent['owner'], credential_ref=parent['credential_ref'], origin=parent['origin'],
            expires_at=parent['expires_at'], snapshot=snapshot, repository=request['repository'],
            editor_workspace=request['editor_workspace'], instructions=request['instructions'], bound=False)
        with self.database() as db:
            db.execute('BEGIN IMMEDIATE')
            live_parent = db.execute('SELECT record,revoked FROM connections WHERE id=?', (parent['connection_id'],)).fetchone()
            require(live_parent and not live_parent['revoked'], 'Workspace connection revoked')
            record['expires_at'] = json.loads(live_parent['record'])['expires_at']
            require(record['expires_at'] > time.time(), 'Workspace connection expired')
            current = [(row['id'], json.loads(row['record'])) for row in db.execute(
                'SELECT id,record FROM sessions WHERE revoked=0')]
            current = [(id_, item) for id_, item in current if item.get('connection_id') == parent['connection_id']
                       and item['project_id'] == request['project_id']]
            require(len(current) <= 1, 'Conflicting active mappings')
            previous = current[0] if current else None
            record['export_documents'] = request.get('export_documents', previous[1].get('export_documents', False) if previous else False)
            require(allow_document_export or not record['export_documents']
                    or previous and previous[1].get('export_documents', False),
                    'Document export must be enabled by a human in Workspace settings')
            # A lost response may be retried with its original expected_mapping.
            if previous and request['enabled'] and all(previous[1].get(k) == record.get(k) for k in
                ('snapshot', 'repository', 'editor_workspace', 'instructions')) and previous[1].get('export_documents', False) == record['export_documents']:
                return dict(session_id=previous[0], enabled=True)
            if not previous and not request['enabled'] and request['expected_mapping']:
                tombstone = db.execute('SELECT record,revoked FROM sessions WHERE id=?', (request['expected_mapping'],)).fetchone()
                if tombstone and tombstone['revoked']:
                    old = json.loads(tombstone['record'])
                    require(old.get('connection_id') == parent['connection_id'] and old['project_id'] == request['project_id'], 'Wrong disabled mapping')
                    return dict(session_id=None, enabled=False)
            require(request['expected_mapping'] == (previous[0] if previous else None), 'Mapping changed; refresh settings')
            if previous:
                db.execute('UPDATE sessions SET revoked=1 WHERE id=?', (previous[0],))
            if request['enabled']:
                db.execute('INSERT INTO sessions(id,digest,record) VALUES (?,NULL,?)', (session_id, canonical(record)))
        return dict(session_id=session_id if request['enabled'] else None, enabled=request['enabled'])

    def connection_revoke(self, actor, connection_id):
        self.managed_connection(actor or {'id': None, 'node_role': 'federation-admin'}, connection_id)
        with self.database() as db:
            db.execute('UPDATE connections SET revoked=1 WHERE id=?', (connection_id,))
        return dict(connection_id=connection_id, revoked=True)

    def connection_exchange(self, parent, request):
        require(isinstance(request, dict) and request.get('connection_id') == parent['connection_id'], 'Wrong Workspace connection')
        action = request.get('action')
        actor = self.connection_actor(parent)
        if action == 'extension-update' and set(request) == {'connection_id', 'action', 'download'}:
            require(type(request['download']) is bool, 'Invalid update request')
            manifest = json.loads((EXTENSION / 'package.json').read_text())
            result = dict(extension_id=manifest['publisher'] + '.' + manifest['name'],
                          version=manifest['version'])
            if request['download']:
                package = self.package()
                result.update(package_base64=base64.b64encode(package).decode(),
                              sha256=hashlib.sha256(package).hexdigest())
            return result
        if action == 'status' and set(request) == {'connection_id', 'action'}:
            projects = self.eligible_projects(actor)
            return dict(connection_id=parent['connection_id'], name=parent['name'],
                        projects=projects, mappings=self.connection_mappings(parent['connection_id'], actor,
                            eligible={p['project_id'] for p in projects}))
        if action == 'owner-queue' and set(request) == {'connection_id', 'action'}:
            return self.owner_queue(parent, actor)
        if action == 'map' and set(request) == {'connection_id', 'action', 'mapping'}:
            mapping = request['mapping']
            require(isinstance(mapping, dict) and mapping.get('connection_id') == parent['connection_id'], 'Wrong connection mapping')
            return self.configure_mapping(actor, mapping, allow_document_export=False)
        if action == 'bind' and set(request) == {'connection_id', 'action', 'session_id', 'repository', 'editor_workspace'}:
            uuid(request['session_id'])
            for key in ('repository', 'editor_workspace'):
                require(isinstance(request[key], str) and 0 < len(request[key]) <= 2048
                        and not any(ord(c) < 32 for c in request[key]), 'Invalid IDE project')
            with self.database() as db:
                db.execute('BEGIN IMMEDIATE')
                live = db.execute('SELECT revoked FROM connections WHERE id=?', (parent['connection_id'],)).fetchone()
                require(live and not live['revoked'], 'Workspace connection revoked')
                row = db.execute('SELECT record,revoked FROM sessions WHERE id=?', (request['session_id'],)).fetchone()
                require(row and not row['revoked'], 'Mapping no longer active')
                record = json.loads(row['record'])
                require(record.get('connection_id') == parent['connection_id'], 'Mapping belongs to another connection')
                self.require_editor(actor, record['project_id'])
                for key in ('repository', 'editor_workspace'):
                    require(record.get(key, '') in {'', request[key]}, 'Mapping target changed; refresh settings')
                    record[key] = request[key]
                record['bound'] = True
                db.execute('UPDATE sessions SET record=? WHERE id=?', (canonical(record), request['session_id']))
            return dict(session_id=record['session_id'], project_id=record['project_id'],
                        repository=record['repository'], editor_workspace=record['editor_workspace'],
                        expires_at=record['expires_at'])
        if action in {'exchange', 'panel', 'document', 'queue', 'queue-document'} and set(request) == {'connection_id', 'action', 'request'}:
            child = request['request']
            require(isinstance(child, dict), 'Invalid project exchange')
            uuid(child.get('session_id'))
            with self.database() as db:
                row = db.execute('SELECT record,revoked FROM sessions WHERE id=?', (child.get('session_id'),)).fetchone()
            require(row and not row['revoked'], 'Mapping no longer active')
            record = json.loads(row['record'])
            require(record.get('connection_id') == parent['connection_id'] and record.get('bound'), 'Project not bound to this connection')
            self.require_editor(actor, record['project_id'])
            if action != 'exchange':
                from spikes.ide_bridge_panel import panel, read_document
                if action == 'queue' and set(child) == {'session_id'}:
                    from spikes.ide_queue import status
                    return {'queue': status(self, record)}
                if action == 'queue-document' and set(child) == {'session_id', 'packet_id', 'artifact_id'}:
                    from spikes.ide_queue import read_document as queue_document
                    return queue_document(self, record, child['packet_id'], child['artifact_id'])
                if action == 'panel' and set(child) == {'session_id'}:
                    return panel(self, record)
                if action == 'document' and set(child) == {'session_id', 'artifact_id'}:
                    return read_document(self, record, child['artifact_id'])
                raise ValueError('Invalid panel request')
            return self.exchange(record, child)
        raise ValueError('Unsupported connection action')


@contextmanager
def desktop_bridge(node, server, *, discovery_root=None):
    """Publish on every desktop start, including credentials issued before discovery."""
    service = IdeBridge(node)
    service.desktop_origin = server.origin
    service.discovery_root = discovery_root
    service.publish_endpoints()
    server.ide_bridge_service = service
    try:
        yield service
    finally:
        # Keep descriptors after exit/crash; their signatures remain valid but the
        # endpoint is offline. Next start atomically replaces them before serving UI.
        server.ide_bridge_service = None
