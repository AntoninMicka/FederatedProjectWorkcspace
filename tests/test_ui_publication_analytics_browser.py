# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
import unittest
from uuid import uuid4
from tests.browser_harness import BrowserPage, require_browser
from spikes.publication_analytics_worker import CLIENT
from spikes.publication_cloudflare import WORKER_SCRIPT


@require_browser
class PublicationAnalyticsBrowserTests(unittest.TestCase):
    def test_cloudflare_is_default_and_native_details_export_and_failure_use_real_api(self):
        from tests.test_publication_native_analytics import NativeAnalyticsTests
        fixture=NativeAnalyticsTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        with BrowserPage(node=fixture.f.node) as page:
            page.server.publication_cms=fixture.f.cms
            page.wait_idle();page.evaluate('openRegisteredProject('+json.dumps(fixture.f.pid)+')');page.wait_idle()
            page.click('#presentations-tab');page.wait_idle();page.click('#sidebar-websites-open')
            page.wait_js('Boolean(publicationContext?.site)','site set loaded')
            page.click('[data-publication-view="analytics"]')
            page.wait_js("document.querySelector('#publication-analytics-summary').textContent.includes('Návštěvy: 8')",'native report loaded')
            self.assertEqual(page.evaluate('analyticsSource()'),'cloudflare')
            self.assertTrue(page.evaluate("analyticsEl('settings').hidden"))
            self.assertNotIn('potvrzenou publikací',page.text('#publication-analytics-status'))
            self.assertIn('UTC',page.text('#publication-analytics-summary'))
            self.assertEqual(page.evaluate("analyticsEl('tables').querySelectorAll('table').length"),6)
            self.assertIn('CZ',page.text('#publication-analytics-tables'))
            self.assertIn('desktop',page.text('#publication-analytics-tables'))
            export=page.evaluate("publicationRequest('analytics/export',analyticsRequest())")
            self.assertIn('cloudflare,UTC,countries',export['csv'])
            page.evaluate("analyticsEl('source').value='d1';analyticsLoad()")
            self.assertIn('Měření není připojené',page.text('#publication-analytics-status'))
            self.assertTrue(page.evaluate("analyticsEl('settings').hidden===false"))
            fixture.transport.fail=True
            page.evaluate("analyticsEl('source').value='cloudflare';analyticsLoad()")
            self.assertEqual(page.text('#publication-analytics-summary'),'')
            self.assertEqual(page.text('#publication-analytics-tables'),'')
            self.assertTrue(page.evaluate("analyticsEl('export').disabled"))
            self.assertIn('Account Analytics Read',page.text('#publication-analytics-status'))
            self.assertEqual(page.exceptions,[])

    def test_delayed_native_report_cannot_replace_the_newly_selected_d1_report(self):
        with BrowserPage() as page:
            page.wait_idle()
            page.evaluate("""(()=>{activeProject={id:'analytics-project',head:'head'};publicationContext={pid:'analytics-project',site:{id:'analytics-site'},status:{can_deploy:false,can_approve:false}};
            window.nativeRelease=null;window.publicationRequest=async(action,request)=>{
              if(action==='analytics/status')return {hosts:['page.test'],enabled_hosts:[],database_id:null};
              if(request.source==='cloudflare')return new Promise(resolve=>nativeRelease=()=>resolve({state:'empty',timezone:'UTC',totals:{visits:0,pageviews:0},daily:[],domains:[],pages:[]}));
              return {state:'unconfigured'};
            };window.firstNativeLoad=analyticsLoad();})()""")
            page.wait_js('Boolean(nativeRelease)','native report delayed')
            page.evaluate("analyticsEl('source').value='d1';analyticsLoad()")
            page.evaluate('nativeRelease();firstNativeLoad')
            self.assertIn('Měření není připojené',page.text('#publication-analytics-status'))
            self.assertTrue(page.evaluate("analyticsEl('export').disabled"))
            self.assertEqual(page.text('#publication-analytics-summary'),'')

    def test_native_workspace_configuration_report_and_export_use_project_scoped_api(self):
        from tests.test_publication_analytics import PublicationAnalyticsTests
        fixture=PublicationAnalyticsTests();fixture.setUp()
        try:
            fixture.transport.rows=[dict(hostname=fixture.host,day=fixture.today,path='',visits=4,pageviews=0),dict(hostname=fixture.host,day=fixture.today,path='/',visits=0,pageviews=6)]
            with BrowserPage(node=fixture.f.node) as page:
                page.server.publication_cms=fixture.f.cms
                page.wait_idle();page.evaluate('openRegisteredProject('+json.dumps(fixture.f.pid)+')');page.wait_idle()
                page.click('#presentations-tab');page.wait_idle();page.click('#sidebar-websites-open')
                page.wait_js('Boolean(publicationContext?.site)','site set loaded')
                page.click('[data-publication-view="analytics"]')
                page.wait_js("Boolean(publicationContext?.analyticsStatus)",'analytics settings loaded')
                page.evaluate("analyticsEl('source').value='d1';analyticsLoad()")
                page.wait_idle()
                page.fill('#publication-analytics-database',fixture.database)
                page.evaluate("document.querySelector('#publication-analytics-enabled').options[0].selected=true")
                page.click('#publication-analytics-configure')
                page.wait_js("Boolean(publicationContext?.analyticsStatus?.database_id)",'native configuration saved')
                page.wait_js("document.querySelector('#publication-analytics-summary').textContent.includes('Relace: 4')",'native D1 report')
                result=page.evaluate("publicationRequest('analytics/export',analyticsRequest())")
                self.assertIn('daily,',result['csv']);self.assertEqual(result['report']['totals'],dict(visits=4,pageviews=6))
                calls=len(fixture.transport.calls)
                error=page.evaluate("publicationRequest('analytics/report',{...analyticsRequest(),hostname:'foreign.test'}).then(()=>null,e=>e.message)")
                self.assertTrue(error);self.assertEqual(len(fixture.transport.calls),calls)
                self.assertEqual(page.exceptions,[])
        finally:fixture.doCleanups()

    def test_collector_deduplicates_without_sending_identity_and_retries_only_after_failure(self):
        with BrowserPage() as page:
            page.wait_idle()
            page.evaluate("(()=>{const RealDate=Date;window.visitTime=Date.now();window.Date=class extends RealDate{constructor(...args){super(...(args.length?args:[visitTime]));}static now(){return visitTime;}};sessionStorage.clear();window.visitCalls=[];window.visitOK=false;window.fetch=async (url,options)=>{visitCalls.push({url,options});return new Response(null,{status:visitOK?204:503});};})()")
            page.evaluate(CLIENT)
            page.wait_js('visitCalls.length===1','first attempt')
            self.assertEqual(page.evaluate('sessionStorage.length'),0)
            page.evaluate("visitOK=true;window.dispatchEvent(new Event('pageshow'))")
            page.wait_js('sessionStorage.length===2','successful visit markers')
            page.evaluate("window.dispatchEvent(new Event('pageshow'))")
            page.settle();self.assertEqual(page.evaluate('visitCalls.length'),2)
            request=page.evaluate('visitCalls[1]');self.assertEqual(request['options']['credentials'],'omit')
            self.assertEqual(json.loads(request['options']['body']),dict(path='/',visit=True,page=True))
            # A different public page counts an opening, not another site session.
            page.evaluate("history.pushState({},'', '/another');window.dispatchEvent(new Event('pageshow'))")
            page.wait_js('visitCalls.length===3','second page')
            self.assertEqual(json.loads(page.evaluate('visitCalls[2].options.body')),dict(path='/another',visit=False,page=True))
            page.evaluate("visitTime+=86400000;window.dispatchEvent(new Event('pageshow'))")
            page.wait_js('visitCalls.length===4','new day')
            self.assertEqual(json.loads(page.evaluate('visitCalls[3].options.body')),dict(path='/another',visit=True,page=True))
            page.evaluate("Object.defineProperty(window,'sessionStorage',{get(){throw Error('disabled');}});window.dispatchEvent(new Event('pageshow'))")
            page.wait_js('visitCalls.length===5','storage unavailable')
            page.evaluate("Object.defineProperty(navigator,'doNotTrack',{value:'1'});window.dispatchEvent(new Event('pageshow'))")
            page.settle();self.assertEqual(page.evaluate('visitCalls.length'),5)

    def test_worker_accepts_only_known_same_origin_html_and_writes_atomic_aggregates(self):
        worker=WORKER_SCRIPT.replace('__HOSTS__',json.dumps(['page.test'])).replace('export default {','const worker={')
        scope=str(uuid4())+':'+str(uuid4())
        with BrowserPage() as page:
            page.wait_idle()
            result=page.evaluate('(async()=>{'+worker+'''const calls=[];const env={FPW_VISITS_CONFIG:JSON.stringify({version:1,scope:'''+json.dumps(scope)+''',hosts:['page.test']}),FPW_VISITS_DB:{prepare(sql){return {bind(...values){return {sql,values};}};},async batch(statements){calls.push(statements);return statements.map(()=>({success:true}));}},ASSETS:{fetch:async()=>new Response('<html><body>Page</body></html>',{headers:{'Content-Type':'text/html'}})}};
const send=(host,origin,body)=>{const r=new Request('https://'+host+'/_analytics/visit',{method:'POST',body:JSON.stringify(body)});return worker.fetch({url:r.url,method:r.method,headers:new Headers({Origin:origin,'Content-Type':'application/json'}),body:r.body},env);};
const good={path:'/',visit:true,page:true};const statuses=[];for(const [host,origin,body]of [['page.test','https://page.test',good],['page.test','https://evil.test',good],['unknown.test','https://unknown.test',good],['page.test','https://page.test',{...good,path:'/?email=private'}],['page.test','https://page.test',{...good,path:'/../secret'}]])statuses.push((await send(host,origin,body)).status);
env.FPW_VISITS_DB.batch=async()=>{throw Error('offline');};statuses.push((await send('page.test','https://page.test',good)).status);
return {statuses,calls};})()''')
            self.assertEqual(result['statuses'],[204,403,404,400,400,503])
            self.assertEqual(len(result['calls']),1);statements=result['calls'][0];self.assertEqual(len(statements),2)
            self.assertEqual(statements[0]['values'][:2],[scope,'page.test']);self.assertEqual(statements[0]['values'][-3:],['',1,0]);self.assertEqual(statements[1]['values'][-3:],['/',0,1])

    def test_measured_html_does_not_reuse_an_old_uninstrumented_conditional_response(self):
        worker=WORKER_SCRIPT.replace('__HOSTS__',json.dumps(['page.test'])).replace('export default {','const worker={')
        scope=str(uuid4())+':'+str(uuid4())
        with BrowserPage() as page:
            page.wait_idle()
            value=page.evaluate('(async()=>{'+worker+'''const inserted=[];
class HTMLRewriter{on(selector,handler){this.element=handler;return this;}onDocument(handler){this.document=handler;return this;}transform(response){this.element.element({append(value){inserted.push(value);}});this.document.end({append(value){inserted.push(value);}});return response;}}
const env={FPW_VISITS_CONFIG:JSON.stringify({version:1,scope:'''+json.dumps(scope)+''',hosts:['page.test']}),FPW_VISITS_DB:{},ASSETS:{fetch:async request=>new URL(request.url).pathname.endsWith('/_routes.json')?new Response('missing',{status:404}):request.headers.has('If-None-Match')?new Response(null,{status:304}):new Response('<body>Page</body>',{headers:{'Content-Type':'text/html','ETag':'old'}})}};
const response=await worker.fetch(new Request('https://page.test/',{headers:{'If-None-Match':'old'}}),env);return {status:response.status,etag:response.headers.get('ETag'),cache:response.headers.get('Cache-Control'),inserted};})()''')
            self.assertEqual(value['status'],200);self.assertIsNone(value['etag']);self.assertEqual(value['cache'],'no-store')
            self.assertEqual(value['inserted'],['<script src="/_analytics/client.js" defer></script>'])

    def test_workspace_tab_renders_report_and_clears_stale_rows_on_unavailable(self):
        # Reuse the real publication panel bootstrap and a scripted native report.
        with BrowserPage() as page:
            page.wait_idle()
            page.evaluate("(()=>{activeProject={id:'analytics-project',head:'head'};publicationContext={pid:'analytics-project',site:{id:'analytics-site'},status:{can_deploy:false,can_approve:false}};window.analyticsFail=false;window.publicationRequest=async(action,request)=>action==='analytics/status'?{state:'configured',hosts:['page.test'],enabled_hosts:['page.test'],database_id:'id',revision:'r'}:analyticsFail?{state:'unavailable',totals:null,daily:[],domains:[],pages:[]}:{state:'current',timezone:'Europe/Prague',totals:{visits:2,pageviews:3},daily:[{day:'2026-12-01',visits:2,pageviews:3}],domains:[{hostname:'page.test',visits:2,pageviews:3}],pages:[{hostname:'page.test',path:'/',pageviews:3,visits:0}]};})()")
            page.evaluate("analyticsEl('source').value='d1';analyticsLoad()")
            self.assertIn('Relace: 2',page.text('#publication-analytics-summary'))
            self.assertEqual(page.evaluate("document.querySelector('#publication-analytics-tables').querySelectorAll('table').length"),3)
            page.evaluate('analyticsFail=true;analyticsReport()')
            self.assertEqual(page.text('#publication-analytics-summary'),'')
            self.assertEqual(page.text('#publication-analytics-tables'),'')
            self.assertTrue(page.evaluate("document.querySelector('#publication-analytics-export').disabled"))
