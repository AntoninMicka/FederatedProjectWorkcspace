# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import copy
import csv
from datetime import datetime, timedelta, timezone
import io
import json
from unittest.mock import patch
import unittest

from spikes.metadata import ValidationError
from spikes.publication_analytics import PublicationAnalytics
from spikes.publication_cloudflare import CloudflareTransport, CloudflareUnavailable
from spikes.publication_native_analytics import DATASET, GROUP_LIMIT
from tests import test_project_publication as fixtures


class NativeTransport:
    def __init__(self, host, day):
        self.calls = []
        self.limits = dict(enabled=True,maxDuration=93*86400,maxPageSize=10000,notOlderThan=184*86400)
        self.groups = dict(total=[dict(count=12,sum=dict(visits=8))],
            daily=[dict(count=12,sum=dict(visits=8),dimensions=dict(date=day))],
            domains=[dict(count=12,sum=dict(visits=8),dimensions=dict(requestHost=host))],
            pages=[dict(count=10,sum=dict(visits=7),dimensions=dict(requestHost=host,requestPath='/'))],
            countries=[dict(count=12,sum=dict(visits=8),dimensions=dict(countryName='CZ'))],
            devices=[dict(count=12,sum=dict(visits=8),dimensions=dict(deviceType='desktop'))],
            referrers=[dict(count=12,sum=dict(visits=8),dimensions=dict(refererHost=''))])
        self.fail=False
        self.after_query=lambda:None

    def _request(self, method, path, token, **kwargs):
        self.calls.append((method,path,kwargs))
        if self.fail:raise CloudflareUnavailable('private provider text')
        query=kwargs['value']['query']
        account=dict(settings={DATASET:copy.deepcopy(self.limits)}) if 'WorkspaceAnalyticsLimits' in query else copy.deepcopy(self.groups)
        if 'WorkspaceAnalyticsLimits' not in query:self.after_query()
        return dict(viewer=dict(accounts=[account]))


class NativeAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.ProjectPublicationTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.f.target();self.scope=dict(project_id=self.f.pid,site_set_id=self.f.sid)
        self.host=self.f.config['sites'][0]['hostname'];self.day=datetime.now(timezone.utc).date().isoformat()
        self.transport=NativeTransport(self.host,self.day);self.f.cms.deployment.transport=self.transport
        self.api=PublicationAnalytics(self.f.service)

    def request(self,**changes):
        return dict(self.scope,source='cloudflare',start=self.day,end=self.day,hostname=self.host,**changes)

    def test_native_report_is_read_only_scoped_and_contains_provider_details(self):
        head=self.f.head();before=self.f.cms.deployment.analytics_config()
        result=self.api.report(self.request())
        self.assertEqual(result['state'],'current');self.assertEqual(result['totals'],dict(visits=8,pageviews=12))
        self.assertEqual(result['timezone'],'UTC');self.assertEqual(result['countries'][0]['value'],'CZ')
        self.assertEqual(result['devices'][0]['value'],'desktop');self.assertEqual(result['referrers'][0]['value'],'')
        self.assertEqual(self.f.head(),head);self.assertEqual(self.f.cms.deployment.analytics_config(),before)
        self.assertEqual(len(self.transport.calls),2)
        for method,path,kwargs in self.transport.calls:
            self.assertEqual((method,path),('POST','/graphql'));self.assertTrue(kwargs['graphql'])
        payload=self.transport.calls[-1][2]['value'];self.assertEqual(payload['variables']['filter']['requestHost_in'],[self.host])
        self.assertIn('total:',payload['query']);self.assertIn('date_ASC',payload['query'])
        self.assertEqual(payload['variables']['filter']['datetime_geq'],self.day+'T00:00:00Z')

    def test_foreign_host_project_and_unknown_source_reject_before_provider(self):
        for change in (dict(hostname='foreign.test'),dict(project_id='00000000-0000-4000-8000-000000000001'),dict(source='other')):
            request=self.request();request.update(change)
            with self.assertRaises((ValueError,PermissionError)):self.api.report(request)
        self.assertEqual(self.transport.calls,[])
        self.f.service._authorize=lambda *a,**kw:(_ for _ in ()).throw(PermissionError('denied'))
        with self.assertRaises(PermissionError):self.api.report(self.request())
        self.assertEqual(self.transport.calls,[])

    def test_unassigned_target_or_candidate_cannot_read_other_account_data(self):
        with patch.object(self.f.service,'_target',side_effect=ValueError('not assigned')):
            result=self.api.report(self.request());self.assertEqual(result['diagnostic'],'target-unassigned')
        from spikes.publication_native_analytics import CloudflareWebAnalytics
        native=CloudflareWebAnalytics(self.f.service)
        with patch.object(native.legacy,'_scope',return_value=[self.host,'new.example']):
            request=self.request();request['hostname']='new.example'
            result=native.report(request);self.assertEqual(result['diagnostic'],'hostname-unassigned')
        self.assertEqual(self.transport.calls,[])

    def test_all_webs_intersects_target_policy_and_binding_is_checked_before_query(self):
        from spikes.publication_native_analytics import CloudflareWebAnalytics
        native=CloudflareWebAnalytics(self.f.service)
        with patch.object(native.legacy,'_scope',return_value=[self.host,'unassigned.example']):
            request=self.request();request['hostname']=None
            result=native.report(request)
            self.assertEqual(result['state'],'current');self.assertEqual(result['excluded_hosts'],['unassigned.example'])
            self.assertEqual(self.transport.calls[-1][2]['value']['variables']['filter']['requestHost_in'],[self.host])
        self.transport.calls.clear()
        target=self.f.service._target(self.f.pid,self.f.sid)
        with patch.object(self.f.service,'_target',return_value=dict(target,binding_sha256='0'*64)):
            self.assertEqual(native.report(self.request())['diagnostic'],'scope-changed')
        self.assertEqual(self.transport.calls,[])

    def test_unavailable_disabled_malformed_and_partial_reports_never_become_zero(self):
        self.transport.fail=True
        result=self.api.report(self.request());self.assertEqual(result['state'],'unavailable');self.assertIsNone(result['totals'])
        self.assertNotIn('private provider text',result['message'])
        self.transport.fail=False;self.transport.limits['enabled']=False
        self.assertEqual(self.api.report(self.request())['diagnostic'],'dataset-unavailable')
        self.transport.limits['enabled']=True
        original=copy.deepcopy(self.transport.groups)
        for broken in ('missing','foreign','bad-value','duplicate','bad-day','missing-total','absolute-path'):
            with self.subTest(broken=broken):
                self.transport.groups=copy.deepcopy(original)
                if broken=='missing':del self.transport.groups['countries']
                elif broken=='foreign':self.transport.groups['pages'][0]['dimensions']['requestHost']='foreign.test'
                elif broken=='bad-value':self.transport.groups['total'][0]['count']=float('nan')
                elif broken=='duplicate':self.transport.groups['domains']*=2
                elif broken=='bad-day':self.transport.groups['daily'][0]['dimensions']['date']='2020-01-01'
                elif broken=='missing-total':self.transport.groups['total']=[]
                elif broken=='absolute-path':self.transport.groups['pages'][0]['dimensions']['requestPath']='//foreign.test/path'
                result=self.api.report(self.request());self.assertEqual(result['state'],'unavailable');self.assertIsNone(result['totals'])

    def test_provider_limits_reject_unavailable_history_without_silent_truncation(self):
        self.transport.limits['notOlderThan']=86400
        request=self.request();request['start']=(datetime.now(timezone.utc).date()-timedelta(days=2)).isoformat()
        self.assertEqual(self.api.report(request)['diagnostic'],'interval-unavailable');self.assertEqual(len(self.transport.calls),1)
        self.transport.limits['notOlderThan']=184*86400;self.transport.limits['maxDuration']=86400
        self.assertEqual(self.api.report(request)['diagnostic'],'interval-unavailable')
        self.transport.limits['maxPageSize']=1
        self.assertEqual(self.api.report(self.request())['state'],'unavailable')

    def test_empty_data_warns_about_collection_and_top_lists_do_not_change_totals(self):
        saved=copy.deepcopy(self.transport.groups)
        self.transport.groups={key:[] for key in saved}
        result=self.api.report(self.request());self.assertEqual(result['state'],'empty');self.assertIn('nedokládá',result['message'])
        self.transport.groups=saved
        self.transport.groups['pages']=[dict(count=1,sum=dict(visits=1),dimensions=dict(requestHost=self.host,requestPath='/page-'+str(i))) for i in range(GROUP_LIMIT+1)]
        result=self.api.report(self.request());self.assertEqual(result['totals']['pageviews'],12)
        self.assertEqual(result['truncated_groups'],['pages']);self.assertEqual(len(result['pages']),GROUP_LIMIT)

    def test_config_rotation_during_report_discards_data(self):
        original=self.f.cms.deployment._binding
        before=original();after=dict(before,credential_revision=before['credential_revision']+1)
        self.transport.after_query=lambda:setattr(self.f.cms.deployment,'_binding',lambda:after)
        result=self.api.report(self.request());self.assertEqual(result['diagnostic'],'scope-changed');self.assertIsNone(result['totals'])
        self.f.cms.deployment._binding=original

    def test_export_labels_source_timezone_details_and_escapes_spreadsheet_formulas(self):
        self.transport.groups['referrers'][0]['dimensions']['refererHost']='=untrusted'
        self.transport.groups['pages'][0]['dimensions']['requestPath']='/path?private=1#hidden'
        export=self.api.export(self.request());rows=list(csv.DictReader(io.StringIO(export['csv'])))
        self.assertTrue(all(row['source']=='cloudflare' and row['timezone']=='UTC' for row in rows))
        self.assertEqual(next(row for row in rows if row['dimension']=='referrers')['value'],"'=untrusted")
        self.assertEqual(next(row for row in rows if row['dimension']=='pages')['path'],'/path')
        self.transport.fail=True
        with self.assertRaises(ValidationError):self.api.export(self.request())


