# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
from uuid import uuid4
import unittest
from tests import test_web_server as fixtures
from spikes.task_outcomes import TaskOutcomes


class SearchSecurityWebTests(unittest.TestCase):
    setUp = fixtures.WebTests.setUp
    stop = fixtures.WebTests.stop
    request = fixtures.WebTests.request
    create_project = fixtures.WebTests.create_project

    def test_persisted_local_only_answer_and_report_are_absent_from_https(self):
        pid = json.loads(self.create_project('Veřejný příjemce')[1])['id']
        service = self.server.chat_service; node_id, user_id = service._identity()
        task_id, thread_id = str(uuid4()), str(uuid4())
        request = dict(task_id=task_id, project_id=pid, thread_id=thread_id, message_id=str(uuid4()),
                       content='LOCAL-ONLY-REQUEST', privacy='local-only', created_at='2026-12-13T16:00:00Z')
        routed = dict(task_id=task_id, privacy='local-only', project_commit=service.projects.workspace(pid).git.head(),
                      run_id=str(uuid4()), manifest_id=str(uuid4()),
                      outcome=dict(schema_version=1, kind='direct-answer', content='LOCAL-ONLY-ANSWER'))
        tasks = TaskOutcomes(service._root())
        tasks.prepare(node_id=node_id, user_id=user_id, request=request, routed=routed)
        tasks.finish(task_id, node_id, user_id, 'completed', result=dict(schema_version=1, kind='direct-answer',
                     content='LOCAL-ONLY-ANSWER', project_search={'query': 'LOCAL-ONLY-QUERY'}))
        code, raw, _ = self.request(path='/v1/tasks/list', body=json.dumps(dict(project_id=pid, thread_id=thread_id)))
        self.assertEqual(code, 200, raw)
        self.assertNotIn(b'LOCAL-ONLY', raw); self.assertNotIn(task_id.encode(), raw)
        self.assertEqual(json.loads(raw)['outcomes'], [])
