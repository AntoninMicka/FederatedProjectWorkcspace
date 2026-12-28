# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Publication work outlives its HTTP request (AUDIT-B10-T1).

Preparing, confirming and comparing a release take longer than an HTTP worker
may be held. The work runs in one background thread per node; the request
waits only ``ANSWER_WITHIN`` seconds and then returns a job handle to poll.

Nothing here is durable. The intent in ``publication-workflows``, the project
journal and the deployment journal stay the authority: a job lost with its
process is the crash boundary of the same step (ADR 0050), and repeating the
original request resumes it. The registry never repeats or approves anything.
"""
from contextvars import copy_context
import json
import sqlite3
from uuid import uuid4

from spikes.content_receive_jobs import ReceiveJobs
from spikes.request_ownership import ProjectBusy

ANSWER_WITHIN = 5
ACTIONS = frozenset({'publish/prepare', 'publish/confirm', 'bulk/check'})


def failure(exc):
    """The same typed answer for a direct request and for a finished job."""
    from spikes.administration import AccessDenied
    from spikes.publication_cloudflare import CloudflareUnknown
    from spikes.publication_workflow import publication_error
    if isinstance(exc, PublicationJobFailed): return exc.answer
    if isinstance(exc, ProjectBusy):
        # A lock was refused somewhere inside; earlier steps may be durable.
        return 503, {'error': 'resource busy', 'retry': 'same-operation', 'outcome': 'unknown',
                     'busy_resource': exc.busy_resource}
    if isinstance(exc, AccessDenied):
        return 403, {'error': 'Publikační operace není pro tento projekt povolena.'}
    if isinstance(exc, (CloudflareUnknown, sqlite3.Error)):
        return 409, {**publication_error(exc), 'outcome': 'unknown', 'retry': 'refresh-state'}
    if isinstance(exc, (ValueError, OSError)):
        return 422, publication_error(exc)
    return 500, {'error': 'Publikační operace selhala. Obnovte stav publikování.',
                 'outcome': 'unknown', 'retry': 'refresh-state'}


class PublicationJobFailed(Exception):
    def __init__(self, answer):
        super().__init__('Publication job failed'); self.answer = answer


JOBS = ReceiveJobs(describe_error=failure, name='publication-job')


def _answer(job, handle):
    if not job.done.is_set():
        return dict(state='running', job=handle, phase=job.phase_source(),
                    elapsed_ms=job.elapsed_ms())
    if job.error is not None: raise PublicationJobFailed(job.error)
    return job.result


def run(service, action, request, call):
    """Start or join the work and answer directly when it ends soon enough."""
    from spikes.federation_sync import SyncBusy
    # A comparison has no identity: a new request must read the current state.
    operation = str(uuid4()) if action == 'bulk/check' else request.get('operation_id')
    handle = action.split('/')[1]+':'+str(operation)
    stage, previous = [None], service.checkpoint
    def checkpoint(name):
        stage[0] = name; previous(name)
    service.checkpoint = checkpoint
    context = copy_context()  # request-scoped permissions and bounded locks
    body = json.dumps(request, sort_keys=True, ensure_ascii=False).encode()
    try:
        job = JOBS.start_or_attach(service.cms.state_dir, _key(service, request, handle), body,
                                   lambda: context.run(call, request), lambda: stage[0])
    except SyncBusy as exc:
        raise ProjectBusy('Publication runner is busy', outcome='not-started',
                          resource='execution-capacity') from exc
    job.done.wait(ANSWER_WITHIN)
    return _answer(job, handle)


def progress(service, request):
    """Observe one job of this user and project; never starts or repeats work."""
    from spikes.metadata import require
    require(set(request) == {'project_id', 'job'} and isinstance(request['job'], str)
            and len(request['job']) <= 64, 'Invalid publication progress request')
    service._authorize(request['project_id'], manage=True); service._admin()
    job = JOBS.find(service.cms.state_dir, _key(service, request, request['job']))
    if job is None: return dict(state='absent', job=request['job'])
    return _answer(job, request['job'])


def _key(service, request, handle):
    return service.user_id, request['project_id'], handle
