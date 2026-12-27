# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Project-scoped DNS and Worker-domain operations with a separate durable journal."""
import ipaddress
import json
import re
from urllib.parse import urlencode,quote
from spikes.metadata import require,uuid
from spikes import publication_release as releases
from spikes import publication_schema as schema
from spikes.publication_cloudflare import CloudflareUnknown,CloudflareUnavailable,CloudflareRejected

ID=re.compile(r'[a-f0-9]{32}')
NAME=re.compile(r'[a-z0-9_][a-z0-9_.-]{0,251}[a-z0-9]')
FIELDS=('id','type','name','content','ttl','proxied','priority','comment','modified_on')

class DomainConfigurationError(ValueError):pass
class DomainZoneError(ValueError):pass

class DomainReadError(ValueError):
    def __init__(self,permission,denied):
        self.denied=denied
        super().__init__('Cloudflare data nelze načíst. Ověřte '+('oprávnění tokenu ' if denied else 'spojení a oprávnění ')+permission+' pro daný účet a zónu.')


def record(value):
    require(isinstance(value,dict) and {'type','name','content','ttl','proxied'}<=set(value)<=set(FIELDS)-{'id','modified_on'},'Invalid DNS record fields')
    require(value['type'] in {'A','AAAA','CNAME','TXT','MX','NS'},'Unsupported DNS record type')
    require(isinstance(value['name'],str) and NAME.fullmatch(value['name']) and '..' not in value['name'],'Invalid DNS name')
    require(isinstance(value['content'],str) and 0<len(value['content'])<=2048 and not any(c in value['content'] for c in '\0\r\n'),'Invalid DNS content')
    require(type(value['ttl']) is int and (value['ttl']==1 or 60<=value['ttl']<=86400) and type(value['proxied']) is bool,'Invalid DNS TTL or proxy')
    require(not value['proxied'] or value['type'] in {'A','AAAA','CNAME'} and value['ttl']==1,'Proxy requires an address record and automatic TTL')
    if value['type'] in {'A','AAAA'}:
        require(ipaddress.ip_address(value['content']).version==(4 if value['type']=='A' else 6),'Invalid address family')
    if value['type'] in {'CNAME','MX','NS'}:require(NAME.fullmatch(value['content']) is not None and '_' not in value['content'],'Invalid DNS target')
    if value['type']=='MX':require(type(value.get('priority')) is int and 0<=value['priority']<=65535,'MX priority is required')
    else:require('priority' not in value,'Priority only applies to MX')
    require('comment' not in value or isinstance(value['comment'],str) and len(value['comment'])<=200,'Invalid DNS comment')
    return value


