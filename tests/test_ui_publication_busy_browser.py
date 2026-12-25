# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
import unittest
from uuid import uuid4
from tests.browser_harness import BrowserPage,Reply,require_browser


@require_browser
class PublicationBusyBrowserTests(unittest.TestCase):
    def scope(self,page):
        pid,sid,op=(str(uuid4()) for _ in range(3))
        page.evaluate('activeProject={id:'+json.dumps(pid)+'};publicationContext={pid:'+json.dumps(pid)+',site:{id:'+json.dumps(sid)+'},selectedHost:"page.example.test"}')
        return dict(site_set_id=sid,operation_id=op,preview_sha256='a'*64,approved=True)

    def test_pre_dispatch_busy_retries_identical_confirm_request(self):
        attempts=[]
        def answer(body):
            attempts.append(body)
            if len(attempts)<3:return Reply(dict(error='server busy',code='server_busy'),status=503)
            return dict(state='completed')
        with BrowserPage() as page:
            page.wait_idle();request=self.scope(page)
            page.api.route('/v1/project-publication/publish/confirm',answer)
            result=page.evaluate('publicationRequest("publish/confirm",'+json.dumps(request)+')')
            self.assertEqual(result['state'],'completed')
            self.assertEqual(len(attempts),3)
            self.assertEqual(attempts,[attempts[0]]*3)
            self.assertEqual(attempts[0]['operation_id'],request['operation_id'])

    def test_unknown_busy_and_other_errors_are_not_repeated(self):
        with BrowserPage() as page:
            page.wait_idle();request=self.scope(page)
            attempts=[]
            def answer(body):
                attempts.append(body);return Reply(dict(error='server busy',code='server_busy',outcome='unknown'),status=503)
            page.api.route('/v1/project-publication/publish/confirm',answer)
            result=page.evaluate('(async()=>{try{await publicationRequest("publish/confirm",'+json.dumps(request)+');return null;}catch(e){return {status:e.status,outcome:e.outcome};}})()')
            self.assertEqual(result,dict(status=503,outcome='unknown'));self.assertEqual(len(attempts),1)
            page.evaluate("window.busyTransportCalls=0;window.originalPublicationTransport=projectRequest;projectRequest=async()=>{busyTransportCalls++;throw new TypeError('Network response lost');}")
            result=page.evaluate('(async()=>{try{await publicationRequest("publish/confirm",'+json.dumps(request)+');}catch(e){return e.message;}finally{projectRequest=originalPublicationTransport;}})()')
            self.assertEqual(result,'Network response lost');self.assertEqual(page.evaluate('busyTransportCalls'),1)

    def test_retry_limit_is_bounded_and_host_switch_stops_retry(self):
        with BrowserPage() as page:
            page.wait_idle();request=self.scope(page);attempts=[]
            def answer(body):
                attempts.append(body);return Reply(dict(error='server busy',code='server_busy'),status=503)
            page.api.route('/v1/project-publication/publish/confirm',answer)
            result=page.evaluate('(async()=>{try{await publicationRequest("publish/confirm",'+json.dumps(request)+');}catch(e){return e.message;}})()')
            self.assertEqual(len(attempts),4);self.assertIn('Tento požadavek nebyl spuštěn',result)
            attempts.clear();page.api.route('/v1/project-publication/publish/prepare',answer)
            request['hostname']='page.example.test'
            result=page.evaluate('(async()=>{const result=publicationRequest("publish/prepare",'+json.dumps(request)+');setTimeout(()=>{publicationContext.selectedHost="other.example.test"},100);try{await result;}catch(e){return e.message;}})()')
            self.assertEqual(len(attempts),1);self.assertIn('doména se změnila',result)
