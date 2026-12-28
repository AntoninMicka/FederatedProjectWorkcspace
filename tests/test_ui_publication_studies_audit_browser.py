# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import base64,mimetypes,unittest
from urllib.parse import urlsplit
from uuid import uuid4
from tests.browser_harness import BrowserPage,require_browser
from tests import test_publication_studies_audit as fixtures
from spikes.publication_pages import PublicationPages
from spikes.publication_background import Backgrounds


@require_browser
class StudiesBrowserTests(unittest.TestCase):
    setUp=fixtures.StudiesAuditTests.setUp
    head=fixtures.StudiesAuditTests.head
    save=fixtures.StudiesAuditTests.save
    source=fixtures.StudiesAuditTests.source
    page=fixtures.StudiesAuditTests.page
    configure=fixtures.StudiesAuditTests.configure
    install=fixtures.StudiesAuditTests.install

    def test_discovery_contrast_metadata_mobile_and_inert_thumbnail(self):
        req=self.install();child=dict(req,page_id=str(uuid4()),slug='child',hostname='child.example',title='Distinct child',editorial=fixtures.editorial(parent='example'),description='Descriptive child summary');parent=dict(req,editorial=fixtures.editorial(cards=['child'],directory=True))
        fields=lambda r:{k:v for k,v in r.items() if k not in {'project_id','site_set_id','expected_head','operation_id'}}
        self.pages.save_many(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),pages=[fields(parent),fields(child)]));preview=self.service.preview(self.pid,self.sid,'another.example');result=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),input_digest=preview['input_digest'],approved=True));release=next(r for r in result['records'] if r['schema']=='fpw-publication-release-v1');files=dict(self.service._materialize_release(self.service._snapshot(self.pid),release)[2].contents);files['another.example/inert.html']=PublicationPages._combined(files,'candidate','another.example').encode()
        with BrowserPage() as page:
            page.wait_idle();missing=[]
            def serve(p):
                u=urlsplit(p['request']['url']);key=u.path.removeprefix('/_shared/') if u.path.startswith('/_shared/') else u.hostname+u.path+('index.html' if u.path.endswith('/') else '');raw=files.get(key)
                if raw is None and u.path!='/favicon.ico':missing.append(key)
                page._pipe.send('Fetch.fulfillRequest',dict(requestId=p['requestId'],responseCode=200 if raw is not None else 404,responseHeaders=[dict(name='Content-Type',value=mimetypes.guess_type(key)[0] or 'application/octet-stream')],body=base64.b64encode(raw or b'Not found').decode()),page._session)
            page._paused=serve
            for width in (360,390,768,1280):
                page._call('Emulation.setDeviceMetricsOverride',dict(width=width,height=1000,deviceScaleFactor=1,mobile=False),session=page._session);page.navigate('https://another.example/');page.wait_js("!document.querySelector('.editorial-filters').hidden",'discovery filters')
                self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth'),page.evaluate("[...document.body.querySelectorAll('*')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,8).map(e=>[e.tagName,e.className,e.getBoundingClientRect().width])"));self.assertEqual(page.evaluate("document.querySelectorAll('h1').length"),1)
                page.evaluate("(()=>{let q=document.querySelector('[data-search]');q.value='missing';q.dispatchEvent(new Event('input'))})()")
                self.assertEqual(page.evaluate("document.querySelectorAll('.editorial-cards [data-editorial-item]:not([hidden])').length"),0)
                page.evaluate("(()=>{let q=document.querySelector('[data-search]');q.value='Distinct';q.dispatchEvent(new Event('input'));document.documentElement.style.fontSize='200%'})()")
                self.assertEqual(page.evaluate("document.querySelectorAll('.editorial-cards [data-editorial-item]:not([hidden])').length"),1);self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth'),page.evaluate("[...document.body.querySelectorAll('*')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,8).map(e=>[e.tagName,e.className,e.getBoundingClientRect().width])"))
                contrast=page.evaluate("(()=>{const bg=getComputedStyle(document.querySelector('main')).backgroundColor.match(/[\\d.]+/g).map(Number),fg=getComputedStyle(document.querySelector('main p')).color.match(/[\\d.]+/g).map(Number);const alpha=bg[3]??1,back=bg.slice(0,3).map(v=>v*alpha+255*(1-alpha)),L=c=>c.map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((a,v,i)=>a+v*[.2126,.7152,.0722][i],0);return (L(fg.slice(0,3))+.05)/(L(back)+.05)})()")
                self.assertGreaterEqual(contrast,4.5)
                page.navigate('https://another.example/inert.html');self.assertEqual(page.evaluate('document.scripts.length'),0);self.assertTrue(page.evaluate("document.querySelector('.editorial-cards img').src.startsWith('data:image/png;base64,')"));self.assertTrue(page.evaluate("document.querySelector('.editorial-filters').hidden"))
            self.assertFalse(missing,missing);self.assertEqual(page.exceptions,[])
