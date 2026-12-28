# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Bounded literal search of authorized committed artifacts, without a new store."""
from collections import Counter
from array import array
from pathlib import PurePosixPath
import json
import time
import unicodedata

from spikes.artifact_preview import MAX_PREVIEW, _SafeHTMLMarkdown, _unique_json_object, pdf_text
from spikes.cross_references import ReferenceUnavailable
from spikes.metadata import require, uuid
from spikes.project_relation_resolver import ProjectRelationResolver, RelationViewUnavailable
from spikes.reporting_schema import PRIVACY, digest, encoded
from spikes.storage import StaleIndex

EXTRACTOR = 'fpw-search-text-v1'
MAX_BYTES = 4 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_ITEMS = 512


class SearchBudgetExceeded(ValueError):
    """Content-free, actionable diagnostics for the public search budgets."""
    MESSAGES = {
        'time': 'Hledání překročilo časový limit. Zkuste omezit rozsah pomocí filtrů.',
        'items': 'Rozsah hledání překračuje limit 512 položek.',
        'bytes': 'Podklady překračují limit hledání 64 MiB. Zkuste omezit rozsah pomocí filtrů.',
    }

    def __init__(self, budget):
        self.code = 'project_search_' + budget + '_limit'
        super().__init__(self.MESSAGES[budget])


def normalized(text):
    """NFC/casefold with offsets back into the original Unicode string."""
    if text.isascii():
        return text.casefold(), (range(len(text)), range(1, len(text) + 1))
    def clusters():
        value, start = '', 0
        for pos, char in enumerate(text):
            if value and not (unicodedata.combining(char) or
                    unicodedata.normalize('NFC', value + char) !=
                    unicodedata.normalize('NFC', value) + unicodedata.normalize('NFC', char)):
                yield value, start, pos
                value, start = '', pos
            value += char
            require(len(value) <= 256, 'Search Unicode cluster exceeds budget')
        if value:
            yield value, start, len(text)
    parts, starts, ends = [], array('I'), array('I')
    for value, start, end in clusters():
        part = unicodedata.normalize('NFC', value).casefold()
        parts.append(part); starts.extend([start] * len(part)); ends.extend([end] * len(part))
    return ''.join(parts), (starts, ends)


def extract(raw, source, metadata):
    """Return text, coverage and location type; never truncate silently."""
    if len(raw) > MAX_BYTES:
        return '', 'limit-exceeded', 'source'
    suffix = PurePosixPath(source['path']).suffix.lower()
    if suffix == '.pdf':
        if len(raw) > MAX_PREVIEW:
            return '', 'limit-exceeded', 'extracted'
        try:
            # Raster-only or mixed PDFs cannot promise complete visual coverage.
            return pdf_text(raw), 'partial', 'extracted'
        except ValueError:
            return '', 'extraction-failed', 'extracted'
    if suffix not in {'.md', '.txt', '.json', '.html', '.htm'}:
        return '', 'unsupported', 'source'
    try:
        text = raw.decode('utf-8')
    except UnicodeError:
        return '', 'extraction-failed', 'source'
    if '\0' in text:
        return '', 'extraction-failed', 'source'
    if suffix == '.md' and 'file' not in metadata and text.startswith('---'):
        lines = text.splitlines(keepends=True)
        end = next((i for i in range(1, len(lines)) if lines[i].strip() == '---'), None)
        require(end is not None, 'Unclosed validated frontmatter')
        text = ''.join(lines[end + 1:])
    if suffix in {'.html', '.htm'}:
        parser = _SafeHTMLMarkdown(); parser.feed(text); parser.close()
        return parser.markdown(), 'complete', 'extracted'
    if suffix == '.json':
        try:
            json.loads(text, object_pairs_hook=_unique_json_object)
        except (ValueError, RecursionError):
            return text, 'partial', 'source'
    return text, 'complete', 'body' if suffix == '.md' else 'source'


