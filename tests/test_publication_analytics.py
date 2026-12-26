# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import copy
import json
from datetime import datetime
from zoneinfo import ZoneInfo
from uuid import uuid4
import unittest
from spikes.metadata import ValidationError
from spikes.publication_analytics import PublicationAnalytics
from spikes.publication_cloudflare import CloudflareUnavailable, analytics_bindings
from tests import test_project_publication as fixtures


class AnalyticsTransport:
    def __init__(self):self.calls=[];self.rows=[];self.unavailable=False
    def _request(self,method,path,token,**kwargs):
        self.calls.append((method,path,kwargs))
        if self.unavailable:raise CloudflareUnavailable('offline')
        return [dict(success=True,results=[] if 'LIMIT 0' in kwargs['value']['sql'] else copy.deepcopy(self.rows))]


class PublicationAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.ProjectPublicationTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.f.target();self.service=self.f.service;self.api=PublicationAnalytics(self.service)
        self.transport=AnalyticsTransport();self.f.cms.deployment.transport=self.transport
        self.scope=dict(project_id=self.f.pid,site_set_id=self.f.sid)
        self.today=datetime.now(ZoneInfo('Europe/Prague')).date().isoformat()
        self.database=str(uuid4());self.host=self.f.config['sites'][0]['hostname']

    def request(self,**changes):
        return dict(self.scope,database_id=self.database,hosts=[self.host],expected_revision=self.api.status(self.scope)['revision'],operation_id=str(uuid4()),confirmed=True,**changes)

    def report(self,**changes):
        return self.api.report(dict(self.scope,start=self.today,end=self.today,hostname=None,**changes))

    def test_config_receipt_replay_cas_and_crash_are_one_local_transaction(self):
        request=self.request();self.service.checkpoint=lambda stage: (_ for _ in ()).throw(RuntimeError('crash'))
        with self.assertRaises(RuntimeError):self.api.configure(request)
        self.service.checkpoint=lambda stage:None
        result=self.api.configure(request);self.assertEqual(result['state'],'saved');self.assertEqual(len(self.transport.calls),1)
        self.assertEqual(self.api.configure(request),result)
        with self.assertRaisesRegex(ValidationError,'another request'):self.api.configure(dict(request,hosts=[]))
        with self.assertRaisesRegex(ValidationError,'changed'):self.api.configure(dict(request,operation_id=str(uuid4())))
        self.service._target(self.f.pid,self.f.sid)  # Measurement does not invalidate provider authority.
        self.assertEqual(self.api.status(self.scope)['enabled_hosts'],[self.host])

    def test_report_and_export_are_scoped_aggregates_and_disabled_keeps_history(self):
        self.api.configure(self.request())
        self.transport.rows=[dict(hostname=self.host,day=self.today,path='',visits=2,pageviews=0),dict(hostname=self.host,day=self.today,path='/',visits=0,pageviews=3)]
        result=self.report();self.assertEqual(result['totals'],dict(visits=2,pageviews=3));self.assertEqual(result['pages'][0]['path'],'/')
        query=self.transport.calls[-1][2]['value'];self.assertIn(self.f.pid+':'+self.f.sid,query['params']);self.assertIn(self.host,query['params']);self.assertIn('scope=?',query['sql'])
        export=self.api.export(dict(self.scope,start=self.today,end=self.today,hostname=None));self.assertIn('pages,,',export['csv']);self.assertEqual(export['report']['totals'],result['totals'])
        request=self.request();request['hosts']=[];self.api.configure(request)
        self.assertEqual(self.report()['totals'],result['totals'])
        self.assertEqual(analytics_bindings(self.f.cms.deployment.analytics_config()),[])

    def test_unavailable_is_not_zero_and_invalid_scope_date_or_rows_are_rejected(self):
        self.assertEqual(self.report()['state'],'unconfigured')
        from spikes.publication_analytics import AnalyticsConnectionError
        self.transport.unavailable=True
        with self.assertRaises(AnalyticsConnectionError):self.api.configure(self.request())
        self.assertEqual(self.api.status(self.scope)['state'],'unconfigured')
        self.transport.unavailable=False
        self.api.configure(self.request());self.assertEqual(self.report()['state'],'empty')
        self.transport.unavailable=True;result=self.report();self.assertEqual(result['state'],'unavailable');self.assertIsNone(result['totals'])
        self.transport.unavailable=False
        for change in (dict(hostname='foreign.example'),dict(start='2020-01-01'),dict(end='9999-12-31')):
            request=dict(self.scope,start=self.today,end=self.today,hostname=None);request.update(change)
            with self.assertRaises((ValidationError,ValueError)):self.api.report(request)
        self.transport.rows=[dict(hostname='foreign.example',day=self.today,path='/',visits=100,pageviews=100)]
        with self.assertRaises(ValidationError):self.report()

    def test_read_authorization_and_admin_configuration_are_checked_before_provider(self):
        from spikes.administration import AccessDenied
        self.service._authorize=lambda *args,**kw:(_ for _ in ()).throw(AccessDenied('denied'))
        with self.assertRaises(AccessDenied):self.api.status(self.scope)
        with self.assertRaises(AccessDenied):self.report()
        self.assertEqual(self.transport.calls,[])

    def test_binding_survives_provider_rotation_and_is_pinned_in_deployment_plan(self):
        self.api.configure(self.request());config=self.f.cms.deployment.analytics_config()
        bindings=analytics_bindings(config);self.assertEqual(bindings[0]['database_id'],self.database);self.assertEqual(json.loads(bindings[1]['text'])['scope'],self.f.pid+':'+self.f.sid)
        self.f.cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='a'*32,worker_name='publication',api_token='new-token-'+'x'*32))
        self.assertEqual(self.f.cms.deployment.analytics_config(),config)
        self.f.cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='b'*32,worker_name='publication',api_token='other-token-'+'x'*32))
        self.assertIsNone(self.f.cms.deployment.analytics_config())

    def test_deployment_pins_configuration_and_later_publications_keep_d1_binding(self):
        self.api.configure(self.request())
        self.transport.status=self.f.transport.status;self.transport.deploy=self.f.transport.deploy
        _,_,release=self.f.generate();self.f.approve(release)
        scope=self.f.scope(release)
        old=self.service.deployment('preview',scope)
        self.assertEqual(old['plan']['analytics']['database_id'],self.database)
        changed=self.request();changed['database_id']=str(uuid4());self.api.configure(changed)
        with self.assertRaisesRegex(ValidationError,'stale'):
            self.service.deployment('confirm',dict(scope,operation_id=str(uuid4()),preview_sha256=old['preview_sha256'],approved=True))
        for _ in range(2):
            preview=self.service.deployment('preview',scope)
            self.assertEqual(preview['plan']['worker_script_sha256'],release['manifest']['routing_sha256'])
            self.service.deployment('confirm',dict(scope,operation_id=str(uuid4()),preview_sha256=preview['preview_sha256'],approved=True))
        calls=[c for c in self.f.transport.calls if c[0]=='deploy']
        self.assertEqual(len(calls),2)
        self.assertTrue(all(c[1]['analytics']['database_id']==changed['database_id'] for c in calls))
        self.assertTrue(all('CREATE' not in c[2]['value']['sql'] for c in self.transport.calls))

    def test_concrete_cloudflare_version_payload_keeps_d1_and_scope_bindings(self):
        from tests.test_publication_cms import RecordingCloudflareTransport
        self.api.configure(self.request());config=self.f.cms.deployment.analytics_config()
        output=self.f.base/'analytics-output';root=output/self.host;root.mkdir(parents=True)
        (root/'index.html').write_text('<html><body>Content</body></html>');(root/'app.css').write_text('body{}')
        transport=RecordingCloudflareTransport()
        transport.deploy(dict(account_id='a'*32,worker_name='publication',analytics=config),'test-token',output,[self.host],'f'*64,'2026-09-17')
        payload=next(call[3]['value'] for call in transport.requests if call[1].endswith('/versions'))
        bindings={item['name']:item for item in payload['bindings']}
        self.assertEqual(bindings['FPW_VISITS_DB'],dict(type='d1',name='FPW_VISITS_DB',database_id=self.database))
        public=json.loads(bindings['FPW_VISITS_CONFIG']['text'])
        self.assertEqual(public['scope'],self.f.pid+':'+self.f.sid);self.assertEqual(public['hosts'],[self.host])
        self.assertEqual(bindings['ASSETS']['type'],'assets')
