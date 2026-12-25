# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Request-scoped facade; project and provider permissions remain server-side."""
from spikes.metadata import require
from spikes.project_publication import ProjectPublications

PREFIX='/v1/project-publication/'
ACTIONS=('status','save','preview','release-preview','generate','approve','revoke','public-selection','candidates','target/configure',
         'deployment/status','deployment/preview','deployment/confirm','deployment/cancel',
         'migration/preview','migration/import','migration/cutover-preview','migration/cutover','migration/rollback')
ROUTES={PREFIX+a for a in ACTIONS}


def dispatch(handler, request):
    require(isinstance(request,dict) and 'project_id' in request, 'Publication project scope is required')
    chat=handler.server.chat_service; refs=chat.cross_references()
    service=ProjectPublications(handler.server.projects.node_path,handler.server.publication_cms,
        user_id=refs.user_id,allowed_projects=refs.allowed_projects,writable_projects=refs.writable_projects,
        boundary='private-network' if getattr(handler.server.projects,'network',False) else 'same-node')
    service.resolver=chat.relation_resolver(request['project_id'])
    action=handler.path[len(PREFIX):]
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
            result['default_config']={'schema_version':2,'sites':[dict(hostname=h,presentation='proof-of-idea-original' if h=='proofofidea.cz' else 'standard',sections=['profile'],
                title='Web projektu',description='Veřejná prezentace projektu.',catalog=dict(kind='both',title='Projekty'),
                contacts=[],links=[],cv=[],timeline=[]) for h in ('proofofidea.cz','antoninmicka.cz','tonymicka.cz')]}
        except (ValueError,OSError): result['module_ready']=False
        return result
    if action=='preview':
        require(set(request)=={'project_id','site_set_id','hostname'},'Invalid publication preview request')
        return service.preview(**request)
    if action=='release-preview':
        require(set(request)=={'project_id','site_set_id','release_artifact_id','hostname'},'Invalid exact release preview request')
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
