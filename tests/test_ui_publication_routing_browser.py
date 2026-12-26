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
