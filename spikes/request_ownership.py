# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Ephemeral HTTP ownership; persistent journals remain the write authority."""
from contextlib import contextmanager
from contextvars import ContextVar
import threading
import time

from spikes import platform_ops


bounded_project_wait = ContextVar('bounded_project_wait', default=False)


BUSY_RESOURCES = frozenset({
    'unknown', 'incoming-capacity', 'outbound-capacity', 'project-journal',
    'project-index', 'sync-journal', 'node-registry', 'node-operations',
    'project-admission', 'process-owner', 'native-owner', 'sqlite',
    'snapshot-changed', 'pending-publication', 'git-budget', 'history-validation',
    'execution-capacity', 'message-pools', 'chat-threads',
})
_RESOURCE_LABELS = {
    'Project journal': 'project-journal', 'Project index': 'project-index',
    'Content synchronization journal': 'sync-journal',
    'Node registry': 'node-registry',
    'Message pools': 'message-pools', 'chat thread store': 'chat-threads',
}


def safe_busy_resource(value):
    return value if isinstance(value, str) and value in BUSY_RESOURCES else 'unknown'


def busy_resource_for(label, default):
    return _RESOURCE_LABELS.get(label, default) if isinstance(label, str) else default


class ProjectBusy(Exception):
    """A project writer is busy; no automatic retry is implied."""
    def __init__(self, message, *, outcome='unknown', resource='unknown'):
        super().__init__(message)
        self.outcome = outcome
        self.busy_resource = safe_busy_resource(resource)


def bounded_flock(handle, *, resource, shared=False, blocking=True):
    """Keep native locking unchanged; never park an HTTP worker on a flock."""
    bounded = bounded_project_wait.get()
    try:
        platform_ops.lock(handle, shared=shared, blocking=blocking and not bounded)
    except BlockingIOError as exc:
        if bounded:
            raise ProjectBusy(resource + ' is busy', resource=busy_resource_for(resource, 'native-owner')) from exc
        raise


@contextmanager
def bounded_process_lock(lock, *, resource):
    """Retain reentrancy and ownership while bounding HTTP contention."""
    acquired = (lock.acquire(timeout=0.1) if bounded_project_wait.get()
                else lock.acquire())
    if not acquired:
        raise ProjectBusy(resource + ' is busy', resource=busy_resource_for(resource, 'process-owner'))
    try:
        yield
    finally:
        lock.release()


class OwnerLane:
    """FIFO admission for one owner (or ``capacity`` readers); newcomers never
    pass a waiter. Holding is process-local; native locks stay the authority."""
    def __init__(self, capacity=1, *, max_waiting=8):
        self.capacity, self.max_waiting = capacity, max_waiting
        self.condition = threading.Condition()
        self.active = 0
        self.queue = []
        self.closed = False
        self.since = None

    def _take(self):
        self.active += 1
        if self.active == 1: self.since = time.monotonic()
        return True

    def acquire(self, blocking=True, timeout=-1, *, abandoned=None):
        """``abandoned`` is polled so a client that left frees its place."""
        with self.condition:
            if self.closed: return False
            if self.active < self.capacity and not self.queue: return self._take()
            if not blocking or len(self.queue) >= self.max_waiting: return False
            deadline = None if timeout < 0 else time.monotonic() + timeout
            ticket = object(); self.queue.append(ticket)
            try:
                while not self.closed:
                    if self.queue[0] is ticket and self.active < self.capacity:
                        return self._take()
                    remaining = None if deadline is None else deadline - time.monotonic()
                    if remaining is not None and remaining <= 0: return False
                    if abandoned is not None:
                        if abandoned(): return False
                        remaining = .5 if remaining is None else min(.5, remaining)
                    self.condition.wait(remaining)
                return False
            finally:
                self.queue.remove(ticket); self.condition.notify_all()

    def release(self):
        with self.condition:
            if not self.active: raise RuntimeError('release unlocked lane')
            self.active -= 1
            if not self.active: self.since = None
            self.condition.notify_all()

    def locked(self):
        with self.condition: return self.active >= self.capacity

    def waiting_count(self):
        with self.condition: return len(self.queue)

    def held_seconds(self):
        with self.condition: return None if self.since is None else time.monotonic() - self.since

    def close(self):
        with self.condition:
            self.closed = True; self.condition.notify_all()


class ProjectLanes:
    """One bounded owner per active project, with no retained idle keys."""
    def __init__(self):
        self.guard = threading.Lock()
        self.entries = {}

    @contextmanager
    def lane(self, project_id):
        """The project's lane, kept alive while a request owns or awaits it."""
        with self.guard:
            entry = self.entries.setdefault(project_id, [OwnerLane(), 0])
            entry[1] += 1
        try:
            yield entry[0]
        finally:
            with self.guard:
                entry[1] -= 1
                if not entry[1]: del self.entries[project_id]

    def close(self):
        with self.guard: lanes = [entry[0] for entry in self.entries.values()]
        for lane in lanes: lane.close()

    @contextmanager
    def acquire(self, project_id, timeout):
        with self.lane(project_id) as lane:
            if not lane.acquire(timeout=timeout):
                raise ProjectBusy('Project HTTP owner is busy', outcome='not-started', resource='project-admission')
            try:
                yield
            finally:
                lane.release()


class BoundedWaitingLane:
    """One owner and one waiting HTTP worker; newcomers cannot pass the waiter."""
    def __init__(self):
        self.condition = threading.Condition()
        self.active = False
        self.waiting = False
        self.closed = False

    def acquire(self, blocking=True, timeout=-1):
        with self.condition:
            if self.closed:
                return False
            if not self.active and not self.waiting:
                self.active = True
                return True
            if not blocking or self.waiting:
                return False
            deadline = None if timeout < 0 else time.monotonic() + timeout
            self.waiting = True
            try:
                while self.active and not self.closed:
                    remaining = None if deadline is None else deadline - time.monotonic()
                    if remaining is not None and remaining <= 0:
                        return False
                    self.condition.wait(remaining)
                if self.closed or (deadline is not None and time.monotonic() >= deadline):
                    return False
                self.active = True
                return True
            finally:
                self.waiting = False

    def release(self):
        with self.condition:
            if not self.active:
                raise RuntimeError('release unlocked lane')
            self.active = False
            self.condition.notify_all()

    def locked(self):
        with self.condition:
            return self.active

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.notify_all()


@contextmanager
def bounded_project_requests():
    token = bounded_project_wait.set(True)
    try:
        yield
    finally:
        bounded_project_wait.reset(token)
