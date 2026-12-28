# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Closed reasons for a refused content sync; never exception text or identities.

A code is attached only after the sender's signature was verified, so an
unauthenticated caller learns nothing beyond the generic refusal. Codes explain
a refusal to the user; they never authorize recovery, retry or deletion.
"""
from contextlib import contextmanager
import json
import sqlite3
import subprocess

CODES = frozenset({
    'operation-conflict',       # the operation ID already names another request
    'chat-recipient-missing',   # no active project account for a synchronized chat
    'content-invalid',          # payload or history failed validation
    'destination-unavailable',  # the receiver's project cannot be opened
    'publication-failed',       # verified content could not be published
    'response-failed',          # published, but the answer could not be prepared
    'response-too-large',       # the answer needs the transfer in parts
    'content-base-missing',     # commits the difference builds on are not held
    'peer-parts-unsupported',   # an older peer cannot receive a large history
})
REJECTED = 'Peer rejected content sync'
TOO_LARGE = 'Content sync bundle exceeds 64 MiB'
PRIVACY_REFUSED = 'Transfer grant does not allow'


@contextmanager
def refusing(code):
    """Annotate a definite failure with its phase; keep its type and message."""
    if code not in CODES:
        raise ValueError('Unknown content sync refusal code')
    try:
        yield
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        if refusal_code(exc) is None:
            exc.sync_refusal = code
        raise


def refusal_code(exc):
    code = getattr(exc, 'sync_refusal', None)
    return code if isinstance(code, str) and code in CODES else None


def refusal_fields(exc):
    code = refusal_code(exc)
    return {'reason': code} if code else {}


def peer_code(body):
    """The code of an answer from a peer; an older or unknown one gives None."""
    try:
        value = json.loads(body) if len(body) <= 4096 else None
    except (ValueError, UnicodeError):
        return None
    code = value.get('reason') if isinstance(value, dict) else None
    return code if isinstance(code, str) and code in CODES else None


def stored_reason(state, detail):
    """Derive the display reason from the stored runtime row; no new schema."""
    if state == 'error' and detail == TOO_LARGE:
        return 'bundle-too-large'
    if state == 'error' and isinstance(detail, str) and detail.startswith(PRIVACY_REFUSED + ' '):
        # The class only; the entity and commit in the detail stay out of the UI.
        return 'privacy-local-only' if detail[len(PRIVACY_REFUSED) + 1:].startswith('local-only ') else 'privacy-not-shared'
    if state == 'rejected' and isinstance(detail, str) and detail.startswith(REJECTED + ': '):
        code = detail[len(REJECTED) + 2:]
        return code if code in CODES else None
    return None
