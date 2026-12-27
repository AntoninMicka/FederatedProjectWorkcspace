# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import copy,json,unittest
from urllib.parse import urlsplit,parse_qs
from uuid import uuid4
from spikes.metadata import ValidationError
from spikes.publication_domains import PublicationDomains
from spikes.publication_cloudflare import CloudflareUnknown,CloudflareUnavailable
from tests import test_project_publication as fixtures
from tests.test_publication_cms import Crash

class DomainTransport:
    def __init__(self):self.records=[];self.domains=[];self.calls=[];self.lose=False
    def _request(self,method,path,token,**kwargs):
        self.calls.append((method,path));query=parse_qs(urlsplit(path).query);path=urlsplit(path).path
        if path=='/zones':return [dict(id='b'*32,name='proofofidea.cz',account=dict(id='a'*32))] if query.get('name')==['proofofidea.cz'] else []
        if method=='GET':return copy.deepcopy(self.records if '/dns_records' in path else self.domains)
        after=copy.deepcopy(kwargs.get('value'));pool=self.records if '/dns_records' in path else self.domains
        if method in {'POST','PUT'}:result=dict(after,id='c'*32);pool.append(result)
        elif method=='PATCH':result=next(r for r in pool if r['id']==path.rsplit('/',1)[1]);result.update(after)
        else:result=next(r for r in pool if r['id']==path.rsplit('/',1)[1]);pool.remove(result)
        if self.lose:raise CloudflareUnavailable('Lost response after provider mutation')
        return copy.deepcopy(result)