class GraphQLTransportTests(unittest.TestCase):
    def exchange(self,envelope,status=200,**kwargs):
        response=unittest.mock.Mock(status=status)
        response.read.return_value=json.dumps(envelope).encode()
        connection=unittest.mock.Mock();connection.getresponse.return_value=response
        with patch('spikes.publication_cloudflare.http.client.HTTPSConnection',return_value=connection):
            try:return CloudflareTransport()._request('POST','/graphql','not-a-secret',value=dict(query='{viewer{__typename}}'),graphql=True,**kwargs)
            finally:connection.close.assert_called_once()

    def test_graphql_accepts_its_envelope_but_rejects_errors_even_with_partial_data(self):
        self.assertEqual(self.exchange(dict(data=dict(viewer={}),errors=None)),dict(viewer={}))
        for envelope in (dict(data=dict(viewer={}),errors=[dict(message='sensitive upstream message')]),dict(data=None),dict(success=True,result={}),[]):
            with self.assertRaises(CloudflareUnavailable) as error:self.exchange(envelope)
            self.assertNotIn('sensitive',str(error.exception))
        for status in (401,403,429,500,302):
            with self.assertRaises(CloudflareUnavailable):self.exchange({},status=status)

    def test_rest_envelope_remains_strict_and_graphql_cannot_target_another_endpoint(self):
        with self.assertRaises(ValidationError):CloudflareTransport()._request('POST','/other','token',graphql=True)
        response=unittest.mock.Mock(status=200);response.read.return_value=b'{"data":{}}'
        connection=unittest.mock.Mock();connection.getresponse.return_value=response
        with patch('spikes.publication_cloudflare.http.client.HTTPSConnection',return_value=connection):
            with self.assertRaises(CloudflareUnavailable):CloudflareTransport()._request('GET','/zones','token')
