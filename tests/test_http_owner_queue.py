# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Independent HTTP owners, bounded waiting and truthful diagnostics (AUDIT-B9)."""
import http.client
import json
import socket
import threading
import time
import unittest
from uuid import uuid4

from spikes.http_admission_policy import (LANES, PEER_ROUTES, PROJECT_ROUTES, ROUTE_LANES,
                                          STREAM_ROUTES, request_lane)
from spikes.local_api import Handler, running_api
from spikes.request_ownership import OwnerLane

BASE = '/v1/project-publication/'
A, B = str(uuid4()), str(uuid4())


def eventually(condition, timeout=3):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition(): return True
        time.sleep(.01)
    return False


class Gate:
    """A handler whose requests with ``hold`` stay in dispatch until released."""
    def __init__(self):
        self.release, self.order, self.held = threading.Event(), [], threading.Event()
        gate = self
        class GatedHandler(Handler):
            post_paths = frozenset(ROUTE_LANES)
            def dispatch(self, request):
                gate.order.append(request.get('mark', self.path))
                if request.get('hold'):
                    gate.held.set()
                    if not gate.release.wait(15): raise AssertionError('Not released')
                return self.reply(200, {'mark': request.get('mark')})
        self.handler = GatedHandler


class OwnerQueueTests(unittest.TestCase):
    def setUp(self):
        self.gate = Gate(); self.threads = []
        self.addCleanup(self.finish)

    def finish(self):
        self.gate.release.set()
        for thread in self.threads: thread.join(10)

    def post(self, server, path, **body):
        connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=15)
        try:
            connection.request('POST', path, body=json.dumps(body), headers={
                'Authorization': 'Bearer ' + server.token, 'Content-Type': 'application/json'})
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally: connection.close()

    def start(self, server, path, **body):
        result = []
        def run():
            try: result.append(self.post(server, path, **body))
            except OSError as exc: result.append(exc)
        thread = threading.Thread(target=run); self.threads.append(thread); thread.start()
        return result

    def hold(self, server, path, **body):
        result = self.start(server, path, hold=True, **body)
        self.assertTrue(self.gate.held.wait(5)); return result

    def raw(self, server, path, body, length=None):
        client = socket.create_connection(('127.0.0.1', server.server_port), timeout=5)
        client.sendall((f'POST {path} HTTP/1.0\r\nHost: 127.0.0.1:{server.server_port}\r\n'
                        f'Authorization: Bearer {server.token}\r\nContent-Type: application/json\r\n'
                        f'Content-Length: {length or len(body)}\r\n\r\n').encode() + body)
        return client

    def test_publication_of_one_project_blocks_no_other_owner(self):
        with running_api('http', handler=self.gate.handler) as server:
            self.hold(server, BASE + 'publish/confirm', project_id=A)
            for path, project in ((BASE + 'publish/cancel', A), (BASE + 'publish/status', A),
                                  (BASE + 'pages/save', B), ('/v1/projects/open', B),
                                  ('/v1/artifacts/editor/save', B)):
                body = {'document': {'project_id': project}} if path.endswith('editor/save') else {'project_id': project}
                with self.subTest(path=path):
                    started = time.monotonic()
                    self.assertEqual(self.post(server, path, **body)[0], 200)
                    self.assertLess(time.monotonic() - started, 2)
            self.gate.release.set()

    def test_colliding_operations_both_succeed_in_order(self):
        with running_api('http', handler=self.gate.handler) as server:
            path = BASE + 'pages/save'
            first = self.hold(server, path, project_id=A, mark=0)
            rest = []
            for mark in (1, 2, 3):
                rest.append(self.start(server, path, project_id=A, mark=mark))
                self.assertTrue(eventually(lambda: server.http_diagnostics()['waiting_requests'] == mark))
            self.assertEqual(self.gate.order, [0])
            self.gate.release.set()
            self.assertTrue(eventually(lambda: first and all(rest)))
            self.assertEqual([r[0][0] for r in [first, *rest]], [200] * 4)
            self.assertEqual(self.gate.order, [0, 1, 2, 3])

    def test_waiting_requests_keep_workers_free_and_overflow_is_refused_unstarted(self):
        with running_api('http', handler=self.gate.handler) as server:
            path = BASE + 'pages/save'
            self.hold(server, path, project_id=A, mark='owner')
            waiting = [self.start(server, path, project_id=A, mark='waiting') for _ in range(8)]
            self.assertTrue(eventually(lambda: server.http_diagnostics()['waiting_requests'] == 8))
            self.assertEqual(self.post(server, path, project_id=B, mark='other')[0], 200)
            status, payload = self.post(server, path, project_id=A, mark='overflow')
            self.assertEqual((status, payload['outcome']), (503, 'not-started'))
            self.assertNotIn('overflow', self.gate.order)
            self.gate.release.set()
            self.assertTrue(eventually(lambda: all(waiting)))
            self.assertTrue(all(r[0][0] == 200 for r in waiting))
            self.assertTrue(eventually(lambda: server.http_diagnostics()['waiting_requests'] == 0))
            self.assertEqual(self.post(server, path, project_id=A)[0], 200)

    def test_request_of_a_client_that_left_is_never_dispatched(self):
        with running_api('http', handler=self.gate.handler) as server:
            path = BASE + 'pages/save'
            self.hold(server, path, project_id=A, mark='owner')
            client = self.raw(server, path, json.dumps({'project_id': A, 'mark': 'gone'}).encode())
            self.assertTrue(eventually(lambda: server.http_diagnostics()['waiting_requests'] == 1))
            client.close()
            self.assertTrue(eventually(lambda: server.http_diagnostics()['waiting_requests'] == 0))
            self.gate.release.set()
            self.assertEqual(self.post(server, path, project_id=A, mark='next')[0], 200)
            self.assertEqual(self.gate.order, ['owner', 'next'])

    def test_incomplete_body_holds_no_owner(self):
        with running_api('http', handler=self.gate.handler) as server:
            for path in (BASE + 'publish/confirm', BASE + 'pages/save', '/v1/administration'):
                with self.subTest(path=path):
                    client = self.raw(server, path, b'{"project_id"', length=200)
                    try:
                        self.assertTrue(eventually(lambda: any(
                            r['kind'] == 'request-body' and r['stage'] == 'reading' for r in server.http_diagnostics()['requests'])))
                        self.assertEqual(self.post(server, path, project_id=A)[0], 200)
                    finally: client.close()

    def test_diagnostics_name_phase_owner_and_awaited_owner(self):
        operation = str(uuid4())
        with running_api('http', handler=self.gate.handler) as server:
            path = BASE + 'publish/confirm'
            self.hold(server, path, project_id=A, operation_id=operation, secret='not-for-diagnostics')
            self.start(server, path, project_id=B)
            self.assertTrue(eventually(lambda: server.http_diagnostics()['waiting_requests'] == 1))
            value = server.http_diagnostics(); requests = {r['stage']: r for r in value['requests']}
            owner, waiting = requests['processing'], requests['waiting']
            self.assertEqual(owner['operation_id'], operation)
            self.assertIn('held_ms', owner); self.assertIn('waited_ms', owner)
            self.assertEqual(waiting['waiting_for'], ROUTE_LANES[path] + '_lane')
            self.assertNotIn('not-for-diagnostics', json.dumps(value))
            self.gate.release.set()

    def test_every_lane_reports_processing_while_it_is_held(self):
        examples = {}
        for path, lane in sorted(ROUTE_LANES.items()):
            if path not in PEER_ROUTES | STREAM_ROUTES | set(PROJECT_ROUTES): examples.setdefault(lane, path)
        for lane, path in examples.items():
            with self.subTest(lane=lane):
                self.gate = Gate(); self.addCleanup(self.gate.release.set)
                with running_api('http', handler=self.gate.handler) as server:
                    self.hold(server, path)
                    held = [r for r in server.http_diagnostics()['requests'] if 'held_ms' in r]
                    self.assertEqual([r['stage'] for r in held], ['processing'], path)
                    self.assertEqual(held[0]['kind'].removesuffix('_lane'), lane)
                    self.gate.release.set()

    def test_every_route_has_a_declared_owner(self):
        self.assertNotIn('application', ROUTE_LANES.values())
        for path in ROUTE_LANES: self.assertIn(request_lane(path).removesuffix('_lane'), {*LANES, 'project'})

    def test_closed_lane_refuses_waiters(self):
        lane, result = OwnerLane(), []
        self.assertTrue(lane.acquire())
        thread = threading.Thread(target=lambda: result.append(lane.acquire(timeout=10))); thread.start()
        self.assertTrue(eventually(lambda: lane.waiting_count() == 1))
        lane.close(); thread.join(2)
        self.assertEqual(result, [False]); lane.release()


if __name__ == '__main__':
    unittest.main()
