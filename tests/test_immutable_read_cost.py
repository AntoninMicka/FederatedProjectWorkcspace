# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Repeated reads of one immutable commit stay cheap and never become authority."""
from collections import Counter
from contextlib import contextmanager
import json
import os
import resource
import shutil
import subprocess
import threading
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from spikes import validated_commits
from spikes.artifacts import Artifacts
from spikes.git_budget import GitDeadlineExceeded, git_budget
from spikes.monitoring_blocks import MonitoringBlocks
from spikes.projects import Projects
from spikes.project_publication_ui import JS as publication_ui
from spikes.publication_bulk import PublicationBulk
from spikes.storage import Git, StaleIndex
from spikes import metadata, publication_release
from tests import test_monitoring_blocks as block_fixture
from tests import test_project_http_ownership as project_fixture
from tests import test_project_publication as publication_fixture
from tests import test_publication_bulk as bulk_fixture


@contextmanager
def counted():
    """Count full validations and Git processes, which do not depend on machine speed."""
    counts = Counter(); lock = threading.Lock()
    run, validate = Git.run, metadata._validate_snapshot
    def git_run(git, *args, **kwargs):
        with lock: counts['git'] += 1; counts['git ' + args[0]] += 1
        return run(git, *args, **kwargs)
    def validation(*args, **kwargs):
        with lock: counts['validation'] += 1
        return validate(*args, **kwargs)
    with patch.object(Git, 'run', git_run), patch('spikes.metadata._validate_snapshot', validation):
        yield counts


