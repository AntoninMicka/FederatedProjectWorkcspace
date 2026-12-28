# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import http.client
import io
import os
import json
from pathlib import Path
import secrets
import ssl
import subprocess
import tempfile
import threading
import tarfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import uuid4

from spikes.web_server import make_server, secret, validate_hostname, WEB_HTML, WEB_CSS, WEB_JS
from spikes.desktop_ui import HTML as SHARED_HTML, CSS as SHARED_CSS, JS as SHARED_JS
from spikes.projects import Projects
from spikes.artifacts import Artifacts, main_todo_id
from tests import test_projects
from tests.fixtures import markdown, metadata, ENTITY
from spikes.source_import import Sources, request_from_bytes
from spikes.configuration import parse_node, read_config
from spikes.chat_threads import ChatThreads
from spikes.project_creation import ProjectCreation
from tests.test_notebooklm_import import valid_members


from tests.fixtures import short_owner_wait
setUpModule, tearDownModule = short_owner_wait()


class WebTests(unittest.TestCase):
    def test_account_revoked_between_authentication_and_admission_cannot_dispatch(self):
        from spikes.web_server import WebHandler
        _, raw, _ = self.request(path='/v1/administration',body='{"action":"list"}')
        state=json.loads(raw)
        code, raw, _ = self.request(path='/v1/administration',body=json.dumps({
            'action':'create-user','expected_commit':state['commit_id'],
            'name':'Revoked','node_role':'node-admin'}))
        self.assertEqual(code,200,raw);state=json.loads(raw)
        user,key=state['users'][0],state['access_key']
        original=WebHandler.authorized
        def revoke_after_auth(handler, auth):
            allowed=original(handler,auth)
            if allowed and handler.actor.get('id')==user['id']:
                self.server.administration.request(
                    {'id':None,'node_role':'federation-admin','memberships':{}},
                    {'action':'update-user','expected_commit':state['commit_id'],
                     'user_id':user['id'],'active':False,'node_role':'member','memberships':{}})
            return allowed
        with patch.object(WebHandler,'authorized',revoke_after_auth):
            code, raw, _ = self.request(path='/v1/administration',body='{"action":"list"}',
                headers={'Authorization':'Bearer '+key})
        self.assertEqual(code,401,raw)

    def test_account_authentication_shares_registry_reader_on_other_routes(self):
        code, raw, _ = self.request(path='/v1/administration',body='{"action":"list"}')
        self.assertEqual(code,200,raw);state=json.loads(raw)
        code, raw, _ = self.request(path='/v1/administration',body=json.dumps({
            'action':'create-user','expected_commit':state['commit_id'],
            'name':'Reader','node_role':'member'}))
        self.assertEqual(code,200,raw);key=json.loads(raw)['access_key']
        with self.server.administration.read_locked():
            code, raw, _ = self.request(path='/v1/session',body='{}',
                headers={'Authorization':'Bearer '+key})
            self.assertEqual(code,200,raw)
            self.assertEqual(json.loads(raw)['node_role'],'member')

    def test_slow_content_receive_does_not_own_ui_application_or_presenter(self):
        import time
        from spikes.web_server import WebHandler
        # Keep the real TLS server, admission, authentication and UI handlers.
        # Only the expensive peer protocol body is gated deterministically.
        for slow_path, duration in (('/v1/federation/content-sync', .5),
                                    ('/v1/chat/test', 1.2)):
            with self.subTest(slow_path=slow_path):
                entered, release = threading.Event(), threading.Event()
                results = []
                # Peer protocols enter directly in _do_POST; JSON services
                # acquire their owner after body validation, before dispatch.
                entry = '_do_POST' if slow_path.endswith('content-sync') else 'dispatch'
                original = getattr(WebHandler, entry)

                def gated(handler, *args):
                    if handler.path != slow_path:
                        return original(handler, *args)
                    entered.set()
                    if not release.wait(5):
                        return handler.reply(504, {'error': 'test timeout'})
                    time.sleep(duration)
                    return handler.reply(200, {'done': True})

                with patch.object(WebHandler, entry, gated):
                    worker = threading.Thread(target=lambda: results.append(
                        self.request(path=slow_path)))
                    worker.start()
                    try:
                        self.assertTrue(entered.wait(2))
                        for method, path, body in (
                                ('GET', '/', ''),
                                ('POST', '/v1/projects', '{}'),
                                ('POST', '/v1/presentation/public', '{}'),
                                ('POST', '/v1/presentation/control', '{"action":"blackout"}'),
                                ('POST', '/v1/node-telemetry/status', '{}'),
                                ('POST', '/v1/administration', '{"action":"list"}'),
                                ('POST', '/v1/diagnostics/status', '{}')):
                            code, raw, _ = self.request(method=method, path=path, body=body)
                            self.assertEqual(code, 200, (path, raw))
                            self.assertTrue(worker.is_alive())
                        if slow_path.endswith('content-sync'):
                            code, raw, _ = self.request(path='/v1/counter',
                                                       body='{"action":"increment"}')
                            self.assertEqual(code, 200, raw)
                            self.assertEqual(json.loads(raw)['value'], 1)
                        code, raw, _ = self.request(path=slow_path)
                        self.assertEqual(code, 503, raw)
                        diagnostic = self.server.http_diagnostics()
                        owner = next(row for row in diagnostic['requests']
                                     if row['operation'] == slow_path)
                        self.assertEqual(owner['stage'], 'processing')
                        self.assertLessEqual(diagnostic['active_workers'], diagnostic['worker_limit'])
                    finally:
                        release.set()
                        worker.join(5)
                    self.assertFalse(worker.is_alive())
                    self.assertEqual(results[0][0], 200, results)

    def test_catalog_and_presenter_authentication_is_readonly(self):
        self.assertEqual(self.create_project('Concurrent catalog')[0], 200)
        code, raw, _ = self.request(path='/v1/administration', body='{"action":"list"}')
        self.assertEqual(code, 200, raw)
        state = json.loads(raw)
        code, raw, _ = self.request(path='/v1/administration', body=json.dumps({
            'action': 'create-user', 'expected_commit': state['commit_id'],
            'name': 'Catalog reader', 'node_role': 'member'}))
        self.assertEqual(code, 200, raw)
        key = json.loads(raw)['access_key']
        self.server.application_lane.acquire()
        try:
            with patch.object(self.server.administration, 'authenticate',
                              side_effect=AssertionError('mutable authentication')):
                for path in ('/v1/projects', '/v1/presentation/public'):
                    code, raw, _ = self.request(path=path, headers={'Authorization': 'Bearer ' + key})
                    self.assertEqual(code, 200, raw)
                    if path == '/v1/projects':
                        self.assertEqual(json.loads(raw)['projects'], [])
                    self.assertEqual(self.request(path=path, headers={
                        'Authorization': 'Bearer invalid'})[0], 401)
        finally:
            self.server.application_lane.release()

    def test_full_tls_pool_returns_readable_503_before_dispatch(self):
        from unittest.mock import patch
        from spikes.web_server import WebHandler
        # Reserve every admission slot; no additional handler may be created.
        for _ in range(self.server.worker_limit):
            self.assertTrue(self.server._worker_slots.acquire(blocking=False))
        try:
            with patch.object(WebHandler, '_do_GET', side_effect=AssertionError('dispatch')):
                code, body, _ = self.request(method='GET', path='/', body='')
            self.assertEqual(code, 503)
            self.assertEqual(json.loads(body), {'error': 'server busy', 'code': 'server_busy'})
            self.assertEqual(self.server.http_diagnostics()['admission_rejections'], 1)
        finally:
            for _ in range(self.server.worker_limit):
                self.server._worker_slots.release()
        self.assertEqual(self.request(method='GET', path='/', body='')[0], 200)

    def test_busy_web_lane_rejects_without_queuing_or_dispatch(self):
        from unittest.mock import patch
        from spikes.web_server import WebHandler
        import time
        self.server.node_preferences_lane.acquire()
        try:
            started = time.monotonic()
            with patch.object(WebHandler, 'dispatch', side_effect=AssertionError('dispatch')):
                code, body, _ = self.request(path='/v1/counter')
            self.assertEqual(code, 503, body)
            self.assertLess(time.monotonic() - started, 1.5)
        finally:
            self.server.node_preferences_lane.release()

    def test_ui_assets_have_reserved_capacity_beside_four_busy_post_workers(self):
        from unittest.mock import patch
        from spikes.web_server import WebHandler
        release = threading.Event()
        entered = threading.Barrier(5)
        replies = []

        original_post = WebHandler.dispatch

        def block(handler, request):
            if handler.path == '/v1/diagnostics/status':
                return original_post(handler, request)
            entered.wait(timeout=5)
            if not release.wait(10):
                return handler.reply(504, {'error': 'test timeout'})
            return handler.reply(200, {'done': True})

        routes = ['/v1/counter', '/v1/node-telemetry/status',
                  '/v1/chat/availability', '/v1/roadmap-refinement/list']
        with patch.object(WebHandler, 'dispatch', block):
            clients = [threading.Thread(target=lambda route=route:
                       replies.append(self.request(path=route))) for route in routes]
            for client in clients:
                client.start()
            try:
                entered.wait(timeout=5)
                code, body, _ = self.request(path='/v1/diagnostics/status')
                self.assertEqual(code, 200, body)
                self.assertEqual(json.loads(body)['scope'], 'local-process')
                self.assertTrue(json.loads(body)['http']['ui_capacity_reserved'])
                self.assertTrue(json.loads(body)['http']['lanes_busy']['node_preferences_lane'])
                requests = json.loads(body)['http']['requests']
                self.assertTrue(any(item['kind'] == 'node_preferences_lane'
                                    and item['stage'] == 'processing' for item in requests))
                self.assertTrue(all(item['elapsed_ms'] >= 0 for item in requests))
                # The fifth POST cannot occupy capacity reserved for the UI.
                code, _, _ = self.request(path='/v1/projects')
                self.assertEqual(code, 503)
                code, body, _ = self.request(method='GET', path='/', body='')
                self.assertEqual(code, 200)
                self.assertIn(b'<html', body.lower() if isinstance(body, bytes) else body.lower().encode())
            finally:
                release.set()
                for client in clients:
                    client.join(10)
        self.assertEqual(len(replies), 4)
        self.assertTrue(all(reply[0] == 200 for reply in replies))

    def test_diagnostics_requires_admin_and_uses_readonly_authentication(self):
        from unittest.mock import patch
        self.assertEqual(self.create_project('Diagnostic access')[0], 200)
        code, raw, _ = self.request(path='/v1/administration', body='{"action":"list"}')
        self.assertEqual(code, 200)
        for role in ('member', 'node-admin'):
            state = json.loads(raw)
            code, data, _ = self.request(path='/v1/administration', body=json.dumps({
                'action': 'create-user', 'expected_commit': state['commit_id'],
                'name': 'Diagnostic ' + role, 'node_role': role}))
            self.assertEqual(code, 200, data)
            headers = {'Authorization': 'Bearer ' + json.loads(data)['access_key']}
            with patch.object(self.server.administration, 'authenticate',
                              side_effect=AssertionError('mutable authentication')):
                code, _, _ = self.request(path='/v1/diagnostics/status', headers=headers)
            self.assertEqual(code, 200 if role == 'node-admin' else 403)
            code, raw, _ = self.request(path='/v1/administration', body='{"action":"list"}')
            self.assertEqual(code, 200)

    def test_dns_hostname_validation_is_fail_closed(self):
        self.assertEqual(validate_hostname('Workspace.Cacke.Internal'),
                         'workspace.cacke.internal')
        for hostname in ('workspace', '192.168.100.20', '*.cacke.internal',
                         'bad..cacke.internal'):
            with self.subTest(hostname=hostname), self.assertRaises(ValueError):
                validate_hostname(hostname)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cert, self.key = self.root/'cert.pem', self.root/'key.pem'
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                        '-keyout', str(self.key), '-out', str(self.cert), '-days', '1',
                        '-subj', '/CN=localhost', '-addext', 'subjectAltName=IP:127.0.0.1'],
                       check=True, capture_output=True)
        self.token = secrets.token_urlsafe(32)
        self.token_file = self.root/'token'
        self.token_file.write_text(self.token); self.token_file.chmod(0o600)
        self.server = make_server('127.0.0.1', 0, '192.168.100.0/24', self.cert, self.key,
                                  self.token_file, self.root/'node.json',
                                  hostname='workspace.cacke.internal')
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.addCleanup(self.stop)
        self.authority = f'127.0.0.1:{self.server.server_port}'
        self.dns_authority = f'workspace.cacke.internal:{self.server.server_port}'
        self.context = ssl.create_default_context(cafile=self.cert)

    def test_availability_is_readonly_and_does_not_wait_for_application_lane(self):
        from unittest.mock import patch
        from tests.test_ollama_backend import OllamaBindingTests
        release, entered = threading.Event(), threading.Event()
        def probe(*args, **kwargs):
            entered.set()
            self.assertTrue(release.wait(3))
            return {'model_available': True}
        # Initial bootstrap is a normal serialized operation. Availability must
        # subsequently authenticate without entering the mutable admin path.
        self.assertEqual(200, self.create_project('Availability test')[0])
        code, data, _ = self.request(path='/v1/administration', body='{"action":"list"}')
        self.assertEqual(200, code, data)
        state = json.loads(data)
        code, data, _ = self.request(path='/v1/administration', body=json.dumps({
            'action': 'create-user', 'expected_commit': state['commit_id'],
            'name': 'Availability admin', 'node_role': 'node-admin'}))
        self.assertEqual(200, code, data)
        headers = {'Authorization': 'Bearer ' + json.loads(data)['access_key']}
        with patch('spikes.backend_availability.OllamaAdapter.probe', side_effect=probe) as call:
            self.server.application_lane.acquire()
            try:
                with patch.object(self.server.administration, 'authenticate',
                                  side_effect=AssertionError('mutable authentication')):
                    code, data, _ = self.request(path='/v1/chat/availability',
                        body=json.dumps(OllamaBindingTests().binding()), headers=headers)
                    self.assertEqual(code, 200, data)
                    self.assertIsNone(json.loads(data)['available'])
                    self.assertTrue(entered.wait(1))
                    self.assertEqual(call.call_count, 1)
            finally:
                self.server.application_lane.release()
                release.set()

    def stop(self):
        self.server.shutdown(); self.thread.join(); self.server.server_close()

    def request(self, method='POST', path='/v1/projects', body='{}', headers=None):
        conn = http.client.HTTPSConnection('127.0.0.1', self.server.server_port,
                                          context=self.context, timeout=5)
        h = {'Content-Type': 'application/json', 'Authorization': 'Bearer '+self.token}
        h.update(headers or {})
        conn.request(method, path, body=body if method == 'POST' else None, headers=h)
        result = conn.getresponse()
        code, data, response_headers = result.status, result.read(), dict(result.getheaders())
        conn.close()
        return code, data, response_headers

    @unittest.skipUnless(os.environ.get('M0_DESKTOP_TEST') == '1', 'Requires real Qt/WebEngine')
    def test_real_browser_installs_ide_bridge_and_revokes_session(self):
        from tests.ide_bridge_browser import run
        run(self)

    def test_ide_workspace_connection_and_project_mapping_use_live_account_scope(self):
        code, data, _ = self.create_project('IDE connection scope')
        self.assertEqual(200, code, data); project_id = json.loads(data)['id']
        view = self.server.projects.open(project_id)
        head = Artifacts(self.root/'node.json').save(dict(project_id=project_id,
            artifact_id=main_todo_id(project_id), base_head=view['commit_id'],
            title='Tasks', body='- [ ] [TASK-01] Implement\n', new=True), str(uuid4()))['commit_id']
        def post(path, body, token=None):
            code, data, _ = self.request(path=path, body=json.dumps(body),
                headers={'Authorization': 'Bearer ' + (token or self.token)})
            return code, json.loads(data)
        def admin(body):
            code, value = post('/v1/administration', body); self.assertEqual(200, code, value); return value
        state = admin({'action': 'list'})
        state = admin({'action': 'create-user', 'expected_commit': state['commit_id'],
                       'name': 'IDE owner', 'node_role': 'member'})
        user, key = state['users'][0], state['access_key']
        code, value = post('/v1/ide-bridge/connection/create', {'name': 'Work IDE'}, key)
        self.assertEqual(200, code, value); pairing = value['pairing']; token = pairing['token']
        self.assertNotIn('project_id', pairing)
        status_request = dict(connection_id=pairing['connection_id'], action='status')
        code, status = post('/v1/ide-bridge/connection/exchange', status_request, token)
        self.assertEqual(200, code, status); self.assertEqual([], status['projects'])
        mapping = dict(connection_id=pairing['connection_id'], project_id=project_id, enabled=True,
            expected_head=head, repository='', editor_workspace='', instructions='', expected_mapping=None)
        self.assertEqual(422, post('/v1/ide-bridge/connection/exchange',
            dict(status_request, action='map', mapping=mapping), token)[0])
        state = admin({'action': 'update-user', 'expected_commit': state['commit_id'],
            'user_id': user['id'], 'active': True, 'node_role': 'member', 'memberships': {project_id: 'editor'}})
        code, status = post('/v1/ide-bridge/connection/exchange', status_request, token)
        self.assertEqual(200, code, status); self.assertEqual([project_id], [p['project_id'] for p in status['projects']])
        code, assigned = post('/v1/ide-bridge/connection/exchange', dict(status_request, action='map', mapping=mapping), token)
        self.assertEqual(200, code, assigned)
        for path in ('/v1/projects', '/v1/ide-bridge/connections', '/v1/ide-bridge/exchange', '/v1/ide-bridge/review'):
            self.assertEqual(401, post(path, {}, token)[0])
        proposed = mapping | {'expected_mapping': assigned['session_id'], 'export_documents': True}
        self.assertEqual(422, post('/v1/ide-bridge/connection/exchange',
            dict(status_request, action='map', mapping=proposed), token)[0])
        code, granted = post('/v1/ide-bridge/connection/map', proposed, key)
        self.assertEqual(200, code, granted)
        repository = str(self.server.projects.repository(project_id).root)
        code, bound = post('/v1/ide-bridge/connection/exchange', dict(status_request, action='bind',
            session_id=granted['session_id'], repository=repository, editor_workspace=repository), token)
        self.assertEqual(200, code, bound)
        code, panel = post('/v1/ide-bridge/connection/exchange', dict(status_request, action='panel',
            request={'session_id': granted['session_id']}), token)
        self.assertEqual(200, code, panel); self.assertTrue(panel['documents'])
        message = dict(message_id=str(uuid4()),task_id='TASK-01',kind='completed',body='Verified by editor',
                       revision=panel['revision'],repository_commit=head)
        code, _ = post('/v1/ide-bridge/connection/exchange', dict(status_request,action='exchange',
            request={'session_id':granted['session_id'],'messages':[message]}), token)
        self.assertEqual(200, code)
        code, reviewed = post('/v1/ide-bridge/review', dict(project_id=project_id,session_id=granted['session_id'],
            message_id=message['message_id'],decision='accepted',note='Actual user review',expected_head=head,operation_id=str(uuid4())), key)
        self.assertEqual(200, code, reviewed); head=reviewed['result']['commit_id']
        self.assertEqual(user['id'],reviewed['reviewed_by'])
        code, other = post('/v1/ide-bridge/connection/create', {'name': 'Admin IDE'})
        self.assertEqual(200, code, other)
        self.assertEqual(422, post('/v1/ide-bridge/connection/revoke',
            {'connection_id':other['connection_id']}, key)[0])
        self.assertEqual(422, post('/v1/ide-bridge/connection/renew',
            {'connection_id': other['connection_id'], 'expected_expires_at': other['pairing']['expires_at']}, key)[0])
        from spikes.ide_bridge import IdeBridge
        service = IdeBridge(self.root/'node.json', network=True)
        renewal = '/v1/ide-bridge/connection/renewal'
        for from_ide in [False, True]:
            with service.database() as db:
                row = db.execute('SELECT record FROM connections WHERE id=?', (pairing['connection_id'],)).fetchone()
                record = json.loads(row['record']); record['expires_at'] = 100
                db.execute('UPDATE connections SET record=? WHERE id=?', (json.dumps(record), pairing['connection_id']))
            self.assertEqual(401, post('/v1/ide-bridge/connection/exchange', status_request, token)[0])
            code, lease = post(renewal, status_request, token)
            self.assertEqual(200, code, lease)
            self.assertEqual(lease, {'connection_id': pairing['connection_id'], 'expires_at': 100})
            request = {'connection_id': pairing['connection_id'], 'expected_expires_at': 100}
            route, credential = '/v1/ide-bridge/connection/renew', key
            if from_ide:
                route, credential = renewal, token
                request['action'] = 'renew'
            code, renewed = post(route, request, credential)
            self.assertEqual(200, code, renewed)
            self.assertGreater(renewed['expires_at'], 100)
            self.assertEqual(200, post('/v1/ide-bridge/connection/exchange', status_request, token)[0])
        state = admin({'action': 'update-user', 'expected_commit': state['commit_id'],
            'user_id': user['id'], 'active': False, 'node_role': 'member', 'memberships': {project_id:'editor'}})
        self.assertEqual(401, post('/v1/ide-bridge/connection/exchange', status_request, token)[0])
        self.assertEqual(401, post(renewal, status_request, token)[0])
        self.assertEqual(head, self.server.projects.open(project_id)['commit_id'])

    def test_ide_bridge_scoped_transport_rbac_and_live_revocation(self):
        code, data, _ = self.create_project('IDE bridge')
        self.assertEqual(200, code, data)
        project_id = json.loads(data)['id']
        view = self.server.projects.open(project_id)
        head = Artifacts(self.root/'node.json').save(dict(project_id=project_id,
            artifact_id=main_todo_id(project_id), base_head=view['commit_id'],
            title='Tasks', body='- [ ] [TASK-01] Implement\n', new=True), str(uuid4()))['commit_id']
        def admin(request):
            code, data, _ = self.request(path='/v1/administration', body=json.dumps(request))
            self.assertEqual(200, code, data)
            return json.loads(data)
        state = admin({'action': 'list'})
        state = admin({'action': 'create-user', 'expected_commit': state['commit_id'],
                       'name': 'Bridge editor', 'node_role': 'member'})
        user, user_key = state['users'][0], state['access_key']
        state = admin({'action': 'update-user', 'expected_commit': state['commit_id'],
            'user_id': user['id'], 'active': True, 'node_role': 'member',
            'memberships': {project_id: 'reader'}})
        headers = {'Authorization': 'Bearer ' + user_key}
        create = dict(project_id=project_id, expected_head=head, repository='https://example.invalid/repo.git', instructions='Test')
        self.assertEqual(403, self.request(path='/v1/ide-bridge/create', body=json.dumps(create), headers=headers)[0])
        state = admin({'action': 'update-user', 'expected_commit': state['commit_id'],
            'user_id': user['id'], 'active': True, 'node_role': 'member',
            'memberships': {project_id: 'editor'}})
        code, data, _ = self.request(path='/v1/ide-bridge/create', body=json.dumps(create), headers=headers)
        self.assertEqual(200, code, data)
        pairing = json.loads(data)['pairing']
        scoped = {'Authorization': 'Bearer ' + pairing['token']}
        request = {'session_id': pairing['session_id'], 'messages': []}
        code, data, _ = self.request(path='/v1/ide-bridge/exchange', body=json.dumps(request), headers=scoped)
        self.assertEqual(200, code, data)
        self.assertEqual(project_id, json.loads(data)['snapshot']['project_id'])
        self.assertEqual(401, self.request(path='/v1/projects', headers=scoped)[0])
        self.assertEqual(403, self.request(path='/v1/ide-bridge/exchange', body=json.dumps(request),
            headers=dict(scoped, Origin='https://evil.invalid'))[0])
        state = admin({'action': 'update-user', 'expected_commit': state['commit_id'],
            'user_id': user['id'], 'active': True, 'node_role': 'member',
            'memberships': {project_id: 'reader'}})
        self.assertEqual(401, self.request(path='/v1/ide-bridge/exchange', body=json.dumps(request), headers=scoped)[0])
        self.assertEqual(head, self.server.projects.open(project_id)['commit_id'])

    def test_task_queue_roles_owner_isolation_and_confirmation(self):
        code, data, _ = self.create_project('Task queue')
        self.assertEqual(200, code, data); pid = json.loads(data)['id']
        view = self.server.projects.open(pid)
        head = Artifacts(self.root/'node.json').save(dict(project_id=pid,
            artifact_id=main_todo_id(pid), base_head=view['commit_id'], title='Roadmap',
            body='- [ ] [TASK-A] A\n- [ ] [TASK-B] B\n  - depends_on: TASK-A\n- [ ] [TASK-X] X\n', new=True), str(uuid4()))['commit_id']
        def queue(action, extra=None, headers=None):
            return self.request(path='/v1/task-queue', body=json.dumps(dict(
                project_id=pid, action=action, **(extra or {}))), headers=headers)
        self.assertEqual(200, queue('status')[0])
        extra = dict(task_id='TASK-A', expected_head=head, revision=0)
        code, data, _ = queue('add', extra); self.assertEqual(200, code, data)
        self.assertEqual(['TASK-B'], json.loads(data)['following'])
        def admin(body):
            code, data, _ = self.request(path='/v1/administration', body=json.dumps(body))
            self.assertEqual(200, code, data); return json.loads(data)
        state = admin({'action': 'list'})
        state = admin({'action': 'create-user', 'expected_commit': state['commit_id'],
                       'name': 'Queue user', 'node_role': 'member'})
        user, key = state['users'][0], state['access_key']; headers = {'Authorization': 'Bearer ' + key}
        self.assertEqual(403, queue('status', headers=headers)[0])
        state = admin({'action': 'update-user', 'expected_commit': state['commit_id'],
            'user_id': user['id'], 'active': True, 'node_role': 'member', 'memberships': {pid: 'reader'}})
        code, data, _ = queue('status', headers=headers); self.assertEqual(200, code, data)
        self.assertEqual([], json.loads(data)['task_ids'])
        self.assertEqual(403, queue('add', extra, headers)[0])
        self.assertEqual(403, queue('move', dict(extra, target_index=0), headers)[0])
        self.assertEqual(403, queue('set-flag', dict(extra, flag='held', value=True), headers)[0])
        for action in ('repair-preview','repair','remove-single-preview','remove-single'):
            self.assertEqual(403,queue(action,extra,headers)[0])
        state = admin({'action': 'update-user', 'expected_commit': state['commit_id'],
            'user_id': user['id'], 'active': True, 'node_role': 'member', 'memberships': {pid: 'editor'}})
        self.assertEqual(200, queue('add', extra, headers)[0])
        self.assertEqual(200, queue('add', dict(extra, task_id='TASK-X', revision=1), headers)[0])
        code, data, _ = queue('move', dict(extra, task_id='TASK-X', revision=2, target_index=0), headers)
        self.assertEqual(200, code, data)
        self.assertEqual(['TASK-X', 'TASK-A'], json.loads(data)['task_ids'])
        self.assertEqual(['TASK-A'], json.loads(queue('status')[1])['task_ids'])
        self.assertEqual(422, queue('move', dict(extra, task_id='TASK-X', revision=2, target_index=1), headers)[0])
        self.assertEqual(422, queue('remove', dict(extra, revision=3, preview_sha256='bad'), headers)[0])
        self.assertEqual(head, self.server.projects.repository(pid).head())

        head=Artifacts(self.root/'node.json').save(dict(project_id=pid,artifact_id=main_todo_id(pid),
            base_head=head,title='Roadmap',body='- [ ] [TASK-A] A\n  - depends_on: TASK-X\n- [ ] [TASK-B] B\n  - depends_on: TASK-A\n- [ ] [TASK-X] X\n',new=False),str(uuid4()))['commit_id']
        before=json.loads(queue('status')[1]);self.assertFalse(before['valid'])
        repair=dict(revision=before['revision'],expected_head=head)
        code,data,_=queue('repair-preview',repair);self.assertEqual(200,code,data)
        preview=json.loads(data);self.assertEqual(preview['added_ids'],['TASK-X'])
        code,data,_=queue('repair',dict(repair,preview_sha256=preview['preview_sha256']))
        self.assertEqual(200,code,data);self.assertTrue(json.loads(data)['valid'])
        self.assertEqual(json.loads(data)['task_ids'],['TASK-X','TASK-A'])
        self.assertEqual(json.loads(queue('status',headers=headers)[1])['revision'],3)

        def owner_queue(body, user_headers=headers):
            code, data, _ = self.request(path='/v1/task-queue', body=json.dumps(body), headers=user_headers)
            return code, json.loads(data)
        code, global_view = owner_queue({'action':'owner-status'})
        self.assertEqual(code,200,global_view)
        self.assertEqual([i['id'] for i in global_view['items']],['TASK-X','TASK-A'])
        self.assertTrue(all(i['project_id']==pid for i in global_view['items']))
        self.assertEqual(owner_queue({'action':'owner-status','owner_id':user['id']})[0],422)
        code, moved = owner_queue(dict(action='owner-move',project_id=pid,task_id='TASK-A',
            target_index=1,revision=global_view['revision'],view_revision=global_view['view_revision'],expected_head=head))
        self.assertEqual(code,200,moved)
        self.assertEqual([i['id'] for i in moved['items']],['TASK-X','TASK-A'])
        self.assertEqual(json.loads(queue('status',headers=headers)[1])['task_ids'],['TASK-X','TASK-A'])
        self.assertEqual([i['id'] for i in owner_queue({'action':'owner-status'},None)[1]['items']],['TASK-X','TASK-A'])
        state = admin({'action':'update-user','expected_commit':state['commit_id'],
            'user_id':user['id'],'active':True,'node_role':'member','memberships':{pid:'reader'}})
        code, readonly = owner_queue({'action':'owner-status'})
        self.assertEqual(code,200,readonly)
        self.assertTrue(all(i['read_only'] for i in readonly['items']))
        self.assertEqual(owner_queue(dict(action='owner-move',project_id=pid,task_id='TASK-X',
            target_index=0,revision=readonly['revision'],view_revision=readonly['view_revision'],expected_head=head))[0],403)
        state = admin({'action':'update-user','expected_commit':state['commit_id'],
            'user_id':user['id'],'active':True,'node_role':'member','memberships':{}})
        code, hidden = owner_queue({'action':'owner-status'})
        self.assertEqual(code,200,hidden)
        self.assertEqual(hidden['items'],[])
        self.assertEqual(hidden['projects'],[])

    def test_roadmap_graph_projection_and_revision_pinned_svg_export(self):
        code, data, _ = self.request(path='/v1/roadmap/graph',
                                     body=json.dumps({'format': 'json'}))
        self.assertEqual(200, code)
        projection = json.loads(data)
        self.assertEqual('fpw-roadmap-graph-v1', projection['schema'])
        self.assertIn('DEV-ROADMAP-GRAPH-01',
                      {item['id'] for item in projection['nodes']})
        code, data, _ = self.request(path='/v1/roadmap/graph', body=json.dumps({
            'format': 'svg', 'revision': projection['revision']}))
        self.assertEqual(200, code)
        exported = json.loads(data)
        self.assertEqual(projection['revision'], exported['revision'])
        self.assertIn('<svg ', exported['svg'])
        self.assertIn(projection['revision'], exported['svg'])
        code, data, _ = self.request(path='/v1/roadmap/graph', body=json.dumps({
            'format': 'svg', 'revision': '0' * 64}))
        self.assertEqual(409, code)
        self.assertIn('změnila', json.loads(data)['error'])

    def test_julia_workspace_routes_keep_preview_and_execution_separate(self):
        code, data, _ = self.create_project('Julia workspace routes')
        self.assertEqual(200, code, data); project_id = json.loads(data)['id']

        class Service:
            def __init__(self): self.calls = []
            def definitions(inner, project, head):
                inner.calls.append(('definitions', project, head))
                return {'schema': 'fpw-julia-workspace-v1', 'project_id': project,
                        'project_commit': head, 'definitions': []}
            def prepare(inner, request, *, user_id=None):
                inner.calls.append(('preview', request, user_id))
                return {'operation_id': request['operation_id'], 'state': 'prepared'}
            def execute(inner, request, *, user_id=None):
                inner.calls.append(('execute', request, user_id))
                return {'operation_id': request['operation_id'], 'accepted': True,
                        'state': 'dispatching'}
            def editor_open(inner, project, head, definition_path=None):
                inner.calls.append(('editor-open', project, head, definition_path))
                return {'schema': 'fpw-julia-editor-v1', 'new': definition_path is None}
            def editor_save(inner, request, *, user_id=None):
                inner.calls.append(('editor-save', request, user_id))
                return {'schema': 'fpw-julia-editor-result-v1',
                        'project_id': request['project_id']}
            def editor_delete_preview(inner, project, head, definition_path):
                inner.calls.append(('editor-delete-preview', project, head,
                                    definition_path))
                return {'schema': 'fpw-julia-editor-delete-preview-v1',
                        'preview_sha256': 'd' * 64}
            def editor_delete(inner, request, *, user_id=None):
                inner.calls.append(('editor-delete', request, user_id))
                return {'schema': 'fpw-julia-editor-delete-result-v1',
                        'project_id': request['project_id']}

        service = Service(); self.server.julia_workspace = service
        head = Projects(self.root/'node.json').open(project_id)['commit_id']
        code, data, _ = self.request(path='/v1/julia/definitions', body=json.dumps({
            'project_id': project_id, 'expected_head': head}))
        self.assertEqual(200, code, data)
        operation_id = str(uuid4())
        preview = {'operation_id': operation_id, 'project_id': project_id,
            'expected_head': head, 'definition_path': 'artifacts/a/computation.json',
            'parameters': {}}
        code, data, _ = self.request(path='/v1/julia/preview', body=json.dumps(preview))
        self.assertEqual(200, code, data)
        code, data, _ = self.request(path='/v1/julia/execute', body=json.dumps({
            'operation_id': operation_id, 'project_id': project_id,
            'approval_digest': 'a' * 64}))
        self.assertEqual(200, code, data)
        code, data, _ = self.request(path='/v1/julia/editor/open', body=json.dumps({
            'project_id': project_id, 'expected_head': head}))
        self.assertEqual(200, code, data)
        code, data, _ = self.request(path='/v1/julia/editor/save', body=json.dumps({
            'operation_id': operation_id, 'project_id': project_id, 'privacy': 'project'}))
        self.assertEqual(200, code, data)
        code, data, _ = self.request(path='/v1/julia/editor/delete/preview',
            body=json.dumps({'project_id': project_id, 'expected_head': head,
                             'definition_path': 'artifacts/a/computation.json'}))
        self.assertEqual(200, code, data)
        code, data, _ = self.request(path='/v1/julia/editor/delete/confirm',
            body=json.dumps({'operation_id': operation_id, 'project_id': project_id,
                'base_head': head, 'definition_path': 'artifacts/a/computation.json',
                'preview_sha256': 'd' * 64}))
        self.assertEqual(200, code, data)
        self.assertEqual(['definitions', 'preview', 'execute', 'editor-open', 'editor-save',
                          'editor-delete-preview', 'editor-delete'],
                         [item[0] for item in service.calls])

    def test_roadmap_refinement_routes_separate_read_and_decision_actions(self):
        code, data, _ = self.create_project('Roadmap review routes')
        self.assertEqual(200, code, data); project_id = json.loads(data)['id']
        proposal_id = str(uuid4()); calls = []
        class Service:
            def __init__(inner, node, selected):
                self.assertEqual(project_id, selected)
            def review_list(inner):
                calls.append(('list',))
                return [{'proposal_id': proposal_id, 'state': 'pending'}]
            def review_detail(inner, selected):
                calls.append(('detail', selected)); return {'row': {}, 'context': {}}
            def decide(inner, selected, decision):
                calls.append(('decide', selected, decision)); return {'proposal_id': selected}
            def decide_many(inner, selected, decision):
                calls.append(('many', selected, decision)); return {'updated': len(selected)}
            def reconciliation_preview(inner, proposal_ids=None):
                calls.append(('preview', proposal_ids)); return {'preview_sha256': 'b' * 64,
                    'proposal_ids': [proposal_id], 'blockers': []}
            def apply(inner, operation_id, preview_sha256, proposal_ids=None):
                calls.append(('apply', operation_id, preview_sha256, proposal_ids)); return {
                    'operation_id': operation_id, 'receipt': {'commit_id': 'a' * 40},
                    'applied_proposals': [proposal_id]}
        operation_id = str(uuid4())
        with patch('spikes.roadmap_refinement.RoadmapRefinement', Service):
            for path, body in (
                ('/v1/roadmap-refinement/list', {'project_id': project_id}),
                ('/v1/roadmap-refinement/detail', {'project_id': project_id,
                                                   'proposal_id': proposal_id}),
                ('/v1/roadmap-refinement/decide', {'project_id': project_id,
                    'proposal_id': proposal_id, 'decision': 'accept'}),
                ('/v1/roadmap-refinement/decide-all', {'project_id': project_id,
                    'proposal_ids': [proposal_id], 'decision': 'reset'}),
                ('/v1/roadmap-refinement/reconcile/preview', {'project_id': project_id,
                    'proposal_ids': [proposal_id]}),
                ('/v1/roadmap-refinement/apply', {'project_id': project_id,
                    'operation_id': operation_id, 'preview_sha256': 'b' * 64,
                    'proposal_ids': [proposal_id]})):
                code, data, _ = self.request(path=path, body=json.dumps(body))
                self.assertEqual(200, code, data)
            def admin(body):
                code, value, _ = self.request(path='/v1/administration',
                    body=json.dumps(body)); self.assertEqual(200, code, value); return json.loads(value)
            state = admin({'action': 'list'})
            state = admin({'action': 'create-user', 'expected_commit': state['commit_id'],
                           'name': 'Roadmap reader', 'node_role': 'member'})
            user, key = state['users'][0], state['access_key']
            state = admin({'action': 'update-user', 'expected_commit': state['commit_id'],
                'user_id': user['id'], 'active': True, 'node_role': 'member',
                'memberships': {project_id: 'reader'}})
            headers = {'Authorization': 'Bearer ' + key}
            self.assertEqual(200, self.request(path='/v1/roadmap-refinement/list',
                body=json.dumps({'project_id': project_id}), headers=headers)[0])
            self.assertEqual(200, self.request(
                path='/v1/roadmap-refinement/reconcile/preview',
                body=json.dumps({'project_id': project_id}), headers=headers)[0])
            self.assertEqual(403, self.request(path='/v1/roadmap-refinement/decide',
                body=json.dumps({'project_id': project_id, 'proposal_id': proposal_id,
                                 'decision': 'accept'}), headers=headers)[0])
            self.assertEqual(403, self.request(path='/v1/roadmap-refinement/apply',
                body=json.dumps({'project_id': project_id,
                                 'operation_id': str(uuid4()),
                                 'preview_sha256': 'b' * 64}), headers=headers)[0])
        self.assertEqual([('list',), ('detail', proposal_id),
                          ('decide', proposal_id, 'accept'),
                          ('many', [proposal_id], 'reset'),
                          ('preview', [proposal_id]),
                          ('apply', operation_id, 'b' * 64, [proposal_id]),
                          ('list',), ('preview', None)], calls)
    def test_document_pattern_catalog_and_validation_are_read_only(self):
        code, data, _ = self.request(path='/v1/document-patterns', body=json.dumps({
            'action': 'catalog'}))
        self.assertEqual(200, code, data)
        catalog = json.loads(data)
        self.assertEqual('fpw-document-pattern-catalog-v1', catalog['schema'])
        self.assertEqual({'markdown', 'task-plan', 'presentation', 'julia'},
                         {item['id'] for item in catalog['adapters']})
        self.assertTrue(catalog['coverage'])
        self.assertTrue(all(item['format_help']
                            for item in catalog['adapters']))
        self.assertTrue(all(item['format_examples']
                            for item in catalog['adapters']))
        self.assertTrue(all(item['example'] for item in catalog['patterns']))
        code, data, _ = self.request(path='/v1/document-patterns', body=json.dumps({
            'action': 'validate', 'adapter_id': 'julia',
            'format': 'application/json', 'content': '{broken'}))
        self.assertEqual(422, code, data)
        self.assertIn('JSON', json.loads(data)['error'])
        code, _, _ = self.request(path='/v1/document-patterns', body=json.dumps({
            'action': 'save', 'adapter_id': 'markdown',
            'format': 'text/markdown', 'content': '# forbidden'}))
        self.assertEqual(400, code)

    def create_planned_project(self):
        _, data, _ = self.create_project('Plánovaný projekt'); project = json.loads(data)['id']
        artifacts = Artifacts(self.root/'node.json'); head = Projects(self.root/'node.json').open(project)['commit_id']
        head = artifacts.save(dict(project_id=project, artifact_id=main_todo_id(project),
            base_head=head, title='Hlavní TODO', body='''# TODO
- [x] [CORE-01] Základ
- [ ] [UI-01] Rozhraní
  - závisí na: CORE-01
- [ ] [DOC-01] Návod
  - souvisí s: UI-01
''', new=True), str(uuid4()))['commit_id']
        for title, body in [('Rozhraní', '- [ ] [UI-01]\n- [ ] [DOC-01]\n'),
                            ('Jádro', '- [x] [CORE-01]\n')]:
            head = artifacts.save(dict(project_id=project, artifact_id=str(uuid4()),
                base_head=head, title=title, body=body, new=True,
                metadata={'tags':['plan-subgraph']}), str(uuid4()))['commit_id']
        return project

    def create_profiled_roadmap_project(self):
        _, data, _ = self.create_project('Milníková roadmapa'); project = json.loads(data)['id']
        artifacts = Artifacts(self.root/'node.json'); head = Projects(self.root/'node.json').open(project)['commit_id']
        artifacts.save(dict(project_id=project, artifact_id=main_todo_id(project),
            base_head=head, title='Hlavní TODO', body='''<!-- fpw-plan-profile: software-development/v1 -->
# TODO
- [ ] [MILESTONE-01] Import
  - type: milestone
  - Importovat původní projektové podklady.
  - [x] [BATCH-01] Načíst roadmapu
    - type: batch
    - Načíst hlavní i doplňkové soubory.
    - [ ] [TASK-01] Ověřit soubor
      - type: task
      - Zachovat původní bajty.
      - [x] Import zachová původní bajty.
      - [ ] Náhled nevykreslí aktivní HTML.
- [ ] [MILESTONE-02] Zobrazení
  - type: milestone
  - Zobrazit materializovaný plán.
  - [ ] [BATCH-02] Vykreslit roadmapu
    - type: batch
    - Navázat na import z prvního milníku.
    - depends_on: BATCH-01
''', new=True), str(uuid4()))
        return project

    def test_project_open_projects_canonical_task_plan_and_two_subgraphs(self):
        project = self.create_planned_project()
        code, data, _ = self.request(path='/v1/projects/open', body=json.dumps({'project_id':project}))
        self.assertEqual(200, code); plan = json.loads(data)['plan']
        self.assertEqual('ready', plan['status']); self.assertEqual(3, len(plan['nodes']))
        self.assertEqual(['CORE-01', 'UI-01'], plan['critical_path'])
        self.assertEqual(2, len(plan['subgraphs'])); self.assertIn('<svg ', plan['svg'])

    def test_task_plan_draft_validation_route_is_read_only(self):
        project = self.create_planned_project()
        before = Projects(self.root/'node.json').open(project)['commit_id']
        body = '''# TODO
- [x] [CORE-01] Základ
- [ ] [UI-01] Upravené rozhraní
  - depends_on: CORE-01
- [ ] [DOC-01] Návod
  - relates_to: UI-01
'''
        code, data, _ = self.request(path='/v1/artifacts/editor/validate-plan',
            body=json.dumps({'project_id': project, 'artifact_id': main_todo_id(project),
                             'expected_head': before, 'body': body}))
        self.assertEqual(200, code, data)
        self.assertTrue(json.loads(data)['valid'])
        self.assertEqual(before, Projects(self.root/'node.json').open(project)['commit_id'])

    def create_project(self, title, operation_id=None, headers=None):
        operation_id = operation_id or str(uuid4())
        code, data, _ = self.request(path='/v1/projects/create/preview', headers=headers,
            body=json.dumps({'title': title, 'operation_id': operation_id,
                             'location_capability': None, 'remember_parent': False}))
        if code != 200:
            return code, data, {}
        return self.request(path='/v1/projects/create/confirm', headers=headers,
                            body=json.dumps({'plan': json.loads(data)}))

    def test_telemetry_uses_separate_lane_and_authority_is_request_local(self):
        self.server.application_lane.acquire()
        try:
            code, data, _ = self.request(path='/v1/node-telemetry/status',
                                         body=json.dumps({'group': 'activity'}))
        finally:
            self.server.application_lane.release()
        self.assertEqual(200, code, data)
        self.assertEqual('activity', json.loads(data)['system']['group'])
        self.assertFalse(hasattr(self.server, 'authority'))

    def test_roadmap_review_reads_use_separate_lane(self):
        self.server.application_lane.acquire()
        try:
            code, data, _ = self.request(path='/v1/roadmap-refinement/list',
                body=json.dumps({'project_id': str(uuid4())}))
        finally:
            self.server.application_lane.release()
        self.assertEqual(200, code, data)
        self.assertEqual([], json.loads(data)['rows'])

    def test_admin_project_removal_routes_require_preview_and_restore_from_trash(self):
        code, data, _ = self.create_project('Disposable project')
        self.assertEqual(code, 200, data)
        created = json.loads(data)
        code, data, _ = self.request(path='/v1/projects/delete/preview', body=json.dumps({
            'project_id': created['id'], 'mode': 'trash'}))
        self.assertEqual(code, 200, data)
        preview = json.loads(data)
        self.assertEqual(preview['blockers'], [])
        operation = str(uuid4())
        code, data, _ = self.request(path='/v1/projects/delete/confirm', body=json.dumps({
            'preview': preview, 'operation_id': operation}))
        self.assertEqual(code, 200, data)
        self.assertTrue(json.loads(data)['unregistered'])
        code, data, _ = self.request(path='/v1/projects', body=json.dumps({'details': True}))
        self.assertEqual(json.loads(data)['projects'], [])
        code, data, _ = self.request(path='/v1/projects/delete/trash', body='{}')
        self.assertEqual(code, 200, data)
        self.assertEqual(json.loads(data)['projects'][0]['operation_id'], operation)
        code, data, _ = self.request(path='/v1/projects/delete/restore/preview',
            body=json.dumps({'operation_id': operation}))
        self.assertEqual(code, 200, data)
        restore_preview = json.loads(data)
        code, data, _ = self.request(path='/v1/projects/delete/restore/confirm', body=json.dumps({
            'preview': restore_preview, 'operation_id': str(uuid4())}))
        self.assertEqual(code, 200, data)
        self.assertTrue(json.loads(data)['restored'])
        code, data, _ = self.request(path='/v1/projects', body=json.dumps({'details': True}))
        self.assertEqual(json.loads(data)['projects'][0]['id'], created['id'])

    def test_project_repair_capability_is_not_exposed_by_network_handler(self):
        project_id = str(uuid4())
        for suffix, body in (
                ('check', {'project_id': project_id}),
                ('preview', {'project_id': project_id}),
                ('confirm', {'plan': {}}),
                ('receipt', {'project_id': project_id, 'operation_id': str(uuid4())})):
            code, data, _ = self.request(path='/v1/projects/repair/' + suffix,
                                         body=json.dumps(body))
            self.assertEqual(code, 404, data)
        self.assertFalse(hasattr(self.server, 'project_repair_actions'))

    def notebook_archive(self):
        path = self.root / 'notebooklm.tgz'
        with tarfile.open(path, 'w:gz') as bundle:
            for member_name, raw in valid_members().items():
                info = tarfile.TarInfo(member_name); info.size = len(raw); info.mode = 0o600
                bundle.addfile(info, io.BytesIO(raw))
        return path

    def test_https_auth_origin_host_routes_and_no_token_bootstrap(self):
        self.assertEqual(self.request()[0], 200)
        for headers, code in [({'Authorization':''},401), ({'Authorization':'Bearer bad'},401),
                              ({'Origin':'https://evil.invalid'},403), ({'Host':'evil.invalid'},403),
                              ({'Sec-Fetch-Site':'cross-site'},403)]:
            self.assertEqual(self.request(headers=headers)[0], code)
        self.assertEqual(self.request(headers={'Origin':'https://'+self.authority})[0],200)
        self.assertEqual(self.request(headers={'Host':self.dns_authority,
            'Origin':'https://'+self.dns_authority})[0], 200)
        self.assertEqual(self.request(headers={'Host':self.dns_authority,
            'Origin':'https://'+self.authority})[0], 403)
        self.assertEqual(self.request('GET', '/', headers={'Host':self.dns_authority})[0], 200)
        self.assertEqual(self.request(path='/v1/projects/create/preview', body='{}')[0], 422)
        code, data, _ = self.create_project('Nový projekt')
        self.assertEqual(code, 200)
        created = json.loads(data)
        code, catalog, _ = self.request(body='{"details":true}')
        self.assertEqual(code, 200)
        self.assertIn(created['id'], [p['id'] for p in json.loads(catalog)['projects']])
        self.assertEqual(self.request(path='/v1/projects/open', body=json.dumps({'project_id':created['id']}))[0], 200)
        code, data, _ = self.request(path='/v1/workflows/status',
            body=json.dumps({'project_id': created['id']}))
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(data), {'workflows': []})
        code, data, _ = self.request(path='/v1/autonomy/status',
            body=json.dumps({'project_id': created['id']}))
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(data)['workflows'], [])
        local_plan = {'schema_version': 1, 'workflow_id': str(uuid4()),
            'project_id': created['id'],
            'expected_head': self.server.projects.workspace(
                created['id'], blocking=False).git.head(),
            'mode': 'manual', 'privacy': 'local-only',
            'budget': {'max_steps': 1, 'max_cost_units': 1,
                       'max_seconds': 60},
            'steps': [{'step_id': str(uuid4()),
                'action': {'id': 'analysis.read-only', 'version': '1.0'},
                'privacy': 'local-only', 'cost_units': 1, 'depends_on': [],
                'input': {'selection_sha256': '1' * 64}}]}
        self.server.autonomy_service.prepare(local_plan)
        code, data, _ = self.request(path='/v1/autonomy/status',
            body=json.dumps({'project_id': created['id']}))
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(data)['workflows'], [])
        code, data, _ = self.request(path='/v1/autonomy/prepare',
                                     body=json.dumps(local_plan))
        self.assertEqual(code, 422)
        self.assertIn('local-only', json.loads(data)['error'])
        for path in ('/', '/app.js', '/app.css'):
            code, data, headers = self.request('GET',path)
            self.assertEqual(code,200)
            self.assertNotIn(self.token.encode(),data)
            self.assertEqual(headers['Cache-Control'],'no-store')
        self.assertEqual(self.request('GET','/../node.json')[0],404)
        self.assertNotIn('localStorage', WEB_JS)
        self.assertFalse(WEB_JS.endswith('loadProjects();\n'))
        self.assertEqual(WEB_HTML, SHARED_HTML)
        self.assertEqual(WEB_CSS, SHARED_CSS)
        self.assertTrue(WEB_JS.endswith(SHARED_JS))
        self.assertIn("document.body.dataset.runtime='server'", WEB_JS)
        self.assertIn('window.workspaceAutoStart=false', WEB_JS)
        self.assertIn('id="settings-users-tab"', WEB_HTML)
        self.assertIn('id="settings-cms-tab"', WEB_HTML)
        self.assertIn('id="settings-profile-tab" type="button" role="tab" aria-selected="false" aria-controls="settings-profile-panel" tabindex="-1" hidden', WEB_HTML)
        self.assertIn('data-settings-item="settings-profile-tab" hidden', WEB_HTML)
        self.assertNotIn("querySelector('#settings-profile-tab').hidden=false", WEB_JS)
        self.assertIn('id="presenter-fullscreen" type="button" hidden disabled', WEB_HTML)
        self.assertNotIn("querySelector('#presenter-fullscreen').hidden=false", WEB_JS)
        self.assertIn('id="federation-tab" role="tab" aria-label="Federace"', WEB_HTML)
        self.assertIn('id="federation-tab" role="tab" aria-label="Federace" aria-controls="sidebar-federation" aria-selected="false" tabindex="-1" hidden', WEB_HTML)
        self.assertIn("querySelector('#federation-tab').hidden=!admin", WEB_JS)
        self.assertIn("!['desktop','server'].includes(document.body.dataset.runtime)", WEB_JS)
        self.assertIn("querySelector('#open-federation-network').closest('li').hidden=true", WEB_JS)
        self.assertIn("querySelector('#open-federation-deployment').closest('li').hidden=true", WEB_JS)
        register = WEB_HTML.split('id="sidebar-register-project"', 1)[1].split('</button>', 1)[0]
        self.assertIn('hidden', register)
        self.assertNotIn("getElementById('sidebar-register-project').hidden=false", WEB_JS)
        self.assertIn('id="administration" class="settings-card" hidden', WEB_HTML)
        self.assertNotIn('<dialog id="administration"', WEB_HTML)
        self.assertIn('id="admin-peer-editor"', WEB_HTML)
        self.assertIn('id="admin-user-editor"', WEB_HTML)
        self.assertIn('id="admin-user-confirm-dialog"', WEB_HTML)
        self.assertIn('id="admin-user-add"', WEB_HTML)
        self.assertNotIn('id="admin-user-create"', WEB_HTML)
        self.assertIn('id="admin-peer-add"', WEB_HTML)
        self.assertIn('id="admin-peer-edit" type="button" disabled', WEB_HTML)
        self.assertIn('id="admin-peer-enroll" type="button" hidden disabled', WEB_HTML)
        self.assertIn('id="admin-peer-enroll-form"', WEB_HTML)
        self.assertIn('id="admin-peer-remove" class="danger" type="button" disabled', WEB_HTML)
        self.assertIn('name="sharing_level"', WEB_HTML)
        self.assertIn('id="admin-project-shares"', WEB_HTML)
        self.assertNotIn('id="admin-remote-projects"', WEB_HTML)
        self.assertIn("localExists&&remoteExists?'Sync':localExists?'Push':'Pull'", WEB_JS)
        self.assertIn('id="admin-project-share-dialog"', WEB_HTML)
        self.assertNotIn("insertBefore(document.querySelector('#admin-project-sharing')", WEB_JS)
        self.assertIn("action:'set-project-share'", WEB_JS)
        self.assertIn("'/v1/federation/catalog/reconcile'", WEB_JS)
        self.assertIn("peer.sharing_level==='external'", WEB_JS)
        self.assertIn('.admin-share-matrix thead{display:none}', WEB_CSS)
        self.assertIn('P2P — server ↔ server', WEB_HTML)
        self.assertIn("action:'convert-peer'", WEB_JS)
        self.assertIn("action:'add-peer-relationship'", WEB_JS)
        self.assertIn("'/v1/federation/enroll'", WEB_JS)
        self.assertIn('Dynamická adresa klienta', WEB_JS)
        self.assertIn('id="admin-federation-transition" hidden', WEB_HTML)
        self.assertIn("action:'update-peer'", WEB_JS)
        self.assertIn('id="admin-replication-create"', WEB_HTML)
        self.assertIn('id="admin-replications"', WEB_HTML)
        self.assertIn("fetch('/v1/replications/sync'", WEB_JS)
        self.assertIn('id="project-read-only"', WEB_HTML)
        self.assertIn("activeProject.readOnly", WEB_JS)
        self.assertIn("querySelector('#settings-users-tab').hidden=!admin", WEB_JS)
        self.assertIn("querySelector('[data-settings-item=\"settings-users-tab\"]').hidden=!admin", WEB_JS)
        self.assertIn("querySelector('#settings-cms-tab').hidden=!admin", WEB_JS)
        self.assertIn("querySelector('#settings-access-tab').hidden=!admin", WEB_JS)
        self.assertIn('id="application-access-form"', WEB_HTML)
        self.assertIn("projectRequest('/v1/application-access',{action:'status'})", WEB_JS)
        self.assertIn("querySelector('#settings-federation-tab').hidden=!admin", WEB_JS)
        self.assertIn("querySelector('[data-settings-item=\"settings-federation-tab\"]').hidden=!admin", WEB_JS)
        self.assertIn("querySelector('#backend-metrics-indicator').hidden=!admin", WEB_JS)
        self.assertIn("querySelector('#openai-resource-provider').hidden=!admin", WEB_JS)
        self.assertIn("querySelector('#resource-runtime-policy').hidden=!admin", WEB_JS)
        self.assertIn("querySelector('#model-catalog-import').hidden=!admin", WEB_JS)
        self.assertIn("querySelector('#model-catalog-knowledge').readOnly=!admin", WEB_JS)
        self.assertIn("querySelector('#atlascloud-backend-form').hidden=!admin", WEB_JS)
        self.assertIn("'/v1/node-telemetry/status'", WEB_JS)
        self.assertIn("'/v1/node-telemetry/configure'", WEB_JS)
        self.assertIn("'/v1/node-telemetry/run'", WEB_JS)
        self.assertIn("querySelector('#sidebar-create-project').hidden=!admin", WEB_JS)
        self.assertIn('await loadProjects();await restoreDocumentWindow();if(admin)await loadBackendMetrics()', WEB_JS)
        self.assertIn('id="workflow-tab"', WEB_HTML)
        self.assertIn('Projekt z archivu (NotebookLM notebook)', WEB_HTML)
        self.assertIn('id="notebooklm-selection"', WEB_HTML)
        self.assertIn('id="open-notebooklm-import"', WEB_HTML)
        self.assertIn('<div id="notebooklm-import-view" hidden>', WEB_HTML)
        self.assertIn('id="notebooklm-destination"', WEB_HTML)
        self.assertIn('notebookImportButton.hidden=!admin', WEB_JS)
        self.assertEqual(WEB_HTML.count('id="source-import-form"'), 1)
        self.assertIn('<div id="source-import-view" hidden>', WEB_HTML)
        self.assertIn('id="open-source-import"', WEB_HTML)
        self.assertIn('id="history-view" hidden', WEB_HTML)
        self.assertIn('id="outputs-overview-tab" role="tab"', WEB_HTML)
        self.assertIn('id="outputs-overview-panel" role="tabpanel"', WEB_HTML)
        self.assertIn('id="outputs-overview-list"', WEB_HTML)
        self.assertIn("querySelector('#outputs-overview-tab').hidden=false", WEB_JS)
        self.assertIn("if(tab.id==='presentations-tab'&&activeProject){const project=activeProject;await openOutputsOverview();", WEB_JS)
        self.assertIn("projectRequest('/v1/outputs/definitions'", WEB_JS)
        self.assertNotIn("querySelector('#presentations-tab').hidden=true", WEB_JS)
        self.assertIn("projectRequest('/v1/artifacts/history/list'", WEB_JS)
        self.assertIn("projectRequest('/v1/artifacts/history/compare'", WEB_JS)
        self.assertIn('id="artifact-editor-view" hidden', WEB_HTML)
        self.assertIn('id="new-document"', WEB_HTML)
        self.assertIn("projectRequest('/v1/artifacts/editor/save',{operation_id:artifactEditorAttempt.operation_id,document:artifactEditorAttempt.document}", WEB_JS)
        self.assertIn('new:Boolean(artifactEditorItem.new)', WEB_JS)
        self.assertIn('function openMainTodoEditor()', WEB_JS)
        self.assertIn("window.addEventListener('beforeunload'", WEB_JS)
        self.assertIn('id="project-create-preview"', WEB_HTML)
        self.assertIn("projectRequest('/v1/projects/create/preview'", WEB_JS)
        self.assertIn("projectRequest('/v1/projects/create/confirm'", WEB_JS)
        self.assertNotIn("fetch('/v1/projects/create'", WEB_JS)
        self.assertIn("querySelector('#source-import-local-only').disabled=true", WEB_JS)
        self.assertNotIn('web-source-import', WEB_HTML)
        self.assertIn("projectRequest('/v1/workflows/prepare'", WEB_JS)
        self.assertIn('id="autonomy-queue"', WEB_HTML)
        self.assertIn("autonomyRequest('/v1/autonomy/advance'", WEB_JS)
        self.assertEqual(self.request(path='/v1/backend-metrics/status')[0], 200)
        self.assertEqual(self.request(path='/v1/user-profile', body='{"action":"load"}')[0], 503)

    def test_application_access_requires_preview_and_persists_node_local_policy(self):
        code, data, _ = self.request(path='/v1/application-access',
                                     body=json.dumps({'action': 'status'}))
        self.assertEqual(200, code, data)
        status = json.loads(data)
        self.assertEqual({'mode': 'private-network', 'allowed': []}, status['settings'])
        self.assertEqual('192.168.100.0/24', status['private_network'])
        self.assertEqual('127.0.0.1', status['client_address'])

        settings = {'mode': 'allowlist', 'allowed': ['203.0.113.10', '10.20.0.0/16']}
        code, data, _ = self.request(path='/v1/application-access', body=json.dumps({
            'action': 'preview', 'settings': settings}))
        self.assertEqual(200, code, data)
        plan = json.loads(data)['plan']
        self.assertTrue(plan['current_client_allowed'])  # loopback is never locked out
        self.assertEqual(settings, plan['settings'])
        code, data, _ = self.request(path='/v1/application-access', body=json.dumps({
            'action': 'confirm', 'plan': plan, 'confirmed_disconnect': False}))
        self.assertEqual(200, code, data)
        self.assertEqual(settings, json.loads(data)['settings'])
        self.assertEqual(settings, self.server.application_access.load())

        code, data, _ = self.request(path='/v1/application-access', body=json.dumps({
            'action': 'preview', 'settings': {'mode': 'allowlist', 'allowed': ['host.local']}}))
        self.assertEqual(422, code)
        self.assertIn('IP', json.loads(data)['error'])

    def test_google_drive_https_configuration_picker_callback_and_privacy(self):
        _, data, _ = self.create_project('Drive HTTPS')
        project = json.loads(data)['id']; view = Projects(self.root/'node.json').open(project)
        code, data, _ = self.request(path='/v1/google-drive/status')
        self.assertEqual(code, 200); self.assertFalse(json.loads(data)['configured'])
        code, data, _ = self.request(path='/v1/google-drive/configure', body=json.dumps({
            'client_id':'client-id-1234567890.apps.googleusercontent.com',
            'client_secret':'client-secret-value'}))
        self.assertEqual(code, 200, data); self.assertNotIn(b'client-secret-value', data)
        authorize = {'project_id':project, 'expected_head':view['commit_id'], 'privacy':'project'}
        code, data, _ = self.request(path='/v1/google-drive/authorize', body=json.dumps(authorize))
        self.assertEqual(code, 200, data); started = json.loads(data)
        parsed = urlsplit(started['authorization_url']); query = parse_qs(parsed.query)
        self.assertEqual(parsed.netloc, 'accounts.google.com')
        self.assertEqual(query['scope'], ['https://www.googleapis.com/auth/drive.file'])
        self.assertEqual(query['redirect_uri'], [
            'https://' + self.authority + '/oauth/google-drive/callback'])
        authorize['privacy'] = 'local-only'
        self.assertEqual(self.request(path='/v1/google-drive/authorize',
                                     body=json.dumps(authorize))[0], 403)
        callback = '/oauth/google-drive/callback?' + urlencode({
            'state':query['state'][0], 'code':'code', 'picked_file_ids':'file-id',
            'iss':'https://accounts.google.com',
            'scope':'https://www.googleapis.com/auth/drive.file'})
        with patch.object(self.server.google_drive_import, 'callback',
                          return_value={'status':'selected'}) as called:
            code, data, headers = self.request('GET', callback)
            self.assertEqual(code, 200); self.assertIn('Vraťte se'.encode(), data)
            self.assertEqual(headers['Referrer-Policy'], 'no-referrer')
            called.assert_called_once()

    def test_output_definitions_preserve_external_pending_operation_as_conflict(self):
        code, data, _ = self.create_project('Pending output definitions')
        self.assertEqual(code, 200, data); pid = json.loads(data)['id']
        workspace = Projects(self.root / 'node.json').workspace(pid)
        head = workspace.git.head(); operation = str(uuid4())
        marker = json.dumps({'kind': 'external-replication', 'operation_id': operation})
        with workspace.journal.connect() as db:
            db.execute('INSERT INTO operations(id,record) VALUES (?,?)', (operation, marker))
        code, data, _ = self.request(path='/v1/outputs/definitions',
                                    body=json.dumps({'project_id': pid, 'expected_head': head}))
        self.assertEqual(code, 409, data)
        with workspace.journal.connect() as db:
            self.assertEqual(db.execute('SELECT record,done FROM operations WHERE id=?',
                                         (operation,)).fetchone(), (marker, 0))
        self.assertEqual(workspace.git.head(), head)

    def test_inherited_feature_routes_have_complete_web_runtime_wiring(self):
        self.assertEqual(self.create_project('Runtime wiring')[0], 200)
        shared = self.server.chat_service.state_dir
        services = (
            ('summary', self.server.summary_service),
            ('extraction', self.server.extraction_service),
            ('metadata-suggestions', self.server.metadata_suggestion_service),
        )
        for name, service in services:
            self.assertEqual(service.state_dir, shared)
            self.assertEqual(service.chat_state_dir, shared)
            code, data, _ = self.request(path=f'/v1/{name}/status', body='{}')
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(data)['tasks'], [])
            for action in ('preview', 'publish'):
                with self.subTest(service=name, action=action), patch.object(
                        service, action, return_value={'service': name, 'action': action}):
                    code, data, _ = self.request(
                        path=f'/v1/{name}/{action}', body='{}')
                    self.assertEqual(code, 200)
                    self.assertEqual(json.loads(data), {'service': name, 'action': action})

    def test_mobile_layout_has_accessible_drawer_and_bounded_priority_flows(self):
        self.assertIn('id="mobile-sidebar-toggle" type="button" aria-controls="workspace-sidebar"', WEB_HTML)
        self.assertIn('id="mobile-sidebar-backdrop" type="button" aria-label="Zavřít navigaci"', WEB_HTML)
        self.assertIn('id="workspace-sidebar" aria-label="Navigace pracovního prostoru"', WEB_HTML)
        self.assertIn('id="sidebar-layout-toggle" type="button" aria-pressed="false"', WEB_HTML)
        self.assertNotIn('Na tomto uzlu', WEB_HTML)
        self.assertNotIn('Zkušební verze', WEB_HTML)
        self.assertIn("window.matchMedia('(max-width:640px)')", WEB_JS)
        self.assertIn("workspaceSidebar.inert=mobileViewport.matches&&!open", WEB_JS)
        self.assertIn("event.key!=='Escape'", WEB_JS)
        self.assertIn("document.body.classList.contains('mobile-sidebar-open')", WEB_JS)
        self.assertIn("const visible=mainTabs.filter(item=>!item.hidden)", WEB_JS)
        self.assertIn("const visible=sidebarTabs.filter(item=>!item.hidden&&!item.disabled)", WEB_JS)
        self.assertIn("#open-notebooklm-import,#sidebar-create-project,#sidebar-register-project,#resource-monitor-open", WEB_JS)
        self.assertIn(".sidebar-list-main,.sidebar-item-menu-items button,#chat-new-thread')){closeMobileSidebar();closeCompactSidebarMenu();}",
                      WEB_JS)
        self.assertIn('id="chats-tab"', WEB_HTML)
        self.assertIn("querySelector('#outputs-overview-tab').hidden=false", WEB_JS)
        self.assertIn('.outputs-overview-grid{display:grid', WEB_CSS)
        self.assertIn('.presentation-editor-workspace,.outputs-overview-grid{grid-template-columns:1fr}', WEB_CSS)
        self.assertIn('id="sidebar-chat-tree" role="tree"', WEB_HTML)
        self.assertIn('class="sidebar-chat-primary-actions"', WEB_HTML)
        self.assertIn("items.className='sidebar-item-menu-items sidebar-chat-menu-items'", WEB_JS)
        self.assertIn("item.setAttribute('role','menuitem')", WEB_JS)
        self.assertNotIn('id="back-projects"', WEB_HTML)
        self.assertIn('grid-template-columns:51px minmax(0,1fr)', WEB_CSS)
        self.assertIn('.sidebar-tab-icon{width:22px;height:22px', WEB_CSS)
        self.assertIn('#sidebar-tabs button:hover .sidebar-tab-label,#sidebar-tabs button:focus-visible .sidebar-tab-label', WEB_CSS)
        self.assertIn('#resource-monitor-dialog::backdrop', WEB_CSS)
        self.assertIn('aside.sidebar-compact{width:70px', WEB_CSS)
        self.assertNotIn('localStorage', WEB_JS)
        self.assertIn('#sidebar-layout-toggle{display:none}', WEB_CSS)
        self.assertIn('overflow-y:auto;overscroll-behavior:contain', WEB_CSS)
        self.assertIn('@media(max-width:640px)', WEB_CSS)
        self.assertIn('max-width:calc(100vw - 48px)', WEB_CSS)
        self.assertIn('grid-template-columns:minmax(0,1fr)', WEB_CSS)
        self.assertIn('overflow-x:auto;overscroll-behavior-x:contain', WEB_CSS)
        self.assertIn('body[data-runtime="server"]:not(.authenticated)>#mobile-sidebar-toggle', WEB_CSS)
        self.assertIn('#notebooklm-preview{max-height:50vh;max-width:100%', WEB_CSS)

    def test_individual_keys_membership_rotation_and_revocation_over_https(self):
        from uuid import uuid4
        _, data, _ = self.create_project('Restricted')
        project = json.loads(data)['id']
        def admin(request):
            return self.request(path='/v1/administration', body=json.dumps(request))
        code, data, _ = admin({'action':'list'})
        self.assertEqual(code, 200)
        state = json.loads(data)
        code, data, _ = admin({'action':'create-user', 'expected_commit':state['commit_id'], 'name':'Reader', 'node_role':'member'})
        self.assertEqual(code, 200)
        state = json.loads(data); key = state['access_key']; user = state['users'][0]
        headers = {'Authorization':'Bearer '+key}
        self.assertEqual(json.loads(self.request(headers=headers)[1])['projects'], [])
        self.assertEqual(self.request(path='/v1/projects/open', body=json.dumps({'project_id':project}), headers=headers)[0], 403)
        history_request = {'project_id':project, 'artifact_id':str(uuid4()), 'expected_head':'0'*40}
        self.assertEqual(self.request(path='/v1/artifacts/history/list', body=json.dumps(history_request), headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/artifacts/editor/open', body=json.dumps(history_request), headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/artifacts/editor/plan-item/open', body=json.dumps(history_request | {'task_id':'TASK-01'}), headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/artifacts/editor/plan-item/delete/preview', body=json.dumps({
            'project_id':project, 'task_id':'TASK-01', 'expected_head':'0'*40}), headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/outputs/definitions', body=json.dumps({
            'project_id':project, 'expected_head':'0'*40}), headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/administration', body='{"action":"list"}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/federation/content/start-all',
                                      body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/federation/content/settings',
            body='{"automatic_enabled":false,"expected_revision":0}',
            headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/chat/test', body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/chat/availability', body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/chat/models', body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/chat/configure', body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/atlascloud/configure', body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/atlascloud/models', body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/atlascloud/remove', body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/search/test', body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/search/configure', body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/model-catalog/import', body='{}',
                                      headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/backend-catalog/reset', body='{}',
                                      headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/model-selection/preferences', body='{}',
                                      headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/tasks/search/preview', body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/tasks/search/confirm', body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/backend-metrics/status', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/application-access',
                                      body='{"action":"status"}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/media/openai/configure', body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/publication-cms/status', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/external/request',
            body=json.dumps({'run_id':str(uuid4())}), headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/external/send-stream',
            body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/chat/send-stream',
            body=json.dumps({'project_id': project}), headers=headers)[0], 403)
        self.assertEqual(self.create_project('Denied', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/projects/delete/preview', body=json.dumps({
            'project_id': project, 'mode': 'trash'}), headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/notebooklm/preview',
            body='{"archive_path":"/tmp/denied.tgz","archive_capability":null}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/google-drive/configure', body='{}', headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/google-drive/authorize', body=json.dumps({
            'project_id':project, 'expected_head':'0'*40, 'privacy':'project'}), headers=headers)[0], 403)
        code, data, _ = admin({'action':'update-user', 'expected_commit':state['commit_id'], 'user_id':user['id'],
                              'active':True, 'node_role':'member', 'memberships':{project:'reader'}})
        self.assertEqual(code, 200); state = json.loads(data)
        self.assertEqual(self.request(path='/v1/projects/open', body=json.dumps({'project_id':project}), headers=headers)[0], 200)
        self.assertEqual(self.request(path='/v1/artifacts/history/list', body=json.dumps(history_request), headers=headers)[0], 409)
        self.assertEqual(self.request(path='/v1/artifacts/editor/open', body=json.dumps(history_request), headers=headers)[0], 409)
        view = Projects(self.root/'node.json').open(project)
        self.assertEqual(self.request(path='/v1/outputs/definitions', body=json.dumps({
            'project_id':project, 'expected_head':view['commit_id']}), headers=headers)[0], 200)
        self.assertEqual(self.request(path='/v1/outputs/definitions', body=json.dumps({
            'project_id':project, 'expected_head':'0'*40}), headers=headers)[0], 409)
        self.assertEqual(self.request(path='/v1/artifacts/editor/save', body=json.dumps({
            'operation_id':str(uuid4()), 'document':{'project_id':project}}), headers=headers)[0], 403)
        for action in ('save', 'create', 'dependencies', 'delete'):
            self.assertEqual(self.request(path='/v1/artifacts/editor/plan-item/'+action, body=json.dumps({
                'operation_id':str(uuid4()), 'item':{'project_id':project}}), headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/artifacts/delete/confirm', body=json.dumps({
            'project_id':project}), headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/media/preview', body=json.dumps({
            'project_id': project}), headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/workflows/status', body=json.dumps({
            'project_id': project}), headers=headers)[0], 403)
        self.assertEqual(self.request(path='/v1/autonomy/status', body=json.dumps({
            'project_id': project}), headers=headers)[0], 403)
        source = request_from_bytes(project, view['commit_id'], 'reader.md', b'denied', 'Denied', '', [], 'project')
        self.assertEqual(self.request(path='/v1/sources/import', body=json.dumps({
            'operation_id': str(uuid4()), 'source': source}), headers=headers)[0], 403)
        code, data, _ = admin({'action':'rotate-key', 'expected_commit':state['commit_id'], 'user_id':user['id']})
        self.assertEqual(code, 200); state=json.loads(data)
        self.assertEqual(self.request(headers=headers)[0],401)
        headers={'Authorization':'Bearer '+state['access_key']}
        self.assertEqual(self.request(headers=headers)[0],200)
        code, _, _ = admin({'action':'update-user', 'expected_commit':state['commit_id'], 'user_id':user['id'],
                           'active':False, 'node_role':'member', 'memberships':{project:'reader'}})
        self.assertEqual(code,200)
        self.assertEqual(self.request(headers=headers)[0],401)

    def test_chat_history_and_mutation_use_authenticated_web_account(self):
        def admin(request):
            return self.request(path='/v1/administration', body=json.dumps(request))

        code, data, _ = self.create_project('Chat identity seed')
        self.assertEqual(200, code, data)
        project_id = json.loads(data)['id']
        code, data, _ = admin({'action': 'list'})
        self.assertEqual(200, code, data)
        state = json.loads(data)
        code, data, _ = admin({
            'action': 'create-user', 'expected_commit': state['commit_id'],
            'name': 'Chat owner', 'node_role': 'member'})
        self.assertEqual(200, code, data)
        state = json.loads(data)
        user = state['users'][0]
        editor_key = state['access_key']
        code, data, _ = admin({
            'action': 'update-user', 'expected_commit': state['commit_id'],
            'user_id': user['id'], 'active': True, 'node_role': 'member',
            'memberships': {project_id: 'editor'}})
        self.assertEqual(200, code, data)
        state = json.loads(data)
        headers = {'Authorization': 'Bearer ' + editor_key}
        code, data, _ = admin({
            'action': 'create-user', 'expected_commit': state['commit_id'],
            'name': 'Chat reader', 'node_role': 'member'})
        self.assertEqual(200, code, data)
        state = json.loads(data); reader = state['users'][-1]
        reader_key = state['access_key']
        code, data, _ = admin({
            'action': 'update-user', 'expected_commit': state['commit_id'],
            'user_id': reader['id'], 'active': True, 'node_role': 'member',
            'memberships': {project_id: 'reader'}})
        self.assertEqual(200, code, data)
        state = json.loads(data)
        reader_headers = {'Authorization': 'Bearer ' + reader_key}

        node_path = self.root / 'node.json'
        node_id = parse_node(read_config(node_path), location=node_path)['id']
        store = ChatThreads(self.server.chat_service._root())
        owned_thread, node_thread, shared_thread = (
            str(uuid4()), str(uuid4()), str(uuid4()))
        created_at = '2026-10-26T10:00:00.000000Z'
        store.create(thread_id=owned_thread, node_id=node_id,
                     user_id=user['id'], created_at=created_at)
        store.create(thread_id=node_thread, node_id=node_id,
                     user_id=ProjectCreation(self.root / 'node.json').author_id(),
                     created_at=created_at)
        store.create(thread_id=shared_thread, node_id=node_id,
                     user_id=ProjectCreation(self.root / 'node.json').author_id(),
                     created_at=created_at, project_id=project_id)

        code, data, _ = self.request(path='/v1/chat/assign', headers=headers,
            body=json.dumps({'project_id': project_id, 'thread_id': owned_thread,
                             'expected_revision': 0}))
        self.assertEqual(200, code, data)
        self.assertEqual(project_id, json.loads(data)['project_id'])

        code, data, _ = self.request(path='/v1/chat/status', headers=headers)
        self.assertEqual(200, code, data)
        status = json.loads(data)
        self.assertEqual(sorted([owned_thread, shared_thread]), sorted(
            row['thread_id'] for row in status['threads']))
        code, data, _ = self.request(path='/v1/chat/archive', headers=headers,
            body=json.dumps({'thread_id': owned_thread, 'expected_revision': 1}))
        self.assertEqual(200, code, data)
        self.assertEqual('archived', json.loads(data)['status'])
        code, data, _ = self.request(path='/v1/chat/archive', headers=headers,
            body=json.dumps({'thread_id': shared_thread, 'expected_revision': 0}))
        self.assertEqual(200, code, data)
        self.assertEqual('archived', json.loads(data)['status'])
        self.assertEqual('active', store.get(
            node_thread, node_id,
            ProjectCreation(self.root / 'node.json').author_id())['status'])

        code, data, _ = self.request(path='/v1/chat/status', headers=reader_headers)
        self.assertEqual(200, code, data)
        self.assertEqual(sorted([owned_thread, shared_thread]), sorted(
            row['thread_id'] for row in json.loads(data)['threads']))
        code, _, _ = self.request(path='/v1/chat/archive', headers=reader_headers,
            body=json.dumps({'thread_id': shared_thread, 'expected_revision': 1}))
        self.assertNotEqual(200, code)

    def test_admin_sync_status_does_not_expose_transport_account(self):
        code, data, _ = self.create_project('Chat transport diagnostic')
        self.assertEqual(200, code, data)
        project_id = json.loads(data)['id']
        statuses = {'peer:' + project_id: {
            'state': 'idle', 'detail': 'Content synchronized',
            'chat_summary': {'shared': 2, 'received': 2, 'active_mappings': 1}}}
        with patch('spikes.federation_sync.ContentSyncControl.statuses',
                   return_value=statuses):
            code, data, _ = self.request(
                path='/v1/administration', body='{"action":"list"}')
        self.assertEqual(200, code, data)
        chats = next(iter(json.loads(data)['content_sync_statuses'].values()))[
            'chat_summary']
        self.assertEqual({'shared': 2, 'received': 2, 'active_mappings': 1}, chats)

    def test_admin_can_configure_and_start_all_content_sync(self):
        code, data, _ = self.create_project('Sync controls seed')
        self.assertEqual(200, code, data)
        code, data, _ = self.request(path='/v1/administration',
                                     body='{"action":"list"}')
        self.assertEqual(200, code, data)
        self.assertEqual({'schema_version': 1, 'revision': 0,
                          'automatic_enabled': True},
                         json.loads(data)['content_sync_settings'])
        code, data, _ = self.request(path='/v1/federation/content/settings',
            body='{"automatic_enabled":false,"expected_revision":0}')
        self.assertEqual(200, code, data)
        self.assertEqual(False, json.loads(data)['content_sync_settings'][
            'automatic_enabled'])
        code, data, _ = self.request(path='/v1/federation/content/start-all',
                                     body='{}')
        self.assertEqual(200, code, data)
        batch = json.loads(data)['batch']
        self.assertEqual({'started': 0, 'already_running': 0,
                          'skipped': 0, 'errors': 0},
                         {key: batch[key] for key in (
                             'started', 'already_running', 'skipped', 'errors')})

    def test_shared_history_routes_list_and_compare_committed_document(self):
        _, data, _ = self.create_project('History')
        project = json.loads(data)['id']
        artifacts = Artifacts(self.root/'node.json'); view = Projects(self.root/'node.json').open(project)
        artifact = main_todo_id(project)
        first = artifacts.save(dict(project_id=project, artifact_id=artifact,
            base_head=view['commit_id'], title='Tasks', body='- [ ] One\n', new=True), str(uuid4()))['commit_id']
        second = artifacts.save(dict(project_id=project, artifact_id=artifact,
            base_head=first, title='Tasks', body='- [x] One\n', new=False), str(uuid4()))['commit_id']
        request = {'project_id':project, 'artifact_id':artifact, 'expected_head':second}
        code, data, _ = self.request(path='/v1/artifacts/history/list', body=json.dumps(request))
        self.assertEqual(code, 200); rows = json.loads(data)['versions']
        self.assertEqual([row['commit_id'] for row in rows], [second, first])
        request.update(older=first, newer=second)
        code, data, _ = self.request(path='/v1/artifacts/history/compare', body=json.dumps(request))
        self.assertEqual(code, 200); result = json.loads(data)
        self.assertEqual(result['after']['body'], '- [x] One\n')
        self.assertIn('+- [x] One', result['diff'])
        editor_request = {'project_id':project, 'artifact_id':artifact, 'expected_head':second}
        code, data, _ = self.request(path='/v1/artifacts/editor/open', body=json.dumps(editor_request))
        self.assertEqual(code, 200); opened = json.loads(data)
        document = dict(project_id=project, artifact_id=artifact, base_head=second,
            title='Renamed', body='- [x] Edited\n', new=False, filename='renamed.md',
            metadata={'description':'Edited', 'tags':['web']})
        code, data, _ = self.request(path='/v1/artifacts/editor/save', body=json.dumps({
            'operation_id':str(uuid4()), 'document':document}))
        self.assertEqual(code, 200); edited_head = json.loads(data)['commit_id']
        created = str(uuid4())
        code, data, _ = self.request(path='/v1/artifacts/editor/save', body=json.dumps({
            'operation_id':str(uuid4()), 'document':dict(project_id=project,
                artifact_id=created, base_head=edited_head, title='New web document',
                body='# New\n', new=True, filename='new.md', metadata={})}))
        self.assertEqual(code, 200); edited_head = json.loads(data)['commit_id']
        self.assertIn(created, {item['id'] for item in Projects(self.root/'node.json').open(project)['artifacts']})
        code, data, _ = self.request(path='/v1/artifacts/delete/preview', body=json.dumps({
            'project_id':project, 'artifact_id':artifact, 'expected_head':edited_head}))
        self.assertEqual(code, 200); deletion = json.loads(data)
        code, data, _ = self.request(path='/v1/artifacts/delete/confirm', body=json.dumps({
            'project_id':project, 'artifact_id':artifact, 'base_head':edited_head,
            'preview_sha256':deletion['preview_sha256'], 'operation_id':str(uuid4())}))
        self.assertEqual(code, 200)
        self.assertEqual({item['id'] for item in Projects(self.root/'node.json').open(project)['artifacts']},
                         {created})

    def test_sharing_routes_share_attach_and_open_with_member_scope(self):
        def post(path, body, key=None):
            code, data, _ = self.request(path=path, body=json.dumps(body),
                                         headers={'Authorization': 'Bearer ' + key} if key else None)
            return code, json.loads(data) if data else None
        source = json.loads(self.create_project('Zdroj sdílení')[1])['id']
        target = json.loads(self.create_project('Cíl sdílení')[1])['id']
        node = self.root / 'node.json'; artifacts = Artifacts(node); artifact = str(uuid4())
        artifacts.save(dict(project_id=source, artifact_id=artifact, base_head=Projects(node).open(source)['commit_id'],
                            title='Zadání', body='Text zadání\n', new=True), str(uuid4()))
        code, offer = post('/v1/sharing/share/preview', dict(project_id=source, artifact_id=artifact,
                           targets=[target], purpose='share', reason='Pro cílový tým'))
        self.assertEqual(200, code, offer)
        self.assertEqual(400, post('/v1/sharing/share/confirm', dict(preview=offer['preview']))[0])
        code, value = post('/v1/sharing/share/confirm', dict(preview=offer['preview'], sha256='0' * 64,
                                                            operation_id=str(uuid4())))
        self.assertEqual(422, code, value)
        code, value = post('/v1/sharing/share/confirm', dict(preview=offer['preview'], sha256=offer['sha256'],
                                                            operation_id=str(uuid4())))
        self.assertEqual(200, code, value)
        share_id = offer['preview']['share_id']
        code, view = post('/v1/sharing/overview', dict(project_id=target))
        self.assertEqual(200, code, view); self.assertEqual([share_id], [o['share_id'] for o in view['offers']])
        code, attach = post('/v1/sharing/attach/preview', dict(project_id=target, source_project_id=source,
                            share_id=share_id, title='Zadání ze zdroje', reason='Plníme jej'))
        self.assertEqual(200, code, attach)
        code, value = post('/v1/sharing/attach/confirm', dict(preview=attach['preview'], sha256=attach['sha256'],
                                                             operation_id=str(uuid4())))
        self.assertEqual(200, code, value)
        ref = attach['preview']['reference_id']
        rows = Projects(node).open(target)['artifacts']
        self.assertIn(dict(id=ref, title='Zadání ze zdroje', kind='document', sharing='reference'), rows)
        self.assertNotIn(share_id, {row['id'] for row in Projects(node).open(source)['artifacts']})
        code, opened = post('/v1/sharing/reference/view', dict(project_id=target, reference_id=ref))
        self.assertEqual(200, code, opened)
        self.assertEqual((opened['preview']['text'], opened['source_title']), ('Text zadání\n', 'Zdroj sdílení'))
        code, value = post('/v1/sharing/attach/preview', dict(project_id=source, source_project_id=target,
                           share_id=share_id, title='X', reason='Y'))
        self.assertEqual(409, code, value); self.assertEqual('not-shared', value['state'])
        state = post('/v1/administration', {'action': 'list'})[1]
        state = post('/v1/administration', {'action': 'create-user', 'expected_commit': state['commit_id'],
                                            'name': 'Člen cíle', 'node_role': 'member'})[1]
        user, key = state['users'][0], state['access_key']
        state = post('/v1/administration', {'action': 'update-user', 'expected_commit': state['commit_id'],
            'user_id': user['id'], 'active': True, 'node_role': 'member', 'memberships': {target: 'editor'}})[1]
        self.assertEqual(403, post('/v1/sharing/overview', dict(project_id=source), key)[0])
        code, view = post('/v1/sharing/overview', dict(project_id=target), key)
        self.assertEqual(200, code, view)
        self.assertEqual(([], []), (view['candidates'], view['offers']))
        self.assertNotIn('Zdroj sdílení', json.dumps(view, ensure_ascii=False))
        code, value = post('/v1/sharing/reference/view', dict(project_id=target, reference_id=ref), key)
        # XREF-02-D: the target descriptor stays visible; the source grants nothing to this member.
        self.assertEqual((200, 'source-inaccessible', None, None),
                         (code, value['state'], value['preview'], value['source_title']), value)
        self.assertNotIn('Text zadání', json.dumps(value, ensure_ascii=False))
        # XREF-02-C: the member edits only the target, so source revocation is refused.
        self.assertEqual(403, post('/v1/sharing/revoke/preview', dict(project_id=source, share_id=share_id), key)[0])
        artifacts.save(dict(project_id=source, artifact_id=artifact, base_head=Projects(node).open(source)['commit_id'],
                            title='Zadání', body='Text zadání v2\n', new=False), str(uuid4()))
        code, update = post('/v1/sharing/repin/preview', dict(project_id=target, reference_id=ref))
        self.assertEqual(200, code, update); self.assertIn('+Text zadání v2', update['display']['diff']['lines'])
        code, value = post('/v1/sharing/repin/confirm', dict(preview=update['preview'], sha256=update['sha256'],
                                                            operation_id=str(uuid4())))
        self.assertEqual(200, code, value)
        code, revoke = post('/v1/sharing/revoke/preview', dict(project_id=source, share_id=share_id))
        self.assertEqual(200, code, revoke)
        code, value = post('/v1/sharing/revoke/confirm', dict(preview=revoke['preview'], sha256=revoke['sha256'],
                                                             operation_id=str(uuid4())))
        self.assertEqual(200, code, value)
        code, opened = post('/v1/sharing/reference/view', dict(project_id=target, reference_id=ref))
        self.assertEqual((200, 'share-revoked', None), (code, opened['state'], opened['preview']))
        code, value = post('/v1/sharing/fork/preview', dict(project_id=target, reference_id=ref))
        self.assertEqual((409, 'share-revoked'), (code, value['state']))
        code, detach = post('/v1/sharing/detach/preview', dict(project_id=target, reference_id=ref))
        self.assertEqual(200, code, detach)
        code, value = post('/v1/sharing/detach/confirm', dict(preview=detach['preview'], sha256=detach['sha256'],
                                                             operation_id=str(uuid4())))
        self.assertEqual(200, code, value)
        self.assertNotIn(ref, {row['id'] for row in Projects(node).open(target)['artifacts']})

    def test_shared_conflict_routes_preview_and_publish_two_parent_merge(self):
        _, data, _ = self.create_project('Conflict')
        project = json.loads(data)['id']; node = self.root / 'node.json'
        artifacts = Artifacts(node); initial = Projects(node).open(project)['commit_id']
        artifact = str(uuid4())
        base = artifacts.save(dict(project_id=project, artifact_id=artifact,
            base_head=initial, title='Document', body='base\n', new=True),
            str(uuid4()))['commit_id']
        local = artifacts.save(dict(project_id=project, artifact_id=artifact,
            base_head=base, title='Document', body='local\n', new=False),
            str(uuid4()))['commit_id']
        workspace = Projects(node).workspace(project); git = workspace.git
        content = next(path for path in git.snapshot(base)
                       if path.startswith(f'artifacts/{artifact}/') and path.endswith('.md'))
        git.run('switch', '-c', 'peer', base)
        (workspace.git.root / content).write_text('peer\n')
        peer = git.commit('Peer conflict')
        git.run('switch', 'main'); git.run('read-tree', '--reset', '-u', local)
        peer_id = str(uuid4())
        incoming = (f'refs/federation/incoming/{peer_id}/{uuid4()}/main')
        git.run('update-ref', incoming, peer, '0' * 40)
        actor = {'id': None, 'node_role': 'federation-admin',
                 'memberships': {project: 'project-admin'}}
        state = self.server.administration.request(actor, {'action': 'list'})
        state = self.server.administration.request(actor, {
            'action': 'add-peer-relationship',
            'expected_commit': state['commit_id'],
            'relationship_type': 'p2p', 'sharing_level': 'same-team',
            'node_id': peer_id, 'name': 'Peer',
            'endpoint': 'https://127.0.0.1:8443', 'fingerprint': 'a' * 64})
        self.server.administration.request(actor, {
            'action': 'update-peer', 'expected_commit': state['commit_id'],
            'node_id': peer_id, 'name': 'Peer',
            'endpoint': 'https://127.0.0.1:8443', 'trust': 'approved',
            'sharing_level': 'same-team'})

        request = {'project_id': project, 'expected_head': local}
        code, data, _ = self.request(path='/v1/projects/conflicts/list',
                                     body=json.dumps(request))
        self.assertEqual(code, 200); self.assertEqual(
            json.loads(data)['conflicts'][0]['ref'], incoming)
        (workspace.git.root / content).write_text('Uncommitted roadmap change\n')
        code, data, _ = self.request(path='/v1/projects/conflicts/list',
                                     body=json.dumps(request))
        self.assertEqual(code, 200)
        local_change = json.loads(data)['local_changes'][0]
        self.assertEqual(local_change['path'], content)
        self.assertIn('+Uncommitted roadmap change', local_change['diff'])
        self.assertEqual(git.head(), local)
        (workspace.git.root / content).write_text('local\n')
        request['incoming_ref'] = incoming
        code, data, _ = self.request(path='/v1/projects/conflicts/preview',
                                     body=json.dumps(request))
        self.assertEqual(code, 200); preview = json.loads(data)
        resolutions = []
        for item in preview['files']:
            row = {'path': item['path'], 'choice':
                   'manual' if item['path'] == content else
                   ('ours' if item['conflict'] else 'auto')}
            if row['choice'] == 'manual': row['text'] = 'local\npeer\n'
            resolutions.append(row)
        resolution = {key: preview[key] for key in (
            'project_id', 'expected_head', 'incoming_ref', 'incoming_head',
            'base', 'preview_sha256')} | {'resolutions': resolutions}
        code, data, _ = self.request(path='/v1/projects/conflicts/confirm',
            body=json.dumps({'operation_id': str(uuid4()),
                             'resolution': resolution}))
        self.assertEqual(code, 200); merged = json.loads(data)['commit_id']
        self.assertEqual(git.run('show', '-s', '--format=%P', merged).stdout.split(),
                         [local, peer])
        self.assertEqual(git.snapshot(merged)[content], b'local\npeer\n')

    def test_create_retries_have_one_receipt_and_project(self):
        from uuid import uuid4
        operation=str(uuid4())
        code,data,_=self.request(path='/v1/projects/create/preview',body=json.dumps({
            'title':'Retry','operation_id':operation,'location_capability':None,
            'remember_parent':False}))
        self.assertEqual(code,200);body=json.dumps({'plan':json.loads(data)})
        first=self.request(path='/v1/projects/create/confirm',body=body)
        second=self.request(path='/v1/projects/create/confirm',body=body)
        self.assertEqual(first[0],200);self.assertEqual(second[0],200)
        self.assertEqual(json.loads(first[1]),json.loads(second[1]))
        self.assertEqual(len(json.loads(self.request()[1])['projects']),1)

    def test_local_change_resolution_web_preview_confirm_and_reader_denial(self):
        _, data, _ = self.create_project('Local edit')
        project = json.loads(data)['id']; node = self.root / 'node.json'
        workspace = Projects(node).workspace(project); artifact = str(uuid4())
        head = Artifacts(node).save(dict(project_id=project, artifact_id=artifact,
            base_head=workspace.git.head(), title='Document', body='Saved\n', new=True), str(uuid4()))['commit_id']
        path = f'artifacts/{artifact}/content.md'; target = workspace.git.root / path
        for choice in ('restore', 'keep'):
            target.write_text('Reviewed working edit\n')
            request = dict(project_id=project, expected_head=head, path=path, choice=choice)
            code, data, _ = self.request(path='/v1/projects/conflicts/local-preview', body=json.dumps(request))
            self.assertEqual(code, 200, data); preview = json.loads(data)
            operation = str(uuid4())
            confirmation = dict(**preview, operation_id=operation, message='Reviewed decision', confirm=True)
            code, data, _ = self.request(path='/v1/projects/conflicts/local-confirm', body=json.dumps(confirmation))
            self.assertEqual(code, 200, data); result = json.loads(data)
            repeated = self.request(path='/v1/projects/conflicts/local-confirm', body=json.dumps(confirmation))
            self.assertEqual(repeated[0], 200, repeated[1])
            self.assertEqual(json.loads(repeated[1]), result)
            if choice == 'restore':
                self.assertEqual(workspace.git.head(), head)
                self.assertEqual(target.read_text(), 'Saved\n')
                self.assertEqual(result['backup_operation_id'], operation)
            else:
                self.assertNotEqual(workspace.git.head(), head)
                self.assertEqual(workspace.git.snapshot(result['commit_id'])[path], b'Reviewed working edit\n')
                head = result['commit_id']
        target.write_text('Reader must not resolve this\n')
        state = json.loads(self.request(path='/v1/administration', body='{"action":"list"}')[1])
        state = json.loads(self.request(path='/v1/administration', body=json.dumps(dict(
            action='create-user', expected_commit=state['commit_id'], name='Reader', node_role='member')))[1])
        user, key = state['users'][0], state['access_key']
        self.request(path='/v1/administration', body=json.dumps(dict(action='update-user',
            expected_commit=state['commit_id'], user_id=user['id'], active=True,
            node_role='member', memberships={project:'reader'})))
        headers = {'Authorization':'Bearer '+key}
        self.assertEqual(403, self.request(path='/v1/projects/conflicts/local-preview',
            body=json.dumps(dict(project_id=project, expected_head=head, path=path, choice='restore')), headers=headers)[0])
        self.assertEqual(403, self.request(path='/v1/projects/conflicts/local-confirm',
            body=json.dumps(confirmation), headers=headers)[0])
        self.assertEqual(target.read_text(), 'Reader must not resolve this\n')

    def test_project_open_negotiates_compact_gzip_without_changing_the_view(self):
        import gzip
        _, data, _ = self.create_project('Compressed project')
        pid = json.loads(data)['id']; node = self.root / 'node.json'
        head = Projects(node).open(pid)['commit_id']
        Artifacts(node).save(dict(project_id=pid, artifact_id=main_todo_id(pid),
            base_head=head, title='Příliš žluťoučké úkoly',
            body=''.join(f'- [ ] [TASK-{number}] Příliš žluťoučký úkol {number}\n' for number in range(1000)),
            new=True), str(uuid4()))
        body = json.dumps({'project_id':pid})
        code, raw, headers = self.request(path='/v1/projects/open', body=body)
        self.assertEqual(code, 200, raw)
        self.assertNotIn('Content-Encoding', headers)
        self.assertIn('Příliš'.encode(), raw)
        code, packed, headers = self.request(path='/v1/projects/open', body=body,
            headers={'Accept-Encoding':'br, gzip;q=0.8'})
        self.assertEqual(code, 200, packed)
        self.assertEqual(headers['Content-Encoding'], 'gzip')
        self.assertEqual(headers['Vary'], 'Accept-Encoding')
        self.assertEqual(headers['Cache-Control'], 'no-store')
        self.assertEqual(int(headers['Content-Length']), len(packed))
        self.assertEqual(json.loads(gzip.decompress(packed)), json.loads(raw))
        self.assertLess(len(packed), len(raw) // 4)
        code, uncompressed, headers = self.request(path='/v1/projects/open', body=body,
            headers={'Accept-Encoding':'gzip;q=0'})
        self.assertEqual(code, 200)
        self.assertNotIn('Content-Encoding', headers)
        self.assertEqual(json.loads(uncompressed), json.loads(raw))

    def test_admin_previews_plans_and_confirms_server_local_notebooklm_export(self):
        archive = self.notebook_archive()
        code, data, _ = self.request(path='/v1/notebooklm/preview',
                                     body=json.dumps({'archive_path': str(archive),
                                                      'archive_capability': None}))
        self.assertEqual(200, code)
        preview = json.loads(data)
        operation = str(uuid4())
        request = {'archive_path': str(archive), 'archive_capability': None,
                   'selection_digest': preview['notebooks'][0]['selection_digest'],
                   'privacy': 'confidential', 'operation_id': operation,
                   'target_capability': None}
        code, data, _ = self.request(path='/v1/notebooklm/plan', body=json.dumps(request))
        self.assertEqual(200, code)
        plan = json.loads(data)
        self.assertEqual('confidential', plan['privacy'])
        self.assertIn(str(self.root / 'projects'), plan['target_root'])
        body = json.dumps({'archive_path': str(archive), 'archive_capability': None,
                           'plan': plan})
        first = self.request(path='/v1/notebooklm/confirm', body=body)
        second = self.request(path='/v1/notebooklm/confirm', body=body)
        self.assertEqual(200, first[0]); self.assertEqual(first, second)
        receipt = json.loads(first[1])
        self.assertEqual(plan['project_id'], receipt['id'])
        self.assertEqual(6, len(Projects(self.root / 'node.json').open(receipt['id'])['artifacts']))

    def test_web_notebooklm_api_rejects_desktop_capabilities_and_local_only(self):
        archive = self.notebook_archive()
        self.assertEqual(422, self.request(path='/v1/notebooklm/preview', body=json.dumps({
            'archive_path': None, 'archive_capability': str(uuid4())}))[0])
        code, data, _ = self.request(path='/v1/notebooklm/preview', body=json.dumps({
            'archive_path': str(archive), 'archive_capability': None}))
        self.assertEqual(200, code)
        preview = json.loads(data)
        request = {'archive_path': str(archive), 'archive_capability': None,
            'selection_digest': preview['notebooks'][0]['selection_digest'],
            'privacy': 'local-only', 'operation_id': str(uuid4()),
            'target_capability': None}
        self.assertEqual(422, self.request(path='/v1/notebooklm/plan',
                                           body=json.dumps(request))[0])

    def test_web_import_preserves_bytes_and_retries_one_operation(self):
        from uuid import uuid4
        _, data, _ = self.create_project('Web import')
        project = json.loads(data)
        raw = b'# Evidence\n' + b'x' * 70000
        source = request_from_bytes(project['id'], project['commit_id'], 'evidence.md', raw,
                                    'Evidence', '', ['web'], 'project')
        body = json.dumps({'operation_id': str(uuid4()), 'source': source})
        first = self.request(path='/v1/sources/import', body=body)
        second = self.request(path='/v1/sources/import', body=body)
        self.assertEqual(first[0], 200); self.assertEqual(second[0], 200)
        self.assertEqual(json.loads(first[1]), json.loads(second[1]))
        opened = Sources(self.root/'node.json').open(project['id'])
        self.assertEqual(len(opened['sources']), 1)
        project_root = Path(parse_node(read_config(self.root/'node.json'),
                                       location=self.root/'node.json')['projects'][0]['root'])
        imported = json.loads((project_root/'artifacts'/source['artifact_id']/'metadata.json').read_text())
        self.assertEqual(imported['import']['importer']['name'], 'workspace-web-import')
        self.assertEqual((project_root/'artifacts'/source['artifact_id']/'evidence.md').read_bytes(), raw)

    def test_web_import_rejects_local_only(self):
        from uuid import uuid4
        _, data, _ = self.create_project('Privacy')
        project = json.loads(data)
        source = request_from_bytes(project['id'], project['commit_id'], 'private.md', b'private',
                                    'Private', '', [], 'local-only')
        code, _, _ = self.request(path='/v1/sources/import', body=json.dumps({
            'operation_id': str(uuid4()), 'source': source}))
        self.assertEqual(code, 422)
        self.assertEqual(Sources(self.root/'node.json').open(project['id'])['sources'], [])

    def test_router_entry_redirects_to_live_https_and_rejects_bad_certificate(self):
        import ipaddress
        from http.server import HTTPServer
        from unittest.mock import patch, Mock
        from scripts.router_entry import EntryHandler
        entry = HTTPServer(('127.0.0.1', 0), EntryHandler)
        entry.target = ('workspace-m0', ipaddress.ip_network('127.0.0.0/8'),
                        self.server.server_port, str(self.cert))
        thread = threading.Thread(target=entry.serve_forever); thread.start()
        try:
            def info(args, **kwargs):
                return Mock(stdout='RUNNING' if args[-1]=='-sH' else '127.0.0.1')
            with patch('scripts.router_entry.subprocess.run', side_effect=info):
                for ca, expected in [(str(self.cert),302), (str(self.root/'missing-ca'),503)]:
                    entry.target = (*entry.target[:3], ca)
                    conn = http.client.HTTPConnection(*entry.server_address, timeout=10)
                    conn.request('GET','/federated-workspace/')
                    response = conn.getresponse()
                    self.assertEqual(response.status, expected)
                    self.assertEqual(response.getheader('Cache-Control'),'no-store')
                    if expected == 302:
                        self.assertEqual(response.getheader('Location'),'https://'+self.authority+'/')
                    else:
                        self.assertIsNone(response.getheader('Location'))
                    response.read(); conn.close()
        finally:
            entry.shutdown(); thread.join(); entry.server_close()

    def test_secret_permissions_symlink_and_invalid_keys(self):
        self.token_file.chmod(0o644)
        with self.assertRaises(ValueError): secret(self.token_file)
        self.token_file.chmod(0o600)
        link = self.root/'link'; link.symlink_to(self.token_file)
        with self.assertRaises(ValueError): secret(link)
        self.token_file.write_text('short')
        with self.assertRaises(ValueError): secret(self.token_file)

    def test_bad_tls_client_does_not_prevent_following_request(self):
        import socket
        with socket.create_connection(('127.0.0.1',self.server.server_port)) as sock:
            sock.sendall(b'GET / HTTP/1.0\r\n\r\n')
        self.assertEqual(self.request()[0],200)

    @unittest.skipUnless(os.environ.get('M0_DESKTOP_TEST') == '1', 'Requires real Qt/WebEngine')
    def test_real_shared_editor_creates_document_todo_and_guards_draft(self):
        _, data, _ = self.create_project('Shared editor')
        project = json.loads(data)
        import sys
        code = r"""
import json, os, sys
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
app=QApplication([]);view=QWebEngineView();phase=0;ticks=0
view.page().certificateError.connect(lambda error:error.acceptCertificate())
key=os.environ['WORKSPACE_SMOKE_KEY']
def run(script): view.page().runJavaScript(script)
def finish(message,code=1): print(message,flush=True);app.exit(code)
def result(value):
 global phase
 if isinstance(value,str) and value.startswith('FAIL:'): finish(value);return
 if value!='ready': return
 if phase==0:
  phase=1;run("document.querySelector('#access-key').value="+json.dumps(key)+";document.querySelector('#login-form').requestSubmit();")
 elif phase==1:
  phase=2;run("document.querySelector('.project-card').click();")
 elif phase==2:
  phase=3;run("document.querySelector('#new-document').click();")
 elif phase==3:
  phase=4;run("(()=>{const root=document.querySelector('#artifact-raw-widget'),select=root.querySelector('[data-raw-pattern]'),title=root.querySelector('[data-raw-help-title]'),body=root.querySelector('[data-raw-help-body]'),example=root.querySelector('[data-raw-help-example]'),textarea=root.querySelector('[data-raw-content]');if(select.value!==''||title.textContent!=='Nápověda k souboru'||!body.textContent.includes('Celý soubor')||!example.textContent.includes('# Zápis z technické porady')){artifactEditorStatus.textContent='FAIL: default file help unavailable';return;}select.value='markdown.section';select.dispatchEvent(new Event('change',{bubbles:true}));if(title.textContent!=='Sekce'||!body.textContent.includes('pozici kurzoru')||!example.textContent.includes('## Omezení')){artifactEditorStatus.textContent='FAIL: pattern help unavailable';return;}textarea.value='# Začátek\\n\\nKonec\\n';const offset=textarea.value.indexOf('Konec');textarea.setSelectionRange(offset,offset);root.querySelector('[data-raw-insert]').click();if(!(textarea.value.indexOf('## <!-- DOPLNIT: název části -->')<textarea.value.indexOf('Konec'))){artifactEditorStatus.textContent='FAIL: raw insertion ignored cursor';return;}root.querySelector('[data-raw-validate]').click();})()")
 elif phase==4:
  phase=5;run("artifactEditorForm.elements.title.value='Sdílený dokument';artifactEditorForm.elements.body.value='# Obsah\\n';artifactEditorForm.dispatchEvent(new Event('input',{bubbles:true}));artifactEditorForm.requestSubmit();")
 elif phase==5:
  phase=6;run("(async()=>{await navigateSidebarTab(document.querySelector('#todo-tab'));await openNewArtifactEditor({todo:true});artifactEditorForm.elements.body.value='<!-- fpw-plan-profile: software-development/v1 -->\\n\\n# Hlavní seznam úkolů\\n\\n- [ ] [MILESTONE-FIRST] První\\n  - type: milestone\\n\\n- [ ] [MILESTONE-LAST] Poslední\\n  - type: milestone\\n';artifactEditorForm.dispatchEvent(new Event('input',{bubbles:true}));setTimeout(()=>{const position=document.querySelector('#task-plan-insert-position');position.value='MILESTONE-LAST';document.querySelector('[data-task-pattern=\"task-plan.milestone\"]').click();const text=artifactEditorForm.elements.body.value;if(taskPlanEditor.hidden||taskPlanBlocks.children.length!==3||!(text.indexOf('MILESTONE-FIRST')<text.indexOf('MILESTONE-01')&&text.indexOf('MILESTONE-01')<text.indexOf('MILESTONE-LAST'))){artifactEditorStatus.textContent='FAIL: positioned task insertion unavailable';}else{artifactEditorForm.elements.body.value='<!-- fpw-plan-profile: software-development/v1 -->\\n\\n# Hlavní seznam úkolů\\n\\n- [ ] [MILESTONE-01] Ověřit editor\\n  - type: milestone\\n';artifactEditorForm.dispatchEvent(new Event('input',{bubbles:true}));artifactEditorForm.requestSubmit();}},100);})()")
 elif phase==6:
  phase=7;run("(async()=>{await openNewArtifactEditor();artifactEditorForm.elements.title.value='Rozepsáno';artifactEditorForm.dispatchEvent(new Event('input',{bubbles:true}));document.querySelector('#artifact-editor-close').click();document.querySelector('[data-leave-choice=cancel]').click();})()")
 elif phase==7:
  phase=8;run("document.querySelector('#artifact-editor-close').click();document.querySelector('[data-leave-choice=discard]').click();")
 elif phase==8: finish('shared editor smoke: pattern, document, TODO and draft guard OK',0)
def poll():
 global ticks
 ticks+=1
 if ticks>350: view.page().runJavaScript("JSON.stringify({editor:artifactEditorStatus.textContent,raw:document.querySelector('#artifact-raw-widget [data-raw-status]').textContent,bodyLength:artifactEditorForm.elements.body.value.length})",lambda value:finish('shared editor smoke timeout at phase '+str(phase)+' '+str(value)));return
 checks={
 0:"document.querySelector('#login-form')&&!document.body.classList.contains('authenticated')?'ready':'waiting'",
 1:"document.body.classList.contains('authenticated')&&document.querySelector('.project-card')?'ready':'waiting'",
 2:"!document.querySelector('#project-view').hidden?'ready':'waiting'",
 3:"document.querySelector('#artifact-raw-widget [data-raw-pattern]')?.querySelector('option[value=\\\"markdown.section\\\"]')?'ready':'waiting'",
 4:"(()=>{const failure=artifactEditorStatus.textContent;if(failure.startsWith('FAIL:'))return failure;const root=document.querySelector('#artifact-raw-widget');return artifactEditorForm.elements.body.value.includes('DOPLNIT: název části')&&root.querySelector('[data-raw-status]').textContent.startsWith('Obsah je validní')?'ready':'waiting'})()",
 5:"(()=>{if(currentArtifacts.some(item=>item.title==='Sdílený dokument'))return'ready';const s=document.querySelector('#artifact-editor-status').textContent;return s&&s!=='Ukládám dokument…'?'FAIL: '+s:'waiting'})()",
 6:"document.querySelector('#todo-tree').textContent.includes('Ověřit editor')?'ready':'waiting'",
 7:"!artifactEditorView.hidden&&artifactEditorForm.elements.title.value==='Rozepsáno'?'ready':'FAIL: dirty draft was discarded'",
 8:"artifactEditorView.hidden?'ready':'waiting'"}
 view.page().runJavaScript(checks[phase],result)
timer=QTimer();timer.timeout.connect(poll);timer.start(100)
view.load(QUrl(os.environ['WORKSPACE_SMOKE_URL']));view.show();sys.exit(app.exec())
"""
        result = subprocess.run([sys.executable, '-c', code], env=dict(
            os.environ, WORKSPACE_SMOKE_KEY=self.token,
            WORKSPACE_SMOKE_URL='https://'+self.authority+'/'),
            capture_output=True, text=True, timeout=45)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('shared editor smoke: pattern, document, TODO and draft guard OK', result.stdout)
        opened = Projects(self.root/'node.json').open(project['id'])
        self.assertEqual({item['title'] for item in opened['artifacts']},
                         {'Sdílený dokument', 'Hlavní seznam úkolů'})
        self.assertEqual(opened['main_todo']['items'][0]['title'],
                         '[MILESTONE-01] Ověřit editor')

    @unittest.skipUnless(os.environ.get('M0_DESKTOP_TEST') == '1', 'Requires real Qt/WebEngine')
    def test_real_browser_opens_julia_pattern_editor_and_guards_draft(self):
        _, data, _ = self.create_project('Julia pattern editor')
        project = json.loads(data)
        import sys
        code = r"""
import json, os, sys
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
app=QApplication([]);view=QWebEngineView();phase=0;ticks=0
view.page().certificateError.connect(lambda error:error.acceptCertificate())
key=os.environ['WORKSPACE_SMOKE_KEY']
def run(script): view.page().runJavaScript(script)
def finish(message,code=1): print(message,flush=True);app.exit(code)
def result(value):
 global phase
 if isinstance(value,str) and value.startswith('FAIL:'): finish(value);return
 if value!='ready': return
 if phase==0:
  phase=1;run("document.querySelector('#access-key').value="+json.dumps(key)+";document.querySelector('#login-form').requestSubmit();")
 elif phase==1:
  phase=2;run("document.querySelector('.project-card').click();")
 elif phase==2:
  phase=3;run("(async()=>{await navigateSidebarTab(document.querySelector('#tools-tab'));await navigateMainTab(document.querySelector('#tools-main-tab'));const toolbar=document.querySelector('.sidebar-tool-primary-actions'),list=document.querySelector('#sidebar-tool-list'),input=document.querySelector('#julia-import-file');if(!toolbar||list.children.length!==0||!document.querySelector('#sidebar-tools-status').textContent.includes('Počet nástrojů: 0')||!document.querySelector('#julia-editor-new')){juliaToolsStatus.textContent='FAIL: Julia tool evidence unavailable';return;}const transfer=new DataTransfer();transfer.items.add(new File(['# imported smoke\\nvalue = 7\\n'],'smoke-model.jl',{type:'text/x-julia'}));input.files=transfer.files;input.dispatchEvent(new Event('change',{bubbles:true}));})()")
 elif phase==3:
  phase=4;run("(()=>{const root=document.querySelector('#julia-source-raw-widget'),select=root.querySelector('[data-raw-pattern]'),title=root.querySelector('[data-raw-help-title]'),body=root.querySelector('[data-raw-help-body]'),example=root.querySelector('[data-raw-help-example]'),textarea=root.querySelector('[data-raw-content]');if(juliaEditor.elements.title.value!=='smoke-model'||!textarea.value.includes('imported smoke')||!juliaToolsStatus.textContent.includes('lokálním konceptu')){juliaEditorStatus.textContent='FAIL: Julia import draft unavailable';return;}if(select.value!==''||title.textContent!=='Nápověda k souboru'||!body.textContent.includes('Celý soubor je Julia')||!example.textContent.includes('function total')){juliaEditorStatus.textContent='FAIL: Julia file help unavailable';return;}select.value='julia.function';select.dispatchEvent(new Event('change',{bubbles:true}));if(title.textContent!=='Julia funkce'||!example.textContent.includes('function total')){juliaEditorStatus.textContent='FAIL: Julia pattern help unavailable';return;}textarea.setSelectionRange(textarea.value.length,textarea.value.length);root.querySelector('[data-raw-insert]').click();if(!textarea.value.includes('function model')){juliaEditorStatus.textContent='FAIL: Julia pattern insertion unavailable';return;}root.querySelector('[data-raw-validate]').click();})()")
 elif phase==4:
  phase=5;run("document.querySelector('#julia-editor-close').click();document.querySelector('[data-leave-choice=cancel]').click();")
 elif phase==5:
  phase=6;run("document.querySelector('#julia-editor-close').click();document.querySelector('[data-leave-choice=discard]').click();")
 elif phase==6: finish('Julia pattern editor smoke OK',0)
def poll():
 global ticks
 ticks+=1
 if ticks>300: view.page().runJavaScript("JSON.stringify({hidden:juliaEditor.hidden,title:juliaEditor.elements.title.value,code:juliaEditor.elements.julia_code.value,status:juliaEditorStatus.textContent,tools:juliaToolsStatus.textContent,patterns:[...document.querySelector('#julia-source-raw-widget [data-raw-pattern]').options].map(item=>item.value)})",lambda value:finish('Julia pattern editor timeout at phase '+str(phase)+' '+str(value)));return
 checks={
 0:"document.querySelector('#login-form')&&!document.body.classList.contains('authenticated')?'ready':'waiting'",
 1:"document.body.classList.contains('authenticated')&&document.querySelector('.project-card')?'ready':'waiting'",
 2:"!document.querySelector('#project-view').hidden?'ready':'waiting'",
 3:"(()=>{if(document.querySelector('#julia-source-raw-widget [data-raw-pattern]')?.querySelector('option[value=\\\"julia.function\\\"]')&&!juliaEditor.hidden&&juliaEditor.elements.julia_code.value.includes('imported smoke'))return'ready';const s=juliaEditorStatus.textContent||juliaToolsStatus.textContent;return s&&s.startsWith('FAIL:')?s:'waiting'})()",
 4:"(()=>{const failure=juliaEditorStatus.textContent;if(failure.startsWith('FAIL:'))return failure;return document.querySelector('#julia-source-raw-widget [data-raw-status]').textContent.startsWith('Obsah je validní')?'ready':'waiting'})()",
 5:"!juliaEditor.hidden&&juliaEditor.elements.julia_code.value.includes('function model')?'ready':'FAIL: Julia draft was discarded without confirmation'",
 6:"juliaEditor.hidden?'ready':'waiting'"}
 view.page().runJavaScript(checks[phase],result)
timer=QTimer();timer.timeout.connect(poll);timer.start(100)
view.load(QUrl(os.environ['WORKSPACE_SMOKE_URL']));view.show();sys.exit(app.exec())
"""
        result = subprocess.run([sys.executable, '-c', code], env=dict(
            os.environ, WORKSPACE_SMOKE_KEY=self.token,
            WORKSPACE_SMOKE_URL='https://'+self.authority+'/'),
            capture_output=True, text=True, timeout=40)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Julia pattern editor smoke OK', result.stdout,
                      result.stdout + result.stderr + f'\nreturncode={result.returncode}')
        opened = Projects(self.root/'node.json').open(project['id'])
        self.assertEqual([], opened['artifacts'])

    @unittest.skipUnless(os.environ.get('M0_DESKTOP_TEST') == '1', 'Requires real Qt/WebEngine')
    def test_real_browser_settings_omit_alternative_roadmap(self):
        import sys
        code = r"""
import json, os, sys
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
app=QApplication([]);view=QWebEngineView();view.resize(1200,800)
view.page().certificateError.connect(lambda error:error.acceptCertificate())
phase=0;ticks=0;key=os.environ['WORKSPACE_SMOKE_KEY']
def run(script): view.page().runJavaScript(script)
def finish(message,code=1): print(message);app.exit(code)
def result(value):
 global phase
 if isinstance(value,str) and value.startswith('FAIL:'): finish(value);return
 if value!='ready': return
 if phase==0:
  phase=1;run("document.querySelector('#access-key').value="+json.dumps(key)+";document.querySelector('#login-form').requestSubmit();")
 elif phase==1:
  phase=2;run("openSettings();")
 elif phase==2: finish('roadmap smoke: alternative settings view removed',0)
def poll():
 global ticks
 ticks+=1
 if ticks>350: finish('roadmap smoke timeout at phase '+str(phase));return
 checks={
 0:"document.querySelector('#login-form')&&!document.body.classList.contains('authenticated')?'ready':'waiting'",
 1:"document.body.classList.contains('authenticated')?'ready':'waiting'",
 2:"!document.querySelector('#settings-view').hidden&&!document.querySelector('#settings-roadmap-tab')&&!document.querySelector('#settings-roadmap-panel')?'ready':'waiting'"}
 view.page().runJavaScript(checks[phase],result)
timer=QTimer();timer.timeout.connect(poll);timer.start(100)
view.load(QUrl(os.environ['WORKSPACE_SMOKE_URL']));view.show();sys.exit(app.exec())
"""
        result = subprocess.run([sys.executable, '-c', code], env=dict(
            os.environ, WORKSPACE_SMOKE_KEY=self.token,
            WORKSPACE_SMOKE_URL='https://'+self.authority+'/'),
            capture_output=True, text=True, timeout=45)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('roadmap smoke: alternative settings view removed', result.stdout)

    @unittest.skipUnless(os.environ.get('M0_DESKTOP_TEST') == '1', 'Requires real Qt/WebEngine')
    def test_real_browser_opens_project_plan_and_subgraph(self):
        project = self.create_planned_project()
        import sys
        code = r"""
import json, os, sys
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
app=QApplication([]);view=QWebEngineView();view.resize(1200,800)
view.page().certificateError.connect(lambda error:error.acceptCertificate())
phase=0;ticks=0;key=os.environ['WORKSPACE_SMOKE_KEY'];project=os.environ['WORKSPACE_PROJECT']
def run(script): view.page().runJavaScript(script)
def finish(message,code=1): print(message,flush=True);app.exit(code)
def result(value):
 global phase
 if isinstance(value,str) and value.startswith('FAIL:'): finish(value);return
 if value!='ready': return
 if phase==0: phase=1;run("document.querySelector('#access-key').value="+json.dumps(key)+";document.querySelector('#login-form').requestSubmit();")
 elif phase==1: phase=2;run("[...document.querySelectorAll('#sidebar-project-list button')].find(b=>b.dataset.id==="+json.dumps(project)+").click();")
 elif phase==2: phase=3;run("document.querySelector('#plan-tab').click();")
 elif phase==3: phase=4;run("[...document.querySelectorAll('#sidebar-plan-list button')].find(button=>button.textContent.startsWith('Rozhraní (')).click();")
 elif phase==4: phase=5;run("document.querySelector('.roadmap-node').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));")
 elif phase==5: finish('project plan smoke: main graph, subgraph and keyboard detail OK',0)
def poll():
 global ticks
 ticks+=1
 if ticks>350:
  view.page().runJavaScript("JSON.stringify({selection:taskPlanSelection,status:document.querySelector('#plan-status').textContent,nodes:document.querySelectorAll('.roadmap-node').length,head:activeProject?.head,queue:taskQueueView?.expected_head})",lambda value:finish('project plan timeout at '+str(phase)+' '+str(value)));return
 checks={0:"document.querySelector('#login-form')&&!document.body.classList.contains('authenticated')?'ready':'waiting'",1:"document.body.classList.contains('authenticated')&&document.querySelector('#sidebar-project-list button')?'ready':'waiting'",2:"document.querySelector('#project-title').textContent==='Plánovaný projekt'&&!document.querySelector('#project-view').hidden?'ready':'waiting'",3:"!document.querySelector('#plan-panel').hidden&&document.querySelectorAll('.roadmap-node').length===3?'ready':'waiting'",4:"document.querySelectorAll('.roadmap-node').length===2?'ready':'waiting'",5:"document.querySelector('#plan-detail h3').textContent.includes('UI-01')||document.querySelector('#plan-detail h3').textContent.includes('DOC-01')?'ready':'waiting'"}
 view.page().runJavaScript(checks[phase],result)
timer=QTimer();timer.timeout.connect(poll);timer.start(100)
view.load(QUrl(os.environ['WORKSPACE_SMOKE_URL']));view.show();sys.exit(app.exec())
"""
        result = subprocess.run([sys.executable, '-c', code], env=dict(os.environ,
            WORKSPACE_SMOKE_KEY=self.token, WORKSPACE_SMOKE_URL='https://'+self.authority+'/',
            WORKSPACE_PROJECT=project), capture_output=True, text=True, timeout=45)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('project plan smoke: main graph, subgraph and keyboard detail OK', result.stdout)

    @unittest.skipUnless(os.environ.get('M0_DESKTOP_TEST') == '1', 'Requires real Qt/WebEngine')
    def test_real_browser_renders_profiled_milestones_descriptions_and_cross_lane_edge(self):
        project = self.create_profiled_roadmap_project()
        import sys
        code = r"""
import json, os, sys
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
app=QApplication([]);view=QWebEngineView();view.resize(1200,800)
view.page().certificateError.connect(lambda error:error.acceptCertificate())
phase=0;ticks=0;key=os.environ['WORKSPACE_SMOKE_KEY'];project=os.environ['WORKSPACE_PROJECT']
def run(script): view.page().runJavaScript(script)
def finish(message,code=1): print(message,flush=True);app.exit(code)
def result(value):
 global phase
 if isinstance(value,str) and value.startswith('FAIL:'): finish(value);return
 if value!='ready': return
 if phase==0: phase=1;run("document.querySelector('#access-key').value="+json.dumps(key)+";document.querySelector('#login-form').requestSubmit();")
 elif phase==1: phase=2;run("[...document.querySelectorAll('#sidebar-project-list button')].find(b=>b.dataset.id==="+json.dumps(project)+").click();")
 elif phase==2: phase=3;run("document.querySelector('#plan-tab').click();")
 elif phase==3: phase=4;run("document.querySelector('#sidebar-plan-hierarchy>li>button').click();")
 elif phase==4: phase=5;run("document.querySelector('.plan-task-card').click();")
 elif phase==5: phase=6;run("document.querySelector('#sidebar-plan-hierarchy>li>ul button').click();")
 elif phase==6: finish('profiled roadmap smoke: tree, milestone tasks, checklist and batch narrowing OK',0)
def poll():
 global ticks
 ticks+=1
 if ticks>350: finish('profiled roadmap timeout at '+str(phase));return
 checks={0:"document.querySelector('#login-form')&&!document.body.classList.contains('authenticated')?'ready':'waiting'",1:"document.body.classList.contains('authenticated')&&document.querySelector('#sidebar-project-list button')?'ready':'waiting'",2:"document.querySelector('#project-title').textContent==='Milníková roadmapa'&&!document.querySelector('#project-view').hidden?'ready':'waiting'",3:"(()=>{if(document.querySelector('#plan-panel').hidden)return'waiting';const labels=document.querySelectorAll('.plan-milestone-label'),cards=document.querySelectorAll('.plan-batch-card'),edges=document.querySelectorAll('.plan-roadmap-edges path'),graph=document.querySelector('#plan-graph'),tree=document.querySelector('#sidebar-plan-tree');if(labels.length!==2||cards.length!==2||edges.length!==1)return'FAIL: wrong root roadmap shape';if(!labels[0].textContent.includes('Importovat původní projektové podklady.')||!cards[1].textContent.includes('Navázat na import z prvního milníku.'))return'FAIL: descriptions missing';if(graph.textContent.includes('TASK-01'))return'FAIL: task rendered in root graph';if(!tree.textContent.includes('/')||tree.querySelectorAll('#sidebar-plan-hierarchy>li').length!==2||tree.querySelectorAll('#sidebar-plan-hierarchy>li>ul button').length!==2||tree.textContent.includes('TASK-01'))return'FAIL: wrong roadmap tree';if(getComputedStyle(labels[0]).position!=='sticky')return'FAIL: milestone label is not sticky';if(graph.scrollWidth<=graph.clientWidth)return'FAIL: roadmap is not horizontally scrollable';return'ready'})()",4:"(()=>{const lanes=document.querySelectorAll('.plan-batch-lane'),tasks=document.querySelectorAll('.plan-task-card');return lanes.length===1&&tasks.length===1&&tasks[0].textContent.includes('TASK-01')&&tasks[0].textContent.includes('Podmínky: 1/2')?'ready':'FAIL: milestone task view missing'})()",5:"document.querySelector('#plan-detail h3').textContent.includes('TASK-01')&&document.querySelector('#plan-detail').textContent.includes('☑ Import zachová původní bajty.')&&document.querySelector('#plan-detail').textContent.includes('☐ Náhled nevykreslí aktivní HTML.')?'ready':'waiting'",6:"document.querySelectorAll('.plan-batch-lane').length===1&&document.querySelectorAll('.plan-task-card').length===1?'ready':'FAIL: batch narrowing failed'"}
 view.page().runJavaScript(checks[phase],result)
timer=QTimer();timer.timeout.connect(poll);timer.start(100)
view.load(QUrl(os.environ['WORKSPACE_SMOKE_URL']));view.show();sys.exit(app.exec())
"""
        result = subprocess.run([sys.executable, '-c', code], env=dict(os.environ,
            WORKSPACE_SMOKE_KEY=self.token, WORKSPACE_SMOKE_URL='https://'+self.authority+'/',
            WORKSPACE_PROJECT=project), capture_output=True, text=True, timeout=45)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('profiled roadmap smoke: tree, milestone tasks, checklist and batch narrowing OK',
                      result.stdout)

    @unittest.skipUnless(os.environ.get('M0_DESKTOP_TEST') == '1', 'Requires real Qt/WebEngine')
    def test_real_browser_login_catalog_and_logout(self):
        import sys
        # Accept only the ephemeral test certificate, never a production TLS policy.
        code = r"""
import json, os, sys
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
app=QApplication([]); view=QWebEngineView(); view.resize(1000,750)
view.page().certificateError.connect(lambda error:error.acceptCertificate())
phase=0; ticks=0
key=os.environ['WORKSPACE_SMOKE_KEY']
def result(value):
 global phase
 if phase==0 and value=='ready':
  phase=1
  view.page().runJavaScript("document.querySelector('#access-key').value="+json.dumps(key)+";document.querySelector('#login-form').requestSubmit();")
 elif phase==1 and value=='loaded':
  phase=2
  view.page().runJavaScript("document.querySelector('#logout').click();")
 elif phase==2 and value=='ready':
  print('web smoke: login, catalog and logout OK');app.exit(0)
def poll():
 global ticks
 ticks+=1
 if ticks>150: app.exit(1);return
 view.page().runJavaScript("document.querySelector('#login-form') ? (document.body.classList.contains('authenticated') ? (document.querySelector('#project-status').textContent==='Zatím nemáte žádný projekt.' && !document.querySelector('#backend-metrics-indicator').hidden?'loaded':'waiting') : 'ready') : 'waiting'",result)
timer=QTimer();timer.timeout.connect(poll);timer.start(100)
view.load(QUrl(os.environ['WORKSPACE_SMOKE_URL']));view.show()
sys.exit(app.exec())
"""
        result = subprocess.run([sys.executable, '-c', code], env=dict(os.environ,
            WORKSPACE_SMOKE_KEY=self.token, WORKSPACE_SMOKE_URL='https://'+self.authority+'/'),
            capture_output=True, text=True, timeout=25)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('web smoke: login, catalog and logout OK', result.stdout)

    @unittest.skipUnless(os.environ.get('M0_DESKTOP_TEST') == '1', 'Requires real Qt/WebEngine')
    def test_real_mobile_browser_import_catalog_preview_and_keyboard_drawer(self):
        title = 'Český projekt s velmi dlouhým názvem ' + 'bez-mezer-' * 14
        _, data, _ = self.create_project(title)
        project = json.loads(data)
        source = request_from_bytes(project['id'], project['commit_id'], 'mobile.md',
                                    b'# Mobilni nahled\nBezpecny text.', 'Mobilní podklad',
                                    'Dlouhý popis pro telefon', ['mobile'], 'project')
        code, _, _ = self.request(path='/v1/sources/import', body=json.dumps({
            'operation_id': str(uuid4()), 'source': source}))
        self.assertEqual(code, 200)
        archive = self.notebook_archive()
        import sys
        code = r"""
import json, os, sys
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
app=QApplication([]);view=QWebEngineView();view.resize(390,844)
view.page().certificateError.connect(lambda error:error.acceptCertificate())
phase=0;ticks=0;key=os.environ['WORKSPACE_SMOKE_KEY'];archive=os.environ['WORKSPACE_NOTEBOOK_ARCHIVE']
def run(script): view.page().runJavaScript(script)
def finish(message,code=1): print(message);app.exit(code)
def result(value):
 global phase
 if isinstance(value,str) and value.startswith('FAIL:'): finish(value);return
 if value!='ready': return
 if phase==0:
  phase=1;run("document.querySelector('#access-key').value="+json.dumps(key)+";document.querySelector('#login-form').requestSubmit();")
 elif phase==1:
  phase=2;run("document.querySelector('#open-notebooklm-import').click();document.querySelector('#notebooklm-archive').value="+json.dumps(archive)+";document.querySelector('#notebooklm-load').click();")
 elif phase==2:
  phase=3;run("document.querySelector('#notebooklm-plan').click();")
 elif phase==3:
  phase=4;run("const c=document.querySelector('#notebooklm-confirm');c.checked=true;c.dispatchEvent(new Event('change',{bubbles:true}));document.querySelector('.project-card').click();")
 elif phase==4:
  phase=5;run("document.querySelector('#mobile-sidebar-toggle').click();")
 elif phase==5:
  phase=6;run("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));")
 elif phase==6:
  phase=7;run("document.querySelector('#mobile-sidebar-toggle').click();")
 elif phase==7:
  phase=8;run("document.querySelector('#sidebar-artifact-list button').click();")
 elif phase==8:
  phase=9;run("document.querySelector('#mobile-sidebar-toggle').click();")
 elif phase==9:
  phase=10;run("document.querySelector('#logout').click();")
 elif phase==10: finish('mobile web smoke: import plan, catalog, keyboard drawer and preview OK',0)
def poll():
 global ticks
 ticks+=1
 if ticks>450: finish('mobile web smoke timeout at phase '+str(phase));return
 checks={
 0:"document.querySelector('#login-form')&&!document.body.classList.contains('authenticated')?'ready':'waiting'",
 1:"(()=>{if(!document.body.classList.contains('authenticated')||document.querySelectorAll('.project-card').length!==1)return'waiting';if(innerWidth!==390)return'FAIL: wrong viewport '+innerWidth;if(document.documentElement.scrollWidth>document.documentElement.clientWidth)return'FAIL: home overflow';const b=document.querySelector('#mobile-sidebar-toggle');if(getComputedStyle(b).display==='none'||parseFloat(getComputedStyle(b).minHeight)<44)return'FAIL: touch target';return'ready'})()",
 2:"!document.querySelector('#notebooklm-import-view').hidden&&document.querySelector('#notebooklm-selection')&&!document.querySelector('#notebooklm-selection').disabled?'ready':'waiting'",
 3:"(()=>{const row=document.querySelector('#notebooklm-confirm-row'),destination=document.querySelector('#notebooklm-destination');if(row.hidden)return'waiting';if(!destination.textContent.startsWith('/'))return'FAIL: target path missing';if(document.documentElement.scrollWidth>document.documentElement.clientWidth)return'FAIL: import overflow';return'ready'})()",
 4:"(()=>{if(document.querySelector('#project-view').hidden||!document.querySelector('#sidebar-artifact-list button'))return'waiting';const form=document.querySelector('#chat-composer'),action=document.querySelector('#task-action'),submit=document.querySelector('#chat-submit'),control=document.querySelector('label[for=chat-mode]'),label=control.querySelector('span'),currentPrompt=document.querySelector('#task-source-current-prompt'),output=document.querySelector('#task-output-kind');if(form.hidden)return'FAIL: prompt hidden';if(document.querySelector('#prompt-widget-toggle')||document.querySelector('#task-search-editor'))return'FAIL: obsolete prompt control';renderProjectHistory({entries:Array.from({length:8},(_,i)=>({subject:'Změna '+i,date:'2026-10-21T00:00:00Z',author:'Test',commit_id:String(i).padStart(8,'0')})),truncated:false});renderProjectOverview({status:'ready',items:Array.from({length:8},(_,i)=>({title:'Úkol '+i,checked:false,depth:0})),completed:0,total:8,truncated:false});const history=document.querySelector('#project-overview-history-list'),tasks=document.querySelector('#project-overview-task-list'),historyCard=document.querySelector('.project-overview-history'),taskCard=document.querySelector('.project-overview-tasks');if(history.children.length!==5||tasks.children.length!==5)return'FAIL: mobile overview limit';if(getComputedStyle(history).overflowY!=='visible'||getComputedStyle(tasks).overflowY!=='visible'||getComputedStyle(historyCard).overflowY!=='visible'||getComputedStyle(taskCard).overflowY!=='visible')return'FAIL: nested mobile overview scroll';action.value='search';action.dispatchEvent(new Event('change',{bubbles:true}));if(currentPrompt.hidden||output.value!=='conversation'||!output.disabled)return'FAIL: search contract';if(document.documentElement.scrollWidth>document.documentElement.clientWidth)return'FAIL: prompt overflow';const formRect=form.getBoundingClientRect(),submitRect=submit.getBoundingClientRect(),controlRect=control.getBoundingClientRect(),labelRect=label.getBoundingClientRect();if(controlRect.height<44||labelRect.top<controlRect.top||labelRect.bottom>controlRect.bottom)return'FAIL: embedded label geometry';if(submitRect.left<formRect.left||submitRect.right>formRect.right+1||submitRect.width<44||submitRect.height<44)return'FAIL: prompt submit geometry '+JSON.stringify({form:[formRect.left,formRect.right],submit:[submitRect.left,submitRect.right,submitRect.width,submitRect.height]});action.value='answer';action.dispatchEvent(new Event('change',{bubbles:true}));return'ready'})()",
 5:"(()=>{const b=document.querySelector('#mobile-sidebar-toggle'),s=document.querySelector('#workspace-sidebar');if(b.getAttribute('aria-expanded')!=='true')return'waiting';if(s.inert)return'FAIL: open drawer inert';return'ready'})()",
 6:"(()=>{const b=document.querySelector('#mobile-sidebar-toggle'),s=document.querySelector('#workspace-sidebar');if(b.getAttribute('aria-expanded')!=='false')return'waiting';if(!s.inert)return'FAIL: closed drawer focusable';if(document.activeElement!==b)return'FAIL: drawer focus not restored';return'ready'})()",
 7:"document.querySelector('#mobile-sidebar-toggle').getAttribute('aria-expanded')==='true'?'ready':'waiting'",
 8:"(()=>{if(document.querySelector('#preview-title').textContent!=='Mobilní podklad')return'waiting';const currentFile=document.querySelector('#task-source-current-file');if(currentFile.hidden||!currentFile.textContent.includes('Mobilní podklad'))return'FAIL: current file input missing';if(document.documentElement.scrollWidth>document.documentElement.clientWidth)return'FAIL: preview overflow';const s=document.querySelector('#workspace-sidebar');if(!s.inert)return'FAIL: selected drawer focusable';return'ready'})()",
 9:"document.querySelector('#mobile-sidebar-toggle').getAttribute('aria-expanded')==='true'?'ready':'waiting'",
 10:"document.querySelector('#login-form')&&!document.body.classList.contains('authenticated')?'ready':'waiting'"}
 view.page().runJavaScript(checks[phase],result)
timer=QTimer();timer.timeout.connect(poll);timer.start(100)
view.load(QUrl(os.environ['WORKSPACE_SMOKE_URL']));view.show();sys.exit(app.exec())
"""
        result = subprocess.run([sys.executable, '-c', code], env=dict(
            os.environ, WORKSPACE_SMOKE_KEY=self.token,
            WORKSPACE_SMOKE_URL='https://'+self.authority+'/',
            WORKSPACE_NOTEBOOK_ARCHIVE=str(archive)), capture_output=True, text=True,
            timeout=55)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('mobile web smoke: import plan, catalog, keyboard drawer and preview OK', result.stdout)


