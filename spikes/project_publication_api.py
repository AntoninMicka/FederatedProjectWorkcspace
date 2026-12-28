# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Request-scoped facade; project and provider permissions remain server-side."""
from spikes.metadata import require
from spikes.project_publication import ProjectPublications

PREFIX='/v1/project-publication/'
ACTIONS=('cleanup/preview','cleanup/confirm','publish/progress','pages/route-preview','pages/relocate','bulk/list','bulk/check','analytics/status','analytics/configure','analytics/report','analytics/export','shared/list','shared/save','shared/configure','publish/close-preview','publish/close-confirm','publish/cancel','publish/pending','publish/prepare','publish/confirm','publish/status','domains/cancel','domains/status','domains/preview','domains/confirm','pages/list','pages/save','pages/save-many','pages/preview','status','save','preview','release-preview','generate','approve','revoke','public-selection','candidates','target/configure',
         'deployment/status','deployment/preview','deployment/confirm','deployment/cancel',
         'migration/preview','migration/import','migration/cutover-preview','migration/cutover','migration/rollback')
ROUTES={PREFIX+a for a in ACTIONS}


def dispatch(handler, request):
    from spikes.publication_jobs import ACTIONS as BACKGROUND,progress,run
    require(isinstance(request,dict) and 'project_id' in request, 'Publication project scope is required')
    chat=handler.server.chat_service; refs=chat.cross_references()
    service=ProjectPublications(handler.server.projects.node_path,handler.server.publication_cms,
        user_id=refs.user_id,allowed_projects=refs.allowed_projects,writable_projects=refs.writable_projects,
        boundary='private-network' if getattr(handler.server.projects,'network',False) else 'same-node')
    if service.boundary=='private-network':
        handler.server.projects.plan_view(request['project_id'])  # ADR 0020: deny the whole project when any entity is local-only.
    service.resolver=chat.relation_resolver(request['project_id'])
    action=handler.path[len(PREFIX):]
    if action=='publish/progress':return progress(service,request)
    if action in BACKGROUND:
        service._authorize(request['project_id'],manage=True);service._admin()
        return run(service,action,request,_background(service,action))
    if action.startswith('cleanup/'):
        from spikes.publication_cleanup import PublicationCleanup
        return getattr(PublicationCleanup(service),action.split('/')[1])(request)
    if action.startswith('bulk/'):
        from spikes.publication_bulk import PublicationBulk
        return getattr(PublicationBulk(service),action.split('/')[1])(request)
    if action.startswith('analytics/'):
        from spikes.publication_analytics import PublicationAnalytics
        return getattr(PublicationAnalytics(service),action.split('/')[1])(request)
    if action.startswith('shared/'):
        from spikes.publication_shared import SharedContent
        shared=SharedContent(service)
        if action=='shared/list':
            require(set(request)=={'project_id','site_set_id'},'Invalid shared library scope')
            return shared.list(**request)
        return getattr(shared,action.split('/')[1])(request)
    if action.startswith('publish/'):
        from spikes.publication_workflow import PublicationWorkflow
        return getattr(PublicationWorkflow(service),action.split('/')[1].replace('-','_'))(request)
    if action.startswith('domains/'):
        from spikes.publication_domains import PublicationDomains
        domains=PublicationDomains(service)
        if action=='domains/status':
            require(set(request)=={'project_id','site_set_id','hostname'},'Invalid domain status request')
            return domains.status(**request)
        return getattr(domains,action.split('/')[1])(request)
    if action.startswith('pages/'):
        from spikes.publication_pages import PublicationPages
        pages=PublicationPages(service)
        if action=='pages/save':return pages.save(request)
        if action=='pages/save-many':return pages.save_many(request)
        if action=='pages/route-preview':return pages.route_preview(request)
        if action=='pages/relocate':return pages.relocate(request)
        if action=='pages/list':
            require(set(request)=={'project_id','site_set_id'},'Invalid page list request')
            return pages.list(**request)
        require({'project_id','site_set_id','mode'}<=set(request)<={'project_id','site_set_id','mode','hostname','path'},'Invalid site graph preview request')
        return pages.preview(**request)
    if action=='status':
        require(set(request)=={'project_id'},'Invalid publication status request')
        result=service.status(**request)
        for name,check in [('can_edit',lambda:service._authorize(request['project_id'],write=True)),
                           ('can_approve',lambda:service._authorize(request['project_id'],manage=True)),
                           ('can_deploy',service._admin)]:
            from spikes.administration import AccessDenied
            try: check();result[name]=True
            except AccessDenied: result[name]=False
        try:
            _,_,root,version,_=service.cms._enabled_module();result['module_version']=version;result['module_ready']=True
            result['default_config']={'schema_version':2,'sites':[]}
        except (ValueError,OSError): result['module_ready']=False
        return result
    if action=='preview':
        require({'project_id','site_set_id','hostname'}<=set(request)<={'project_id','site_set_id','hostname','path'},'Invalid publication preview request')
        return service.preview(**request)
    if action=='release-preview':
        require({'project_id','site_set_id','release_artifact_id','hostname'}<=set(request)<={'project_id','site_set_id','release_artifact_id','hostname','path'},'Invalid exact release preview request')
        return service.release_preview(**request)
    if action=='candidates':
        require(set(request)=={'project_id','site_set_id'},'Invalid publication candidates request')
        return service.candidates(**request)
    if action.startswith('deployment/'): return service.deployment(action.split('/')[1],request)
    if action.startswith('migration/'):
        from spikes.publication_migration import PublicationMigration
        return PublicationMigration(service).dispatch(action.split('/')[1],request)
    methods={'save':service.save,'generate':service.generate,'approve':service.approve,'revoke':service.revoke,
             'public-selection':service.public_selection,'target/configure':service.target_configure}
    require(action in methods,'Unknown publication action')
    return methods[action](request)


def _background(service,action):
    from spikes.publication_bulk import PublicationBulk
    from spikes.publication_workflow import PublicationWorkflow
    if action=='bulk/check':return PublicationBulk(service).check
    return getattr(PublicationWorkflow(service),action.split('/')[1])
