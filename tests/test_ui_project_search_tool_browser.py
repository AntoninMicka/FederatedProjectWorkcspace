# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import re
from uuid import uuid4
from spikes.artifacts import Artifacts
from tests.ui_flow_case import UiFlowCase, require_browser


@require_browser
class ProjectSearchToolBrowserTests(UiFlowCase):
    def test_enabled_tool_searches_and_answers_with_exact_source_citation(self):
        artifacts = Artifacts(self.node); id_ = str(uuid4()); ws = artifacts.workspace(self.project_id)
        artifacts.save(dict(project_id=self.project_id, artifact_id=id_, base_head=ws.git.head(),
            title='Nosnost', body='Most má nosnost dvanáct tun.', new=True), str(uuid4()))
        def answer(request):
            citation = re.search(r'\[project:[0-9a-f-]{36}/artifact:[0-9a-f-]{36}@[0-9a-f]{40,64}\]', request['prompt']).group()
            return dict(schema_version=1, kind='direct-answer', content='Nosnost je dvanáct tun. ' + citation)
        page = self.start(configure_search=False, answers=[
            dict(schema_version=1, kind='tool-request', name='project_search', arguments={'query': 'dvanáct'}), answer])
        self.open_project_chat()
        self.assertFalse(page.evaluate("document.querySelector('#task-project-search').disabled"))
        page.click('#task-project-search')
        self.submit_prompt('Najdi nosnost mostu v podkladech.')
        page.wait_js("taskOutcomes.some(p=>p.outcome?.project_search)", 'project search answer')
        outcome = page.evaluate('taskOutcomes.find(p=>p.outcome?.project_search).outcome')
        self.assertIn(id_, outcome['content'])
        self.assertIn('dvanáct tun', outcome['content'])
        self.assertEqual(len(outcome['project_search']['rounds']), 1)
        self.assertEqual(len(self.ollama.requests), 2)
        self.assertEqual(page.exceptions, [])