class NetworkPrivacyTests(unittest.TestCase):
    def test_local_only_catalog_open_and_preview_with_real_git(self):
        fixture = test_projects.ProjectTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        projects = Projects(fixture.node_path, network=True)
        self.assertTrue(projects.catalog()[0]['available'])
        self.assertEqual(projects.open(ENTITY)['id'],ENTITY)
        meta = metadata(); meta['privacy']='local-only'
        (fixture.gits[0].root/'artifacts'/ENTITY/'note.md').write_bytes(markdown(meta))
        head = fixture.gits[0].commit('Local only')
        self.assertNotIn(ENTITY, str(projects.catalog()))
        self.assertNotIn(ENTITY, str(projects.list()))
        with self.assertRaises(ValueError): projects.open(ENTITY)
        with self.assertRaises(ValueError): projects.preview(ENTITY,ENTITY,head)
        # The native/local boundary retains access.
        self.assertEqual(fixture.projects.open(ENTITY)['id'],ENTITY)

class BootstrapTests(unittest.TestCase):
    def test_repeated_initialization_preserves_identity_key_and_registration(self):
        from spikes.web_bootstrap import initialize
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            initialize(root)
            before={p.name:p.read_bytes() for p in root.iterdir()}
            initialize(root)
            self.assertEqual(before,{p.name:p.read_bytes() for p in root.iterdir()})
            for p in root.iterdir(): self.assertEqual(p.stat().st_mode & 0o777,0o600)
            (root/'access-key').write_text('corrupt')
            with self.assertRaises(ValueError): initialize(root)
            self.assertEqual((root/'access-key').read_text(),'corrupt')