class CommitCacheTests(unittest.TestCase):
    def setUp(self):
        self.f = project_fixture.ProjectHTTPOwnershipTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        validated_commits.clear(); self.addCleanup(validated_commits.clear)
        self.pid = self.f.ids[0]
        self.ws = self.f.projects.workspace(self.pid, for_snapshot=True)

    def save(self, title='Další dokument'):
        return Artifacts(self.f.node).save(dict(project_id=self.pid, artifact_id=str(uuid4()),
            base_head=self.ws.git.head(), new=True, title=title, body='Text'), str(uuid4()))['commit_id']

    def test_repeated_read_validates_once_and_new_head_is_never_served_as_old(self):
        with counted() as counts:
            head, files, entities = self.ws.committed_snapshot(self.pid)
            again = self.ws.committed_snapshot(self.pid)
        self.assertEqual(counts['validation'], 1)
        self.assertEqual((again[0], dict(again[1]), again[2]), (head, dict(files), entities))
        self.assertEqual(dict(files), self.ws.git.snapshot(head))
        changed = self.save()
        current, _, updated = self.ws.committed_snapshot(self.pid)
        self.assertEqual(current, changed); self.assertEqual(len(updated), len(entities) + 1)

    def test_head_change_during_cached_read_is_refused(self):
        self.ws.committed_snapshot(self.pid)
        original = validated_commits.derived
        def change(*args):
            result = original(*args)
            if args[2] == 'snapshot': self.save('Souběžný zápis')
            return result
        with patch('spikes.validated_commits.derived', change), self.assertRaises(StaleIndex):
            self.ws.committed_snapshot(self.pid)

    def test_callers_cannot_change_another_readers_result(self):
        head = self.save()
        _, first = validated_commits.snapshot(self.ws.git, head)
        next(iter(first.values()))['title'] = 'Přepsáno volajícím'; first.clear()
        _, second = validated_commits.snapshot(self.ws.git, head)
        self.assertTrue(second); self.assertNotIn('Přepsáno volajícím', json.dumps(second, ensure_ascii=False))

    def test_concurrent_readers_share_one_computation(self):
        head = self.ws.git.head(); entered, release = threading.Event(), threading.Event()
        calls, results = [], []
        def compute():
            calls.append(1); entered.set(); release.wait(5)
            return {'value': 1}
        def read(): results.append(validated_commits.derived(self.ws.git, head, 'test', compute))
        readers = [threading.Thread(target=read) for _ in range(4)]
        readers[0].start(); self.assertTrue(entered.wait(5))
        for reader in readers[1:]: reader.start()
        with self.assertRaises(GitDeadlineExceeded), git_budget(0.2):
            validated_commits.derived(self.ws.git, head, 'test', compute)
        release.set()
        for reader in readers: reader.join(5)
        self.assertEqual((len(calls), results), (1, [{'value': 1}] * 4))

    def test_failure_is_not_stored_and_waiting_reader_retries(self):
        head = self.ws.git.head(); entered, release = threading.Event(), threading.Event(); outcome = []
        def fail(): entered.set(); release.wait(5); raise ValueError('temporary')
        def first():
            try: validated_commits.derived(self.ws.git, head, 'test', fail)
            except ValueError as exc: outcome.append(str(exc))
        owner = threading.Thread(target=first); owner.start(); self.assertTrue(entered.wait(5))
        waiter = threading.Thread(target=lambda: outcome.append(
            validated_commits.derived(self.ws.git, head, 'test', lambda: 'retried')))
        waiter.start(); release.set(); owner.join(5); waiter.join(5)
        self.assertCountEqual(outcome, ['temporary', 'retried'])

    def test_repositories_with_replaceable_history_are_never_cached(self):
        old = self.ws.git.head(); head = self.save(); calls = []
        def compute(): calls.append(1); return 1
        self.ws.git.run('update-ref', 'refs/replace/' + head, old)
        for _ in range(2): validated_commits.derived(self.ws.git, head, 'test', compute)
        self.ws.git.run('pack-refs', '--all')
        validated_commits.derived(self.ws.git, head, 'test', compute)
        self.ws.git.run('update-ref', '-d', 'refs/replace/' + head)
        (self.ws.git.root / '.git/info').mkdir(exist_ok=True)
        (self.ws.git.root / '.git/info/grafts').write_text(head + '\n')
        validated_commits.derived(self.ws.git, head, 'test', compute)
        self.assertEqual(len(calls), 4)
        validated_commits.derived(self.ws.git, 'HEAD', 'test', compute)
        self.assertEqual(len(calls), 5)

    def test_memory_and_entry_limits_evict_oldest(self):
        head = self.ws.git.head()
        with patch.object(validated_commits, 'MAX_BYTES', 4000), patch.object(validated_commits, 'MAX_ENTRIES', 3):
            for i in range(5): validated_commits.derived(self.ws.git, head, f'k{i}', lambda: b'x' * 1500)
            self.assertLessEqual(validated_commits._size, 4000)
            self.assertEqual(sum(map(len, validated_commits._ENTRIES.values())), validated_commits._size)
            validated_commits.derived(self.ws.git, head, 'large', lambda: b'x' * 3000)
            self.assertNotIn('large', {key[-1] for key in validated_commits._ENTRIES})

    def test_lazy_files_use_bounded_processes_and_equal_the_snapshot(self):
        for index in range(30): self.save(f'Dokument {index}')
        head = self.ws.git.head(); expected = self.ws.git.snapshot(head)
        validated_commits.snapshot(self.ws.git, head)
        files, _ = validated_commits.snapshot(self.ws.git, head)
        with counted() as counts:
            self.assertEqual({path: files[path] for path in files}, expected)
        self.assertLessEqual(counts['git'], 2 * validated_commits.SINGLE_READS + 1)
        with self.assertRaises(KeyError): files['artifacts/missing']
        self.assertIsNone(files.get('artifacts/missing'))

    def test_privacy_and_role_stay_live_over_a_cached_commit(self):
        self.ws.committed_snapshot(self.pid, network=True)
        with patch('spikes.workspace.validated_snapshot', return_value=({}, {'x': {'privacy': 'local-only'}})), \
                self.assertRaisesRegex(ValueError, 'local-only'):
            self.ws.committed_snapshot(self.pid, network=True)


