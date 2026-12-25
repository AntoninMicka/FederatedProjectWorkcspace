# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4
from tests.browser_harness import BrowserPage, require_browser
from tests.test_publication_cms import cms_module
from spikes.project_creation import ProjectCreation
from spikes.project_publication import ProjectPublications
from spikes.publication_cms import PublicationCms
from spikes.publication_shared import LOADER


@require_browser
class SharedContentBrowserTests(unittest.TestCase):
    def test_editor_creates_edits_versions_and_binds_an_item(self):
        with tempfile.TemporaryDirectory(prefix='shared-browser-') as temp:
            base=Path(temp);node=base/'node.json'
            pid=ProjectCreation(node).create('Shared content',str(base/'project'),str(uuid4()))['id']
            module,reviewed,config=cms_module(base)
            with BrowserPage(node=node) as page:
                cms=PublicationCms(page.server.chat_service.state_dir,reviewed_sources=reviewed,module_roots=(base,))
                page.server.publication_cms=cms
                cms.configure(dict(module_id='cz.proofofidea.publication-experiment-registry',enabled=True))
                service=ProjectPublications(node,cms);sid=str(uuid4())
                service.save(dict(project_id=pid,site_set_id=sid,expected_head=service._snapshot(pid)[1],operation_id=str(uuid4()),title='Websites',config=config,catalog=[]))
                page.wait_idle();page.evaluate('openRegisteredProject('+json.dumps(pid)+')');page.wait_idle()
                page.click('#presentations-tab');page.wait_idle();page.click('#sidebar-websites-open')
                page.wait_js('Boolean(publicationContext?.shared)','loaded shared data')
                page.click('[data-publication-view="shared"]');page.wait_idle()
                page.fill('#shared-hostname','content.example.cz');page.click('#shared-configure')
                page.wait_js("publicationContext?.shared?.library?.hostname==='content.example.cz'",'library saved')
                page.fill('#shared-title','Common header');page.fill('#shared-text','First shared heading');page.click('#shared-save')
                page.wait_js('publicationContext?.shared?.items.length===1','shared item saved')
                page.wait_js("document.querySelector('#shared-title').value==='Common header'",'item reselected')
                page.fill('#shared-text','Second shared heading');page.click('#shared-save')
                page.wait_js('publicationContext.shared.items[0].revision===2','new shared revision')
                self.assertEqual(page.evaluate('publicationContext.shared.items[0].history.length'),1)
                page.evaluate("document.querySelector('[data-shared-slot=header]').value=publicationContext.shared.items[0].id")
                selected=page.evaluate('publicationContext.selectedHost');page.click('#shared-bind-save')
                page.wait_js('Boolean(publicationContext.shared.library.bindings['+json.dumps(selected)+']?.header?.length)','shared binding saved')
                page.click('#shared-open-domain')
                self.assertEqual(page.evaluate('publicationContext.selectedHost'),'content.example.cz')
                self.assertFalse(page.evaluate("document.querySelector('#publication-view-shared').hidden"))
                self.assertEqual(page.exceptions,[])

    def test_loader_refreshes_latest_safely_and_reports_failure(self):
        with BrowserPage() as page:
            page.wait_idle()
            page.evaluate(r'''(()=>{const el=document.createElement('header');el.id='shared-runtime-test';el.dataset.sharedUrl='https://content.example.test/artifacts/test/latest.json';el.dataset.sharedKind='header';document.body.append(el);window.sharedRevision=1;window.sharedFail=false;window.sharedCalls=[];window.fetch=async(url,options)=>{window.sharedCalls.push({url,options});if(window.sharedFail)throw Error('offline');return {ok:true,json:async()=>({kind:'header',payload:{text:'Latest '+window.sharedRevision,items:[{label:'<img src=x onerror=alert(1)>',url:'https://example.test/',description:'Safe text'}]}})};};})()''')
            page.evaluate(LOADER)
            page.wait_js("document.querySelector('#shared-runtime-test').textContent.includes('Latest 1')",'first shared revision')
            self.assertEqual(page.evaluate("document.querySelector('#shared-runtime-test img')"),None)
            self.assertEqual(page.evaluate("sharedCalls[0].options.cache"),'no-store')
            self.assertEqual(page.evaluate("sharedCalls[0].options.credentials"),'omit')
            page.evaluate("(()=>{sharedRevision=2;const event=new Event('pageshow');Object.defineProperty(event,'persisted',{value:true});window.dispatchEvent(event)})()")
            page.wait_js("document.querySelector('#shared-runtime-test').textContent.includes('Latest 2')",'latest without rebuilding page')
            page.evaluate("(()=>{sharedFail=true;const event=new Event('pageshow');Object.defineProperty(event,'persisted',{value:true});window.dispatchEvent(event)})()")
            page.wait_js("document.querySelector('#shared-runtime-test').dataset.sharedError==='true'",'shared failure state')
            self.assertNotIn('Latest 2',page.evaluate("document.querySelector('#shared-runtime-test').textContent"))

    def test_worker_serves_latest_json_with_cors_and_without_cache(self):
        from spikes.publication_cloudflare import WORKER_SCRIPT
        worker=WORKER_SCRIPT.replace('__HOSTS__',json.dumps(['content.example.test'])).replace('export default {','const worker = {')
        with BrowserPage() as page:
            page.wait_idle()
            value=page.evaluate('(async()=>{'+worker+"const request=new Request('https://content.example.test/artifacts/00000000-0000-4000-8000-000000000001/latest.json');const response=await worker.fetch(request,{ASSETS:{fetch:async()=>new Response('{}',{headers:{'Content-Type':'application/json','ETag':'test'}})}});return {status:response.status,cache:response.headers.get('Cache-Control'),cors:response.headers.get('Access-Control-Allow-Origin'),etag:response.headers.get('ETag')};})()")
            self.assertEqual(value,dict(status=200,cache='no-store',cors='*',etag='test'))
