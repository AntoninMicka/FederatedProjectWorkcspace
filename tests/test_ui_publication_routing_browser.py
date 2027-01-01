# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
import unittest
from tests.browser_harness import BrowserPage, require_browser
from tests import test_publication_pages as fixtures


@require_browser
class PageRoutingBrowserTests(unittest.TestCase):
    setUp=fixtures.PublicationPageTests.setUp
    head=fixtures.PublicationPageTests.head
    save=fixtures.PublicationPageTests.save
    source=fixtures.PublicationPageTests.source
    page=fixtures.PublicationPageTests.page

    def flow(self,web):
        candidate,_=self.page()
        with BrowserPage(node=self.node,web=web) as page:
            page.server.publication_cms=self.cms;page.wait_idle()
            if web:
                page.fill('#access-key',page.access_key)
                page.evaluate("document.querySelector('#login-form').requestSubmit()")
                page.wait_js("document.body.classList.contains('authenticated')",'login');page.wait_idle()
            page.evaluate('openRegisteredProject('+json.dumps(self.pid)+')');page.wait_idle()
            page.click('#presentations-tab');page.wait_idle();page.click('#sidebar-websites-open')
            page.wait_js('Boolean(publicationContext?.pageData)','page data')
            page.click('[data-hostname="another.example"]')
            page.evaluate("document.querySelector('#publication-routing').open=true")
            page.fill('#publication-route-host','proofofidea.cz');page.fill('#publication-route-path','/')
            page.click('#publication-route-apply')
            page.wait_js("document.querySelector('#publication-route-message').textContent.includes('Adresu už používá')",'collision explained')
            page.fill('#publication-route-path','/home/dashboard/')
            page.evaluate("window.routingConfirmations=[];window.confirm=m=>{window.routingConfirmations.push(m);return true;}")
            page.click('#publication-route-apply')
            page.wait_js("document.querySelector('#publication-route-message').textContent.includes('Adresy jsou uložené')",'move stored')
            self.assertEqual(len(page.evaluate('window.routingConfirmations')),1)
            self.assertEqual(page.evaluate('publicationContext.selectedHost'),'proofofidea.cz')
            self.assertEqual(page.evaluate('publicationContext.selectedPageId'),candidate['page_id'])
            self.assertTrue(page.evaluate("Boolean(document.querySelector('[data-page-path=\"/home/dashboard/\"]'))"))
            page.click('[data-publication-view="preview"]');page.click('#publication-graph-preview')
            page.wait_js("publicationContext.graphPreview?.hostname==='proofofidea.cz'",'nested preview')
            self.assertIn('PUBLIC_CANDIDATE',page.evaluate('publicationContext.graphPreview.html'))
            page.click('[data-hostname="proofofidea.cz"]')
            page.wait_js("publicationContext.graphPreview&&!publicationContext.graphPreview.html.includes('PUBLIC_CANDIDATE')",'root preview stays separate')
            self.assertEqual(page.exceptions,[])
        saved=self.service._snapshot(self.pid)[4][candidate['page_id']]
        self.assertEqual(saved['path'],'/home/dashboard/')
        self.assertEqual(saved['aliases'],[dict(hostname='another.example',path='/')])
        self.assertFalse(any(c[0]=='deploy' for c in self.transport.calls))

    def test_desktop_move_alias_tree_and_isolated_preview(self):self.flow(False)
    def test_authenticated_web_move_alias_tree_and_isolated_preview(self):self.flow(True)

    def sidebar_scroll(self,web):
        self.page()
        with BrowserPage(node=self.node,web=web) as page:
            page.server.publication_cms=self.cms;page.wait_idle()
            if web:
                page.fill('#access-key',page.access_key)
                page.evaluate("document.querySelector('#login-form').requestSubmit()")
                page.wait_js("document.body.classList.contains('authenticated')",'login');page.wait_idle()
            page.evaluate('openRegisteredProject('+json.dumps(self.pid)+')');page.wait_idle()
            page.click('#presentations-tab');page.wait_idle();page.click('#sidebar-websites-open')
            page.wait_js('Boolean(publicationContext?.pageData?.pages.length)','page data')
            page.wait_idle()
            # A large nested tree exercises clipping independently of project I/O.
            page.evaluate('''(()=>{
              const sample=publicationContext.pageData.pages[0];
              publicationContext.pageData.pages=Array.from({length:36},(_,index)=>({...sample,
                id:crypto.randomUUID(),slug:'long-list-'+index,hostname:'proofofidea.cz',
                path:'/pages/item-'+String(index).padStart(2,'0')+'/',aliases:[],title:'Stránka '+index}));
              publicationRenderTree();
              window.lastTreePageId=publicationContext.pageData.pages.at(-1).id;
            })()''')
            for width,height,compact in [(1280,720,False),(1280,420,True),(390,720,False)]:
                with self.subTest(web=web,width=width,height=height,compact=compact):
                    page._call('Emulation.setDeviceMetricsOverride',dict(width=width,height=height,deviceScaleFactor=1,mobile=False),session=page._session)
                    page.evaluate('document.querySelector("aside").classList.toggle("sidebar-compact",'+json.dumps(compact)+');document.querySelector("aside").classList.add("sidebar-menu-open")')
                    if width == 390:
                        # The viewport change handler closes the menu before the user opens it.
                        page.wait_js("document.querySelector('#workspace-sidebar').inert", 'mobile layout')
                        page.click('#mobile-sidebar-toggle')
                        page.wait_js("""(() => {
                            const sidebar = document.querySelector('#workspace-sidebar');
                            return !sidebar.inert && sidebar.getBoundingClientRect().left >= 0;
                        })()""", 'mobile sidebar slide-in')
                    page.evaluate("document.querySelector('.publication-domain-sidebar').scrollTop=0")
                    self.assertEqual(page.evaluate("document.querySelectorAll('#publication-domain-tree [data-page-id]').length"),36)
                    box=page.evaluate('''(()=>{const el=document.querySelector('.publication-domain-sidebar'),r=el.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2,height:el.clientHeight,content:el.scrollHeight,bottom:r.bottom};})()''')
                    self.assertGreater(box['height'],0)
                    self.assertGreater(box['content'],box['height'])
                    self.assertLessEqual(box['bottom'],height)
                    self.assertTrue(page.evaluate(
                        f"!!document.elementFromPoint({box['x']},{box['y']})?.closest('.publication-domain-sidebar')"))
                    page._call('Input.dispatchMouseEvent',dict(type='mouseWheel',x=box['x'],y=box['y'],deltaX=0,deltaY=100000),session=page._session)
                    page.wait_js("document.querySelector('.publication-domain-sidebar').scrollTop>0",'tree wheel scroll')
                    page.settle()
                    self.assertTrue(page.evaluate('''(()=>{const el=document.querySelector('.publication-domain-sidebar'),r=el.getBoundingClientRect(),last=el.querySelector('[data-page-id="'+lastTreePageId+'"]').getBoundingClientRect();return last.top>=r.top&&last.bottom<=r.bottom;})()'''))
                    page.click('[data-page-path="/pages/item-35/"]')
                    self.assertEqual(page.evaluate('publicationContext.selectedPageId'),page.evaluate('lastTreePageId'))
            self.assertEqual(page.exceptions,[])

    def test_desktop_long_page_tree_scrolls_to_last_page(self):self.sidebar_scroll(False)
    def test_authenticated_web_long_page_tree_scrolls_to_last_page(self):self.sidebar_scroll(True)
