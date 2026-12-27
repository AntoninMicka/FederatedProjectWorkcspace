# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Long runs, peers and local requests have separate capacity (AUDIT-B10-T2/T3)."""
import unittest
from unittest.mock import patch

from spikes.local_api import running_api
from spikes.task_stream import observer
from tests import test_http_owner_queue as queue

LONG = ('/v1/project-publication/publish/confirm', '/v1/chat/send', '/v1/monitoring/run', '/v1/julia/publish')
LOCAL = (('/v1/projects/open', dict(project_id=queue.A)), ('/v1/node-telemetry/status', {}),
         ('/v1/tasks/cancel', {}), ('/v1/project-publication/publish/cancel', dict(project_id=queue.A)))
PEERS = ('/v1/federation/content-state', '/v1/federation/content-sync', '/v1/federation/catalog',
         '/v1/federation/probe')


class RunCapacityTests(unittest.TestCase):
    setUp = queue.OwnerQueueTests.setUp
    finish = queue.OwnerQueueTests.finish
    post = queue.OwnerQueueTests.post
    start = queue.OwnerQueueTests.start

    def hold(self, server, *paths):
        before = len(self.gate.order)
        for path in paths: self.start(server, path, hold=True)
        self.assertTrue(queue.eventually(lambda: len(self.gate.order) == before + len(paths)))

    def test_four_long_operations_leave_local_and_peer_requests_available(self):
        for reserve in (False, True):
            with self.subTest(reserve=reserve):
                self.setUp(); self.gate.handler.reserve_ui_worker = reserve
                with running_api('http', handler=self.gate.handler) as server:
                    self.hold(server, *LONG)
                    for path, body in LOCAL: self.assertEqual(self.post(server, path, **body)[0], 200, path)
                    for path in PEERS: self.assertEqual(self.post(server, path)[0], 200, path)
                    self.gate.release.set()
                    self.assertTrue(queue.eventually(lambda: server.active_worker_count() == 0))
                    for _ in range(server.worker_limit + 1):
                        self.assertEqual(self.post(server, '/v1/projects')[0], 200)

    def test_flood_from_peers_is_bounded_and_does_not_block_local_requests(self):
        with running_api('http', handler=self.gate.handler) as server:
            self.hold(server, *PEERS[:3])
            status, answer = self.post(server, PEERS[3])
            self.assertEqual((status, answer['outcome'], answer['busy_resource']),
                             (503, 'not-started', 'incoming-capacity'))
            for path, body in LOCAL: self.assertEqual(self.post(server, path, **body)[0], 200, path)
            self.gate.release.set()

    def test_exhausted_run_capacity_refuses_before_start_and_is_returned(self):
        with patch('spikes.local_api.MAX_EXECUTIONS', 1), \
                running_api('http', handler=self.gate.handler) as server:
            self.hold(server, LONG[0])
            status, answer = self.post(server, LONG[1], mark='refused')
            self.assertEqual((status, answer['outcome'], answer['busy_resource']),
                             (503, 'not-started', 'execution-capacity'))
            self.assertNotIn('refused', self.gate.order)
            for path, body in LOCAL: self.assertEqual(self.post(server, path, **body)[0], 200, path)
            self.gate.release.set()
            self.assertTrue(queue.eventually(lambda: self.post(server, LONG[1])[0] == 200))

    def test_departed_observer_does_not_stop_the_run(self):
        frames, finished = [], []
        def emit(value):
            if value['type'] == 'result': finished.append(value)
            frames.append(value)
            if len(frames) > 1: raise BrokenPipeError()
        observe = observer(emit)
        for index in range(4): observe(dict(type='delta', delta=str(index)))
        observe(dict(type='result', result={}))
        self.assertEqual([f['type'] for f in frames], ['delta', 'delta', 'result'])
        self.assertEqual(len(finished), 1)


if __name__ == '__main__':
    unittest.main()