class DomainTests(unittest.TestCase):
    head=fixtures.ProjectPublicationTests.head
    save=fixtures.ProjectPublicationTests.save
    def setUp(self):
        fixtures.ProjectPublicationTests.setUp(self)
        self.cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='a'*32,worker_name='publication',api_token='secret-token-not-in-receipt-123'))
        self.transport=DomainTransport();self.cms.deployment.transport=self.transport;self.domains=PublicationDomains(self.service)
        self.scope=dict(project_id=self.pid,site_set_id=self.sid,hostname='proofofidea.cz')
    def change(self,**kw):
        return dict(self.scope,action='dns-create',record_id=None,record=dict(type='A',name='proofofidea.cz',content='192.0.2.10',ttl=1,proxied=True),**kw)
    def request(self,change):
        preview=self.domains.preview(change);return dict(self.scope,operation_id=str(uuid4()),preview_sha256=preview['preview_sha256'],approved=True,change={k:change[k] for k in ('action','record_id','record')})
    def test_scoped_preview_confirm_and_receipt_replay(self):
        req=self.request(self.change());self.assertFalse(any(c[0]!='GET' for c in self.transport.calls))
        receipt=self.domains.confirm(req);calls=len(self.transport.calls);self.assertEqual(self.domains.confirm(req),receipt);self.assertEqual(len(self.transport.calls),calls)
        self.assertNotIn('secret-token',json.dumps(receipt));self.assertEqual(len(self.transport.records),1)
        item=self.transport.records[0];change=dict(self.scope,action='dns-update',record_id=item['id'],record=dict(type='A',name='proofofidea.cz',content='192.0.2.11',ttl=1,proxied=True))
        self.domains.confirm(self.request(change));self.assertEqual(self.transport.records[0]['content'],'192.0.2.11')
        self.domains.confirm(self.request(dict(self.scope,action='dns-delete',record_id=item['id'],record=None)));self.assertFalse(self.transport.records)
    def test_lost_response_is_not_retried_and_read_only_status_reconciles(self):
        req=self.request(self.change());self.transport.lose=True
        with self.assertRaises(CloudflareUnknown):self.domains.confirm(req)
        calls=len(self.transport.calls)
        with self.assertRaises(CloudflareUnknown):self.domains.confirm(req)
        self.assertEqual(len(self.transport.calls),calls);self.assertTrue(self.cms.deployment._has_pending())
        with self.assertRaises(ValidationError):self.cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='a'*32,worker_name='publication',api_token='different-token-1234567'))
        result=self.domains.status(**self.scope);self.assertFalse(result['pending']);self.assertFalse(self.cms.deployment._has_pending());self.assertTrue(self.domains.confirm(req)['reconciled'])
    def test_prepared_crash_resumes_once_and_stale_plan_is_rejected(self):
        req=self.request(self.change())
        self.cms.deployment.checkpoint=lambda stage: (_ for _ in ()).throw(Crash()) if stage=='domain-prepared' else None
        with self.assertRaises(Crash):self.domains.confirm(req)
        self.assertFalse(self.transport.records);self.cms.deployment.checkpoint=lambda stage:None
        self.domains.confirm(req);self.assertEqual(len(self.transport.records),1)
        change=dict(self.scope,action='dns-delete',record_id=self.transport.records[0]['id'],record=None);req=self.request(change);self.transport.records[0]['ttl']=120
        with self.assertRaises(ValidationError):self.domains.confirm(req)
    def test_custom_domain_uses_same_worker_without_takeover_and_reconciles(self):
        change=dict(self.scope,action='domain-attach',record_id=None,record=None);req=self.request(change);self.domains.confirm(req)
        self.assertEqual(self.transport.domains[0]['service'],'publication')
        with self.assertRaises(ValidationError):self.domains.preview(change)
        self.domains.confirm(self.request(dict(change,action='domain-detach')));self.assertFalse(self.transport.domains)
    def test_scope_and_project_editor_cannot_manage_provider(self):
        from spikes.project_publication import ProjectPublications
        from spikes.administration import AccessDenied
        with self.assertRaises(ValidationError):self.domains.preview(dict(self.change(),hostname='unrelated.example'))
        with self.assertRaises(ValidationError):self.domains.preview(dict(self.change(),record=dict(type='A',name='unrelated.example',content='192.0.2.10',ttl=1,proxied=True)))
        editor=ProjectPublications(self.node,self.cms,writable_projects={self.pid},allowed_projects={self.pid},user_id=str(uuid4()))
        with self.assertRaises((AccessDenied,ValidationError)):PublicationDomains(editor).status(**self.scope)

    def test_unknown_cannot_be_cancelled_and_prepared_cancel_has_no_effect(self):
        req=self.request(self.change());self.cms.deployment.checkpoint=lambda stage: (_ for _ in ()).throw(Crash()) if stage=='domain-prepared' else None
        with self.assertRaises(Crash):self.domains.confirm(req)
        cancel=dict(self.scope,operation_id=req['operation_id'],confirmed=True)
        self.assertFalse(self.domains.cancel(cancel)['external_effect']);self.assertFalse(self.transport.records)
        self.cms.deployment.checkpoint=lambda stage:None
        with self.assertRaises(ValidationError):self.domains.confirm(req)
        req=self.request(self.change());self.transport.lose=True
        with self.assertRaises(CloudflareUnknown):self.domains.confirm(req)
        with self.assertRaises(ValidationError):self.domains.cancel(dict(cancel,operation_id=req['operation_id']))

    def test_prepared_plan_revalidates_project_at_dispatch_boundary(self):
        req=self.request(self.change())
        def checkpoint(stage):
            if stage=='domain-prepared':self.save(title='Changed project configuration')
        self.cms.deployment.checkpoint=checkpoint
        with self.assertRaises(ValidationError):self.domains.confirm(req)
        self.assertFalse(self.transport.records)

    def test_dns_read_permission_failure_is_separate_from_worker_connectivity(self):
        def denied(*args,**kwargs):raise CloudflareUnavailable('HTTP 403')
        self.transport._request=denied
        result=self.domains.status(**self.scope);self.assertEqual(result['state'],'permission-denied');self.assertIn('Zone Read',result['message'])
        self.assertFalse(self.cms.deployment._has_pending())

    def test_crash_after_dispatch_is_never_retried_or_inferred_success_from_absence(self):
        req=self.request(self.change());self.cms.deployment.checkpoint=lambda stage: (_ for _ in ()).throw(Crash()) if stage=='domain-dispatching' else None
        with self.assertRaises(Crash):self.domains.confirm(req)
        self.assertFalse(self.transport.records)
        status=self.domains.status(**self.scope);self.assertEqual(status['pending'][0]['state'],'dispatching')
        with self.assertRaises(CloudflareUnknown):self.domains.confirm(req)
        self.assertFalse(self.transport.records)

    def test_worker_domain_setup_does_not_require_low_level_dns_record_read(self):
        original=self.transport._request
        def no_dns(method,path,token,**kwargs):
            if method=='GET' and '/dns_records' in path:raise CloudflareUnavailable('HTTP 403')
            return original(method,path,token,**kwargs)
        self.transport._request=no_dns
        status=self.domains.status(**self.scope);self.assertEqual(status['state'],'missing');self.assertFalse(status['dns_readable'])
        change=dict(self.scope,action='domain-attach',record_id=None,record=None);self.domains.confirm(self.request(change))
        self.assertEqual(self.domains.status(**self.scope)['state'],'ok')
        with self.assertRaises(ValueError):self.domains.preview(self.change())

    def test_definitive_provider_rejection_does_not_leave_an_unknown_mutation(self):
        from spikes.publication_cloudflare import CloudflareRejected
        change=dict(self.scope,action='domain-attach',record_id=None,record=None);request=self.request(change);original=self.transport._request;attempts=[]
        def denied(method,path,token,**kwargs):
            if method=='PUT':attempts.append(True);raise CloudflareRejected(403)
            return original(method,path,token,**kwargs)
        self.transport._request=denied
        with self.assertRaisesRegex(ValidationError,'HTTP 403'):self.domains.confirm(request)
        self.assertFalse(self.cms.deployment._has_pending());self.assertFalse(self.transport.domains)
        with self.assertRaises(ValidationError):self.domains.confirm(request)
        self.assertEqual(len(attempts),1)
