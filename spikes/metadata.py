# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
#
"""Executable M0 schema and bounded metadata parsing, independent of storage."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from collections import OrderedDict
import hashlib
import json
from pathlib import PurePosixPath
import re
from uuid import UUID

import yaml

from spikes.resource_limits import LIMITS

MAX_METADATA = 64 * 1024
MAX_FILE = 16 * 1024 * 1024
MAX_SNAPSHOT = LIMITS.project_snapshot_bytes
STATES = {
    'assumptions': {'open', 'confirmed', 'rejected'},
    'hypotheses': {'open', 'supported', 'rejected'},
    'questions': {'open', 'answered', 'closed'},
    'risks': {'open', 'mitigated', 'accepted', 'closed'},
    'decisions': {'proposed', 'accepted', 'rejected', 'superseded'},
    'rejected-variants': {'rejected', 'reopened'},
    'sources': {'unverified', 'verified', 'rejected'},
    'reviews': {'open', 'verified', 'rejected'},
    'tasks': {'open', 'in-progress', 'done', 'cancelled'},
}
METADATA_VERSIONS = frozenset({1, 2, 3, 4})
REQUIRED = {'schema_version', 'id', 'title', 'kind', 'created_at', 'author_id', 'privacy', 'provenance'}
OPTIONAL = {'description', 'tags', 'source_url', 'relations'}
IMPORT_REQUIRED = {'imported_at', 'imported_by', 'content_sha256', 'importer'}
IMPORT_OPTIONAL = {'source_author', 'source_created_at', 'source_revision',
                   'source_mime_type', 'export_mime_type'}


class ValidationError(ValueError):
    pass


def require(condition, message, error=None):
    if not condition:
        raise (error or ValidationError)(message)


class OwnerUnavailable(ValidationError):
    """The owned record is missing or belongs to another owner (B-ODD-03).

    Callers that treat a missing record as "create new" branch on this type,
    never on the message text.
    """
    code = 'owner_unavailable'


# Version compatibility contract K1 (docs/version-compatibility.md): an
# unknown version is a typed, visible error, checked before any field.
_SUBJECT = re.compile(r'[A-Za-z0-9._:/@-]{1,200}')
_UPDATE_TEXT = {'this-node': 'tento Workspace', 'peer': 'protistranu',
                'extension': 'rozšíření Workspace', 'backend': 'Workspace backend'}
_seen_versions = ContextVar('unsupported_versions', default=None)


class UnsupportedVersion(ValidationError):
    """A version outside the reader's closed set; never read as an older one."""
    def __init__(self, kind, found, supported, *, subject=None, update='this-node', older=None):
        lo, hi = min(supported), max(supported)
        self.kind = kind
        self.found = found if type(found) is int else None
        self.supported = (lo, hi)
        self.subject = subject if isinstance(subject, str) and _SUBJECT.fullmatch(subject) else None
        # Only a newer version can be fixed by updating; anything else is invalid data.
        self.update = (update if self.found is not None and self.found > hi
                       else older if self.found is not None else None)
        target = f' {self.subject}' if self.subject else ''
        shown = self.found if self.found is not None else 'chybí'
        advice = f' Aktualizujte {_UPDATE_TEXT[self.update]}.' if self.update else ''
        super().__init__(f'Nepodporovaná verze schématu {shown} pro {kind}{target}; '
                         f'podporováno {lo}–{hi}.{advice}')
        seen = _seen_versions.get()
        if seen is not None:
            seen.append(self)

    def details(self):
        return {'error': str(self), 'code': 'unsupported_version', 'kind': self.kind,
                'subject': self.subject, 'found': self.found,
                'supported': list(self.supported), 'update': self.update}


def require_version(value, supported, kind, *, subject=None, update='this-node'):
    if type(value) is not int or value not in supported:
        raise UnsupportedVersion(kind, value, supported, subject=subject, update=update)
    return value