class MonitoringIdleTests(unittest.TestCase):
    def setUp(self):
        validated_commits.clear(); self.addCleanup(validated_commits.clear)
        self.b = block_fixture.BlockTests('test_shared_blocks_usage_and_atomic_validation')
        self.b.setUp(); self.addCleanup(self.b.doCleanups)

    def test_idle_tick_never_validates_history_and_new_definition_is_seen(self):
        b = self.b; b.activate(); b.service.tick(b.f.project)
        with counted() as counts, patch('spikes.reporting.validate_git', side_effect=AssertionError('history')):
            for _ in range(3): b.service.tick(b.f.project)
        self.assertEqual(counts['validation'], 0, counts)
        rows = MonitoringBlocks(b.f.node).read(b.f.project)
        source = next(r for r in rows['blocks'] if r['value']['kind'] == 'source')
        value = json.loads(json.dumps(source['value'])); value['title'] = 'Přejmenovaný zdroj'
        b.service.blocks.save(b.f.project, b.f.git.head(), [dict(id=source['id'], previous=[source['ref']],
            privacy=source['privacy'], value=value)], str(uuid4()))
        self.assertIn('Přejmenovaný zdroj', {r['value']['title']
            for r in b.service.blocks.read(b.f.project)['blocks']})

    def test_unknown_intake_is_visibly_paused_idle_and_released_exactly_once(self):
        b = self.b; b.activate(); calls = []
        def crash(url, **kwargs): calls.append(url); raise TimeoutError('interrupted')
        b.service.fetcher = crash; b.service.tick(b.f.project)
        def later():
            b.monitoring.clock = lambda: 1794161000 + 86400
            b.service.clock = b.service.pools.clock = b.monitoring.clock
        later()
        source = lambda: next(r for r in b.service.catalog(b.f.project)['blocks'] if r['id'] == b.specs[0]['id'])
        paused = source()['runtime']['paused']
        self.assertTrue(source()['runtime']['enabled']); self.assertEqual(paused['started_at'], 1794160000)
        with patch.object(b.service.blocks, 'read', side_effect=AssertionError('paused source is not due')):
            b.service.tick(b.f.project, lane='intake')
        self.assertEqual(len(calls), 1)
        b.service.release_unknown(b.f.project, paused['job_id'], confirm=True)
        self.assertIsNone(source()['runtime']['paused'])
        def fetch(*args, **kwargs): calls.append('released'); return block_fixture.response()
        b.service.fetcher = fetch
        b.service.tick(b.f.project); b.service.tick(b.f.project)
        self.assertEqual(calls[1:], ['released'])


class PublicationCostTests(unittest.TestCase):
    def setUp(self):
        validated_commits.clear(); self.addCleanup(validated_commits.clear)
        self.p = publication_fixture.ProjectPublicationTests(); self.p.setUp(); self.addCleanup(self.p.doCleanups)

    def test_status_cost_does_not_grow_with_records(self):
        costs = []
        for _ in range(3):
            _, _, release = self.p.generate(); self.p.approve(release)
            self.p.service.status(self.p.pid)
            with counted() as counts, patch('spikes.publication_schema.build_manifest',
                                            side_effect=AssertionError('manifest of a known commit')):
                state = self.p.service._snapshot(self.p.pid)
            self.assertEqual(counts['validation'], 0)
            costs.append((counts['git'], len(state[4]), len(state[5])))
        self.assertLess(costs[0][1], costs[2][1]); self.assertLess(costs[0][2], costs[2][2])
        self.assertEqual(costs[0][0], costs[2][0], costs)

    def test_project_writer_passes_while_a_publication_reader_validates(self):
        service = self.p.service; head = self.p.head()
        entered, release, errors = threading.Event(), threading.Event(), []
        original = metadata._validate_snapshot
        def slow(*args, **kwargs):
            if threading.current_thread().name == 'publication-reader':
                entered.set(); release.wait(10)
            return original(*args, **kwargs)
        def read():
            try: service.status(self.p.pid)
            except Exception as exc: errors.append(exc)
        validated_commits.clear()
        with patch('spikes.metadata._validate_snapshot', slow):
            reader = threading.Thread(target=read, name='publication-reader'); reader.start()
            try:
                self.assertTrue(entered.wait(5))
                changed = Artifacts(service.node).save(dict(project_id=self.p.pid, artifact_id=str(uuid4()),
                    base_head=head, new=True, title='Souběžný zápis', body='Text'), str(uuid4()))
                self.assertNotEqual(changed['commit_id'], head); self.assertTrue(reader.is_alive())
            finally: release.set(); reader.join(10)
        self.assertEqual([str(e) for e in errors], ['Publication project changed'])


