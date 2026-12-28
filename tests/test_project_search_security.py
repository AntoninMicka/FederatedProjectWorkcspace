# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import unittest
from unittest.mock import patch
from uuid import uuid4
from spikes.administration import AccessDenied
from spikes.project_search import ProjectSearch
from spikes.storage import StaleIndex
from tests import test_project_relation_resolver as fixtures
from tests import test_project_search_tool as tool_fixtures


class SearchSecurityTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.HierarchyResolverTests('runTest'); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.relation = self.f.relation(self.f.a, self.f.b)
        self.source = self.f.save(self.f.b, 'Tajný most needle')
        self.hidden = self.f.save(self.f.x, 'Skrytý projekt needle')
        self.reader, self.change, self.uid = self.f.member({self.f.a: 'reader'})
        self.search = ProjectSearch(self.f.node, user_id=self.uid)

    def result(self):
        return self.search.search(self.f.a, 'needle', filters={'fields': ['body']})

    def test_denied_project_names_snippets_and_counts_are_absent(self):
        result = self.result()
        self.assertEqual(result['total'], 1)
        self.assertNotIn(self.hidden, str(result))
        self.assertNotIn('Skrytý', str(result))
        self.assertNotIn(self.f.x, str(result))
        with self.assertRaises(AccessDenied): self.search.search(self.f.x, 'needle')

    def test_account_revoked_during_search_cannot_return_partial_results(self):
        from spikes.project_search import extract
        revoked = False
        def revoke(*args):
            nonlocal revoked
            if not revoked:
                revoked = True
                self.change(action='update-user', user_id=self.uid, active=False, node_role='member', memberships={})
            return extract(*args)
        with patch('spikes.project_search.extract', side_effect=revoke):
            with self.assertRaises(AccessDenied): self.result()

    def test_account_revoked_during_final_graph_scan_cannot_release_results(self):
        relations = self.search.resolver.relations
        original_scan = relations._scan
        scans = 0
        def revoke_during_final_scan():
            nonlocal scans
            scanned = original_scan()
            scans += 1
            if scans == 2:
                self.change(action='update-user', user_id=self.uid, active=False, node_role='member', memberships={})
            return scanned
        with patch.object(relations, '_scan', side_effect=revoke_during_final_scan):
            with self.assertRaises(AccessDenied):
                self.result()
        self.assertEqual(scans, 2)

    def test_relation_revocation_invalidates_pins_and_counts_after_restart(self):
        row = self.result()['results'][0]
        self.f.revoke(self.f.a, self.f.b, self.relation)
        fresh = ProjectSearch(self.f.node, user_id=self.uid).search(self.f.a, 'needle')
        self.assertEqual(fresh['total'], 0)
        self.assertNotIn(self.source, str(fresh))
        with self.assertRaises(ValueError):
            self.search.open_result(self.f.a, row['proof'], row['field'], row['location'])

    def test_relation_revoked_during_search_discards_batched_results(self):
        from spikes.project_search import extract
        revoked = False
        def revoke(*args):
            nonlocal revoked
            if not revoked:
                revoked = True
                self.f.revoke(self.f.a, self.f.b, self.relation)
            return extract(*args)
        with patch('spikes.project_search.extract', side_effect=revoke):
            with self.assertRaises(StaleIndex):
                self.result()
        self.assertEqual(self.result()['total'], 0)

    def test_privacy_tightened_during_search_discards_batched_results(self):
        from spikes.project_search import extract
        changed = False
        def tighten(*args):
            nonlocal changed
            if not changed:
                changed = True
                self.f.save(self.f.b, 'Tajný most needle', id_=self.source, new=False, privacy='local-only')
            return extract(*args)
        with patch('spikes.project_search.extract', side_effect=tighten):
            with self.assertRaises(StaleIndex):
                self.search.search(self.f.a, 'needle', boundary='private-network')
        self.assertEqual(self.search.search(self.f.a, 'needle', boundary='private-network')['total'], 0)

    def test_pending_write_during_search_is_not_hidden_by_unchanged_head(self):
        from spikes.project_search import extract
        from spikes.project_relation_resolver import RelationViewUnavailable
        ws = self.f.artifacts.workspace(self.f.a)
        head = ws.git.head()
        interrupted = False
        def crash(stage):
            if stage == 'prepared':
                raise RuntimeError('interrupted revocation')
        def start_revocation(*args):
            nonlocal interrupted
            if not interrupted:
                interrupted = True
                with self.assertRaises(RuntimeError):
                    self.f.revoke(self.f.a, self.f.b, self.relation, checkpoint=crash)
            return extract(*args)
        with patch('spikes.project_search.extract', side_effect=start_revocation):
            with self.assertRaises(RelationViewUnavailable):
                self.result()
        self.assertTrue(interrupted)
        self.assertEqual(ws.git.head(), head)
        ws.recover()
        self.assertEqual(self.result()['total'], 0)

    def test_privacy_tightening_filters_even_historical_pin(self):
        row = self.result()['results'][0]
        self.f.save(self.f.b, 'Tajný most needle', id_=self.source, new=False, privacy='local-only')
        external = self.search.search(self.f.a, 'needle', boundary='private-network')
        self.assertEqual(external['total'], 0)
        self.assertNotIn(self.source, str(external)); self.assertNotIn('Tajný most', str(external))
        with self.assertRaises(ValueError):
            self.search.open_result(self.f.a, row['proof'], row['field'], row['location'], boundary='private-network')
        local = self.search.open_result(self.f.a, row['proof'], row['field'], row['location'])
        self.assertEqual(local['privacy'], 'local-only')

    def test_deletion_invalidates_old_result_and_missing_index_rebuild(self):
        row = self.result()['results'][0]
        ws = self.f.artifacts.workspace(self.f.b)
        self.f.artifacts.delete(dict(project_id=self.f.b, artifact_id=self.source, base_head=ws.git.head()), str(uuid4()))
        ws.index.path.unlink()
        fresh = ProjectSearch(self.f.node, user_id=self.uid).search(self.f.a, 'needle')
        self.assertEqual(fresh['total'], 0)
        with self.assertRaises(ValueError): self.search.open_result(self.f.a, row['proof'], row['field'], row['location'])


class SearchResultBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.f = tool_fixtures.ProjectSearchToolTests('runTest'); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.f.request['privacy'] = 'local-only'
        self.result = self.f.service.task_route(self.f.request)
        self.pid = self.f.request['project_id']

    def test_local_only_report_does_not_cross_web_list_or_projection(self):
        from spikes.chat_service import ChatService
        from spikes.projects import Projects
        network = ChatService(self.f.f.node_path, Projects(self.f.f.node_path, network=True), state_dir=self.f.f.chat_state)
        self.assertEqual(network.task_outcomes(project_id=self.pid), [])
        with self.assertRaises(AccessDenied): network._task_projection(self.result['projection'])
        self.assertEqual(len(self.f.service.task_outcomes(project_id=self.pid)), 1)

    def test_local_only_report_is_not_implicit_web_followup_context(self):
        from spikes.chat_service import ChatService
        from spikes.projects import Projects
        from spikes.ollama_backend import OllamaAdapter
        calls = []
        def direct(binding, raw):
            import json
            body = json.loads(raw); calls.append(body)
            return {'model': binding.model, 'response': json.dumps(dict(schema_version=1, kind='direct-answer', content='Nová odpověď.'))}
        network = ChatService(self.f.f.node_path, Projects(self.f.f.node_path, network=True), state_dir=self.f.f.chat_state,
            adapter_factory=lambda runs: OllamaAdapter(runs, transport=direct))
        request = self.f.f.route_request(expected_head=self.f.f.git.head())
        request.update(thread_id=self.f.request['thread_id'], created_at='2026-09-18T15:00:00Z', content='Pokračuj')
        network.task_route(request)
        self.assertNotIn('dvanáct', calls[0]['prompt'])

    def test_web_cannot_dispatch_or_cancel_local_only_task(self):
        from spikes.chat_service import ChatService
        from spikes.projects import Projects
        from spikes.task_outcomes import TaskOutcomes
        network = ChatService(self.f.f.node_path, Projects(self.f.f.node_path, network=True), state_dir=self.f.f.chat_state)
        with self.assertRaises(AccessDenied): network.task_route(self.f.request)
        store = TaskOutcomes(self.f.f.chat_state)
        node_id, user_id = self.f.service._identity()
        request = dict(self.f.request, task_id=str(uuid4()))
        routed = dict(self.result, task_id=request['task_id'])
        store.prepare(node_id=node_id, user_id=user_id, request=request, routed=routed)
        with self.assertRaises(AccessDenied): network.task_cancel({'task_id': request['task_id']})
        self.assertEqual(store.get(request['task_id'], node_id, user_id)['state'], 'prepared')