def match(text, query, snippet_chars):
    folded, offsets = normalized(text)
    at = folded.find(query)
    if at < 0:
        return None
    start, end = offsets[0][at], offsets[1][at + len(query) - 1]
    left = max(0, start - min(60, max(0, (snippet_chars - (end - start)) // 2)))
    right = min(len(text), left + snippet_chars)
    return dict(snippet=text[left:right], location=dict(start=start, end=end,
                line=text.count('\n', 0, start) + 1),
                highlight=dict(start=start - left, end=min(end, right) - left),
                snippet_clipped=end > right)


class ProjectSearch:
    def __init__(self, node_path, *, user_id=None, allowed_projects=None):
        self.resolver = ProjectRelationResolver(node_path, user_id=user_id, allowed_projects=allowed_projects)

    def search(self, project_id, query, *, boundary='same-node', filters=None,
               limit=20, snippet_chars=320, cursor=None, expected_head=None):
        try:
            with self.resolver.read_batch(project_id) as resolver:
                result, deadline = self._search(project_id, query, boundary=boundary, filters=filters,
                                               limit=limit, snippet_chars=snippet_chars, cursor=cursor,
                                               expected_head=expected_head, resolver=resolver)
            if time.monotonic() >= deadline:
                raise SearchBudgetExceeded('time')
            return result
        except RelationViewUnavailable as error:
            if error.state == 'snapshot-changed':
                raise StaleIndex('Search scope changed') from None
            raise

    def _search(self, project_id, query, *, boundary, filters, limit, snippet_chars,
                cursor, expected_head, resolver):
        uuid(project_id)
        require(isinstance(query, str) and query.strip() and '\0' not in query
                and len(query.encode('utf-8')) <= 256, 'Invalid search query')
        require(type(limit) is int and 1 <= limit <= 100, 'Invalid search limit')
        require(type(snippet_chars) is int and 256 <= snippet_chars <= 1000, 'Invalid snippet limit')
        filters = {} if filters is None else filters
        require(isinstance(filters, dict) and not (filters.keys() - {'project_ids', 'kinds', 'tags', 'fields'}),
                'Invalid search filters')
        for key, values in filters.items():
            require(type(values) is list and len(values) <= 64 and
                    all(isinstance(v, str) and 0 < len(v) <= 256 for v in values), 'Invalid search filter')
            if key == 'project_ids':
                for value in values: uuid(value)
            if key == 'fields':
                require(set(values) <= {'title', 'metadata', 'body'}, 'Invalid search fields')
        r = resolver
        catalog = r.catalog(project_id, boundary=boundary)
        if expected_head is not None and catalog['commit_id'] != expected_head:
            raise StaleIndex('Search snapshot changed')
        if len(catalog['items']) > MAX_ITEMS:
            raise SearchBudgetExceeded('items')
        deadline = time.monotonic() + 30
        rows, coverage, proofs, refs = [], [], [], []
        total_bytes = 0
        needle = normalized(query.strip())[0]
        for item in catalog['items']:
            if time.monotonic() >= deadline:
                raise SearchBudgetExceeded('time')
            if filters.get('kinds') and item['kind'] not in filters['kinds']:
                continue
            pin = None
            if not item['available']:
                # Only a recipient's explicit reference can extend its source grants.
                if item['source_project_id'] != project_id:
                    coverage.append(dict(artifact_id=item['artifact_id'], status='unavailable'))
                    continue
                try:
                    head, value, descriptor = r.references.local(project_id, item['artifact_id'])
                    require(head == catalog['commit_id'], 'Search reference snapshot changed')
                    resolved = r.references.live(value['source'], boundary=boundary,
                                                 share=value.get('share'), target=project_id)
                    require(descriptor['privacy'] != 'local-only' or boundary == 'same-node',
                            'Reference privacy boundary changed')
                except (ReferenceUnavailable, ValueError):
                    coverage.append(dict(artifact_id=item['artifact_id'], status='unavailable'))
                    continue
                source = value['source']; meta = resolved['metadata']; raw = resolved['raw']
                privacy = max(resolved['privacy'], descriptor['privacy'], key=PRIVACY.get)
                refs.append((item['artifact_id'], head, value, descriptor, resolved))
                proof = dict(reference_id=item['artifact_id'], reference_commit=head,
                             source=source, source_head=resolved['source_head'],
                             access_revision=resolved['access_revision'])
            else:
                source = item['source']
                if not source['path'].startswith('artifacts/'):
                    continue
                pin = r.pin(project_id, source['project_id'], source['artifact_id'], boundary=boundary)
                require(pin['source'] == source, 'Search source snapshot changed')
                resolved = r.read(pin, boundary=boundary)
                meta, raw = resolved['metadata'], resolved['raw']
                privacy = resolved['privacy']
                proof = pin
            if filters.get('project_ids') and source['project_id'] not in filters['project_ids']:
                continue
            if filters.get('tags') and not set(filters['tags']) <= set(meta.get('tags', [])):
                continue
            total_bytes += len(raw)
            if total_bytes > MAX_TOTAL_BYTES:
                raise SearchBudgetExceeded('bytes')
            proofs.append(proof)
            text, status, location_type = extract(raw, source, meta)
            coverage.append(dict(project_id=source['project_id'], artifact_id=source['artifact_id'],
                                 commit_id=source['commit_id'], status=status))
            candidates = [('title', meta['title']), ('metadata', json.dumps(meta, ensure_ascii=False, sort_keys=True)),
                          ('body', text)]
            if pin is None:
                candidates.insert(2, ('metadata', json.dumps(descriptor, ensure_ascii=False, sort_keys=True)))
            for field, value_text in candidates:
                if filters.get('fields') and field not in filters['fields']:
                    continue
                found = match(value_text, needle, snippet_chars)
                if found is None:
                    continue
                found['location']['representation'] = (location_type if field == 'body' else
                    'reference-metadata' if pin is None and field == 'metadata' and
                    value_text == json.dumps(descriptor, ensure_ascii=False, sort_keys=True) else field)
                rows.append(dict(project_id=project_id, source=source, title=meta['title'],
                                 privacy=privacy, field=field, extractor=EXTRACTOR, proof=proof, **found))
                break  # One best field per artifact; bounded output independent of occurrence count.
        # Reauthorize every source and compare current catalog after expensive extraction.
        for proof in proofs:
            if 'authorization' in proof:
                r.read(proof, boundary=boundary)
        for reference_id, head, value, descriptor, resolved in refs:
            current_head, current_value, current_descriptor = r.references.local(project_id, reference_id)
            fresh = r.references.live(value['source'], boundary=boundary,
                                      share=value.get('share'), target=project_id)
            require((current_head, current_value, current_descriptor) == (head, value, descriptor)
                    and fresh['source_head'] == resolved['source_head']
                    and fresh['access_revision'] == resolved['access_revision'], 'Search reference changed')
        if r.catalog(project_id, boundary=boundary) != catalog:
            raise StaleIndex('Search scope changed')
        if time.monotonic() >= deadline:
            raise SearchBudgetExceeded('time')
        unique = {}
        for row in rows:
            s = row['source']; unique.setdefault((s['project_id'], s['artifact_id'], s['commit_id']), row)
        rows = sorted(unique.values(), key=lambda row: (
            {'title': 0, 'metadata': 1, 'body': 2}[row['field']],
            normalized(row['title'])[0], row['source']['project_id'], row['source']['artifact_id'],
            row['source']['commit_id']))
        snapshot = digest(encoded(dict(catalog=catalog, proofs=proofs, extractor=EXTRACTOR)))
        request = digest(encoded(dict(query=needle, filters=filters, limit=limit, snippet_chars=snippet_chars)))
        offset = 0
        if cursor is not None:
            require(type(cursor) is dict and cursor.keys() == {'snapshot', 'request', 'offset'}
                    and type(cursor['offset']) is int and cursor['offset'] >= 0, 'Invalid search cursor')
            if cursor['snapshot'] != snapshot or cursor['request'] != request:
                raise StaleIndex('Search cursor expired')
            require(cursor['offset'] <= len(rows), 'Invalid search cursor offset')
            offset = cursor['offset']
        following = offset + limit
        return dict(project_id=project_id, commit_id=catalog['commit_id'], snapshot=snapshot,
                    index_status='validated-snapshot', extractor=EXTRACTOR, results=rows[offset:following],
                    total=len(rows), coverage=coverage,
                    coverage_counts=dict(Counter(row['status'] for row in coverage)),
                    complete=all(row['status'] == 'complete' for row in coverage),
                    next_cursor=(dict(snapshot=snapshot, request=request, offset=following)
                                 if following < len(rows) else None)), deadline

    def open_result(self, project_id, proof, field, location, *, boundary='same-node'):
        """Reauthorize an exact result pin and return inert text; never switch revisions."""
        with self.resolver.read_batch(project_id) as resolver:
            return self._open_result(project_id, proof, field, location, boundary=boundary, resolver=resolver)

    def _open_result(self, project_id, proof, field, location, *, boundary, resolver):
        uuid(project_id)
        require(type(proof) is dict and isinstance(field, str) and field in {'title', 'metadata', 'body'},
                'Invalid search result')
        require(type(location) is dict and location.keys() == {'start', 'end', 'line', 'representation'}
                and all(type(location[k]) is int and location[k] >= 0 for k in ('start', 'end', 'line'))
                and location['end'] >= location['start'], 'Invalid search location')
        r = resolver
        descriptor = None
        if 'authorization' in proof:
            require(proof.get('recipient_project_id') == project_id, 'Search recipient differs')
            resolved = r.read(proof, boundary=boundary)
            source = proof['source']
        else:
            require(proof.keys() == {'reference_id', 'reference_commit', 'source', 'source_head', 'access_revision'},
                    'Invalid reference search proof')
            head, value, descriptor = r.references.local(project_id, proof['reference_id'])
            require(head == proof['reference_commit'] and value['source'] == proof['source'],
                    'Search reference changed; search again')
            resolved = r.references.live(value['source'], boundary=boundary,
                                         share=value.get('share'), target=project_id)
            require(descriptor['privacy'] != 'local-only' or boundary == 'same-node', 'Search privacy changed')
            source = value['source']
        body, coverage, representation = extract(resolved['raw'], source, resolved['metadata'])
        if field == 'body':
            require(location['representation'] == representation, 'Search representation differs')
            text = body
        elif field == 'title':
            require(location['representation'] == 'title', 'Search representation differs')
            text = resolved['metadata']['title']
        else:
            require(location['representation'] in {'metadata', 'reference-metadata'}, 'Search representation differs')
            metadata = descriptor if location['representation'] == 'reference-metadata' else resolved['metadata']
            require(metadata is not None, 'Search reference metadata unavailable')
            text = json.dumps(metadata, ensure_ascii=False, sort_keys=True)
        require(location['end'] <= len(text), 'Search location exceeds source')
        if descriptor is None:
            final = r.read(proof, boundary=boundary)
        else:
            require(r.references.local(project_id, proof['reference_id']) == (head, value, descriptor),
                    'Search reference changed')
            final = r.references.live(value['source'], boundary=boundary,
                                      share=value.get('share'), target=project_id)
        require(final['source_head'] == resolved['source_head'] and final['privacy'] == resolved['privacy'],
                'Search source changed while opening')
        return dict(project_id=project_id, source=source, title=resolved['metadata']['title'],
                    source_head=resolved['source_head'],
                    text=text, body=body if field != 'body' else None, location=location,
                    privacy=max(resolved['privacy'], descriptor['privacy'], key=PRIVACY.get) if descriptor else resolved['privacy'],
                    coverage=coverage, newer=bool(resolved['newer']))