class LargeProjectTests(unittest.TestCase):
    """Anonymous generated project near the audited size: 2500 files, 200 MB."""
    def test_idle_cycle_and_reopen_stay_bounded_on_a_large_project(self):
        b = block_fixture.BlockTests('test_shared_blocks_usage_and_atomic_validation'); b.setUp(); self.addCleanup(b.doCleanups)
        b.activate(); root = b.f.git.root
        for index in range(1200):
            id_ = str(uuid4()); directory = root / 'artifacts' / id_; directory.mkdir(parents=True)
            media = index < 200
            name = 'data.png' if media else 'body.md'
            (directory / name).write_bytes(b'\x89PNG\r\n\x1a\n' + os.urandom(1024 * 1024) if media else b'Text\n')
            (directory / 'metadata.json').write_text(json.dumps(dict(schema_version=1, id=id_, title=f'Dokument {index}',
                kind='document', created_at='2026-11-01T10:00:00Z', author_id=id_, privacy='project',
                provenance='user', file=name)))
        for part in range(20):
            b.f.git.run('add', '--', 'artifacts'); b.f.git.run('commit', '--allow-empty', '-m', f'Část {part}')
        head = b.f.git.head(); projects = Projects(b.f.node, network=True)
        def cycle():
            b.service.tick(b.f.project)
            row, = projects.catalog(); self.assertTrue(row['available'])
            ws = projects.workspace(b.f.project, for_snapshot=True)
            return ws.committed_snapshot(b.f.project, network=True)
        def cpu():
            return sum(sum(resource.getrusage(who)[:2]) for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN))
        started = time.perf_counter()
        current, files, entities = cycle()
        first = time.perf_counter() - started
        self.assertEqual(current, head); self.assertGreater(len(files), 2400); self.assertGreater(len(entities), 1200)
        self.assertGreater(sum(size for _, size in files._table.values()), 200 * 1024 * 1024)
        del files
        with counted() as counts, patch.object(Git, 'blobs', side_effect=AssertionError('content of a known commit')):
            before, started = cpu(), time.perf_counter()
            for _ in range(5): cycle()
            repeated, spent = (time.perf_counter() - started) / 5, (cpu() - before) / 5
        self.assertEqual(counts['validation'], 0)
        self.assertLessEqual(counts['git'] / 5, 30, counts)
        # Timing depends on the machine and is evidence, not a CI limit.
        print(f'\nlarge project: first {first:.2f} s, repeated {repeated * 1000:.0f} ms, '
              f'idle {spent / 10 * 100:.2f} % core per 10 s cycle, {counts["git"] / 5:.0f} Git processes')


@unittest.skipUnless(shutil.which('node'), 'Requires Node.js')
class PublicationBudgetTests(unittest.TestCase):
    def test_exhausted_action_names_finished_and_unstarted_steps(self):
        start = publication_ui.index('function publicationBudget('); end = publication_ui.index('function publicationMessage(')
        script = "const assert=require('node:assert/strict');let now=0;Date.now=()=>now;const calls=[];\n" \
            "const publicationRequest=async action=>{calls.push(action);now+=100;return action;};\n" \
            + publication_ui[start:end] + '''
(async()=>{
 const budget=publicationBudget(150);
 assert.equal(await budget.step('načtení','bulk/list',{}),'bulk/list');now+=5000;
 assert.equal(await budget.step('příprava','publish/prepare',{}),'publish/prepare');
 await assert.rejects(budget.step('nasazení','publish/confirm',{}),/Dokončeno: načtení, příprava. Nespuštěno: nasazení/);
 assert.deepEqual(calls,['bulk/list','publish/prepare']);
})().catch(error=>{console.error(error);process.exit(1);});'''
        result = subprocess.run(['node', '-e', script], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)


class PublicationInventoryTests(unittest.TestCase):
    def test_bulk_inventory_names_the_same_hosts_without_render_inputs(self):
        b = bulk_fixture.PublicationBulkTests(); b.setUp(); self.addCleanup(b.doCleanups)
        snapshot = b.service._inputs(b.f.pid, b.f.sid)[2]
        with patch.object(b.service, '_inputs', side_effect=AssertionError('render inputs')), \
                patch.object(publication_release, 'verify', side_effect=AssertionError('release files')):
            result = b.bulk.list(b.scope)
        self.assertEqual([d['hostname'] for d in result['domains']], b.service.cms._hostnames(snapshot))
        self.assertEqual([d['hostname'] for d in result['domains'] if d['kind'] == 'library'],
                         [snapshot['shared_content']['hostname']])


if __name__ == '__main__':
    unittest.main()
