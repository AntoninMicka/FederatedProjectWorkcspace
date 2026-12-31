# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
#
"""M0 transport comparison, not an application server. Linux only; no persistence."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
import hmac
import gzip
import json
import logging
import os
from pathlib import Path
import secrets
import socket
import ssl
from socketserver import ThreadingMixIn
import stat
import tempfile
import threading
import time

from spikes.http_request_budget import RequestReadTimeout, request_reader
from spikes.http_ingress import HeaderAdmission
from spikes.backend_availability import BackendAvailability
from spikes.http_admission_policy import LANES, ROUTE_LANES, PROJECT_ROUTES, PROJECT_READ_ROUTES, PEER_ROUTES, EXECUTION_LANES, RESERVED_ROUTES, ACTION_LANES, DIAGNOSTIC_ACTIONS, STREAM_ROUTES, SERVICE_ROUTES, request_lane
from spikes.request_ownership import BoundedWaitingLane, OwnerLane, ProjectLanes, ProjectBusy, bounded_project_requests

from spikes import bridge_protocol
from spikes.metadata import parse_json, UnsupportedVersion, ValidationError, version_error_scope


def _accepts_project_gzip(headers):
    accepted = False
    for line in headers.get_all('Accept-Encoding', []):
        for item in line.split(','):
            parts = [part.strip().lower() for part in item.split(';')]
            if parts[0] != 'gzip':
                continue
            quality = 1.0
            try:
                for parameter in parts[1:]:
                    if parameter.startswith('q='):
                        quality = float(parameter[2:])
            except ValueError:
                continue
            if quality == 0:
                return False
            accepted = accepted or 0 < quality <= 1
    return accepted

MAX_BODY = 4096
MAX_HTTP_WORKERS = 4
REQUEST_LANE_TIMEOUT = 2
# AUDIT-B9-T3: an ordinary operation outlasts 100 ms, so a colliding request
# waits for its owner. While it waits it holds no worker capacity; these two
# limits bound the parked threads and the total time before a typed refusal.
OWNER_WAIT_TIMEOUT = 20
MAX_WAITING_REQUESTS = 16
# AUDIT-B10: long runs and authenticated peers use capacity of their own. Local
# requests and other nodes therefore cannot push each other out of the pool.
MAX_EXECUTIONS = 6
MAX_PEER_REQUESTS = 3
SHUTDOWN_GRACE_SECONDS = 225


# Typed cross-process state (contract K6); the text stays for older clients.
SERVER_BUSY = {'error': 'server busy', 'code': 'server_busy'}

# Rejections that may stem from validated content; auth/size/route errors never do.
VERSION_ERROR_CODES = frozenset({400, 409, 422, 426})


class BoundedHTTPServer(ThreadingMixIn, HTTPServer):
    """Bounded HTTP workers; handlers retain one socket and response owner."""
    daemon_threads = True
    block_on_close = False

    def __init__(self, server_address, handler, *, max_workers=MAX_HTTP_WORKERS,
                 lane_timeout=REQUEST_LANE_TIMEOUT,
                 shutdown_timeout=SHUTDOWN_GRACE_SECONDS):
        if type(max_workers) is not int or max_workers < 2:
            raise ValueError('HTTP server requires at least two bounded workers')
        if not isinstance(lane_timeout, (int, float)) or lane_timeout <= 0:
            raise ValueError('Request lane timeout must be positive')
        if not isinstance(shutdown_timeout, (int, float)) or shutdown_timeout <= 0:
            raise ValueError('Shutdown timeout must be positive')
        reserve_ui = bool(getattr(handler, 'reserve_ui_worker', False))
        self.worker_limit = max_workers + int(reserve_ui)
        self.post_slots = threading.BoundedSemaphore(max_workers) if reserve_ui else None
        self._worker_slots = threading.BoundedSemaphore(max_workers + int(reserve_ui))
        self._ordinary_worker_slots = threading.BoundedSemaphore(max_workers)
        for name in LANES:
            setattr(self, name + '_lane', OwnerLane())
        # One queued IDE operation absorbs ordinary cross-client overlap.
        # Never let multiple waiting requests consume the entire worker pool.
        self.ide_queue_lane = BoundedWaitingLane()
        # Discovery only reads committed snapshots and native shared checkpoints.
        # Keep one ordinary worker available even in a minimum-size pool.
        self.ide_status_lane = OwnerLane(max_workers - 1)
        self.project_read_lane = OwnerLane(max_workers - 1)
        # Publication views read committed snapshots and stored receipts.
        self.publication_read_lane = OwnerLane(max_workers - 1)
        # Queue status takes only shared queue/journal locks (AUDIT-B2-T1).
        self.task_queue_status_lane = OwnerLane(max_workers - 1)
        # RSS view reads a short cache snapshot, never the network (AUDIT-B2-T2).
        self.rss_view_lane = OwnerLane(max_workers - 1)
        self.backend_availability = BackendAvailability()
        self.project_lanes = ProjectLanes()
        self.request_lane_timeout = lane_timeout
        # An explicit lane timeout bounds the owner queue as well.
        self.owner_wait_timeout = (OWNER_WAIT_TIMEOUT if lane_timeout == REQUEST_LANE_TIMEOUT
                                   else lane_timeout)
        self._waiting_requests = 0
        self.execution_slots = threading.BoundedSemaphore(MAX_EXECUTIONS)
        self.peer_slots = threading.BoundedSemaphore(MAX_PEER_REQUESTS)
        self.shutdown_timeout = shutdown_timeout
        self.shutdown_clean = None
        self._worker_condition = threading.Condition()
        self._active_requests = set()
        self._request_details = {}
        self._admission_rejections = 0
        self._admission_open = True
        super().__init__(server_address, handler)
        self.header_admission = HeaderAdmission(self._dispatch_ready_request, self._reject_request,
            seconds=getattr(handler, 'request_read_seconds', 60),
            static_paths=getattr(handler, 'assets', {}))

    def process_request(self, request, client_address):
        with self._worker_condition:
            if not self._admission_open:
                self.shutdown_request(request)
                return
        self.header_admission.add(request, client_address)

    def _reject_request(self, request, *, code=503):
        with self._worker_condition:
            self._admission_rejections += 1
        payload = b'{"error":"server busy","code":"server_busy"}' if code == 503 else b'{"error":"request rejected"}'
        try:
            request.settimeout(.1)
            request.sendall(('HTTP/1.0 '+str(code)+' Request Rejected\r\n').encode() +
                b'Content-Type: application/json\r\nContent-Length: '+str(len(payload)).encode()+
                b'\r\nCache-Control: no-store\r\nRetry-After: 1\r\nConnection: close\r\n\r\n'+payload)
        except OSError:
            pass
        self.shutdown_request(request)

    def _dispatch_ready_request(self, request, client_address, reserved):
        with self._worker_condition:
            if not self._admission_open:
                self.shutdown_request(request)
                return
        ordinary = not reserved
        if ordinary and not self._ordinary_worker_slots.acquire(blocking=False):
            return self._reject_request(request)
        if not self._worker_slots.acquire(blocking=False):
            if ordinary:
                self._ordinary_worker_slots.release()
            logging.getLogger(__name__).warning(
                'http_admission_rejected reason=worker_limit requests=%s',
                self.http_diagnostics()['requests'])
            # No handler, authentication or dispatch ran. Give fetch a bounded
            # HTTP failure rather than an unexplained closed connection.
            return self._reject_request(request)
        with self._worker_condition:
            if not self._admission_open:
                self._worker_slots.release()
                if ordinary:
                    self._ordinary_worker_slots.release()
                self.shutdown_request(request)
                return
            self._active_requests.add(request)
            self._request_details[request] = {'kind': 'headers', 'stage': 'reading',
                                              'started': time.monotonic(), 'ordinary': ordinary}
        try:
            super().process_request(request, client_address)
        except BaseException:
            with self._worker_condition:
                self._active_requests.discard(request)
                self._request_details.pop(request, None)
                self._worker_condition.notify_all()
            self._worker_slots.release()
            if ordinary:
                self._ordinary_worker_slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self._worker_condition:
                self._active_requests.discard(request)
                item = self._request_details.pop(request, {})
                self._worker_condition.notify_all()
            # A parked request already returned its capacity.
            if item.get('capacity', True):
                self._release_worker(item.get('ordinary'))

    def _release_worker(self, ordinary):
        self._worker_slots.release()
        if ordinary:
            self._ordinary_worker_slots.release()

    def _acquire_worker(self, ordinary, deadline):
        def take(slots):
            return slots.acquire(timeout=max(0, deadline - time.monotonic()))
        if ordinary and not take(self._ordinary_worker_slots):
            return False
        if take(self._worker_slots):
            return True
        if ordinary:
            self._ordinary_worker_slots.release()
        return False

    def wait_for_owner(self, request, lane, seconds, *, post_slots=None, abandoned=None):
        """Queue for a busy owner without occupying HTTP worker capacity.

        Returns (acquired, post slot still held). Nothing ran yet, so a refusal
        is always "not started".
        """
        deadline = time.monotonic() + seconds
        with self._worker_condition:
            item = self._request_details.get(request)
            if item is None or self._waiting_requests >= MAX_WAITING_REQUESTS:
                return False, post_slots is not None
            self._waiting_requests += 1
            item['capacity'] = False
            ordinary = item['ordinary']
        self._release_worker(ordinary)
        if post_slots is not None:
            post_slots.release()
        granted = running = False
        try:
            granted = lane.acquire(timeout=seconds, abandoned=abandoned)
            running = granted and self._acquire_worker(ordinary, deadline)
            if running:
                with self._worker_condition:
                    item['capacity'] = True
                if post_slots is not None and not post_slots.acquire(
                        timeout=max(0, deadline - time.monotonic())):
                    running = False
                    post_slots = None
            else:
                post_slots = None
            return running, post_slots is not None
        finally:
            if granted and not running:
                lane.release()
            with self._worker_condition:
                self._waiting_requests -= 1

    @contextmanager
    def separate_capacity(self, handler, slots, resource):
        """Exchange the HTTP worker of a request for another bounded capacity.

        The thread stays the same; only the limit it counts against changes.
        """
        if not slots.acquire(blocking=False):
            raise ProjectBusy('Separate request capacity is exhausted',
                              outcome='not-started', resource=resource)
        try:
            with self._worker_condition:
                item = self._request_details.get(handler.request)
                moved = item is not None and item.get('capacity', True)
                if moved: item['capacity'] = False
            if moved: self._release_worker(item['ordinary'])
            if getattr(handler, '_post_slot', False):
                handler._post_slot = False; self.post_slots.release()
            yield
        finally:
            slots.release()

    def active_worker_count(self):
        with self._worker_condition:
            return len(self._active_requests)

    def http_diagnostics(self):
        with self._worker_condition:
            active = [{'kind': item['kind'], 'stage': item['stage'],
                       'operation': item.get('operation', 'unclassified'),
                       **({'action': item['action']} if 'action' in item else {}),
                       **({'project_id': item['project_id']} if 'project_id' in item else {}),
                       **({'operation_id': item['operation_id']} if 'operation_id' in item else {}),
                       **({'waiting_for': item['waiting_for']} if item['stage'] == 'waiting'
                          and 'waiting_for' in item else {}),
                       **({'waited_ms': item['waited_ms']} if 'waited_ms' in item else {}),
                       **({'held_ms': round((time.monotonic() - item['owned']) * 1000)}
                          if 'owned' in item else {}),
                       'elapsed_ms': round((time.monotonic() - item['started']) * 1000)}
                      for item in self._request_details.values()]
            rejected = self._admission_rejections
        return {'active_workers': self.active_worker_count(),
                'pending_headers': self.header_admission.count(),
                'worker_limit': self.worker_limit,
                'waiting_requests': self._waiting_requests,
                'admission_rejections': rejected,
                'requests': active,
                'ui_capacity_reserved': self.post_slots is not None,
                'lanes_busy': {name + '_lane': getattr(self, name + '_lane').locked()
                               for name in LANES}}

    def describe_request(self, request, kind, stage, operation=None, project_id=None):
        with self._worker_condition:
            item = self._request_details.get(request)
            if item is not None:
                item.update(kind=kind, stage=stage)
                if operation is not None:
                    item['operation'] = operation
                if project_id is not None:
                    item['project_id'] = project_id

    def describe_ownership(self, request, *, waiting_for=None, waited=None):
        """Who a request waits for, or since when it owns its lane."""
        with self._worker_condition:
            item = self._request_details.get(request)
            if item is None: return
            if waiting_for is not None: item['waiting_for'] = waiting_for
            if waited is not None:
                item['waited_ms'] = round(waited * 1000); item['owned'] = time.monotonic()

    def describe_request_operation(self, request, operation_id):
        with self._worker_condition:
            item = self._request_details.get(request)
            if item is not None: item['operation_id'] = operation_id

    def describe_request_action(self, request, path, body):
        action = body.get('action') if isinstance(body, dict) else None
        if not isinstance(action, str) or action not in DIAGNOSTIC_ACTIONS.get(path, ()):
            return
        with self._worker_condition:
            item = self._request_details.get(request)
            if item is not None:
                item['action'] = action

    def shutdown(self):
        with self._worker_condition:
            self._admission_open = False
        self._close_queues()
        self.header_admission.close()
        return super().shutdown()

    def _close_queues(self):
        """Refuse every request that only waits; running owners finish."""
        for name in LANES:
            getattr(self, name + '_lane').close()
        self.project_lanes.close()

    def server_close(self):
        self._close_queues()
        ingress_clean = self.header_admission.close()
        monitoring=getattr(self,'monitoring',None)
        monitoring_clean=monitoring.close() if monitoring else True
        deadline = time.monotonic() + self.shutdown_timeout
        with self._worker_condition:
            self._admission_open = False
            clean = self._worker_condition.wait_for(
                lambda: not self._active_requests,
                timeout=self.shutdown_timeout)
            active = tuple(self._active_requests)
        probe_clean = self.backend_availability.close(deadline - time.monotonic())
        # Background content receive jobs outlive their HTTP stream; an
        # unfinished one ends with the process like a killed receiver.
        from spikes.content_receive_jobs import JOBS, STATE_JOBS
        jobs_clean = JOBS.drain(deadline - time.monotonic())
        # Read-only state answers hold nothing to recover; still wait so no
        # job thread outlives the server that owns its administration.
        jobs_clean = STATE_JOBS.drain(deadline - time.monotonic()) and jobs_clean
        from spikes.publication_jobs import JOBS as PUBLICATION_JOBS
        jobs_clean = PUBLICATION_JOBS.drain(deadline - time.monotonic()) and jobs_clean
        self.shutdown_clean = (clean and probe_clean and monitoring_clean and ingress_clean
                               and jobs_clean)
        if not clean:
            for request in active:
                try:
                    request.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    request.close()
                except OSError:
                    pass
        super().server_close()


class Handler(BaseHTTPRequestHandler):
    # One request per connection; never accept pipelined mutations.
    protocol_version = 'HTTP/1.0'
    max_body = MAX_BODY
    request_read_seconds = 60

    def setup(self):
        self.request.settimeout(1)
        super().setup()
        self.rfile.close()
        elapsed = time.monotonic() - getattr(self.request, 'header_started', time.monotonic())
        self.rfile = request_reader(self.request, max(.001, self.request_read_seconds-elapsed))

    def log_message(self, *args):
        pass  # Do not log request URLs, headers, tokens or payloads.

    def log_error(self, format, *args):
        # BaseHTTPRequestHandler sends socket timeouts here, otherwise silently
        # discarded by log_message. Never interpolate its request/error text.
        reason = 'socket_timeout' if format.startswith('Request timed out') else 'http_error'
        logging.getLogger(__name__).warning('http_request_failed reason=%s', reason)

    def handle_one_request(self):
        with version_error_scope() as self.version_errors:
            return super().handle_one_request()

    def reply(self, code, payload):
        seen = getattr(self, 'version_errors', None)
        if seen and code in VERSION_ERROR_CODES and isinstance(payload, dict):
            # A route's generic rejection must not hide an unsupported version (K1).
            payload = dict(payload, **seen[-1].details())
        project_view = code == 200 and self.path == '/v1/projects/open'
        compact = project_view or code == 200 and self.path == '/v1/federation/rss-subscriptions'
        data = (json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode()
                if compact else json.dumps(payload).encode())
        compressed = False
        if project_view and len(data) >= 1024 and _accepts_project_gzip(self.headers):
            packed = gzip.compress(data, compresslevel=1, mtime=0)
            if len(packed) < len(data):
                data = packed; compressed = True
        self.close_connection = True
        self.send_response_only(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        if project_view:
            self.send_header('Vary', 'Accept-Encoding')
        if compressed:
            self.send_header('Content-Encoding', 'gzip')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Connection', 'close')
        if code == 503:
            self.send_header('Retry-After', '1')
        if self.path.startswith(bridge_protocol.ROUTE_PREFIX):
            self.send_header(bridge_protocol.HEADER, bridge_protocol.response_header())
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            # The browser can close an in-flight request while a page/profile
            # is shutting down. The response has no durable effect to recover.
            self.close_connection = True

    def send_error(self, code, message=None, explain=None):
        self.reply(code, {'error': 'request rejected'})

    def end_headers(self):
        super().end_headers()
        self.response_started = True

    def single(self, name):
        values = self.headers.get_all(name, [])
        return values[0] if len(values) == 1 else None

    post_paths = {'/v1/counter'}

    def authorized(self, auth):
        return hmac.compare_digest(auth.encode('utf-8'),
                                   ('Bearer ' + self.server.token).encode())

    def request_authority(self):
        authority = self.single('Host')
        return authority if authority == self.server.authority else None

    def request_origin(self, authority):
        return self.server.origin if authority == self.server.authority else None

    def dispatch(self, request):
        if request != {'action': 'increment'}:
            return self.send_error(400)
        self.server.counter += 1
        self.reply(200, {'value': self.server.counter})

    def _client_left(self):
        """True when the client closed its connection; nothing was dispatched.

        A queued request whose sender gave up must not run later. HTTP/1.0
        sends nothing after the body, so on TLS any further bytes are a close.
        """
        import select
        connection = self.connection
        connection = getattr(connection, 'transport', connection)
        try:
            if not select.select([connection], [], [], 0)[0]:
                return False
            if isinstance(connection, ssl.SSLSocket):
                return True
            return connection.recv(1, socket.MSG_PEEK) == b''
        except (OSError, ValueError):
            return True

    def _acquire_owner(self, lane, lane_name):
        """Take a lane; an audited application route may queue without a worker."""
        server = self.server
        queueable = (hasattr(server, 'wait_for_owner') and isinstance(lane, OwnerLane)
                     and self.command == 'POST' and self.path in ROUTE_LANES
                     and self.path not in PEER_ROUTES)
        started = time.monotonic()
        if not queueable:
            # The IDE lane has a single waiting slot. Other unaudited domains and
            # peers retain short admission waits and cannot park the HTTP pool.
            timeout = getattr(server, 'request_lane_timeout', REQUEST_LANE_TIMEOUT)
            if getattr(server, 'post_slots', None) is not None and lane_name != 'ide_queue_lane':
                timeout = min(0.1, timeout)
            acquired = lane.acquire(timeout=timeout)
        else:
            acquired = lane.acquire(blocking=False)
            if not acquired:
                server.describe_ownership(self.request, waiting_for=lane_name)
                held = server.post_slots if getattr(self, '_post_slot', False) else None
                acquired, self._post_slot = server.wait_for_owner(
                    self.request, lane, server.owner_wait_timeout,
                    post_slots=held, abandoned=self._client_left)
                if acquired and self._client_left():
                    lane.release(); acquired = False
        if acquired and hasattr(server, 'describe_ownership'):
            server.describe_ownership(self.request, waited=time.monotonic() - started)
        if not acquired:
            logging.getLogger(__name__).warning('http_request_busy lane=%s requests=%s',
                lane_name, (server.http_diagnostics()['requests']
                    if hasattr(server, 'http_diagnostics') else []))
        return acquired

    def _in_request_lane(self, operation, *, lane_name='application_lane', typed_busy=False):
        lane = getattr(self.server, lane_name, None)
        if lane is None:
            # Small unit fixtures may compose this handler with an already
            # sequential HTTPServer; only BoundedHTTPServer enables concurrency.
            return operation()
        describe = getattr(self.server, 'describe_request', lambda *args: None)
        # Only literal declared routes can enter diagnostics. Unknown URLs and
        # query strings may contain secrets and must never be retained.
        operation_name = self.path if self.path in self.post_paths or self.path in ROUTE_LANES else 'unclassified'
        kind = 'content-sync' if self.path == '/v1/federation/content-sync' else lane_name
        describe(self.request, kind, 'waiting', operation_name)
        if not self._acquire_owner(lane, lane_name):
            if typed_busy:
                raise ProjectBusy('HTTP operation owner is busy', outcome='not-started')
            return self.reply(503, dict(SERVER_BUSY, outcome='not-started'))
        try:
            describe(self.request, kind, 'processing')
            if (lane_name.removesuffix('_lane') in EXECUTION_LANES
                    and hasattr(self.server, 'separate_capacity')):
                with self.server.separate_capacity(self, self.server.execution_slots, 'execution-capacity'):
                    return operation()
            return operation()
        finally:
            lane.release()

    def do_POST(self):
        slots = getattr(self.server, 'post_slots', None)
        if self.path in RESERVED_ROUTES or self.path in PEER_ROUTES:
            slots = None
        if slots is not None and not slots.acquire(blocking=False):
            logging.getLogger(__name__).warning('http_request_busy reason=ui_worker_reserved')
            return self.reply(503, SERVER_BUSY)
        self._post_slot = slots is not None
        try:
            return self._admitted_POST()
        finally:
            if self._post_slot:
                slots.release()

    def _admitted_POST(self):
        with bounded_project_requests():
            try:
                if self.path not in PEER_ROUTES:
                    # AUDIT-B9-T1: a lane is taken after authentication and the
                    # complete body, so a slow sender never blocks an owner.
                    return self._do_POST()
                if not hasattr(self.server, 'separate_capacity'):
                    return self._in_request_lane(self._do_POST, lane_name=request_lane(self.path))
                with self.server.separate_capacity(self, self.server.peer_slots, 'incoming-capacity'):
                    return self._in_request_lane(self._do_POST, lane_name=request_lane(self.path))
            except RequestReadTimeout:
                return self.reply(503, {'error': 'request read timeout',
                    'outcome': 'not-started', 'retry': 'same-operation'})
            except ProjectBusy as exc:
                payload = {'error': 'resource busy',
                           'retry': 'same-operation', 'outcome': exc.outcome,
                           'busy_resource': exc.busy_resource}
                if getattr(self, 'response_started', False):
                    # A stream already sent HTTP 200. Report its terminal error
                    # inside NDJSON, never append a second HTTP response.
                    self.close_connection = True
                    if self.path in STREAM_ROUTES:
                        try:
                            self.wfile.write(json.dumps(dict(payload, type='error', status=503)).encode()+b'\n')
                            self.wfile.flush()
                        except OSError:
                            pass
                    return
                return self.reply(503, payload)

    def _dispatch_request(self, request):
        describe_action = getattr(self.server, 'describe_request_action', lambda *args: None)
        describe_action(self.request, self.path, request)
        if self.path in (STREAM_ROUTES | SERVICE_ROUTES) and isinstance(request, dict):
            from uuid import UUID
            pid = request.get('project_id')
            try:
                if isinstance(pid, str) and str(UUID(pid)) == pid:
                    self.server.describe_request(self.request, request_lane(self.path, request), 'waiting', self.path, pid)
            except (ValueError, AttributeError):
                pass
        operation_id = request.get('operation_id') if isinstance(request, dict) else None
        if isinstance(operation_id, str) and hasattr(self.server, 'describe_request_operation'):
            from uuid import UUID
            try:
                if str(UUID(operation_id)) == operation_id:
                    self.server.describe_request_operation(self.request, operation_id)
            except ValueError:
                pass
        if self.path in PEER_ROUTES:
            return self.dispatch(request)  # already inside its protocol lane
        if self.path not in PROJECT_ROUTES:
            return self._in_request_lane(lambda: self.dispatch(request),
                lane_name=request_lane(self.path, request), typed_busy=self.path in SERVICE_ROUTES)
        from uuid import UUID
        field = PROJECT_ROUTES[self.path]
        scope = request.get(field) if field and isinstance(request, dict) else request
        try:
            project_id = scope['project_id']
            if not isinstance(project_id, str) or str(UUID(project_id)) != project_id:
                raise ValueError('Invalid project ID')
        except (KeyError, TypeError, ValueError, AttributeError):
            return self.send_error(400)
        lanes = getattr(self.server, 'project_lanes', None)
        if lanes is None:
            return self.dispatch(request)
        describe = getattr(self.server, 'describe_request', lambda *args: None)
        if self.path in PROJECT_READ_ROUTES:
            describe(self.request, 'project_read_lane', 'waiting', self.path, project_id)
            return self._in_request_lane(lambda: self.dispatch(request),
                lane_name='project_read_lane', typed_busy=True)
        describe(self.request, 'project', 'waiting', self.path, project_id)
        with lanes.lane(project_id) as lane:
            if not self._acquire_owner(lane, 'project'):
                raise ProjectBusy('Project HTTP owner is busy', outcome='not-started',
                                  resource='project-admission')
            try:
                describe(self.request, 'project', 'processing', self.path, project_id)
                return self.dispatch(request)
            finally:
                lane.release()

    def _do_POST(self):
        authority = self.request_authority()
        if authority is None:
            return self.send_error(403)
        origin = self.headers.get_all('Origin', [])
        # Missing Origin is reserved for token-authenticated native clients.
        # null/file origins and foreign browser origins are not accepted.
        if origin and origin != [self.request_origin(authority)]:
            return self.send_error(403)
        auth = self.single('Authorization') or ''
        if not self.authorized(auth):
            return self.send_error(401)
        if self.headers.get_all('Sec-Fetch-Site', []) not in ([], ['same-origin'], ['none']):
            return self.send_error(403)
        if self.path not in self.post_paths:
            return self.send_error(404)
        # JSON + non-ambient Authorization + no CORS is the CSRF contract.
        if self.single('Content-Type') != 'application/json':
            return self.send_error(415)
        if self.headers.get_all('Transfer-Encoding') or self.headers.get_all('Expect'):
            return self.send_error(400)
        length = self.single('Content-Length')
        if length is None or not length.isascii() or not length.isdecimal():
            return self.send_error(400)
        if len(length) > len(str(self.max_body)) or not 0 < int(length) <= self.max_body:
            return self.send_error(413)
        describe = getattr(self.server, 'describe_request', lambda *args: None)
        describe(self.request, 'request-body', 'reading', self.path)
        try:
            body = self.rfile.read(int(length))
            if len(body) != int(length):
                return self.send_error(400)
            request = parse_json(body, self.max_body)
        except (ValidationError, UnicodeError, ValueError):
            return self.send_error(400)
        try:
            bridge_protocol.check(self.path, self.headers, request)
        except UnsupportedVersion as exc:
            return self.reply(426, exc.details())
        except ValueError:
            return self.send_error(400)
        self._dispatch_request(request)

    def do_GET(self):
        return self._in_request_lane(self._do_GET)

    def _do_GET(self):
        self.send_error(405)

    do_HEAD = do_GET
    do_OPTIONS = do_GET
    do_PUT = do_GET
    do_DELETE = do_GET


def _unix_server(endpoint, handler):
    from socketserver import UnixStreamServer
    import struct

    class UnixAPI(UnixStreamServer):
        def server_close(self):
            monitoring=getattr(self,'monitoring',None)
            if monitoring is not None:monitoring.close()
            sampler = getattr(self, 'backend_availability', None)
            if sampler is not None:
                sampler.close(SHUTDOWN_GRACE_SECONDS)
            return super().server_close()

        def verify_request(self, request, client_address):
            _, uid, _ = struct.unpack('3i', request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            return uid == self.allowed_uid

    return UnixAPI(endpoint, handler)


def private_directory(path):
    """Validate caller-owned runtime parent; no chmod of somebody else's directory."""
    path = Path(path)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError('runtime directory must be owned by this user with mode 0700')
    if path.absolute() != path.resolve():
        raise ValueError('runtime directory must not contain symlinks')
    return path


