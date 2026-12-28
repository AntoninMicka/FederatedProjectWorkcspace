# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Volatile automatic-retry pacing, never recovery or operation authority.

A target is either *waiting* (transient failure, growing delay) or *stopped*
(the same input would fail again). A stopped target is released by a changed
fence, i.e. local content, sharing policy or the peer's signed state. Both are
process memory only: the saved outbound operation and its ID stay untouched,
a restart allows one fresh attempt, and a manual attempt is never paced.
"""
from collections import OrderedDict
import math
import threading
import time

MAX_TARGETS = 1024
# The peer can fix a refusal without any signed state change (an update, freed
# storage). One attempt per interval keeps such a target from stalling forever.
REFUSED_RECHECK = 6 * 3600


class AutomaticRetry:
    def __init__(self):
        self.lock = threading.Lock()
        self.failures = OrderedDict()   # key -> (count, not before, fence)

    def ready(self, key):
        with self.lock:
            row = self.failures.get(key)
            return row is None or time.monotonic() >= row[1]

    def failed(self, key):
        with self.lock:
            count = min(self.failures.get(key, (0, 0, None))[0] + 1, 5)
            self._store(key, count, time.monotonic() + min(900, 60 * 2 ** (count - 1)), None)

    def stopped(self, key, fence, *, recheck=None):
        """Stop until ``fence`` changes; ``recheck`` optionally bounds the stop."""
        with self.lock:
            self._store(key, 0, math.inf if recheck is None else time.monotonic() + recheck, fence)

    def fence(self, key):
        """The fence of a still stopped target, otherwise None."""
        with self.lock:
            row = self.failures.get(key)
            return row[2] if row and time.monotonic() < row[1] else None

    def _store(self, key, count, until, fence):
        self.failures[key] = count, until, fence
        self.failures.move_to_end(key)
        while len(self.failures) > MAX_TARGETS:
            self.failures.popitem(last=False)

    def remaining(self, key):
        """Seconds of a transient delay; a stopped target has no countdown."""
        with self.lock:
            row = self.failures.get(key)
            if not row or row[2] is not None: return 0
            return max(0, math.ceil(row[1] - time.monotonic()))

    def succeeded(self, key):
        with self.lock:
            self.failures.pop(key, None)


automatic_retry = AutomaticRetry()
