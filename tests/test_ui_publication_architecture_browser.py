# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import tempfile,struct,zlib
from pathlib import Path
import unittest
from tests.browser_harness import BrowserPage,require_browser
from spikes.publication_editorial import render,revision
from spikes.publication_pages import PublicationPages
from tests.test_publication_studies_audit import editorial


@require_browser
class ArchitectureBrowserTests(unittest.TestCase):
    def test_native_details_zoom_keyboard_scroll_mobile_and_inert_copy(self):
        def chunk(k,data):return struct.pack('>I',len(data))+k+data+struct.pack('>I',zlib.crc32(k+data)&0xffffffff)
        png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1200,720,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+b'\xff'*3600)*720))+chunk(b'IEND',b'')
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);host=root/'bridge.example';(host/'assets').mkdir(parents=True);(host/'assets/frozen.png').write_bytes(png)
            path=host/'index.html';path.write_text('<html><head><meta charset="utf-8"><style>body{margin:0}main{max-width:900px;margin:auto}img{max-width:100%;height:auto}</style></head><body class="shared-layout"><main><h1>Bridge</h1><p class="status">Concept</p><figure><img src="assets/frozen.png" alt="Diagram"></figure></main></body></html>')
            image=dict(src='https://bridge.example/assets/frozen.png',alt='Diagram',width=1200,height=720);item=dict(slug='bridge',hostname='bridge.example',path='/',title='Bridge',description='Concept',status='Concept',editorial=dict(editorial(),expand_images=True),hero=image,images=[image])
            render(root,dict(shared_content=dict(editorial_pages=[item],editorial_runtime_revision=revision())))
            files={'bridge.example/index.html':path.read_bytes(),'bridge.example/assets/frozen.png':png};(host/'inert.html').write_text(PublicationPages._combined(files,'candidate','bridge.example'))
            with BrowserPage() as page:
                page.wait_idle();page._call('Fetch.disable',{},session=page._session)
                for width in (390,768,1280):
                    page._call('Emulation.setDeviceMetricsOverride',dict(width=width,height=1000,deviceScaleFactor=1,mobile=False),session=page._session)
                    for name in ('index.html','inert.html'):
                        page.navigate((host/name).as_uri());page.evaluate("document.querySelector('.editorial-image-zoom summary').focus()")
                        for kind in ('keyDown','keyUp'):page._call('Input.dispatchKeyEvent',dict(type=kind,key=' ',code='Space',windowsVirtualKeyCode=32),session=page._session)
                        page.wait_js("document.querySelector('.editorial-image-zoom').open",'keyboard opens full image');self.assertEqual(page.evaluate('document.scripts.length'),0)
                        self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth'));self.assertGreater(page.evaluate("document.querySelector('.editorial-zoom-viewport').scrollWidth"),page.evaluate("document.querySelector('.editorial-zoom-viewport').clientWidth"))
                        page.evaluate("document.querySelector('.editorial-zoom-viewport').focus()")
                        for kind in ('keyDown','keyUp'):page._call('Input.dispatchKeyEvent',dict(type=kind,key='ArrowRight',code='ArrowRight',windowsVirtualKeyCode=39),session=page._session)
                        page.wait_js("document.querySelector('.editorial-zoom-viewport').scrollLeft>0",'keyboard scrolls diagram')
                self.assertEqual(page.exceptions,[])
