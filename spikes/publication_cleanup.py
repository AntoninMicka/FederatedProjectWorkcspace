# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Confirmed removal of unused local publication files (AUDIT-B13-T2).

Only releases that no operation, intent, backup or live Worker names are
offered, and only after ``KEEP_DAYS``. Project history keeps the exact bytes of
its own releases, so a removed one can be materialized again. Nothing is
removed automatically.

Crash boundaries: a release leaves ``publication-releases`` by one rename, so
it is either complete there or gone. An interrupted removal leaves files only
in ``publication-removing``, which nothing reads and the next cleanup empties.
"""
import json
import os
import re
import shutil
import sqlite3
import stat
import time

from spikes import publication_release as releases
from spikes.journal import sync_dir
from spikes.metadata import require
from spikes.publication_cloudflare import CloudflareUnavailable
from spikes.publication_migration import PublicationMigration

KEEP_DAYS = 7
KEEP_PREVIEW_DAYS = 1
KEEP_NEWEST = 3
STORES = {'publication-releases': KEEP_DAYS, 'publication-graph-previews': KEEP_PREVIEW_DAYS}
_ID = re.compile(r'(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])')


class PublicationCleanup:
    def __init__(self, service, *, clock=time.time):
        self.service, self.cms, self.clock = service, service.cms, clock

    def _allowed(self, request):
        self.service._admin(); self.service._authorize(request['project_id'], manage=True)

    def _named(self):
        """Every release identity that durable local state still mentions."""
        root = self.cms._root(); found = set(); now = self.clock()
        pointer = root/'publication-active-release.json'
        if pointer.exists(): found.update(_ID.findall(releases.read_file(pointer).decode()))
        for name in ('publication-deployments.sqlite', 'publication-cms-operations.sqlite'):
            path = root/name
            if not path.exists(): continue
            db = sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=2)
            try:
                for table in ('operations', 'publication_target'):
                    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                        continue
                    for row in db.execute('SELECT * FROM '+table):
                        for value in row:
                            if isinstance(value, str): found.update(_ID.findall(value))
            finally: db.close()
        for journal in ('publication-workflows', 'publication-migrations'):
            for path in (root/journal).glob('*/*.json'):
                raw = releases.read_file(path); value = json.loads(raw)
                scope = value.get('generate', {}).get('publication_scope', {}) if isinstance(value, dict) else {}
                if scope.get('baseline_release_id'): found.add(scope['baseline_release_id'])
                stale = (journal == 'publication-workflows' and isinstance(value, dict)
                         and not value.get('receipt') and (value.get('abandoned') or not value.get('confirmed')
                         and path.stat().st_mtime < now-KEEP_DAYS*86400))
                if not stale: found.update(_ID.findall(raw.decode()))
        return found

    def _live(self):
        """The release now served; without that knowledge nothing is removed."""
        deployment = self.cms.deployment
        try: binding = deployment._binding()
        except FileNotFoundError: return set()
        observed = deployment.transport.status(binding, deployment._credential(binding))
        require(not observed.get('exists') or observed.get('version_id') is None or observed.get('release_sha256'),
                'Published content cannot be identified safely')
        return {observed['release_sha256']} if observed.get('release_sha256') else set()

    def _plan(self):
        root = self.cms._root(); now = self.clock(); named = self._named(); items = []; kept = 0
        live = self._live()
        for store, days in STORES.items():
            entries = []
            if (root/store).exists():
                for path in (root/store).iterdir():
                    info = path.lstat()
                    if stat.S_ISDIR(info.st_mode) and _ID.fullmatch(path.name): entries.append((info.st_mtime, path))
            entries.sort(key=lambda item: (-item[0], item[1].name))
            newest = {path.name for _, path in entries[:KEEP_NEWEST]} if store == 'publication-releases' else set()
            for modified, path in entries:
                protected = store == 'publication-releases' and path.name in named | live | newest
                if protected or modified > now-days*86400: kept += 1; continue
                items.append(dict(store=store, release_id=path.name, bytes=sum(
                    child.lstat().st_size for child in path.rglob('*') if not child.is_dir())))
        items.sort(key=lambda item: (item['store'], item['release_id']))
        return dict(items=items, total_bytes=sum(item['bytes'] for item in items), kept=kept,
                    reason='unused-and-old', keep_days=KEEP_DAYS)

    def preview(self, request):
        require(set(request) == {'project_id'}, 'Invalid publication cleanup request'); self._allowed(request)
        try: plan = self._plan()
        except CloudflareUnavailable: raise ValueError('Publication cleanup needs the live release identity') from None
        return dict(plan=plan, preview_sha256=releases.digest(releases.encoded(plan)))

    def confirm(self, request):
        require(set(request) == {'project_id', 'preview_sha256', 'approved'} and request['approved'] is True,
                'Publication cleanup requires explicit confirmation')
        self._allowed(request)
        # The same owners as preparation and deployment: nobody adopts a release
        # between the final check and its removal.
        with PublicationMigration(self.service)._lock(), self.cms.deployment._writer(), self.cms._writer():
            preview = self.preview({'project_id': request['project_id']})
            require(preview['preview_sha256'] == request['preview_sha256'],
                    'Publication cleanup preview changed; review it again')
            root = self.cms._root(); removing = root/'publication-removing'
            removing.mkdir(mode=0o700, exist_ok=True)
            require(removing.resolve() == removing, 'Unsafe publication cleanup directory')
            for item in preview['plan']['items']:
                target = removing/(item['store']+'-'+item['release_id'])
                if target.exists(): shutil.rmtree(target)
                os.rename(root/item['store']/item['release_id'], target)
                sync_dir(root/item['store']); sync_dir(removing)
                self.service.checkpoint('publication-cleanup-detached')
            for leftover in removing.iterdir(): shutil.rmtree(leftover)
        return dict(removed=len(preview['plan']['items']), freed_bytes=preview['plan']['total_bytes'])
