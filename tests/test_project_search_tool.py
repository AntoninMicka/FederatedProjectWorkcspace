# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
from uuid import uuid4
import unittest
from unittest.mock import patch

from spikes.artifacts import Artifacts
from spikes.chat_service import ChatService
from spikes.ollama_backend import OllamaAdapter, UnknownRun
from spikes.projects import Projects
from spikes.task_plan import ExplicitTaskPlan
from spikes.project_search_tool import response_value
from tests import test_chat_service as fixtures
from tests.fixtures import ENTITY


class ProjectSearchToolTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.ChatServiceTests('runTest'); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.source = str(uuid4()); self.calls = []
        Artifacts(self.f.node_path).save(dict(project_id=ENTITY, artifact_id=self.source,
            base_head=self.f.git.head(), title='Most', body='Nosnost mostu je dvanáct tun.', new=True), str(uuid4()))
        self.request = self.f.route_request(expected_head=self.f.git.head())
        self.request['task_plan']['project_search'] = True
        self.service = ChatService(self.f.node_path, Projects(self.f.node_path), state_dir=self.f.chat_state,
            adapter_factory=lambda runs: OllamaAdapter(runs, transport=self.transport))

    def transport(self, binding, raw):
        body = json.loads(raw); self.calls.append(body)
        if 'options' in body: self.assertEqual(body['options']['num_predict'], 2048)
        if len(self.calls) == 1:
            value = {'schema_version': 1, 'kind': 'tool-request', 'name': 'project_search', 'arguments': {'query': 'dvanáct'}}
        else:
            import re
            citation = re.search(r'\[project:[0-9a-f-]{36}/artifact:[0-9a-f-]{36}@[0-9a-f]{40,64}\]', body['prompt']).group()
            value = {'schema_version': 1, 'kind': 'direct-answer', 'content': 'Nosnost je dvanáct tun. ' + citation}
        return {'model': binding.model, 'response': json.dumps(value, ensure_ascii=False), 'done': True}

    def test_continuation_cites_source_and_persists_manifest_provenance(self):
        result = self.service.task_route(self.request)
        self.assertEqual(len(self.calls), 2)
        outcome = result['projection']['outcome']
        report = outcome['project_search']; row = report['rounds'][0]['results'][0]
        self.assertEqual(row['source']['artifact_id'], self.source)
        self.assertIn(row['citation'], outcome['content'])
        self.assertEqual(len(report['runs']), 2)
        self.assertNotEqual(report['runs'][0]['run_id'], report['runs'][1]['run_id'])
        self.assertIn('fpw-project-search-context-v1', self.calls[1]['prompt'])
        self.assertIn(self.source, self.calls[1]['prompt'])
        # Successful replay uses existing run receipts and does not call the transport again.
        replay = self.service.task_route(self.request)
        self.assertEqual(replay, result); self.assertEqual(len(self.calls), 2)

    def test_disabled_plan_rejects_unsolicited_tool(self):
        self.request['task_plan'].pop('project_search')
        with self.assertRaises(ValueError): self.service.task_route(self.request)
        self.assertEqual(len(self.calls), 1)

    def test_query_budget_stops_without_web_or_model_retry(self):
        def request_again(binding, raw):
            self.calls.append(raw)
            return {'model': binding.model, 'response': json.dumps({'schema_version': 1, 'kind': 'tool-request',
                    'name': 'project_search', 'arguments': {'query': 'dvanáct'}})}
        self.service.adapter_factory = lambda runs: OllamaAdapter(runs, transport=request_again)
        with self.assertRaisesRegex(ValueError, 'query budget'): self.service.task_route(self.request)
        self.assertEqual(len(self.calls), 3)

    def test_unknown_child_dispatch_is_not_retried(self):
        original = self.transport
        def fail_second(binding, raw):
            if self.calls:
                self.calls.append(raw); raise TimeoutError('interrupted')
            return original(binding, raw)
        self.service.adapter_factory = lambda runs: OllamaAdapter(runs, transport=fail_second)
        with self.assertRaises(UnknownRun): self.service.task_route(self.request)
        with self.assertRaises(UnknownRun): self.service.task_route(self.request)
        self.assertEqual(len(self.calls), 2)

    def test_unavailable_backend_and_strict_tool_protocol(self):
        plan = dict(self.request['task_plan'], execution='external-openai')
        with self.assertRaisesRegex(ValueError, 'podpor'): ExplicitTaskPlan.parse(plan)
        with self.assertRaises(ValueError): response_value({'response': '{"schema_version":1,"kind":"tool-request","name":"web_search","arguments":{"query":"secret"}}'})
        with self.assertRaises(ValueError): response_value({'response': '{"schema_version":1,"kind":"tool-request","name":"project_search","arguments":{"query":"x","project_id":"other"}}'})

    def test_stream_continuation_keeps_one_cancel_deadline(self):
        from spikes.task_stream import RunDeadline
        control = RunDeadline(lambda _: None, soft=30)
        def stream(binding, raw, on_delta, on_status, control=None):
            value = self.transport(binding, raw); on_delta(value['response']); return value
        self.service.adapter_factory = lambda runs: OllamaAdapter(runs, stream_transport=stream)
        result = self.service.task_route(self.request, control=control, on_delta=lambda _: None, on_status=lambda _: None)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(result['projection']['state'], 'completed')
        self.assertTrue(control.finished)

    def test_cancel_stops_before_search_and_continuation(self):
        from spikes.task_stream import RunDeadline
        control = RunDeadline(lambda _: None, soft=30)
        def stream(binding, raw, on_delta, on_status, control=None):
            value = self.transport(binding, raw); control.stop(); return value
        self.service.adapter_factory = lambda runs: OllamaAdapter(runs, stream_transport=stream)
        with patch('spikes.project_search.ProjectSearch.search', side_effect=AssertionError('cancelled search')):
            with self.assertRaises(UnknownRun):
                self.service.task_route(self.request, control=control, on_delta=lambda _: None, on_status=lambda _: None)
        self.assertEqual(len(self.calls), 1)

    def test_changed_source_before_continuation_refuses_dispatch(self):
        from spikes.project_search import ProjectSearch
        original = ProjectSearch.search
        def changed(search, *args, **kwargs):
            result = original(search, *args, **kwargs)
            self.f.git.run('commit', '--allow-empty', '-m', 'Concurrent change')
            return result
        with patch.object(ProjectSearch, 'search', changed):
            with self.assertRaises(ValueError): self.service.task_route(self.request)
        self.assertEqual(len(self.calls), 1)

    def test_explicit_input_can_be_cited_without_invoking_search(self):
        self.request['selected_artifact_ids'] = [self.source]
        self.request['task_plan']['source_kinds'] = ['conversation', 'artifacts']
        citation = f"[project:{ENTITY}/artifact:{self.source}@{self.request['expected_head']}]"
        def direct(binding, raw):
            self.calls.append(raw)
            return {'model': binding.model, 'response': json.dumps(dict(schema_version=1,
                kind='direct-answer', content='Nosnost je dvanáct tun. ' + citation))}
        self.service.adapter_factory = lambda runs: OllamaAdapter(runs, transport=direct)
        with patch('spikes.project_search.ProjectSearch.search', side_effect=AssertionError('unneeded search')):
            result = self.service.task_route(self.request)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(result['project_search']['rounds'], [])