def peer_unsupported_version(body, subject=None):
    """Translate a peer's typed refusal: the peer is the older side (K3)."""
    try:
        value = json.loads(body) if len(body) <= 4096 else None
    except (ValueError, UnicodeError):
        return None
    if not isinstance(value, dict) or value.get('code') != 'unsupported_version':
        return None
    kind, found, supported = value.get('kind'), value.get('found'), value.get('supported')
    if not (isinstance(kind, str) and re.fullmatch(r'[a-z-]{1,40}', kind) and type(found) is int
            and isinstance(supported, list) and len(supported) == 2
            and all(type(item) is int for item in supported) and supported[0] <= supported[1]):
        return None
    return UnsupportedVersion(kind, found, supported, subject=subject, update='peer')


@contextmanager
def version_error_scope():
    """Collect typed version errors of one request so a generic reply keeps them."""
    seen = []
    token = _seen_versions.set(seen)
    try:
        yield seen
    finally:
        _seen_versions.reset(token)


def uuid(value):
    try:
        require(isinstance(value, str) and str(UUID(value)) == value, 'Expected canonical UUID')
    except (ValueError, AttributeError) as exc:
        raise ValidationError('Expected canonical UUID') from exc


def timestamp(value, field='created_at'):
    require(isinstance(value, str) and bool(re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z', value)),
            f'{field} must be UTC RFC3339 ending in Z')
    try:
        datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValidationError('Invalid calendar timestamp') from exc


def validate_import(value):
    require(isinstance(value, dict) and IMPORT_REQUIRED <= value.keys()
            and value.keys() <= IMPORT_REQUIRED | IMPORT_OPTIONAL, 'Invalid import provenance')
    timestamp(value['imported_at'], 'imported_at')
    uuid(value['imported_by'])
    require(isinstance(value['content_sha256'], str)
            and bool(re.fullmatch(r'[0-9a-f]{64}', value['content_sha256'])), 'Invalid content_sha256')
    importer = value['importer']
    require(isinstance(importer, dict) and importer.keys() in ({'name'}, {'name', 'version'}),
            'Invalid importer')
    for key in ('name', 'version'):
        if key in importer:
            require(isinstance(importer[key], str) and bool(importer[key].strip()), f'Invalid importer {key}')
    for key in ('source_author', 'source_revision', 'source_mime_type',
                'export_mime_type'):
        if key in value:
            require(isinstance(value[key], str) and bool(value[key].strip()), f'Invalid {key}')
    require('export_mime_type' not in value or 'source_mime_type' in value,
            'Export MIME type requires source MIME type')
    if 'source_created_at' in value:
        timestamp(value['source_created_at'], 'source_created_at')
    return value


def validate_generation(value):
    required = {'schema', 'adapter', 'binding_id', 'binding_revision',
                'capability_revision', 'run_id', 'request_sha256',
                'manifest_sha256', 'size', 'quality', 'seed', 'result_sha256',
                'target'}
    require(isinstance(value, dict) and set(value) in (required, required | {'workflow'}),
            'Invalid image generation provenance')
    require(value['schema'] == 'fpw-image-generation-v1'
            and value['adapter'] in {'openai-images', 'comfyui'},
            'Unsupported image generation provenance')
    for key in ('binding_id', 'run_id'):
        uuid(value[key])
    for key in ('binding_revision', 'capability_revision'):
        require(isinstance(value[key], str) and bool(value[key].strip())
                and not any(char in value[key] for char in '\0\r\n'),
                f'Invalid generation {key}')
    for key in ('request_sha256', 'manifest_sha256', 'result_sha256'):
        require(isinstance(value[key], str) and bool(re.fullmatch(r'[0-9a-f]{64}', value[key])),
                f'Invalid generation {key}')
    require(value['size'] in {'1024x1024', '1536x1024', '1024x1536'}
            and value['quality'] in {'auto', 'low', 'medium', 'high'}
            and (value['seed'] is None or
                 (type(value['seed']) is int and 0 <= value['seed'] < 2 ** 63)),
            'Invalid image generation parameters')
    target = value['target']
    require(isinstance(target, dict) and set(target) == {'binding_id',
        'binding_revision', 'boundary', 'target_id', 'model'}
        and target['binding_id'] == value['binding_id']
        and target['binding_revision'] == value['binding_revision']
        and target['boundary'] in {'same-node', 'private-network',
                                   'trusted-federation', 'external-provider'}
        and all(isinstance(target[key], str) and bool(target[key].strip())
                and not any(char in target[key] for char in '\0\r\n')
                for key in ('binding_revision', 'target_id', 'model')),
        'Invalid image generation target')
    if value['adapter'] == 'comfyui':
        workflow = value.get('workflow')
        require(isinstance(workflow, dict)
                and set(workflow) == {'revision', 'sha256', 'prompt_id', 'output'}
                and isinstance(workflow['revision'], str) and bool(workflow['revision'])
                and isinstance(workflow['sha256'], str)
                and bool(re.fullmatch(r'[0-9a-f]{64}', workflow['sha256']))
                and isinstance(workflow['prompt_id'], str) and bool(workflow['prompt_id'])
                and isinstance(workflow['output'], dict)
                and set(workflow['output']) >= {'filename', 'subfolder', 'type'}
                and all(isinstance(workflow['output'][key], str)
                        for key in ('filename', 'subfolder', 'type')),
                'Invalid ComfyUI generation provenance')
    else:
        require('workflow' not in value, 'OpenAI image provenance cannot contain a workflow')
    return value


def validate_computation(value):
    required = {'schema', 'operation_id', 'computation_id', 'project_commit',
                'request_sha256', 'parameters_sha256', 'runtime', 'environment',
                'output', 'inputs'}
    require(isinstance(value, dict) and set(value) == required
            and value['schema'] == 'fpw-julia-run-v1',
            'Invalid computation provenance')
    for key in ('operation_id', 'computation_id'):
        uuid(value[key])
    require(isinstance(value['project_commit'], str)
            and bool(re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', value['project_commit'])),
            'Invalid computation commit')
    for key in ('request_sha256', 'parameters_sha256'):
        require(isinstance(value[key], str) and bool(re.fullmatch(r'[0-9a-f]{64}', value[key])),
                f'Invalid computation {key}')
    runtime = value['runtime']
    require(isinstance(runtime, dict)
            and {'schema', 'binding_id', 'revision', 'version', 'platform',
                 'executable_sha256', 'distribution_sha256', 'sysimage_sha256',
                 'depot_sha256'} == set(runtime)
            and runtime['schema'] == 'fpw-julia-runtime-v1',
            'Invalid computation runtime')
    uuid(runtime['binding_id'])
    require(isinstance(runtime['revision'], str) and bool(runtime['revision'])
            and len(runtime['revision'].encode()) <= 256
            and isinstance(runtime['version'], str)
            and bool(re.fullmatch(r'\d+\.\d+\.\d+', runtime['version']))
            and isinstance(runtime['platform'], str) and bool(runtime['platform'])
            and len(runtime['platform'].encode()) <= 256,
            'Invalid computation runtime identity')
    for key in ('executable_sha256', 'distribution_sha256', 'sysimage_sha256',
                'depot_sha256'):
        require(isinstance(runtime[key], str) and bool(re.fullmatch(r'[0-9a-f]{64}', runtime[key])),
                'Invalid computation runtime hash')
    environment = value['environment']
    require(isinstance(environment, dict)
            and set(environment) == {'project_sha256', 'manifest_sha256'},
            'Invalid computation environment')
    for item in environment.values():
        require(isinstance(item, str) and bool(re.fullmatch(r'[0-9a-f]{64}', item)),
                'Invalid computation environment hash')
    output = value['output']
    require(isinstance(output, dict) and set(output) == {
        'name', 'sha256', 'media_type', 'kind'}
        and isinstance(output['name'], str) and bool(output['name'])
        and isinstance(output['media_type'], str) and bool(output['media_type'])
        and output['kind'] in {'table', 'chart', 'report', 'dataset', 'file'}
        and isinstance(output['sha256'], str)
        and bool(re.fullmatch(r'[0-9a-f]{64}', output['sha256'])),
        'Invalid computation output provenance')
    require(isinstance(value['inputs'], list) and len(value['inputs']) <= 68,
            'Invalid computation inputs')
    paths = set()
    for item in value['inputs']:
        require(isinstance(item, dict) and set(item) == {'path', 'sha256', 'size'}
                and isinstance(item['path'], str) and bool(safe_path(item['path']))
                and item['path'] not in paths
                and isinstance(item['sha256'], str)
                and bool(re.fullmatch(r'[0-9a-f]{64}', item['sha256']))
                and type(item['size']) is int and 0 <= item['size'] <= MAX_FILE,
                'Invalid computation input provenance')
        paths.add(item['path'])
    return value


def safe_path(value):
    require(isinstance(value, str) and bool(value), 'Expected relative path')
    parts = value.split('/')
    require(not any(p in {'', '.', '..', '.git'} for p in parts), 'Unsafe path')
    require(not any(c in value for c in '\\:\x00\r\n'), 'Unsafe path')
    require(not PurePosixPath(value).is_absolute(), 'Absolute path')
    return parts


def pairs(items):
    result = {}
    for key, value in items:
        require(isinstance(key, str) and key not in result, 'Duplicate or non-string key')
        result[key] = value
    return result


def bounded(data, maximum=MAX_METADATA):
    message = 'Metadata exceeds 64 KiB' if maximum == MAX_METADATA else 'Input exceeds allowed size'
    require(isinstance(data, bytes) and len(data) <= maximum, message)
    try:
        return data.decode('utf-8')
    except UnicodeError as exc:
        raise ValidationError('Metadata must be UTF-8') from exc


def parse_json(data, maximum=MAX_METADATA):
    text = bounded(data, maximum)
    # Limit nesting before the recursive JSON decoder, ignoring quoted brackets.
    depth, quoted, escape = 0, False, False
    for char in text:
        if quoted:
            if escape:
                escape = False
            elif char == '\\':
                escape = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in '[{':
            depth += 1
            require(depth <= 16, 'Metadata nesting exceeds 16')
        elif char in ']}':
            depth -= 1
    try:
        return json.loads(text, object_pairs_hook=pairs,
                          parse_constant=lambda _: require(False, 'Non-finite JSON number'))
    except (ValueError, RecursionError) as exc:
        raise ValidationError(str(exc)) from exc


class StrictLoader(yaml.SafeLoader):
    pass


# Keep timestamps as strings so JSON and YAML share one schema.
StrictLoader.yaml_implicit_resolvers = {
    key: [(tag, regex) for tag, regex in rules if tag != 'tag:yaml.org,2002:timestamp']
    for key, rules in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def mapping(loader, node):
    return pairs((loader.construct_object(k, deep=True), loader.construct_object(v, deep=True))
                 for k, v in node.value)


StrictLoader.add_constructor('tag:yaml.org,2002:map', mapping)


def frontmatter(data):
    require(len(data) <= MAX_FILE, 'Artifact exceeds 16 MiB')
    lines = data.splitlines(keepends=True)
    require(lines and lines[0].rstrip(b'\r\n') == b'---', 'Missing frontmatter')
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip(b'\r\n') == b'---'), None)
    require(end is not None, 'Unclosed frontmatter')
    text = bounded(b''.join(lines[1:end]))
    try:
        depth = 0
        for event in yaml.parse(text, Loader=StrictLoader):
            require(not isinstance(event, yaml.AliasEvent) and not getattr(event, 'anchor', None),
                    'YAML anchors and aliases are unsupported')
            require(not getattr(event, 'tag', None), 'Explicit YAML tags are unsupported')
            if isinstance(event, (yaml.MappingStartEvent, yaml.SequenceStartEvent)):
                depth += 1
                require(depth <= 16, 'Metadata nesting exceeds 16')
            elif isinstance(event, (yaml.MappingEndEvent, yaml.SequenceEndEvent)):
                depth -= 1
        result = yaml.load(text, Loader=StrictLoader)
        data.decode('utf-8')
        return result
    except (yaml.YAMLError, UnicodeError, RecursionError) as exc:
        raise ValidationError(str(exc)) from exc


def validate_metadata(meta, *, sidecar=False, registry=None):
    require(isinstance(meta, dict), 'Metadata must be an object')
    require_version(meta.get('schema_version'), METADATA_VERSIONS,
                    'registry' if registry else 'artifact-metadata', subject=meta.get('id'))
    extra = {'file'} if sidecar else ({'status', 'body'} if registry else set())
    require(REQUIRED | extra <= meta.keys(), 'Missing required metadata')
    allowed = REQUIRED | OPTIONAL | extra
    if meta['schema_version'] == 2: allowed |= {'import'}
    if meta['schema_version'] == 3: allowed |= {'generation'}
    if meta['schema_version'] == 4: allowed |= {'computation'}
    require(meta.keys() <= allowed, 'Unknown metadata field')
    uuid(meta['id'])
    uuid(meta['author_id'])
    for key in ['title', 'kind', 'created_at', 'privacy', 'provenance']:
        require(isinstance(meta[key], str) and bool(meta[key].strip()), f'Invalid {key}')
    timestamp(meta['created_at'])
    require(meta['privacy'] in {'public', 'project', 'confidential', 'local-only'}, 'Invalid privacy')
    require(meta['provenance'] in {'user', 'external', 'llm-generated', 'llm-transformed', 'snapshot'},
            'Invalid provenance')
    if meta['schema_version'] == 2 and meta['provenance'] == 'external':
        require('import' in meta, 'External v2 metadata requires import provenance')
        imported = validate_import(meta['import'])
        require(imported['imported_at'] == meta['created_at'], 'imported_at must match created_at')
        require(imported['imported_by'] == meta['author_id'], 'imported_by must match author_id')
    else:
        require('import' not in meta, 'Import provenance is only valid for external v2 metadata')
    if meta['schema_version'] == 3:
        require(meta['kind'] == 'source' and meta['provenance'] == 'llm-generated'
                and meta.get('file') == 'image.png' and 'generation' in meta,
                'Generated image metadata requires source kind and LLM provenance')
        validate_generation(meta['generation'])
    else:
        require('generation' not in meta,
                'Generation provenance is only valid for generated image metadata')
    if meta['schema_version'] == 4:
        require(sidecar and meta['kind'] == 'snapshot' and meta['provenance'] == 'snapshot'
                and 'computation' in meta,
                'Computed snapshot metadata requires sidecar snapshot provenance')
        validate_computation(meta['computation'])
    else:
        require('computation' not in meta,
                'Computation provenance is only valid for computed snapshot metadata')
    for key in ('description', 'source_url'):
        if key in meta:
            require(isinstance(meta[key], str), f'Invalid {key}')
    if 'tags' in meta:
        require(isinstance(meta['tags'], list) and all(isinstance(t, str) and t.strip() for t in meta['tags']),
                'Invalid tags')
    relations = meta.get('relations', [])
    require(isinstance(relations, list), 'Invalid relations')
    for relation in relations:
        require(isinstance(relation, dict) and relation.keys() == {'type', 'target_id'}, 'Invalid relation')
        require(isinstance(relation['type'], str) and bool(relation['type'].strip()), 'Invalid relation type')
        uuid(relation['target_id'])
    if sidecar:
        require(len(safe_path(meta['file'])) == 1 and meta['file'] != 'metadata.json', 'Invalid sidecar file')
    if registry:
        require(registry in STATES and meta['kind'] == registry, 'Invalid registry kind')
        require(isinstance(meta['status'], str) and meta['status'] in STATES[registry], 'Invalid registry status')
        require(isinstance(meta['body'], str), 'Invalid registry body')
    else:
        require(meta['kind'] in {'document', 'source', 'snapshot'}, 'Invalid artifact kind')
    return meta


class _SnapshotMetadataCache:
    """Intrinsic metadata/record checks, never contextual graph or authority."""
    def __init__(self, *, max_entries=1024, max_bytes=8 * 1024 * 1024):
        require(type(max_entries) is int and 0 < max_entries <= 1024
                and type(max_bytes) is int and 0 < max_bytes <= 8 * 1024 * 1024,
                'Invalid metadata cache limits')
        self.entries = OrderedDict()
        self.size = 0
        self.max_entries, self.max_bytes = max_entries, max_bytes

    def metadata(self, data, *, sidecar=False, registry=None, markdown=False):
        key = (sidecar, registry, markdown, data)
        if key in self.entries:
            self.entries.move_to_end(key)
            return self.entries[key]
        value = validate_metadata(frontmatter(data) if markdown else parse_json(data),
                                  sidecar=sidecar, registry=registry)
        self._store(key, value)
        return value

    def _store(self, key, value):
        data = key[3]
        if len(data) <= self.max_bytes:
            if key in self.entries:
                self.entries.pop(key); self.size -= len(data)
            while self.entries and (len(self.entries) >= self.max_entries
                                    or self.size + len(data) > self.max_bytes):
                old, _ = self.entries.popitem(last=False)
                self.size -= len(old[3])
            self.entries[key] = value
            self.size += len(data)

    def record(self, data):
        key = ('reporting', None, None, data)
        value = self.entries.get(key)
        if value is not None:
            self.entries.move_to_end(key)
        return value

    def remember_record(self, data, value):
        self._store(('reporting', None, None, data), value)


def validate_snapshot(files, *, results=None):
    """Validate the complete projection; never trust a previous request's result."""
    return _validate_snapshot(files, results=results)


def _subject(kind, subject, call):
    """Name the snapshot entry by its validated path, never by untrusted content."""
    try:
        return call()
    except UnsupportedVersion as exc:
        raise UnsupportedVersion(kind, exc.found, exc.supported, subject=subject) from None


def _validate_snapshot(files, *, metadata_cache=None, results=None):
    """Validate artifact/registry projection only; project/node configuration is separate."""
    require(len(files) <= 10000 and sum(len(v) for v in files.values()) <= MAX_SNAPSHOT,
            f'Snapshot exceeds limits ({MAX_SNAPSHOT // (1024 * 1024)} MiB or 10000 files)')
    groups, entities = {}, {}

    def insert(meta):
        require(meta['id'] not in entities, 'Duplicate ID')
        entities[meta['id']] = meta

    for path, data in files.items():
        parts = safe_path(path)
        require(isinstance(data, bytes) and len(data) <= MAX_FILE, 'File exceeds PoC limit')
        require(len(parts) == 3, 'Invalid entity layout')
        if parts[0] == 'artifacts':
            uuid(parts[1])
            groups.setdefault(parts[1], {})[parts[2]] = data
        elif parts[0] == 'registries':
            require(parts[1] in STATES and parts[2].endswith('.json'), 'Invalid registry path')
            meta = _subject('registry', f'{parts[1]}/{parts[2][:-5]}', lambda: (
                metadata_cache.metadata(data, registry=parts[1]) if metadata_cache is not None
                else validate_metadata(parse_json(data), registry=parts[1])))
            require(parts[2] == meta['id'] + '.json', 'Registry filename must match ID')
            insert(meta)
        else:
            raise ValidationError('Unsupported snapshot path')
    for artifact_id, entries in groups.items():
        if 'metadata.json' in entries:
            meta = _subject('artifact-metadata', artifact_id, lambda: (
                metadata_cache.metadata(entries['metadata.json'], sidecar=True)
                if metadata_cache is not None else
                validate_metadata(parse_json(entries['metadata.json']), sidecar=True)))
            require(set(entries) == {'metadata.json', meta['file']}, 'Missing or extra sidecar content')
            if meta['schema_version'] == 2 and meta['kind'] == 'source':
                digest = hashlib.sha256(entries[meta['file']]).hexdigest()
                require(meta['import']['content_sha256'] == digest, 'Source content differs from import provenance')
            if meta['schema_version'] == 3:
                digest = hashlib.sha256(entries[meta['file']]).hexdigest()
                require(meta['generation']['result_sha256'] == digest,
                        'Generated image content differs from provenance')
                require(entries[meta['file']].startswith(b'\x89PNG\r\n\x1a\n'),
                        'Generated image content is not PNG')
        else:
            require(len(entries) == 1, 'Expected one Markdown artifact')
            name, data = next(iter(entries.items()))
            require(name.endswith('.md'), 'Binary artifact needs sidecar')
            meta = _subject('artifact-metadata', artifact_id, lambda: (
                metadata_cache.metadata(data, markdown=True) if metadata_cache is not None
                else validate_metadata(frontmatter(data))))
            require(not (meta['schema_version'] == 2 and meta['kind'] == 'source'),
                    'External v2 source requires sidecar metadata')
        require(meta['id'] == artifact_id, 'Artifact directory must match ID')
        insert(meta)
    for meta in entities.values():
        for relation in meta.get('relations', []):
            require(relation['target_id'] in entities, 'Dangling relation')
    from spikes.reporting_schema import records
    records(files, entities, _record_cache=metadata_cache)
    from spikes.reference_schema import references, shares
    references(files, entities)
    shares(files, entities)
    from spikes.project_relation_schema import records as relation_records
    relation_records(files, entities)
    from spikes.task_record_schema import records as task_records
    task_records(files, entities)
    from spikes.publication_schema import records as publication_records
    publications = publication_records(files, entities)
    if results is not None:
        # Validation already parsed these exact bytes; a reader need not repeat it.
        results['publication'] = publications
    return entities


def validate_transition(base_files, candidate_files, *, allow_privacy_relaxation=False):
    """Enforce invariants that require comparing two valid project snapshots."""
    base = validate_snapshot(base_files)
    candidate = validate_snapshot(candidate_files)
    return _validate_transition(base_files, candidate_files, base, candidate,
                                allow_privacy_relaxation=allow_privacy_relaxation)


def _validate_transition(base_files, candidate_files, base, candidate, *,
                         allow_privacy_relaxation=False, _record_cache=None):
    """Internal invariants over snapshots already validated in this operation."""
    from spikes.reporting_schema import immutable_transition
    immutable_transition(base_files, candidate_files, base, candidate, _record_cache=_record_cache)
    from spikes.reference_schema import transition
    transition(base_files, candidate_files, base, candidate)
    from spikes.task_record_schema import transition as task_record_transition
    task_record_transition(base_files, candidate_files, base, candidate)
    from spikes.project_relation_schema import transition as relation_transition
    relation_transition(base_files, candidate_files, base, candidate)
    privacy = {'public': 0, 'project': 1, 'confidential': 2, 'local-only': 3}
    immutable = ('id', 'kind', 'created_at', 'author_id', 'provenance', 'file',
                 'generation', 'computation')

    def content(files, meta):
        prefix = f"artifacts/{meta['id']}/"
        if 'file' in meta:
            return files[prefix + meta['file']]
        paths = [path for path in files if path.startswith(prefix)]
        require(len(paths) == 1, 'Unsupported source layout')
        return files[paths[0]]

    def output_provenance(data):
        markers = [marker for marker in
                   (b'<!-- fpw-chat-output-v1\n', b'<!-- fpw-summary-v1\n')
                   if marker in data]
        if not markers:
            return None
        require(len(markers) == 1, 'Multiple LLM provenance records')
        marker = markers[0]
        require(data.count(marker) == 1, 'Duplicate LLM output provenance')
        tail = data.split(marker, 1)[1]
        require(b'\n-->\n' in tail, 'Unclosed LLM output provenance')
        return marker + tail.split(b'\n-->\n', 1)[0]

    for id_, before in base.items():
        after = candidate.get(id_)
        if (before['kind'] == 'document'
                and before['provenance'] in {'llm-generated', 'llm-transformed'}):
            before_record = output_provenance(content(base_files, before))
            if before_record is not None:
                require(after is not None and after['kind'] == 'document',
                        'LLM output removal is unsupported')
                require(output_provenance(content(candidate_files, after)) == before_record,
                        'LLM output provenance changed')
        if before['kind'] not in {'source', 'snapshot'}:
            continue
        label = before['kind'].capitalize()
        require(after is not None, f'{label} removal is unsupported')
        require(all(before.get(key) == after.get(key) for key in immutable),
                f'Immutable {before["kind"]} metadata changed')
        require(content(base_files, before) == content(candidate_files, after),
                f'Immutable {before["kind"]} content changed')
        if before['kind'] == 'source' and before['schema_version'] == 2:
            require(after['schema_version'] == 2 and before['import'] == after.get('import'),
                    'Immutable source import provenance changed')
        require(allow_privacy_relaxation or privacy[after['privacy']] >= privacy[before['privacy']],
                f'{label} privacy relaxation requires explicit authorization')
    return candidate
