# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""User documents are distinct from monitoring storage and message pools."""
import json
from spikes.reporting_schema import SCHEMA


def document_ids(files, entities):
    hidden = set()
    for id_, meta in entities.items():
        name = meta.get('file', '')
        # Watches are Markdown and records JSON; media bytes cannot hide a document.
        raw = files.get('artifacts/' + id_ + '/' + name, b'') if name.endswith(('.md', '.json')) else b''
        if 'rss-capture' in meta.get('tags', []): hidden.add(id_)
        if 'fpw-artifact-share-v1' in meta.get('tags', []): hidden.add(id_)  # Shown per artifact (ADR 0086).
        if any(t.startswith(('fpw-project-relation-', 'fpw-publication-')) for t in meta.get('tags', [])):
            hidden.add(id_)  # Managed topology/evidence, never ordinary prompt inputs.
        if raw.startswith(b'<!-- fpw-monitoring-watch-v1 -->'):
            hidden.add(id_)
        if (meta.get('kind') not in {'document','snapshot'} or
                SCHEMA not in meta.get('tags', []) or meta.get('file') != 'record.json'):
            continue
        value = json.loads(raw)
        if not isinstance(value,dict) or value.get('schema') != SCHEMA:
            continue
        hidden.add(id_)
        if value.get('type') == 'SourceFinding' and isinstance(value.get('value'),dict):
            capture = value['value'].get('raw_ref')
            if isinstance(capture,dict) and isinstance(capture.get('artifact_id'),str):
                hidden.add(capture['artifact_id'])
    artifacts = {path.split('/')[1] for path in files if path.startswith('artifacts/')}
    return (set(entities) & artifacts) - hidden
