# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import base64
import mimetypes
import unittest
from urllib.parse import urlsplit
from tests.browser_harness import BrowserPage,require_browser
from tests import test_publication_halls as fixtures
from spikes.publication_hall_profiles import HALLS
from spikes.publication_pages import PublicationPages
from tests.test_ui_publication_background_browser import assert_foreground


@require_browser
class HallBrowserTests(unittest.TestCase):
    setUp=fixtures.HallTests.setUp
    head=fixtures.HallTests.head
    save=fixtures.HallTests.save
    configure=fixtures.HallTests.configure
    install=fixtures.HallTests.install
    add_archive=fixtures.HallTests.add_archive
    install_halls=fixtures.HallTests.install_halls
    generate=fixtures.HallTests.generate

    def test_all_variants_responsive_static_controls_and_reduced_motion(self):
        _,req=self.install_halls();self.background.select_many(req);release=self.generate();files=dict(self.service._materialize_release(self.service._snapshot(self.pid),release)[2].contents)
        for name in HALLS:
            host=name+'.proofofidea.cz';files[host+'/index.html']=files[host+'/index.html'].replace(b'</main>',b'<img class=content-sample src="hala-bg/hala.png" alt="Gallery fixture"></main>');files[host+'/inert.html']=PublicationPages._combined(files,'candidate',host).encode()
        with BrowserPage() as page:
            page.wait_idle();requests=[];missing=[]
            def serve(p):
                u=urlsplit(p['request']['url']);key=u.path.removeprefix('/_shared/') if u.path.startswith('/_shared/') else u.hostname+u.path+('index.html' if u.path.endswith('/') else '');raw=files.get(key);requests.append(u.geturl())
                if raw is None and u.path!='/favicon.ico':missing.append(key)
                page._pipe.send('Fetch.fulfillRequest',dict(requestId=p['requestId'],responseCode=200 if raw is not None else 404,responseHeaders=[dict(name='Content-Type',value=mimetypes.guess_type(key)[0] or 'application/octet-stream')],body=base64.b64encode(raw or b'Not found').decode()),page._session)
            page._paused=serve
            def motion(value):
                page._call('Emulation.setEmulatedMedia',dict(features=[dict(name='prefers-reduced-motion',value=value)]),session=page._session);page.settle()
            for name,spec in HALLS.items():
                host=name+'.proofofidea.cz';count=len(spec['layers'])+1
                for width in (1440,390):
                    with self.subTest(name=name,width=width):
                        page._call('Emulation.setDeviceMetricsOverride',dict(width=width,height=900,deviceScaleFactor=1,mobile=False),session=page._session);motion('no-preference');page.navigate('https://'+host+'/')
                        page.wait_js("Boolean(window.LabBg)&&document.querySelectorAll('.lab-bg img').length==="+str(count),'hall layers')
                        page.wait_js("[...document.querySelectorAll('.lab-bg img')].every(i=>i.complete&&i.naturalWidth>0)",'hall raster images')
                        self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth'));self.assertEqual(page.evaluate('getComputedStyle(document.body).backgroundColor'),'rgba(0, 0, 0, 0)');self.assertEqual(page.evaluate("getComputedStyle(document.querySelector('.lab-bg img')).borderRadius"),'0px')
                        self.assertEqual(page.evaluate("document.querySelector('.lab-bg').getBoundingClientRect().width"),page.evaluate('document.documentElement.clientWidth'))
                        self.assertGreaterEqual(page.evaluate("document.querySelector('.lab-bg>div').getBoundingClientRect().width"),width)
                        if width>=1100:
                            self.assertEqual(page.evaluate("document.querySelector('main').getBoundingClientRect().width"),900)
                            self.assertGreaterEqual(page.evaluate("document.querySelector('main').getBoundingClientRect().left"),250)
                        self.assertEqual(page.evaluate("getComputedStyle(document.querySelector('.content-sample')).imageRendering"),'auto')
                        assert_foreground(self,page)
                        page.click('.lab-background-toggle');self.assertTrue(page.evaluate('LabBg.paused'));self.assertEqual(page.evaluate("document.querySelectorAll('.lab-bg img').length"),1)
                        motion('reduce');motion('no-preference');self.assertTrue(page.evaluate('LabBg.paused'))
                        page.evaluate("LabBg.set({scale:'auto',dim:.6,x:.8})");self.assertTrue(page.evaluate('LabBg.paused'))
                        page.click('.lab-background-toggle');self.assertFalse(page.evaluate('LabBg.paused'))
                        motion('reduce');page.evaluate('LabBg.play()');self.assertTrue(page.evaluate('LabBg.paused'));self.assertEqual(page.evaluate("document.querySelectorAll('.lab-bg img').length"),1)
                        page.navigate('https://'+host+'/inert.html');self.assertEqual(page.evaluate('document.scripts.length'),0);self.assertIn('data:image/png;base64,',page.evaluate('getComputedStyle(document.body).backgroundImage'))
                        self.assertEqual(page.evaluate("getComputedStyle(document.body).backgroundSize"),'100% 100%, 1632px 1104px')
            self.assertFalse(missing,missing);self.assertEqual(page.exceptions,[]);self.assertTrue(all(urlsplit(u).hostname in {n+'.proofofidea.cz' for n in HALLS} for u in requests))
