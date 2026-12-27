# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
import unittest
from uuid import uuid4
from tests.browser_harness import BrowserPage,Reply,require_browser


@require_browser
class PublicationBusyBrowserTests(unittest.TestCase):
    def test_manual_closure_needs_confirmation_and_does_not_start_a_deployment(self):
        with BrowserPage() as page:
            page.wait_idle();request=self.scope(page)
            page.evaluate('publicationContext.publishAttempt='+json.dumps(request)+';document.querySelector("#publication-publish-close").hidden=false;window.confirm=()=>false')
            page.api.route('/v1/project-publication/publish/close-preview',dict(state='unknown',resolution_sha256='b'*64,plan={}))
            page.api.route('/v1/project-publication/publish/close-confirm',dict(state='closed-unverified',outcome='unknown'))
            page.evaluate('document.querySelector("#publication-publish-close").click()');page.wait_idle()
            self.assertEqual(page.api.sent('/v1/project-publication/publish/close-confirm'),[])
            self.assertTrue(page.evaluate('Boolean(publicationContext.publishAttempt)'))
            page.evaluate('window.confirm=()=>true;document.querySelector("#publication-publish-close").click()');page.wait_idle()
            sent=page.api.sent('/v1/project-publication/publish/close-confirm')
            self.assertEqual(len(sent),1);self.assertTrue(sent[0]['body']['acknowledge_unknown'])
            self.assertEqual(sent[0]['body']['operation_id'],request['operation_id'])
            self.assertIsNone(page.evaluate('publicationContext.publishAttempt'))
            self.assertEqual(page.api.sent('/v1/project-publication/publish/confirm'),[])
            self.assertEqual(page.api.sent('/v1/project-publication/publish/prepare'),[])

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

    def test_running_work_is_observed_and_never_sent_again(self):
        with BrowserPage() as page:
            page.wait_idle();request=self.scope(page);job='confirm:'+request['operation_id'];polls=[]
            page.api.route('/v1/project-publication/publish/confirm',dict(state='running',job=job))
            def progress(body):
                polls.append(body)
                return [Reply(dict(error='server busy',code='server_busy'),status=503),dict(state='running',job=job),dict(state='completed')][len(polls)-1]
            page.api.route('/v1/project-publication/publish/progress',progress)
            self.assertEqual(page.evaluate('publicationRequest("publish/confirm",'+json.dumps(request)+')')['state'],'completed')
            self.assertEqual(len(page.api.sent('/v1/project-publication/publish/confirm')),1)
            self.assertEqual([p['job'] for p in polls],[job]*3)
            page.api.route('/v1/project-publication/publish/progress',dict(state='absent',job=job))
            self.assertEqual(page.evaluate('(async()=>{try{await publicationRequest("publish/confirm",'+json.dumps(request)+');}catch(e){return e.outcome;}})()'),'unknown')

    def test_preparation_with_a_lost_answer_is_reused_only_for_the_same_selection(self):
        with BrowserPage() as page:
            page.wait_idle();request=self.scope(page)
            stored=dict(project_id='p',site_set_id=request['site_set_id'],operation_id=request['operation_id'],expected_head='old',hostname='page.example.test')
            page.api.route('/v1/project-publication/publish/pending',dict(attempt=None,preparation=dict(request=stored,state='preparing',preview_sha256=None)))
            page.api.route('/v1/project-publication/publish/prepare',dict(preview_sha256='a'*64,plan={}))
            call='publicationPrepare(publicationBudget(),'+json.dumps(request['site_set_id'])+',"new",'
            self.assertEqual(page.evaluate(call+'{hostname:"page.example.test"})')['operation_id'],request['operation_id'])
            other=page.evaluate(call+'{hostnames:["page.example.test"]})')
            self.assertNotEqual(other['operation_id'],request['operation_id'])
            sent=[item['body'] for item in page.api.sent('/v1/project-publication/publish/prepare')]
            self.assertEqual([item['expected_head'] for item in sent],['old','new'])
            self.assertEqual(page.api.sent('/v1/project-publication/publish/confirm'),[])

    def test_cleanup_shows_its_extent_and_removes_only_after_consent(self):
        with BrowserPage() as page:
            page.wait_idle();self.scope(page)
            plan=dict(items=[dict(store='publication-releases'),dict(store='publication-graph-previews')],total_bytes=3*1048576)
            page.api.route('/v1/project-publication/cleanup/preview',dict(plan=plan,preview_sha256='c'*64))
            page.api.route('/v1/project-publication/cleanup/confirm',dict(removed=2,freed_bytes=3*1048576))
            click='document.querySelector("#project-publication-cleanup").click()'
            self.assertTrue(page.evaluate('Boolean(document.querySelector("#publication-advanced #project-publication-cleanup"))'))
            page.evaluate('window.confirm=text=>{window.asked=text;return false};'+click);page.wait_idle()
            self.assertIn('3 MiB',page.evaluate('window.asked'));self.assertEqual(page.api.sent('/v1/project-publication/cleanup/confirm'),[])
            page.evaluate('window.confirm=()=>true;'+click);page.wait_idle()
            sent=page.api.sent('/v1/project-publication/cleanup/confirm')
            self.assertEqual([(item['body']['preview_sha256'],item['body']['approved']) for item in sent],[('c'*64,True)])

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