@contextmanager
def running_api(transport, runtime=None, *, handler=Handler, projects=None,
                max_workers=MAX_HTTP_WORKERS, lane_timeout=REQUEST_LANE_TIMEOUT,
                shutdown_timeout=SHUTDOWN_GRACE_SECONDS):
    """Yield in-process endpoint/token to test driver; no token file or public bootstrap."""
    directory = None
    if transport == 'unix':
        parent = private_directory(runtime)
        directory = tempfile.TemporaryDirectory(prefix='api-', dir=parent)
        endpoint = str(Path(directory.name) / 'api.sock')
        try:
            server = _unix_server(endpoint, handler)
            os.chmod(endpoint, 0o600)
        except BaseException:
            directory.cleanup()
            raise
        server.allowed_uid = os.getuid()
        server.authority = 'workspace.local'
        for name in LANES:
            setattr(server, name + '_lane', threading.Lock())
        server.backend_availability = BackendAvailability()
        server.request_lane_timeout = REQUEST_LANE_TIMEOUT
    elif transport == 'http':
        server = BoundedHTTPServer(('127.0.0.1', 0), handler,
            max_workers=max_workers, lane_timeout=lane_timeout,
            shutdown_timeout=shutdown_timeout)
        server.authority = f'127.0.0.1:{server.server_port}'
    else:
        raise ValueError('unknown transport')
    server.origin = 'http://' + server.authority
    server.token = secrets.token_urlsafe(32)
    server.counter = 0
    server.projects = projects
    thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02})
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
        server.token = ''
        if directory:
            directory.cleanup()
