# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import base64
import mimetypes
import unittest
from urllib.parse import urlsplit
from uuid import uuid4
from tests.browser_harness import BrowserPage,require_browser
from tests import test_publication_idea_map as fixtures
from spikes.publication_pages import PublicationPages


@require_browser
class IdeaMapBrowserTests(unittest.TestCase):
    setUp=fixtures.IdeaMapTests.setUp
    head=fixtures.IdeaMapTests.head
    save=fixtures.IdeaMapTests.save
    source=fixtures.IdeaMapTests.source
    page=fixtures.IdeaMapTests.page
    configure=fixtures.IdeaMapTests.configure
    install=fixtures.IdeaMapTests.install

    def test_filters_selection_keyboard_zoom_mobile_and_inert_preview(self):
        self.install();preview=self.service.preview(self.pid,self.sid,'another.example')
        result=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),input_digest=preview['input_digest'],approved=True));release=next(r for r in result['records'] if r['schema']=='fpw-publication-release-v1');files=dict(self.service._materialize_release(self.service._snapshot(self.pid),release)[2].contents);files['another.example/inert.html']=PublicationPages._combined(files,'candidate','another.example').encode()
        with BrowserPage() as page:
            page.wait_idle();requests=[]
            def serve(p):
                u=urlsplit(p['request']['url']);key=u.path.removeprefix('/_shared/') if u.path.startswith('/_shared/') else u.hostname+u.path+('index.html' if u.path.endswith('/') else '');raw=files.get(key);requests.append(u.geturl());page._pipe.send('Fetch.fulfillRequest',dict(requestId=p['requestId'],responseCode=200 if raw is not None else 404,responseHeaders=[dict(name='Content-Type',value=mimetypes.guess_type(key)[0] or 'application/octet-stream')],body=base64.b64encode(raw or b'Not found').decode()),page._session)
            page._paused=serve
            for width in (1440,390):
                page._call('Emulation.setDeviceMetricsOverride',dict(width=width,height=900,deviceScaleFactor=1,mobile=False),session=page._session);page.navigate('https://another.example/');page.wait_js("!document.querySelector('.idea-controls').hidden",'map enhancement')
                self.assertEqual(page.evaluate("document.querySelectorAll('[data-idea-row]:not([hidden])').length"),2)
                page.evaluate("(()=>{let s=document.querySelector('[data-idea-state]');s.value='concept';s.dispatchEvent(new Event('change'))})()")
                self.assertEqual(page.evaluate("document.querySelectorAll('[data-idea-row]:not([hidden])').length"),1);self.assertEqual(page.evaluate("document.querySelectorAll('li[data-edge]:not([hidden])').length"),0)
                page.evaluate("(()=>{let s=document.querySelector('[data-idea-state]');s.value='';s.dispatchEvent(new Event('change'));s=document.querySelector('[data-idea-type]');s.value='spawned';s.dispatchEvent(new Event('change'))})()")
                self.assertEqual(page.evaluate("document.querySelectorAll('li[data-edge]:not([hidden])').length"),0)
                self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth'))
                if width>600:
                    page.evaluate("document.querySelector('[data-node=parent]').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))")
                    self.assertIn('Parent <safe>',page.evaluate("document.querySelector('[data-idea-selection]').textContent"))
                    before=page.evaluate("document.querySelector('.idea-canvas').getAttribute('viewBox')");page.click('[data-zoom=in]');self.assertNotEqual(before,page.evaluate("document.querySelector('.idea-canvas').getAttribute('viewBox')"))
                    page.evaluate("document.querySelector('svg').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}))");self.assertNotEqual(page.evaluate("document.querySelector('svg').getAttribute('viewBox').split(' ')[0]"),'0')
                else:self.assertEqual(page.evaluate("getComputedStyle(document.querySelector('svg')).display"),'none')
                page.navigate('https://another.example/inert.html');self.assertEqual(page.evaluate('document.scripts.length'),0);self.assertEqual(page.evaluate("document.querySelectorAll('[data-idea-row]').length"),2)
            self.assertEqual(page.exceptions,[]);self.assertTrue(all(urlsplit(u).hostname=='another.example' for u in requests))
