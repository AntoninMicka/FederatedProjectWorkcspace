# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
from types import SimpleNamespace
from uuid import uuid4
import unittest
from unittest.mock import Mock, patch
from tests import test_web_server as fixtures
from spikes.artifacts import Artifacts


class ProjectSearchWebTests(unittest.TestCase):
    setUp = fixtures.WebTests.setUp
    stop = fixtures.WebTests.stop
    request = fixtures.WebTests.request
    create_project = fixtures.WebTests.create_project

    def post(self, path, body, key=None):
        code, data, _ = self.request(path=path, body=json.dumps(body),
            headers={'Authorization': 'Bearer ' + key} if key else None)
        return code, json.loads(data) if data else None

    def test_budget_failures_have_safe_specific_diagnostics(self):
        pid = json.loads(self.create_project('Search limits')[1])['id']
        artifacts = Artifacts(self.root / 'node.json'); ws = artifacts.workspace(pid)
        artifacts.save(dict(project_id=pid, artifact_id=str(uuid4()), base_head=ws.git.head(),
                            title='Kamera', body='kamera', new=True), str(uuid4()))
        query = dict(project_id=pid, query='kamera', filters={}, limit=20,
                     snippet_chars=320, cursor=None, expected_head=ws.git.head())
        cases = [('MAX_ITEMS', 0, 'items'), ('MAX_TOTAL_BYTES', 0, 'bytes'),
                 ('time', SimpleNamespace(monotonic=Mock(side_effect=[0, 31])), 'time')]
        for setting, value, reason in cases:
            with self.subTest(reason=reason), patch('spikes.project_search.' + setting, value):
                code, error = self.post('/v1/projects/search', query)
            self.assertEqual(code, 422, error)
            self.assertEqual(error['code'], 'project_search_' + reason + '_limit')
            self.assertNotIn(str(self.root), str(error))
            self.assertNotIn('Ověřte dotaz', error['error'])

    def test_search_open_private_filter_and_membership(self):
        pid = json.loads(self.create_project('Search web')[1])['id']
        artifacts = Artifacts(self.root / 'node.json'); ws = artifacts.workspace(pid)
        for title, privacy in [('Viditelný', 'project')]:
            artifacts.save(dict(project_id=pid, artifact_id=str(uuid4()), base_head=ws.git.head(),
                title=title, body='Žluťoučký needle', new=True), str(uuid4()), privacy=privacy)
        query = dict(project_id=pid, query='NEEDLE', filters={'fields': ['body']}, limit=20,
                     snippet_chars=320, cursor=None, expected_head=ws.git.head())
        code, result = self.post('/v1/projects/search', query)
        self.assertEqual(code, 200, result); self.assertEqual(result['total'], 1)
        self.assertNotIn('Skrytý', repr(result))
        row = result['results'][0]
        code, opened = self.post('/v1/projects/search/open', dict(project_id=pid, proof=row['proof'],
                                                                  field=row['field'], location=row['location']))
        self.assertEqual(code, 200, opened); self.assertIn('needle', opened['text'])
        self.assertEqual(opened['source'], row['source'])
        self.assertEqual(self.post('/v1/projects/search', dict(query, boundary='same-node'))[0], 400)
        _, state = self.post('/v1/administration', dict(action='list'))
        _, state = self.post('/v1/administration', dict(action='create-user', expected_commit=state['commit_id'],
                                                     name='Reader', node_role='member'))
        key = state['access_key']
        self.assertEqual(self.post('/v1/projects/search', query, key)[0], 403)
        self.assertEqual(self.post('/v1/projects/search/open', dict(project_id=pid, proof=row['proof'],
                                      field=row['field'], location=row['location']), key)[0], 403)
        code, error = self.post('/v1/projects/search', dict(query, expected_head='0' * 40))
        self.assertEqual(code, 409, error)