class PublicationDomains:
    def __init__(self,service):
        self.service=service;self.deployment=service.cms.deployment

    def _access(self,pid,sid,hostname):
        self.service._authorize(pid,manage=True);self.service._admin()
        state,site=self.service._site(pid,sid)
        hosts={s['hostname'] for s in site['config']['sites']}|{p['hostname'] for p in state[4].values() if p['schema']==schema.schema('page') and p['site_set_id']==sid and p['disclosure']=='candidate'}
        hosts.update(a['hostname'] for p in state[4].values() if p['schema']==schema.schema('page') and p['site_set_id']==site['id'] and p['disclosure']=='candidate' for a in p.get('aliases',[]))
        from spikes.publication_shared import SharedContent
        shared=SharedContent(self.service).projection(state,site)
        if shared:hosts.add(shared['hostname'])
        require(hostname in hosts,'Domain is not an active candidate of this project')
        try:binding=self.deployment._binding()
        except FileNotFoundError:
            raise DomainConfigurationError('Nejprve nastavte Cloudflare připojení tohoto uzlu.')
        return state,site,binding,self.deployment._credential(binding)

    def _call(self,method,path,token,**kwargs):
        return self.deployment.transport._request(method,path,token,**kwargs)

    def _list(self,path,token):
        items=[]
        for page in range(1,21):
            try:value=self._call('GET',path+('&' if '?' in path else '?')+urlencode(dict(per_page=100,page=page)),token)
            except CloudflareUnavailable as exc:
                permission='Zone Read' if path.startswith('/zones?') else 'DNS Read/Edit' if '/dns_records' in path else 'Workers Read/Edit'
                raise DomainReadError(permission,any(code in str(exc) for code in ('HTTP 401','HTTP 403'))) from exc
            require(isinstance(value,list),'Invalid Cloudflare list response');items.extend(value)
            if len(value)<100:return items
        raise CloudflareUnavailable('Provider list exceeds bounded pagination')

    def _remote(self,binding,token,host,*,require_dns=False):
        parts=host.split('.');zone=None
        for i in range(len(parts)-1):
            name='.'.join(parts[i:]);zones=self._list('/zones?'+urlencode({'account.id':binding['account_id'],'name':name}),token)
            matching=[z for z in zones if z.get('name')==name and z.get('account',{}).get('id')==binding['account_id'] and ID.fullmatch(z.get('id',''))]
            require(len(matching)<=1,'Ambiguous Cloudflare zone')
            if matching:zone=matching[0];break
        if zone is None:raise DomainZoneError('Zóna pro tuto doménu není v připojeném Cloudflare účtu dostupná.')
        dns_error=None
        try:records=self._list('/zones/'+zone['id']+'/dns_records',token)
        except DomainReadError as exc:
            if require_dns:raise
            records=[];dns_error=str(exc)
        records=[r for r in records if r.get('name')==host or str(r.get('name','')).endswith('.'+host)]
        domains=self._list('/accounts/'+binding['account_id']+'/workers/domains?'+urlencode({'zone_id':zone['id']}),token)
        domains=[d for d in domains if d.get('hostname')==host]
        require(len(domains)<=1,'Ambiguous Worker domain')
        if domains:
            domains[0].setdefault('zone_name',zone['name']);domains[0].setdefault('previews_enabled',False)
        return dict(zone=dict(id=zone['id'],name=zone['name']),dns_readable=dns_error is None,dns_error=dns_error,records=[{k:r[k] for k in FIELDS if k in r} for r in records],
            custom_domain=({k:domains[0][k] for k in ('id','hostname','service','environment','zone_id','zone_name','enabled','previews_enabled') if k in domains[0]} if domains else None))

    def _pending(self,pid,sid,host):
        with self.deployment._database() as db:
            rows=db.execute("SELECT operation_id,request_json,state FROM domain_operations WHERE state IN ('prepared','dispatching','unknown') ORDER BY rowid").fetchall()
        result=[]
        for oid,raw,state in rows:
            request=json.loads(raw);scope=request['plan']['scope']
            if (scope['project_id'],scope['site_set_id'],scope['hostname'])==(pid,sid,host):result.append(dict(operation_id=oid,state=state,preview_sha256=request['preview_sha256'],plan=request['plan'],change=request['request']['change']))
        return result

    @staticmethod
    def _achieved(plan,remote):
        if plan['action'].startswith('dns-'):
            before=plan['before'];after=plan['after'];items=remote['records']
            if plan['action']=='dns-delete':return not any(r['id']==before['id'] for r in items)
            matches=[r for r in items if all(r.get(k,False if k=='proxied' else None)==v for k,v in after.items()) and (not before or r['id']==before['id'])]
            return len(matches)==1
        current=remote['custom_domain']
        if plan['action']=='domain-detach':return current is None
        return current is not None and all(current.get(k)==v for k,v in plan['after'].items())

    def status(self,project_id,site_set_id,hostname):
        with self.deployment._writer():
            try:_,_,binding,token=self._access(project_id,site_set_id,hostname)
            except DomainConfigurationError as exc:
                return dict(project_id=project_id,site_set_id=site_set_id,hostname=hostname,state='unconfigured',message=str(exc),worker_name=None,zone=None,records=[],custom_domain=None,pending=[])
            try:remote=self._remote(binding,token,hostname)
            except DomainZoneError as exc:
                return dict(project_id=project_id,site_set_id=site_set_id,hostname=hostname,state='zone-missing',message=str(exc),worker_name=binding['worker_name'],zone=None,records=[],custom_domain=None,pending=self._pending(project_id,site_set_id,hostname))
            except DomainReadError as exc:
                return dict(project_id=project_id,site_set_id=site_set_id,hostname=hostname,state='permission-denied' if exc.denied else 'unavailable',message=str(exc),worker_name=binding['worker_name'],zone=None,records=[],custom_domain=None,pending=self._pending(project_id,site_set_id,hostname))
            pending=self._pending(project_id,site_set_id,hostname)
            for item in pending:
                achieved=(remote['dns_readable'] or not item['plan']['action'].startswith('dns-')) and self._achieved(item['plan'],remote)
                if achieved and item['plan']['action']=='dns-delete':
                    current=self._call('GET','/zones/'+item['plan']['zone']['id']+'/dns_records/'+item['plan']['before']['id'],token)
                    achieved=current is None
                if item['state'] in {'dispatching','unknown'} and achieved:
                    receipt=dict(operation_id=item['operation_id'],state='completed',action=item['plan']['action'],reconciled=True)
                    with self.deployment._database() as db:db.execute("UPDATE domain_operations SET state='completed',receipt_json=? WHERE operation_id=?",(json.dumps(receipt),item['operation_id']));db.commit()
            current=remote['custom_domain'];pending=self._pending(project_id,site_set_id,hostname)
            state=('ok' if current.get('enabled',True) else 'disabled') if current and current['service']==binding['worker_name'] else 'conflict' if current or any(r['type']=='CNAME' and r['name']==hostname for r in remote['records']) else 'dns-only' if any(r['name']==hostname for r in remote['records']) else 'missing'
            if pending:state='prepared' if all(p['state']=='prepared' for p in pending) else 'unknown'
            return dict(project_id=project_id,site_set_id=site_set_id,hostname=hostname,state=state,worker_name=binding['worker_name'],**remote,pending=pending)

    def preview(self,request):
        require(isinstance(request,dict) and set(request)=={'project_id','site_set_id','hostname','action','record_id','record'},'Invalid domain operation')
        pid,sid,host=(request[k] for k in ('project_id','site_set_id','hostname'));state,_,binding,token=self._access(pid,sid,host)
        action=request['action'];require(action in {'dns-create','dns-update','dns-delete','domain-attach','domain-detach'},'Unknown domain action');remote=self._remote(binding,token,host,require_dns=action.startswith('dns-'))
        before=after=None
        if action.startswith('dns-'):
            if action!='dns-create':
                require(isinstance(request['record_id'],str) and ID.fullmatch(request['record_id']),'Invalid DNS record ID')
                before=next((r for r in remote['records'] if r['id']==request['record_id']),None);require(before is not None,'DNS record is outside the selected domain')
            else:require(request['record_id'] is None,'New DNS record must not have an ID')
            if action!='dns-delete':
                after=record(dict(request['record']));require(after['name']==host or after['name'].endswith('.'+host),'DNS name exceeds the selected domain')
                if action=='dns-create':
                    require(not any(r['name']==after['name'] and (r['type']==after['type'] or 'CNAME' in {r['type'],after['type']}) for r in remote['records']),'Conflicting DNS record already exists; edit it explicitly')
                    after['comment']='fpw-plan:'+releases.digest(releases.encoded(dict(request=request,head=state[1],binding=binding)))
            else:require(request['record'] is None,'Delete only accepts an exact record ID')
        else:
            require(request['record_id'] is None and request['record'] is None,'Worker-domain action cannot modify arbitrary DNS records')
            before=remote['custom_domain']
            if action=='domain-attach':
                require(before is None or before.get('service')==binding['worker_name'] and before.get('enabled') is False,'Hostname is already assigned; automatic takeover is forbidden')
                require(not any(r['type']=='CNAME' and r['name']==host for r in remote['records']),'Existing CNAME must be reviewed separately before attachment')
                after=dict(hostname=host,service=binding['worker_name'],environment='production',zone_id=remote['zone']['id'],zone_name=remote['zone']['name'],enabled=True,previews_enabled=False)
            else:require(before is not None and before['service']==binding['worker_name'],'Only this portal Worker can be detached')
        plan=dict(schema='fpw-publication-domain-plan-v1',scope=dict(project_id=pid,site_set_id=sid,hostname=host,actor=self.service.user_id),
            project_head=state[1],binding=binding,zone=remote['zone'],action=action,before=before,after=after,
            dns_before=remote['records'] if remote['dns_readable'] else None,expected_remote_sha256=releases.digest(releases.encoded(remote)),effects=('DNS record and TLS certificate managed by Cloudflare' if action.startswith('domain-') else 'DNS record change; no content deployment'))
        return dict(plan=plan,preview_sha256=releases.digest(releases.encoded(plan)))

    def confirm(self,request):
        require(isinstance(request,dict) and set(request)=={'project_id','site_set_id','hostname','operation_id','preview_sha256','approved','change'} and request['approved'] is True,'Confirm the exact domain plan')
        uuid(request['operation_id']);pid,sid,host=(request[k] for k in ('project_id','site_set_id','hostname'));require(set(request['change'])=={'action','record_id','record'},'Invalid domain change')
        with self.deployment._writer():
            _,_,binding,token=self._access(pid,sid,host)
            with self.deployment._database() as db:row=db.execute('SELECT request_json,state,receipt_json FROM domain_operations WHERE operation_id=?',(request['operation_id'],)).fetchone()
            if row:
                stored=json.loads(row[0]);require(stored['request']==request and stored['plan']['scope']['actor']==self.service.user_id,'Operation ID belongs to another request or actor')
                if row[1]=='completed':return json.loads(row[2])
                require(row[1] not in {'abandoned','rejected'},'Domain operation was cancelled or rejected; prepare a new explicit request')
                if row[1]!='prepared':raise CloudflareUnknown('Domain mutation is unknown; refresh without retrying')
            else:require(not self.deployment._has_pending(),'Resolve pending provider operations first')
            preview=self.preview(dict(project_id=pid,site_set_id=sid,hostname=host,**request['change']))
            require(preview['preview_sha256']==request['preview_sha256'],'Domain plan is stale; review it again')
            plan=preview['plan'];stored=dict(request=request,plan=plan,preview_sha256=preview['preview_sha256'])
            with self.deployment._database() as db:
                if not row:db.execute('INSERT INTO domain_operations VALUES(?,?,?,NULL)',(request['operation_id'],json.dumps(stored,ensure_ascii=False),'prepared'));db.commit()
            self.deployment.checkpoint('domain-prepared')
            require(self.preview(dict(project_id=pid,site_set_id=sid,hostname=host,**request['change']))['preview_sha256']==request['preview_sha256'],'Domain plan changed before dispatch')
            with self.deployment._database() as db:
                claimed=db.execute("UPDATE domain_operations SET state='dispatching' WHERE operation_id=? AND state='prepared'",(request['operation_id'],));db.commit()
                require(claimed.rowcount==1,'Domain operation was cancelled or rejected; prepare a new explicit request')
            self.deployment.checkpoint('domain-dispatching')
            try:
                zone='/zones/'+plan['zone']['id']+'/dns_records';domains='/accounts/'+binding['account_id']+'/workers/domains';action=plan['action']
                if action=='dns-create':result=self._call('POST',zone,token,value=plan['after'],accepted=(200,201))
                elif action=='dns-update':result=self._call('PATCH',zone+'/'+plan['before']['id'],token,value=plan['after'])
                elif action=='dns-delete':result=self._call('DELETE',zone+'/'+plan['before']['id'],token)
                elif action=='domain-attach':result=self._call('PUT',domains,token,value=plan['after'],accepted=(200,201))
                else:result=self._call('DELETE',domains+'/'+quote(plan['before']['id'],safe=''),token)
                require(isinstance(result,dict) and isinstance(result.get('id'),str) and result['id'],'Provider did not acknowledge the domain mutation')
            except CloudflareRejected as exc:
                with self.deployment._database() as db:db.execute("UPDATE domain_operations SET state='rejected' WHERE operation_id=?",(request['operation_id'],));db.commit()
                from spikes.metadata import ValidationError
                raise ValidationError('Cloudflare nastavení odmítl (HTTP '+str(exc.status_code)+'). Ověřte oprávnění nebo kolizi domény; změna nebyla potvrzena.') from exc
            except Exception as exc:
                with self.deployment._database() as db:db.execute("UPDATE domain_operations SET state='unknown' WHERE operation_id=?",(request['operation_id'],));db.commit()
                raise CloudflareUnknown('Domain change outcome is unknown; refresh provider status without retrying') from exc
            receipt=dict(operation_id=request['operation_id'],state='completed',action=action,hostname=host,provider_id=result.get('id'),reconciled=False)
            with self.deployment._database() as db:db.execute("UPDATE domain_operations SET state='completed',receipt_json=? WHERE operation_id=?",(json.dumps(receipt),request['operation_id']));db.commit()
            return receipt


    def cancel(self,request):
        require(isinstance(request,dict) and set(request)=={'project_id','site_set_id','hostname','operation_id','confirmed'} and request['confirmed'] is True,'Confirm cancellation of the prepared domain operation')
        uuid(request['operation_id'])
        self._access(request['project_id'],request['site_set_id'],request['hostname'])
        with self.deployment._database() as db:
            # The dispatch claim is the only competitor; a confirmation that
            # waits for the provider must not hold up its own cancellation.
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT request_json,state FROM domain_operations WHERE operation_id=?',(request['operation_id'],)).fetchone();require(row is not None,'Prepared domain operation not found')
            value=json.loads(row[0]);scope=value['plan']['scope']
            require(scope==dict(project_id=request['project_id'],site_set_id=request['site_set_id'],hostname=request['hostname'],actor=self.service.user_id),'Operation belongs to another scope or actor')
            require(row[1] in {'prepared','abandoned'},'Dispatched domain changes cannot be cancelled')
            db.execute("UPDATE domain_operations SET state='abandoned' WHERE operation_id=? AND state='prepared'",(request['operation_id'],));db.commit()
            return dict(operation_id=request['operation_id'],state='abandoned',external_effect=False)
