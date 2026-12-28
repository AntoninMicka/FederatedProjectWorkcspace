# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Exact HTTP admission domains, shared by the server and browser.

An independent lane requires an ownership audit, not a read-like route name.
Unknown routes and query variants keep the conservative application domain.
"""

# Each value identifies the exact request field containing the project scope.
# These handlers use request-local work or immutable startup service bindings
# and existing journal/CAS writers;
# they do not replace server.projects or initialize shared server services.
PROJECT_ROUTES = {
    '/v1/projects/search': None,
    '/v1/projects/search/open': None,
    '/v1/projects/open': None,
    '/v1/sources/import': 'source',
    '/v1/outputs/definitions': None,
    '/v1/presentations/open': None,
    '/v1/presentations/save': 'document',
    '/v1/presentations/export/preview': None,
    '/v1/artifacts/preview': None,
    '/v1/artifacts/history/list': None,
    '/v1/artifacts/history/compare': None,
    '/v1/projects/conflicts/list': None,
    '/v1/projects/conflicts/preview': None,
    '/v1/projects/conflicts/confirm': 'resolution',
    '/v1/projects/conflicts/local-preview': None,
    '/v1/projects/conflicts/local-confirm': 'preview',
    '/v1/artifacts/editor/open': None,
    '/v1/artifacts/editor/save': 'document',
    '/v1/artifacts/editor/validate-plan': None,
    '/v1/artifacts/editor/plan-item/open': None,
    '/v1/artifacts/editor/plan-item/delete/preview': None,
    '/v1/artifacts/editor/plan-item/save': 'item',
    '/v1/artifacts/editor/plan-item/create': 'item',
    '/v1/artifacts/editor/plan-item/dependencies': 'item',
    '/v1/artifacts/editor/plan-item/delete': 'item',
    '/v1/artifacts/delete/preview': None,
    '/v1/artifacts/delete/confirm': None,
    '/v1/artifacts/git/status': None,
    '/v1/artifacts/git/preview': None,
    '/v1/artifacts/git/stage': 'request',
    '/v1/artifacts/git/commit': 'preview',
    # Publication editing writes one project through its Workspace journal/CAS
    # and never touches the shared Worker, so the project is its only owner.
    '/v1/project-publication/pages/save': None,
    '/v1/project-publication/pages/save-many': None,
    '/v1/project-publication/pages/relocate': None,
    '/v1/project-publication/shared/save': None,
    '/v1/project-publication/shared/configure': None,
    '/v1/project-publication/save': None,
    '/v1/project-publication/approve': None,
    '/v1/project-publication/revoke': None,
    '/v1/project-publication/public-selection': None,
}

# Request-local views, with native snapshot/HEAD/pending validation. Mutating
# previews and all saves retain the original per-project HTTP writer owner.
PROJECT_READ_ROUTES = frozenset({
    '/v1/projects/open', '/v1/outputs/definitions', '/v1/presentations/open',
    '/v1/presentations/export/preview', '/v1/artifacts/preview',
    '/v1/artifacts/history/list', '/v1/artifacts/history/compare',
    '/v1/projects/conflicts/list', '/v1/projects/conflicts/preview',
    '/v1/projects/conflicts/local-preview', '/v1/artifacts/editor/open',
})

# Provider inventory; execution, status and control overrides follow below.
# Exact audited paths: no prefix classification occurs at request time.
PROVIDER_ROUTES = frozenset({
    '/v1/administration',
    '/v1/atlascloud/configure',
    '/v1/atlascloud/models',
    '/v1/atlascloud/remove',
    '/v1/atlascloud/status',
    '/v1/autonomy/activate',
    '/v1/autonomy/advance',
    '/v1/autonomy/approve',
    '/v1/autonomy/attach',
    '/v1/autonomy/cancel',
    '/v1/autonomy/detach',
    '/v1/autonomy/pause',
    '/v1/autonomy/pause-all',
    '/v1/autonomy/prepare',
    '/v1/autonomy/replace',
    '/v1/autonomy/research/draft',
    '/v1/autonomy/research/prepare',
    '/v1/autonomy/resume',
    '/v1/autonomy/resume-all',
    '/v1/autonomy/revision/confirm',
    '/v1/autonomy/revision/propose',
    '/v1/autonomy/search/edit',
    '/v1/autonomy/search/prepare',
    '/v1/autonomy/send-now',
    '/v1/autonomy/status',
    '/v1/backend-catalog/reset',
    '/v1/backend-catalog/status',
    '/v1/backend-metrics/configure',
    '/v1/backend-metrics/refresh',
    '/v1/backend-metrics/status',
    '/v1/chat/archive',
    '/v1/chat/assign',
    '/v1/chat/configure',
    '/v1/chat/delete/confirm',
    '/v1/chat/delete/preview',
    '/v1/chat/models',
    '/v1/chat/orchestration',
    '/v1/chat/output',
    '/v1/chat/preferences',
    '/v1/chat/response-language',
    '/v1/chat/send',
    '/v1/chat/send-stream',
    '/v1/chat/snapshot',
    '/v1/chat/status',
    '/v1/chat/test',
    '/v1/direct/configure',
    '/v1/direct/models',
    '/v1/direct/remove',
    '/v1/direct/status',
    '/v1/external/cancel',
    '/v1/external/configure',
    '/v1/external/confirm',
    '/v1/external/models',
    '/v1/external/preview',
    '/v1/external/propose',
    '/v1/external/request',
    '/v1/external/send',
    '/v1/external/send-stream',
    '/v1/external/status',
    '/v1/extraction/preview',
    '/v1/extraction/publish',
    '/v1/extraction/status',
    '/v1/google-drive/authorize',
    '/v1/google-drive/configure',
    '/v1/google-drive/confirm',
    '/v1/google-drive/preview',
    '/v1/google-drive/recover',
    '/v1/google-drive/status',
    '/v1/media/comfyui/configure',
    '/v1/media/confirm',
    '/v1/media/openai/configure',
    '/v1/media/preview',
    '/v1/media/publish',
    '/v1/media/status',
    '/v1/metadata-suggestions/preview',
    '/v1/metadata-suggestions/publish',
    '/v1/metadata-suggestions/status',
    '/v1/model-catalog/import',
    '/v1/model-catalog/knowledge',
    '/v1/model-selection/preferences',
    '/v1/model-selection/status',
    '/v1/node-telemetry/configure',
    '/v1/node-telemetry/run',
    '/v1/notebooklm/confirm',
    '/v1/notebooklm/plan',
    '/v1/notebooklm/preview',
    '/v1/projects/create/confirm',
    '/v1/projects/create/preview',
    '/v1/projects/delete/confirm',
    '/v1/projects/delete/preview',
    '/v1/projects/delete/purge/confirm',
    '/v1/projects/delete/purge/preview',
    '/v1/projects/delete/restore/confirm',
    '/v1/projects/delete/restore/preview',
    '/v1/projects/delete/trash',
    '/v1/projects/repair/check',
    '/v1/projects/repair/confirm',
    '/v1/projects/repair/preview',
    '/v1/projects/repair/receipt',
    '/v1/publication-cms/connection/status',
    '/v1/publication-cms/configure',
    '/v1/publication-cms/deployment/configure',
    '/v1/publication-cms/deployment/confirm',
    '/v1/publication-cms/deployment/preview',
    '/v1/publication-cms/deployment/status',
    '/v1/publication-cms/generate',
    '/v1/publication-cms/preview',
    '/v1/publication-cms/status',
    '/v1/search/configure',
    '/v1/search/status',
    '/v1/search/test',
    '/v1/summary/preview',
    '/v1/summary/publish',
    '/v1/summary/status',
    '/v1/tasks/artifact',
    '/v1/tasks/cancel',
    '/v1/tasks/external/cancel',
    '/v1/tasks/external/confirm',
    '/v1/tasks/external/preview',
    '/v1/tasks/file-edit/confirm',
    '/v1/tasks/file-edit/preview',
    '/v1/tasks/list',
    '/v1/tasks/presentation/confirm',
    '/v1/tasks/public-source/confirm',
    '/v1/tasks/public-source/preview',
    '/v1/tasks/public-source/result',
    '/v1/tasks/route',
    '/v1/tasks/route-stream',
    '/v1/tasks/search/confirm',
    '/v1/tasks/search/preview',
    '/v1/tasks/search/query',
    '/v1/workflows/creator/dispatch',
    '/v1/workflows/opponent/dispatch',
    '/v1/workflows/opponent/prepare',
    '/v1/workflows/prepare',
    '/v1/workflows/publish',
    '/v1/workflows/status',
})

# AUDIT-B9-T1: one owner per server service object. Each service keeps its own
# durable store and is constructed once at startup; the shared ChatService
# already serves concurrent execution/status lanes behind its native locks.
# Only creation, deletion, repair and imports replace ``server.projects``.
PROVIDER_SERVICE_PREFIXES = (
    ('/v1/administration', 'administration'),
    ('/v1/autonomy/', 'autonomy'),
    ('/v1/projects/', 'node_projects'), ('/v1/notebooklm/', 'node_projects'),
    ('/v1/google-drive/', 'google_drive'),
    ('/v1/media/', 'media'),
    ('/v1/extraction/', 'derivations'), ('/v1/summary/', 'derivations'),
    ('/v1/metadata-suggestions/', 'derivations'),
    ('/v1/workflows/', 'workflows'),
    ('/v1/search/', 'search'),
    ('/v1/publication-cms/', 'publication'),
)


def _provider_owner(path):
    return next((lane for prefix, lane in PROVIDER_SERVICE_PREFIXES if path.startswith(prefix)), 'provider')


# Resolved once at import; a request only ever matches exact audited paths.
PROVIDER_SERVICE_LANES = {path: _provider_owner(path) for path in PROVIDER_ROUTES}

# Long dispatch remains bounded/ordered, without owning status or control.
# Native run IDs, claim/CAS, configuration guards and privacy remain authority.
PROVIDER_EXECUTION_ROUTES = frozenset({
    '/v1/chat/send', '/v1/chat/send-stream', '/v1/chat/test', '/v1/chat/models',
    '/v1/external/send', '/v1/external/send-stream', '/v1/external/models',
    '/v1/tasks/route', '/v1/tasks/route-stream',
    '/v1/workflows/creator/dispatch', '/v1/workflows/opponent/dispatch',
    '/v1/tasks/search/confirm', '/v1/tasks/public-source/confirm',
    '/v1/tasks/external/confirm', '/v1/external/confirm',
})
PROVIDER_STATUS_ROUTES = frozenset({
    '/v1/chat/status', '/v1/chat/snapshot', '/v1/chat/output', '/v1/tasks/list',
})
PROVIDER_CONTROL_ROUTES = frozenset({
    '/v1/tasks/cancel', '/v1/external/cancel', '/v1/tasks/external/cancel',
    '/v1/autonomy/cancel', '/v1/autonomy/pause', '/v1/autonomy/pause-all',
})

# Listing administration has its own persistent registry/sync-store owners.
# Every mutation and unknown action conservatively retains the provider owner.
ACTION_LANES = {
    '/v1/administration': {'list': 'node_status'},
    # Projection only: native project/index/journal and queue-file locks still
    # guard reads. Mutations retain the bridge publication/review owner.
    '/v1/task-queue': {'status': 'task_queue_status', 'owner-status': 'task_queue_status'},
    '/v1/task-work': {'status': 'task_work_status', 'inspect': 'task_work_status', 'capture': 'task_work_status', 'history': 'task_work_status', 'record-output': 'task_work_status', 'record-list': 'task_work_status', 'record-preview': 'task_work_status', 'record-activity-preview': 'task_work_status'},
    # Catalog discovery and immutable extension packages do not own queue
    # publication/review state. Project/index and SQLite owners still apply.
    '/v1/ide-bridge/connection/exchange': {
        'status': 'ide_status', 'extension-update': 'ide_update',
        # Owner order only (ADR 0090); the shared queue-file lock still applies.
        'owner-queue': 'ide_status',
    },
}

# Exact routes and literal actions only; never retain arbitrary request data.
DIAGNOSTIC_ACTIONS = {
    '/v1/task-queue': frozenset({'status', 'add', 'remove-preview', 'remove',
        'revalidate', 'repair-preview', 'repair', 'remove-single-preview',
        'remove-single', 'move', 'set-flag', 'owner-status', 'owner-move'}),
    '/v1/ide-bridge/connection/exchange': frozenset({'status', 'extension-update',
        'map', 'bind', 'exchange', 'panel', 'document', 'queue', 'queue-document', 'owner-queue'}),
}

# Julia owns its worker/error maps and durable run journal independently of
# providers and monitoring. Keep all twelve HTTP operations serialized together;
# status/cancel/reconcile are not classified as pure reads.
JULIA_ROUTES = frozenset({
    '/v1/julia/cancel',
    '/v1/julia/definitions',
    '/v1/julia/editor/delete/confirm',
    '/v1/julia/editor/delete/preview',
    '/v1/julia/editor/open',
    '/v1/julia/editor/save',
    '/v1/julia/execute',
    '/v1/julia/output',
    '/v1/julia/preview',
    '/v1/julia/publish',
    '/v1/julia/reconcile',
    '/v1/julia/status',
})

# Monitoring lifecycle, publication and sidecar state keep one serialized owner.
# The manual public RSS cache has no project/monitoring state and owns its lane.
MONITORING_ROUTES = frozenset({
    '/v1/monitoring/block-compose',
    '/v1/monitoring/block-configure',
    '/v1/monitoring/block-x-collect',
    '/v1/monitoring/block-process', '/v1/monitoring/block-reprocess',
    '/v1/monitoring/block-publish',
    '/v1/monitoring/block-release',
    '/v1/monitoring/block-task-run',
    '/v1/monitoring/block-tick',
    '/v1/monitoring/blocks',
    '/v1/monitoring/blocks-save',
    '/v1/monitoring/block-delete',
    '/v1/monitoring/legacy-delete-preview',
    '/v1/monitoring/legacy-delete',
    '/v1/monitoring/cancel',
    '/v1/monitoring/correct',
    '/v1/monitoring/definition-save',
    '/v1/monitoring/definitions',
    '/v1/monitoring/filter-preview',
    '/v1/monitoring/finding-transition',
    '/v1/monitoring/migration-apply',
    '/v1/monitoring/migration-cancel',
    '/v1/monitoring/migration-inventory',
    '/v1/monitoring/migration-preview',
    '/v1/monitoring/migration-resume',
    '/v1/monitoring/pool-view',
    '/v1/monitoring/presentation',
    '/v1/monitoring/publish',
    '/v1/monitoring/retry',
    '/v1/monitoring/rss-configure',
    '/v1/monitoring/rss-reconcile',
    '/v1/monitoring/rss-status',
    '/v1/monitoring/rss-tick',
    '/v1/monitoring/run',
    '/v1/monitoring/save',
    '/v1/monitoring/synthesis-freshness',
    '/v1/monitoring/synthesis-run',
    '/v1/monitoring/synthesis-trace',
    '/v1/monitoring/view',
    '/v1/monitoring/output',
    '/v1/monitoring/workflow-run',
    '/v1/monitoring/workflow-save',
})
MONITORING_EXECUTION_ROUTES = frozenset({
    '/v1/monitoring/block-x-collect',
    '/v1/monitoring/run', '/v1/monitoring/synthesis-run', '/v1/monitoring/workflow-run',
    '/v1/monitoring/block-process', '/v1/monitoring/block-reprocess', '/v1/monitoring/block-task-run',
    '/v1/monitoring/block-compose', '/v1/monitoring/block-publish',
    '/v1/monitoring/block-tick', '/v1/monitoring/rss-tick', '/v1/monitoring/publish',
    '/v1/monitoring/migration-preview', '/v1/monitoring/migration-apply',
    '/v1/monitoring/migration-resume',
})
MONITORING_CONTROL_ROUTES = frozenset({
    '/v1/monitoring/cancel', '/v1/monitoring/migration-cancel',
    '/v1/monitoring/block-release',
})
RSS_SOURCE_ROUTES = frozenset({
    '/v1/rss-sources/sync-settings', '/v1/rss-sources/sync', '/v1/rss-sources/sync-resolve',
    '/v1/rss-sources/refresh',
    '/v1/rss-sources/view',
    '/v1/rss-sources/save',
    '/v1/rss-sources/import-preview',
})

# Node-local X configuration, cleanup and unknown-close share a serialized owner.
# Even view can purge retained state. Request-local XService instances use the
# native bounded SQLite writer and credential/pool owners; none of these routes
# performs a paid network read. Collection keeps the monitoring execution lane.
X_SOURCE_ROUTES = frozenset({
    '/v1/x-sources/view', '/v1/x-sources/save',
    '/v1/x-sources/close', '/v1/x-sources/forget',
})

# Bridge mappings, mailbox/review and queue publication share one owner.
IDE_QUEUE_ROUTES = frozenset({
    '/v1/ide-bridge/connection/create',
    '/v1/ide-bridge/connection/exchange',
    '/v1/ide-bridge/connection/map',
    '/v1/ide-bridge/connection/revoke',
    '/v1/ide-bridge/connection/renew',
    '/v1/ide-bridge/connection/renewal',
    '/v1/ide-bridge/connections',
    '/v1/ide-bridge/create',
    '/v1/ide-bridge/exchange',
    '/v1/ide-bridge/review',
    '/v1/ide-bridge/revoke',
    '/v1/ide-bridge/status',
    '/v1/ide-queue/publish',
    '/v1/task-queue',
})

# Refinement reads can initialize/migrate proposals; decisions/apply share that
# same durable review lifecycle. Source references own no live project plan.
REFINEMENT_ROUTES = frozenset({
    '/v1/roadmap-refinement/list',
    '/v1/roadmap-refinement/detail',
    '/v1/roadmap-refinement/reconcile/preview',
    '/v1/roadmap-refinement/decide',
    '/v1/roadmap-refinement/decide-all',
    '/v1/roadmap-refinement/apply',
})
REFERENCE_ROUTES = frozenset({'/v1/document-patterns', '/v1/roadmap/graph'})

# Node preferences share mutable application-access state. Network transfers
# never own their control/status domain; native journals/flocks own correctness.
NODE_PREFERENCE_ROUTES = frozenset({
    '/v1/application-access', '/v1/counter', '/v1/gamepad/settings',
    '/v1/session', '/v1/user-profile',
})
FEDERATION_CONTROL_ROUTES = frozenset({
    '/v1/federation/content/cancel', '/v1/federation/content/reconcile',
    '/v1/federation/content/settings', '/v1/federation/content/start-all',
    '/v1/replications/status',
})
FEDERATION_TRANSFER_LANES = {
    '/v1/federation/catalog/reconcile': 'catalog_transfer',
    '/v1/replications/sync': 'replication_transfer',
    '/v1/federation/enroll': 'enrollment',
}

# Publication (AUDIT-B9-T1). One Cloudflare Worker and one CMS renderer exist
# per node, so building and releasing have a single node owner. Everything else
# is split by what it really protects; native flocks/CAS stay the authority.
_PUBLICATION = '/v1/project-publication/'
PUBLICATION_ROUTES = frozenset(_PUBLICATION + action for action in (
    'publish/prepare', 'publish/confirm', 'publish/close-preview', 'publish/close-confirm',
    'generate', 'target/configure', 'analytics/configure', 'cleanup/preview', 'cleanup/confirm',
    'deployment/preview', 'deployment/confirm', 'domains/preview', 'domains/confirm',
    'migration/preview', 'migration/import', 'migration/cutover-preview',
    'migration/cutover', 'migration/rollback'))
# Committed snapshots and node-local receipts only: no network, no writer lock.
PUBLICATION_READ_ROUTES = frozenset(_PUBLICATION + action for action in (
    'status', 'preview', 'release-preview', 'candidates', 'pages/list', 'pages/preview',
    'pages/route-preview', 'shared/list', 'bulk/list', 'publish/pending', 'analytics/status'))
# May wait for the provider; never blocks editing, reading or cancellation.
PUBLICATION_STATUS_ROUTES = frozenset(_PUBLICATION + action for action in (
    'publish/status', 'deployment/status', 'domains/status'))
PUBLICATION_REPORT_ROUTES = frozenset(_PUBLICATION + action for action in (
    'bulk/check', 'analytics/report', 'analytics/export'))
# A single SQLite transition decides between cancellation and dispatch.
PUBLICATION_CONTROL_ROUTES = frozenset(_PUBLICATION + action for action in (
    'publish/cancel', 'publish/progress', 'deployment/cancel', 'domains/cancel'))

# Sharing and relations read or write two projects per request and maintain the
# shared reference cache: a concurrent read could clear a revocation tombstone
# another one just wrote. They keep one owner, separate from publication.
RELATION_ROUTES = frozenset({
    '/v1/project-relations/graph',
    '/v1/project-relations/overview', '/v1/project-relations/sources',
    '/v1/project-relations/source/view', '/v1/project-relations/source/pin',
    '/v1/project-relations/proposal/preview', '/v1/project-relations/evidence/preview',
    '/v1/project-relations/confirm',
    '/v1/sharing/overview', '/v1/sharing/share/preview', '/v1/sharing/share/confirm',
    '/v1/sharing/attach/preview', '/v1/sharing/attach/confirm', '/v1/sharing/reference/view',
    '/v1/sharing/repin/preview', '/v1/sharing/repin/confirm', '/v1/sharing/fork/preview',
    '/v1/sharing/fork/confirm', '/v1/sharing/detach/preview', '/v1/sharing/detach/confirm',
    '/v1/sharing/revoke/preview', '/v1/sharing/revoke/confirm',
})

# These service domains acquire admission after authentication/body parsing.
SERVICE_ROUTES = (PROVIDER_ROUTES | JULIA_ROUTES | MONITORING_ROUTES | RSS_SOURCE_ROUTES | X_SOURCE_ROUTES
                  | IDE_QUEUE_ROUTES | REFINEMENT_ROUTES | REFERENCE_ROUTES
                  | NODE_PREFERENCE_ROUTES | FEDERATION_CONTROL_ROUTES
                  | PUBLICATION_ROUTES | PUBLICATION_READ_ROUTES | PUBLICATION_STATUS_ROUTES
                  | PUBLICATION_REPORT_ROUTES | PUBLICATION_CONTROL_ROUTES | RELATION_ROUTES
                  | frozenset({'/v1/task-work'}) | frozenset(FEDERATION_TRANSFER_LANES))

# Peer protocols authenticate a signed body themselves, inside their own lane.
PEER_ROUTES = frozenset({
    '/v1/federation/content-sync', '/v1/federation/content-part', '/v1/federation/probe', '/v1/federation/catalog',
    '/v1/federation/rss-subscriptions', '/v1/federation/content-state', '/v1/federation/replicate',
})

# Lanes whose owner waits for a model, a provider, another node or a renderer.
# Such a run leaves the HTTP worker pool for its own bounded capacity
# (AUDIT-B10-T2), so ordinary requests always find a worker.
EXECUTION_LANES = frozenset({
    'provider_execution', 'monitoring_execution', 'julia',
    'publication', 'publication_status', 'publication_report',
    'catalog_transfer', 'replication_transfer', 'enrollment',
})

# Admission priority only; authentication/role/native ownership still apply.
RESERVED_ROUTES = (PROVIDER_CONTROL_ROUTES | MONITORING_CONTROL_ROUTES
                   | PUBLICATION_CONTROL_ROUTES | frozenset({
    '/v1/diagnostics/status', '/v1/tasks/run-control', '/v1/julia/cancel',
    '/v1/federation/content/cancel',
}))

STREAM_ROUTES = frozenset({
    '/v1/chat/send-stream', '/v1/tasks/route-stream', '/v1/external/send-stream',
})

ROUTE_LANES = {
    '/v1/diagnostics/status': 'diagnostics',
    '/v1/node-telemetry/status': 'telemetry',
    '/v1/chat/availability': 'availability',
    '/v1/tasks/run-control': 'availability',
    # Immutable committed Git snapshots and atomically published registration.
    '/v1/projects': 'catalog',
    # All HTTP owners of the selected deck, public state and session identity.
    # This is a serialized mutating domain, not a read-only exemption.
    '/v1/presentations/use': 'presentation',
    '/v1/presentation/status': 'presentation',
    '/v1/presentation/control': 'presentation',
    '/v1/presentation/public': 'presentation',
    # Keep inbound requests serialized, including replay check -> publication
    # -> durable response. Project publication still owns its journal lock.
    '/v1/federation/content-sync': 'content_sync',
    # Validated slices of a large history; the native receive lock still applies.
    '/v1/federation/content-part': 'content_part',
    **dict.fromkeys(PROJECT_ROUTES, 'project'),
    **PROVIDER_SERVICE_LANES,
    **dict.fromkeys(JULIA_ROUTES, 'julia'),
    **dict.fromkeys(MONITORING_ROUTES, 'monitoring'),
    **dict.fromkeys(RSS_SOURCE_ROUTES, 'rss_sources'),
    **dict.fromkeys(X_SOURCE_ROUTES, 'x_sources'),
    # Network wait owns no reader cache; definitions use the native SQLite CAS.
    '/v1/rss-sources/sync': 'catalog_transfer',
    # AUDIT-B2-T2 (A07/A11): readers and control never wait behind fetch/publish.
    # The view takes only a short cache snapshot; Julia status/output/cancel use
    # request-local executors, their SQLite store and the short worker-map mutex.
    '/v1/rss-sources/view': 'rss_view',
    '/v1/julia/status': 'julia_status', '/v1/julia/output': 'julia_status',
    '/v1/julia/cancel': 'julia_control',
    **dict.fromkeys(IDE_QUEUE_ROUTES, 'ide_queue'),
    **dict.fromkeys(REFINEMENT_ROUTES, 'review'),
    # Unrelated reference computations keep separate serialized owners (A11).
    '/v1/roadmap/graph': 'roadmap_graph', '/v1/document-patterns': 'document_patterns',
    **dict.fromkeys(NODE_PREFERENCE_ROUTES, 'node_preferences'),
    **dict.fromkeys(FEDERATION_CONTROL_ROUTES, 'federation_control'),
    **FEDERATION_TRANSFER_LANES,
    **dict.fromkeys(PUBLICATION_ROUTES, 'publication'),
    **dict.fromkeys(PUBLICATION_READ_ROUTES, 'publication_read'),
    **dict.fromkeys(PUBLICATION_STATUS_ROUTES, 'publication_status'),
    **dict.fromkeys(PUBLICATION_REPORT_ROUTES, 'publication_report'),
    **dict.fromkeys(PUBLICATION_CONTROL_ROUTES, 'publication_control'),
    **dict.fromkeys(RELATION_ROUTES, 'relations'),
    **dict.fromkeys(PROJECT_READ_ROUTES, 'project_read'),
    **dict.fromkeys(PROVIDER_EXECUTION_ROUTES, 'provider_execution'),
    **dict.fromkeys(PROVIDER_STATUS_ROUTES, 'provider_status'),
    **dict.fromkeys(PROVIDER_CONTROL_ROUTES, 'provider_control'),
    **dict.fromkeys(MONITORING_EXECUTION_ROUTES, 'monitoring_execution'),
    **dict.fromkeys(MONITORING_CONTROL_ROUTES, 'monitoring_control'),
    # Peer protocols validate their own authentication/body before native writes.
    # Give each protocol bounded capacity without owning unrelated UI domains.
    '/v1/task-work': 'task_work',
    '/v1/federation/probe': 'peer_probe',
    '/v1/federation/catalog': 'peer_catalog',
    '/v1/federation/rss-subscriptions': 'peer_catalog',
    '/v1/federation/content-state': 'peer_state',
    '/v1/federation/replicate': 'peer_replication',
}

LANES = tuple(sorted({'application', *ROUTE_LANES.values(),
                     *(lane for actions in ACTION_LANES.values() for lane in actions.values())} - {'project'}))


def request_lane(path, request=None):
    action = request.get('action') if isinstance(request, dict) else None
    if isinstance(action, str) and action in ACTION_LANES.get(path, {}):
        return ACTION_LANES[path][action] + '_lane'
    return ROUTE_LANES.get(path, 'application') + '_lane'


def validate_route_ownership(paths):
    missing = set(paths) - set(ROUTE_LANES)
    if missing:
        raise ValueError("HTTP routes require an ownership audit: " + ", ".join(sorted(missing)))
