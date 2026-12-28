# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import base64
import mimetypes
import unittest
from urllib.parse import urlsplit

from tests.browser_harness import BrowserPage,require_browser
from tests import test_publication_background as fixtures
from spikes.publication_pages import PublicationPages


def assert_foreground(test,page):
    selector='.lab-foreground-control input'
    test.assertEqual(page.evaluate("document.querySelector('"+selector+"').value"),'75')
    test.assertEqual(page.evaluate("getComputedStyle(document.querySelector('main')).opacity"),'0.75')
    test.assertFalse(page.evaluate("document.querySelector('main').inert"))
    test.assertEqual(page.evaluate("document.querySelector('.lab-foreground-control output').textContent"),'75 %')
    test.assertEqual(page.evaluate("getComputedStyle(document.querySelector('.lab-background-controls')).opacity"),'1')
    page.evaluate("document.querySelector('"+selector+"').focus()")
    for kind in ('keyDown','keyUp'):
        page._call('Input.dispatchKeyEvent',dict(type=kind,key='Home',code='Home',windowsVirtualKeyCode=36),session=page._session)
    page.wait_js("document.querySelector('main').inert",'hidden foreground is inert')
    test.assertEqual(page.evaluate("getComputedStyle(document.querySelector('main')).opacity"),'0')
    test.assertEqual(page.evaluate("getComputedStyle(document.querySelector('.lab-background-controls')).opacity"),'1')
    page.evaluate("(()=>{const e=document.createElement('header');e.id='late-foreground';e.textContent='Late shared content';document.body.prepend(e)})()")
    page.wait_js("document.querySelector('#late-foreground').inert",'late shared foreground is hidden')
    test.assertEqual(page.evaluate("getComputedStyle(document.querySelector('#late-foreground')).opacity"),'0')
    test.assertTrue(page.evaluate("[...document.body.children].filter(e=>!['SCRIPT','STYLE'].includes(e.tagName)&&!['lab-bg','archiv-bg','lab-background-controls'].some(c=>e.classList.contains(c))).every(e=>getComputedStyle(e).opacity==='0'&&e.inert)"))
    page.evaluate("(()=>{const r=document.querySelector('"+selector+"');r.value='50';r.dispatchEvent(new Event('input'))})()")
    test.assertFalse(page.evaluate("document.querySelector('main').inert"))
    test.assertFalse(page.evaluate("document.querySelector('#late-foreground').inert"))
    test.assertEqual(page.evaluate("getComputedStyle(document.querySelector('#late-foreground')).opacity"),'0.5')
    test.assertEqual(page.evaluate("getComputedStyle(document.querySelector('main')).opacity"),'0.5')
    page.evaluate("document.querySelector('"+selector+"').focus()")
    for kind in ('keyDown','keyUp'):
        page._call('Input.dispatchKeyEvent',dict(type=kind,key='End',code='End',windowsVirtualKeyCode=35),session=page._session)
    page.wait_js("document.querySelector('.lab-foreground-control input').value==='100'",'foreground restored')
    test.assertFalse(page.evaluate("document.querySelector('main').inert"))
    test.assertEqual(page.evaluate("getComputedStyle(document.querySelector('#late-foreground')).opacity"),'1')
    page.evaluate("document.querySelector('#late-foreground').remove()")
    test.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth'))


@require_browser
class BackgroundBrowserTests(unittest.TestCase):
    setUp=fixtures.BackgroundTests.setUp
    head=fixtures.BackgroundTests.head
    save=fixtures.BackgroundTests.save
    configure=fixtures.BackgroundTests.configure
    install=fixtures.BackgroundTests.install
    generate=fixtures.BackgroundTests.generate
    add_archive=fixtures.BackgroundTests.add_archive

    def flow(self,archiv=False):
        self.install()
        if archiv:self.add_archive()
        host='antoninmicka.cz' if archiv else 'proofofidea.cz'
        css_class='archiv-bg' if archiv else 'lab-bg'
        api='ArchivBg' if archiv else 'LabBg'
        release=self.generate()
        _,_,materialized=self.service._materialize_release(self.service._snapshot(self.pid),release)
        files=dict(materialized.contents)
        # Add fixture content to make scroll behavior observable on a small site.
        files[host+'/index.html']=files[host+'/index.html'].replace(b'</main>',b'<p style="height:3000px">Scroll fixture</p></main>')
        files[host+'/inert.html']=PublicationPages._combined(files,'candidate',host).encode()
        with BrowserPage() as page:
            page.wait_idle();requests=[]
            def js(expression):return expression.replace('LabBg',api).replace('.lab-bg','.'+css_class)
            def evaluate(expression):return page.evaluate(js(expression))
            def wait_js(expression,label):return page.wait_js(js(expression),label)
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
                    motion('no-preference');page.navigate('https://'+host+'/')
                    wait_js("Boolean(window.LabBg)&&document.querySelectorAll('.lab-bg img').length>0",'background tiles')
                    wait_js("[...document.querySelectorAll('.lab-bg img')].every(i=>i.complete&&i.naturalWidth===256)",'GIF tiles loaded')
                    result=evaluate("(()=>{const r=document.querySelector('.lab-bg').getBoundingClientRect();return {left:r.left,width:r.width,height:r.height,viewport:document.documentElement.clientWidth,body:getComputedStyle(document.body).backgroundColor,radius:getComputedStyle(document.querySelector('.lab-bg img')).borderRadius,overflow:document.documentElement.scrollWidth>innerWidth};})()")
                    self.assertEqual((result['left'],result['width'],result['height']),(0,result['viewport'],900))
                    self.assertEqual(result['body'],'rgba(0, 0, 0, 0)');self.assertEqual(result['radius'],'0px');self.assertFalse(result['overflow'])
                    assert_foreground(self,page)
                    evaluate('scrollTo(0,300)');page.settle()
                    self.assertNotEqual(evaluate("document.querySelector('.lab-bg>div').style.transform"),'translate3d(0px, 0px, 0px)')
                    page.click('.lab-background-toggle');self.assertTrue(evaluate('LabBg.paused'))
                    self.assertEqual(evaluate("document.querySelectorAll('.lab-bg img').length"),0)
                    evaluate('scrollTo(0,600)');page.settle()
                    self.assertEqual(evaluate("document.querySelector('.lab-bg>div').style.transform"),'translate3d(0px, 0px, 0px)')
                    motion('reduce');motion('no-preference');self.assertTrue(evaluate('LabBg.paused'),'Manual pause survives preference changes')
                    page.click('.lab-background-toggle');self.assertFalse(evaluate('LabBg.paused'))
                    motion('reduce');evaluate('LabBg.play()')
                    self.assertTrue(evaluate('LabBg.paused'));self.assertTrue(evaluate("document.querySelector('.lab-background-toggle').disabled"))
                    self.assertEqual(evaluate("document.querySelectorAll('.lab-bg img').length"),0)
                    page.navigate('https://'+host+'/inert.html')
                    self.assertEqual(evaluate('document.scripts.length'),0)
                    self.assertIn('data:image/png;base64,',evaluate('getComputedStyle(document.body).backgroundImage'))
                    self.assertFalse(evaluate('Boolean(window.LabBg)'))
            self.assertTrue(any('/tiles/' in u for u in requests))
            self.assertTrue(all(urlsplit(u).hostname==host for u in requests),requests)
            self.assertEqual(page.exceptions,[])

    def test_animation_pause_reduced_motion_static_preview_and_responsive_scope(self):self.flow()
    def test_archive_animation_pause_reduced_motion_static_preview(self):self.flow(archiv=True)
