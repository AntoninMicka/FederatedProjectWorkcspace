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
    def test_library_only_refresh_updates_lists_bindings_styles_and_runtime_on_two_unchanged_pages(self):
        import copy
        import mimetypes
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from unittest.mock import patch
        import spikes.publication_shared as shared
        from spikes.publication_release import digest
        first,second=str(uuid4()),str(uuid4())
        hosts=['127.0.0.1','localhost']
        snapshot=dict(shared_content=dict(runtime_revision=digest(Path(shared.__file__).read_bytes()),hostname='content.example.test',layout='generic',
            items=[dict(id=first,title='Directory',kind='list',revision=1,payload=dict(text='Original',items=[dict(label='Old link',url='https://example.test/',description='Old description')]))],
            bindings={host:dict(navigation=[first]) for host in hosts}))
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for host in hosts:
                (root/host).mkdir();(root/host/'index.html').write_text('<html><head><title>Page</title></head><body><main><h1>Own content</h1></main></body></html>')
            shared.SharedContent(None).render(root,snapshot)
            files={p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file()}
            original={host:files[host+'/index.html'] for host in hosts}
            updated=copy.deepcopy(snapshot)
            updated['shared_content']['items'].append(dict(id=second,title='New directory',kind='list',revision=1,payload=dict(text='Updated',items=[dict(label='New link',url='https://example.test/',description='New description')])))
            updated['shared_content']['bindings']={host:dict(navigation=[second]) for host in hosts}
            new_runtime="document.documentElement.dataset.runtimeBuild='second';\n"+shared.LOADER
            with patch.object(shared,'LOADER',new_runtime),patch.object(shared,'LAYOUT_CSS',shared.LAYOUT_CSS+'\nbody.shared-layout{background:rgb(20,30,40)}'):
                shared.SharedContent(None).render(root,updated)
            library={p.relative_to(root).as_posix():p.read_bytes() for p in (root/'content.example.test').rglob('*') if p.is_file()}
            calls=[]
            class Handler(BaseHTTPRequestHandler):
                def log_message(self,*args):pass
                def do_GET(self):
                    from urllib.parse import urlsplit
                    path=urlsplit(self.path).path
                    key=path[len('/_shared/'):] if path.startswith('/_shared/') else self.headers['Host'].split(':')[0]+'/index.html'
                    calls.append(path)
                    self.send_response(200 if key in files else 404)
                    self.send_header('Content-Type',mimetypes.guess_type(key)[0] or 'application/octet-stream')
                    self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(files.get(key,b''))
            server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                with BrowserPage() as page:
                    # Public pages do not use the desktop API request policy.
                    page._call('Fetch.disable',session=page._session)
                    for host in hosts:
                        page.navigate('http://'+host+':'+str(server.server_port)+'/')
                        page.wait_js("Boolean(document.querySelector('nav')?.textContent.includes('Old link'))",'original library')
                    files.update(library)
                    for host in reversed(hosts):
                        if host=='localhost':
                            page.evaluate("(()=>{const event=new Event('pageshow');Object.defineProperty(event,'persisted',{value:true});window.dispatchEvent(event)})()")
                        else:page.navigate('http://'+host+':'+str(server.server_port)+'/')
                        page.wait_js("Boolean(document.querySelector('nav')?.textContent.includes('New link'))",'new library on unchanged page')
                        page.wait_js("document.documentElement.dataset.runtimeBuild==='second'",'new shared runtime')
                        page.wait_js("getComputedStyle(document.body).backgroundColor==='rgb(20, 30, 40)'",'new shared styles')
                        self.assertNotIn('Old link',page.text('nav'))
                        self.assertEqual(page.text('main'),'Own content')
                        self.assertEqual(files[host+'/index.html'],original[host])
                    # The open page also changes bindings without reloading HTML.
                    config=json.loads(files['content.example.test/bindings.json'])
                    invalid=dict(config,bindings={'127.0.0.1':{'unknown':[second]}})
                    files['content.example.test/bindings.json']=json.dumps(invalid).encode()
                    page.evaluate("(()=>{const event=new Event('pageshow');Object.defineProperty(event,'persisted',{value:true});window.dispatchEvent(event)})()")
                    page.wait_js("Boolean(document.querySelector('[data-shared-status]'))",'visible invalid configuration')
                    self.assertIn('New link',page.text('nav'))
                    config['bindings']['127.0.0.1']['navigation']=[]
                    files['content.example.test/bindings.json']=json.dumps(config).encode()
                    page.evaluate("(()=>{const event=new Event('pageshow');Object.defineProperty(event,'persisted',{value:true});window.dispatchEvent(event)})()")
                    page.wait_js("!document.querySelector('nav')",'removed shared binding')
                    self.assertFalse(page.evaluate("Boolean(document.querySelector('[data-shared-status]'))"))
                    self.assertIn('/_shared/content.example.test/runtime.js',calls)
            finally:
                server.shutdown();server.server_close();thread.join()

    def test_dynamic_directory_matches_static_domain_tree(self):
        from spikes.publication_shared import SharedContent
        hosts=['room.home.example.cz','other.cz','example.cz','home.example.cz','notexample.cz']
        item=dict(kind='list',payload=dict(text='Weby a poddomény',items=[dict(label=h,url='https://'+h+'/',description='Description <img src=x onerror=alert(1)>') for h in hosts]))
        with BrowserPage() as page:
            page.wait_idle()
            page.evaluate('(()=>{const nav=document.createElement("nav");nav.id="tree-test";nav.dataset.sharedUrl="https://content.example.test/artifacts/test/latest.json";nav.dataset.sharedKind="list";document.body.append(nav);window.fetch=async()=>({ok:true,json:async()=>('+json.dumps(item)+')});const preview=document.createElement("nav");preview.id="tree-preview";preview.innerHTML='+json.dumps(SharedContent.static(item,tree=True))+';document.body.append(preview);})()')
            page.evaluate(LOADER)
            page.wait_js('Boolean(document.querySelector("#tree-test .shared-domain-tree"))','loaded domain tree')
            result=page.evaluate('(()=>{const shape=id=>{const el=document.querySelector(id);return {roots:[...el.querySelectorAll(".shared-domain-tree>li>a")].map(a=>a.textContent),children:[...el.querySelectorAll(".shared-domain-tree>li>ul>li>a")].map(a=>a.textContent),grandchildren:[...el.querySelectorAll(".shared-domain-tree>li>ul>li>ul>li>a")].map(a=>a.textContent),links:el.querySelectorAll("a").length,images:el.querySelectorAll("img").length};};return {live:shape("#tree-test"),preview:shape("#tree-preview")};})()')
            self.assertEqual(result['live'],result['preview'])
            self.assertEqual(result['live']['roots'],['other.cz','example.cz','notexample.cz'])
            self.assertEqual(result['live']['children'],['home.example.cz'])
            self.assertEqual(result['live']['grandchildren'],['room.home.example.cz'])
            self.assertEqual(result['live']['links'],5);self.assertEqual(result['live']['images'],0)

    def test_generic_directory_is_collapsed_and_content_visible_on_mobile_and_desktop(self):
        from spikes.publication_shared import SharedContent
        from spikes.publication_release import digest
        import spikes.publication_shared as shared_module
        aid=str(uuid4())
        item=dict(id=aid,title='Directory',kind='list',revision=1,payload=dict(text='Weby a poddomény',items=[dict(label='Website '+str(n),url='https://example.test/',description='A long description of another website. '*4) for n in range(8)]))
        snapshot=dict(shared_content=dict(runtime_revision=digest(Path(shared_module.__file__).read_bytes()),hostname='content.example.test',layout='generic',items=[item],bindings={'example.test':{'navigation':[aid]}}))
        with tempfile.TemporaryDirectory() as temp:
            output=Path(temp);root=output/'example.test';root.mkdir()
            (root/'index.html').write_text('<html><head><title>Page</title></head><body><main><h1>Nápad nestačí. Ověřme ho.</h1><p>Veřejná laboratoř nápadů</p></main></body></html>')
            SharedContent(None).render(output,snapshot,preview=True)
            html=(root/'index.html').read_text()
        with BrowserPage() as page:
            page.wait_idle()
            target=page._call('Target.createTarget',{'url':'about:blank'})['targetId']
            session=page._call('Target.attachToTarget',{'targetId':target,'flatten':True})['sessionId']
            try:
                page._call('Page.enable',session=session)
                frame=page._call('Page.getFrameTree',session=session)['frameTree']['frame']['id']
                for width in (390,1440):
                    page._call('Emulation.setDeviceMetricsOverride',dict(width=width,height=1000,deviceScaleFactor=1,mobile=False),session=session)
                    page._call('Page.setDocumentContent',dict(frameId=frame,html=html),session=session)
                    result=page._call('Runtime.evaluate',dict(expression='(()=>{const menu=document.querySelector("details");const before=document.querySelector("main").getBoundingClientRect().top;const collapsed=!menu.open;menu.querySelector("summary").click();return {before,collapsed,open:menu.open,links:menu.querySelectorAll("a").length,background:getComputedStyle(document.body).backgroundColor,overflow:document.documentElement.scrollWidth>innerWidth};})()',returnByValue=True),session=session)['result']['value']
                    self.assertLess(result['before'],160);self.assertTrue(result['collapsed'])
                    self.assertTrue(result['open']);self.assertEqual(result['links'],8)
                    self.assertEqual(result['background'],'rgb(11, 13, 16)')
                    self.assertFalse(result['overflow'])
            finally:
                page._call('Target.closeTarget',{'targetId':target})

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
                page.evaluate("document.querySelector('#shared-bindings [data-shared-slot=header]').value=publicationContext.shared.items[0].id")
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
            css=page.evaluate('(async()=>{'+worker+"const response=await worker.fetch(new Request('https://content.example.test/layout.css'),{ASSETS:{fetch:async()=>new Response('body{}',{headers:{'Content-Type':'text/css'}})}});return {cache:response.headers.get('Cache-Control'),type:response.headers.get('Content-Type')};})()")
            self.assertEqual(css,dict(cache='no-store',type='text/css'))

    def test_generic_layout_has_generated_navigation_and_simple_text_editor(self):
        import hashlib
        from spikes.publication_pages import PublicationPages
        from tests import test_publication_pages as page_fixtures
        with tempfile.TemporaryDirectory(prefix='generic-browser-') as temp:
            base=Path(temp);node=base/'node.json'
            pid=ProjectCreation(node).create('Generic pages',str(base/'project'),str(uuid4()))['id']
            module,reviewed,config=cms_module(base)
            renderer=module/'src/publication_registry/sitegen.py';renderer.write_text(page_fixtures.GENERATOR)
            manifest=json.loads(reviewed.read_text());manifest['runtime_files']['src/publication_registry/sitegen.py']=hashlib.sha256(renderer.read_bytes()).hexdigest();reviewed.write_text(json.dumps(manifest))
            with BrowserPage(node=node) as page:
                cms=PublicationCms(page.server.chat_service.state_dir,reviewed_sources=reviewed,module_roots=(base,));page.server.publication_cms=cms
                cms.configure(dict(module_id='cz.proofofidea.publication-experiment-registry',enabled=True))
                service=ProjectPublications(node,cms);sid=str(uuid4());head=lambda:service._snapshot(pid)[1]
                service.save(dict(project_id=pid,site_set_id=sid,expected_head=head(),operation_id=str(uuid4()),title='Shared family',config=config,catalog=[]))
                aid=str(uuid4());PublicationPages(service).save(dict(project_id=pid,site_set_id=sid,expected_head=head(),operation_id=str(uuid4()),page_id=aid,slug='article',hostname='article.proofofidea.cz',title='Article',description='Short introduction',status='Project',placement='page',markdown='Plain text of article.',images=[],related=[],source_artifact_id=None,disclosure='candidate'))
                page.wait_idle();page.evaluate('openRegisteredProject('+json.dumps(pid)+')');page.wait_idle();page.click('#presentations-tab');page.wait_idle();page.click('#sidebar-websites-open')
                page.wait_js('Boolean(publicationContext?.shared)','shared library loaded')
                page.click('[data-publication-view="shared"]');page.wait_idle();page.fill('#shared-hostname','content.proofofidea.cz')
                self.assertEqual(page.evaluate("document.querySelector('#shared-layout').value"),'generic')
                page.click('#shared-configure');page.wait_js("publicationContext.shared.library?.layout==='generic'",'common layout saved')
                self.assertTrue(page.evaluate("document.querySelector('#shared-generated').textContent.includes('Short introduction')"))
                self.assertEqual(page.evaluate('publicationContext.shared.generated_items.length'),3)
                page.evaluate("publicationOpenHost('article.proofofidea.cz')");page.click('[data-publication-view="content"]')
                self.assertFalse(page.evaluate("document.querySelector('#publication-page-advanced').open"))
                self.assertEqual(page.evaluate("document.querySelector('#publication-page-description').value"),'Short introduction')
                page.fill('#publication-page-markdown','Only the updated page text.');page.fill('#publication-page-description','Updated summary')
                page.click('#publication-page-save');page.wait_js("!publicationContext.pageDirty && publicationContext.pageData.pages.some(p=>p.description==='Updated summary')",'simple page save')
                page.click('#publication-graph-preview');page.wait_js("Boolean(publicationContext.preview?.html)",'generic preview')
                html=page.evaluate('publicationContext.preview.html');self.assertIn('Only the updated page text.',html);self.assertIn('Weby a poddomény',html);self.assertIn('Shared family',html);self.assertIn('class="shared-layout"',html)
                roots=page.evaluate('cmsConfig.sites.length')
                page.evaluate("document.querySelector('.publication-add-domain').open=true")
                page.fill('#publication-domain-new-name','new.proofofidea.cz');page.click('#publication-domain-new')
                self.assertEqual(page.evaluate('cmsConfig.sites.length'),roots)
                self.assertEqual(page.evaluate('publicationContext.editPage.placement'),'page')
                page.fill('#publication-page-title','A simple page');page.fill('#publication-page-description','Short summary');page.fill('#publication-page-markdown','Only a title, description and plain text.')
                page.click('#publication-page-save');page.wait_js("!publicationContext.pageDirty && publicationContext.pageData.pages.some(p=>p.hostname==='new.proofofidea.cz')",'new simple page saved')
                self.assertEqual(page.exceptions,[])

    def test_existing_www_aliases_redirect_only_to_published_canonical_hosts(self):
        from spikes.publication_cloudflare import WORKER_SCRIPT
        worker=WORKER_SCRIPT.replace('__HOSTS__',json.dumps(['proofofidea.cz','antoninmicka.cz','tonymicka.cz'])).replace('export default {','const worker = {')
        with BrowserPage() as page:
            page.wait_idle()
            result=page.evaluate('(async()=>{'+worker+"let assetCalls=0;const env={ASSETS:{fetch:async request=>{if(new URL(request.url).pathname.endsWith('/_routes.json'))return new Response('missing',{status:404});assetCalls++;return new Response('asset');}}};const results=[];for(const host of ['www.proofofidea.cz','www.antoninmicka.cz','www.tonymicka.cz','www.unknown.example','proofofidea.cz']){const response=await worker.fetch(new Request('https://'+host+'/projects/?view=all'),env);results.push({host,status:response.status,location:response.headers.get('Location')});}return {results,assetCalls};})()")
            for row in result['results'][:3]:
                self.assertEqual(row['status'],308)
                self.assertEqual(row['location'],'https://'+row['host'][4:]+'/projects/?view=all')
            self.assertEqual(result['results'][3]['status'],404)
            self.assertEqual(result['results'][4]['status'],200)
            self.assertEqual(result['assetCalls'],1)
            limited=WORKER_SCRIPT.replace('__HOSTS__',json.dumps(['proofofidea.cz'])).replace('export default {','const worker = {')
            self.assertEqual(page.evaluate('(async()=>{'+limited+"return (await worker.fetch(new Request('https://www.antoninmicka.cz/'),{})).status;})()"),404)
            explicit=WORKER_SCRIPT.replace('__HOSTS__',json.dumps(['www.proofofidea.cz','proofofidea.cz'])).replace('export default {','const worker = {')
            self.assertEqual(page.evaluate('(async()=>{'+explicit+"return (await worker.fetch(new Request('https://www.proofofidea.cz/'),{ASSETS:{fetch:async request=>new URL(request.url).pathname.endsWith('/_routes.json')?new Response('missing',{status:404}):new Response('own page')}})).status;})()"),200)

    def test_shared_aliases_use_same_origin_and_reject_unknown_hosts_and_paths(self):
        from spikes.publication_cloudflare import WORKER_SCRIPT
        worker=WORKER_SCRIPT.replace('__HOSTS__',json.dumps(['page.example.test','content.example.test'])).replace('export default {','const worker = {')
        with BrowserPage() as page:
            page.wait_idle()
            result=page.evaluate('(async()=>{'+worker+"const calls=[];const env={ASSETS:{fetch:async r=>{calls.push(r.url);return new Response('asset',{headers:{'Content-Type':'text/css'}});}}};const paths=['/_shared/content.example.test/layout.css','/_shared/content.example.test/artifacts/00000000-0000-4000-8000-000000000001/latest.json','/_shared/content.example.test/assets/'+ 'a'.repeat(64)+'.png','/_shared/content.example.test/styles/'+ 'b'.repeat(64)+'.css','/_shared/unknown.example/layout.css','/_shared/content.example.test/index.html','/_shared/content.example.test/layout.css/extra','/_shared/content.example.test/runtime.js','/_shared/content.example.test/bindings.json'];const responses=[];for(const path of paths){const r=await worker.fetch(new Request('https://page.example.test'+path),env);responses.push({status:r.status,cache:r.headers.get('Cache-Control')});}return {calls,responses};})()")
            self.assertEqual([r['status'] for r in result['responses']],[200,200,200,200,404,404,404,200,200])
            self.assertTrue(all(u.startswith('https://page.example.test/content.example.test/') for u in result['calls']))
            self.assertEqual(result['responses'][0]['cache'],'no-store')
            self.assertEqual(result['responses'][1]['cache'],'no-store')
            self.assertTrue(all(result['responses'][i]['cache']=='no-store' for i in (7,8)))

    def test_logo_loader_rebases_library_image_without_using_content_dns(self):
        with BrowserPage() as page:
            page.wait_idle()
            page.evaluate("(()=>{const el=document.createElement('div');el.id='shared-logo-check';el.dataset.sharedUrl='/_shared/content.example.test/artifacts/test/latest.json';el.dataset.sharedKind='logo';document.body.append(el);window.sharedRequest=null;window.fetch=async url=>{window.sharedRequest=url;return {ok:true,json:async()=>({kind:'logo',payload:{src:'https://content.example.test/assets/'+ 'a'.repeat(64)+'.png',alt:'Shared logo',url:''}})};};})()")
            page.evaluate(LOADER)
            page.wait_js("Boolean(document.querySelector('#shared-logo-check img'))",'same-origin shared logo')
            self.assertEqual(page.evaluate('sharedRequest'),'/_shared/content.example.test/artifacts/test/latest.json')
            self.assertEqual(page.evaluate("new URL(document.querySelector('#shared-logo-check img').src).origin"),page.server.origin)
