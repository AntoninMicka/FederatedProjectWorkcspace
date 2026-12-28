# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Read-only multi-host comparison; updates use one existing publication workflow."""
import json
from pathlib import Path
import re
import tempfile
from spikes.metadata import require
from spikes import publication_release as releases
from spikes.publication_cloudflare import CloudflareUnavailable, WORKER_SCRIPT
from spikes.publication_shared import SharedContent
from spikes.publication_workflow import PublicationWorkflow


class PublicationBulk:
    def __init__(self,service):
        self.service=service
        self.flow=PublicationWorkflow(service)

    def _scope(self,request):
        self._access(request)
        state,site,snapshot,identity,_=self.service._inputs(request['project_id'],request['site_set_id'])
        return state,site,snapshot,identity

    def _access(self,request):
        self.service._authorize(request['project_id'],manage=True);self.service._admin()
        target=self.service._read_target()
        require(not target or all(target[k]==request[k] for k in ('project_id','site_set_id')),'Another project owns this publication target')
        if target:self.service._target(request['project_id'],request['site_set_id'])

    def list(self,request):
        require(set(request)=={'project_id','site_set_id'},'Invalid bulk publication scope')
        # An inventory needs names only; rendering inputs belong to check().
        self._access(request)
        state,site=self.service._site(request['project_id'],request['site_set_id'])
        library,hostnames=self.service._domains(state,site)
        titles={s['hostname']:s['title'] for s in site['config']['sites']}
        pending=self.flow.pending(request)['attempt'];selection=[]
        if pending:
            intent=json.loads(releases.read_file(self.service.cms._root()/'publication-workflows'/pending['operation_id']/'intent.json'))
            selection=intent['preview']['plan'].get('selected_hostnames',[intent['request'].get('hostname')])
        return dict(expected_head=state[1],pending=pending,pending_selection=selection,domains=[dict(hostname=h,title='Sdílená knihovna' if h==library else titles.get(h,h),kind='library' if h==library else 'website') for h in hostnames])

    def check(self,request):
        require(set(request)=={'project_id','site_set_id','expected_head','hostnames'},'Invalid bulk check')
        state,site,snapshot,identity=self._scope(request)
        selected=request['hostnames']
        require(isinstance(selected,list) and 0<len(selected)<=32 and all(isinstance(h,str) and h in self.service.cms._hostnames(snapshot) for h in selected)
                and len(selected)==len(set(selected)),'Invalid bulk domain selection')
        require(state[1]==request['expected_head'],'Project changed before bulk check')
        selected=sorted(selected)
        def incomplete(status,message):
            return dict(expected_head=state[1],state=status,message=message,domains=[dict(hostname=h,state=status,changed_files=None) for h in selected])
        try:
            deployment=self.service.cms.deployment;binding=deployment._binding();secret=deployment._credential(binding)
            observed=deployment.transport.status(binding,secret)
            if not observed.get('exists'):return incomplete('unavailable','Publikační Worker není dostupný.')
            if observed.get('drifted'):return incomplete('unknown','Provoz Workeru je rozdělený nebo se změnil; nejprve ověřte jeho stav.')
            try:baseline=self.flow._baseline(binding,observed)
            except (ValueError,FileNotFoundError):return incomplete('unknown','Aktivní vydání nelze spojit s ověřenými soubory.')
            old=releases.verify(self.service.cms._root()/'publication-releases'/baseline,baseline) if baseline else None
            previous=dict(old.contents) if old else {}
            _,_,root,_,_=self.service._module()
            with tempfile.TemporaryDirectory(prefix='publication-bulk-check-',dir=self.service.cms._root()) as temp:
                output=Path(temp)/'sites'
                self.service.cms._run(root,releases.encoded(site['config']),output,inputs=self.service._render_inputs(snapshot))
                SharedContent(self.service).render(output,snapshot)
                current=releases.files(output,self.service.cms._hostnames(snapshot))
            # Both source and provider observations must still match after rendering.
            after=self.service._inputs(request['project_id'],request['site_set_id'])
            require(after[0][1]==state[1] and after[3]==identity,'Project changed during bulk check')
            fresh=deployment.transport.status(binding,secret)
            require(deployment._binding()==binding,'Provider changed during bulk check')
            if any(fresh.get(k)!=observed.get(k) for k in ('version_id','deployment_id','release_sha256','drifted')):
                return incomplete('unknown','Publikované vydání se během kontroly změnilo. Spusťte kontrolu znovu.')
        except (CloudflareUnavailable,OSError):
            return incomplete('unavailable','Stav publikace nelze načíst. Ověřte připojení Cloudflare.')
        worker_current=bool(old and old.manifest['routing_sha256']==releases.digest(WORKER_SCRIPT.replace('__HOSTS__',json.dumps(old.manifest['hostnames'])).encode()))
        rows=[]
        library=(snapshot.get('shared_content') or {}).get('hostname')
        for host in selected:
            paths={p for p in set(current)|set(previous) if p.split('/')[0]==host}
            # Earlier immutable styles are intentionally retained by library releases.
            changed=[p for p in paths if current.get(p)!=previous.get(p) and not (host==library and p not in current and re.fullmatch(re.escape(host)+r'/styles/[0-9a-f]{64}\.css',p))]
            published=any(p.startswith(host+'/') for p in previous)
            status='unpublished' if not published else 'outdated' if changed or not worker_current else 'current'
            rows.append(dict(hostname=host,state=status,changed_files=len(changed)))
        pending=self.flow.pending({k:request[k] for k in ('project_id','site_set_id')})['attempt']
        return dict(expected_head=state[1],state='checked',domains=rows,worker='current' if worker_current else 'outdated',
                    baseline_release_id=baseline,pending=pending,settings='not-checked',
                    message='Obsah porovnán s aktivním vydáním.'+(' Před další aktualizací ověřte rozpracované publikování.' if pending else ''))
