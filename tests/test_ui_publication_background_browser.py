# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import base64
import mimetypes
import unittest
from urllib.parse import urlsplit

from tests.browser_harness import BrowserPage,require_browser
from tests import test_publication_background as fixtures
from spikes.publication_pages import PublicationPages


@require_browser
class BackgroundBrowserTests(unittest.TestCase):
    setUp=fixtures.BackgroundTests.setUp
    head=fixtures.BackgroundTests.head
    save=fixtures.BackgroundTests.save
    configure=fixtures.BackgroundTests.configure
    install=fixtures.BackgroundTests.install
    generate=fixtures.BackgroundTests.generate

    def test_animation_pause_reduced_motion_static_preview_and_responsive_scope(self):
        self.install();release=self.generate()
        _,_,materialized=self.service._materialize_release(self.service._snapshot(self.pid),release)
        files=dict(materialized.contents)
        # Add fixture content to make scroll behavior observable on a small site.
        files['proofofidea.cz/index.html']=files['proofofidea.cz/index.html'].replace(b'</main>',b'<p style="height:3000px">Scroll fixture</p></main>')
        files['proofofidea.cz/inert.html']=PublicationPages._combined(files,'candidate','proofofidea.cz').encode()
        with BrowserPage() as page:
            page.wait_idle();requests=[]
            def serve(params):
                url=urlsplit(params['request']['url']);path=url.path
                if path.startswith('/_shared/'):key=path[len('/_shared/'):]
                else:key=url.hostname+path+('index.html' if path.endswith('/') else '')
                requests.append(url.geturl());raw=files.get(key)
                page._pipe.send('Fetch.fulfillRequest',dict(requestId=params['requestId'],responseCode=200 if raw is not None else 404,
                    responseHeaders=[{'name':'Content-Type','value':mimetypes.guess_type(key)[0] or 'application/octet-stream'}],body=base64.b64encode(raw or b'Not found').decode()),page._session)
            page._paused=serve
            def motion(value):
                page._call('Emulation.setEmulatedMedia',dict(features=[dict(name='prefers-reduced-motion',value=value)]),session=page._session)
                page.settle()
            for width in (1440,390):
                with self.subTest(width=width):
                    page._call('Emulation.setDeviceMetricsOverride',dict(width=width,height=900,deviceScaleFactor=1,mobile=False),session=page._session)
                    motion('no-preference');page.navigate('https://proofofidea.cz/')
                    page.wait_js("Boolean(window.LabBg)&&document.querySelectorAll('.lab-bg img').length>0",'background tiles')
                    page.wait_js("[...document.querySelectorAll('.lab-bg img')].every(i=>i.complete&&i.naturalWidth===256)",'GIF tiles loaded')
                    result=page.evaluate("(()=>{const r=document.querySelector('.lab-bg').getBoundingClientRect();return {left:r.left,width:r.width,height:r.height,viewport:document.documentElement.clientWidth,body:getComputedStyle(document.body).backgroundColor,radius:getComputedStyle(document.querySelector('.lab-bg img')).borderRadius,overflow:document.documentElement.scrollWidth>innerWidth};})()")
                    self.assertEqual((result['left'],result['width'],result['height']),(0,result['viewport'],900))
                    self.assertEqual(result['body'],'rgba(0, 0, 0, 0)');self.assertEqual(result['radius'],'0px');self.assertFalse(result['overflow'])
                    page.evaluate('scrollTo(0,300)');page.settle()
                    self.assertNotEqual(page.evaluate("document.querySelector('.lab-bg>div').style.transform"),'translate3d(0px, 0px, 0px)')
                    page.click('.lab-background-toggle');self.assertTrue(page.evaluate('LabBg.paused'))
                    self.assertEqual(page.evaluate("document.querySelectorAll('.lab-bg img').length"),0)
                    page.evaluate('scrollTo(0,600)');page.settle()
                    self.assertEqual(page.evaluate("document.querySelector('.lab-bg>div').style.transform"),'translate3d(0px, 0px, 0px)')
                    motion('reduce');motion('no-preference');self.assertTrue(page.evaluate('LabBg.paused'),'Manual pause survives preference changes')
                    page.click('.lab-background-toggle');self.assertFalse(page.evaluate('LabBg.paused'))
                    motion('reduce');page.evaluate('LabBg.play()')
                    self.assertTrue(page.evaluate('LabBg.paused'));self.assertTrue(page.evaluate("document.querySelector('.lab-background-toggle').disabled"))
                    self.assertEqual(page.evaluate("document.querySelectorAll('.lab-bg img').length"),0)
                    page.navigate('https://proofofidea.cz/inert.html')
                    self.assertEqual(page.evaluate('document.scripts.length'),0)
                    self.assertIn('data:image/png;base64,',page.evaluate('getComputedStyle(document.body).backgroundImage'))
                    self.assertFalse(page.evaluate('Boolean(window.LabBg)'))
            self.assertTrue(any('/tiles/' in u for u in requests))
            self.assertTrue(all(urlsplit(u).hostname=='proofofidea.cz' for u in requests),requests)
            self.assertEqual(page.exceptions,[])
