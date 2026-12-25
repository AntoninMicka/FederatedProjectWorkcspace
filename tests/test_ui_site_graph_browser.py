# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json,unittest
from tests.browser_harness import BrowserPage,require_browser
from tests import test_publication_pages as fixtures

@require_browser
class SiteGraphBrowserTests(unittest.TestCase):
    head=fixtures.PublicationPageTests.head
    save=fixtures.PublicationPageTests.save
    source=fixtures.PublicationPageTests.source
    page=fixtures.PublicationPageTests.page
    setUp=fixtures.PublicationPageTests.setUp
    def flow(self,web):
        candidate,_=self.page()
        if not web:self.page(True)
        with BrowserPage(node=self.node,web=web) as page:
            page.server.publication_cms=self.cms;page.wait_idle()
            if web:
                page.fill('#access-key',page.access_key);page.evaluate("document.querySelector('#login-form').requestSubmit()");page.wait_js("document.body.classList.contains('authenticated')",'login');page.wait_idle()
            page.evaluate('openRegisteredProject('+json.dumps(self.pid)+')');page.wait_idle();page.click('#presentations-tab');page.wait_idle();page.click('#sidebar-websites-open')
            page.wait_js('Boolean(publicationContext?.pageData)','editorial graph data')
            self.assertEqual(page.evaluate('publicationContext.pageData.pages.length'),1 if web else 2)
            self.assertEqual(page.evaluate("document.querySelector('#publication-hold-preview').hidden"),web)
            page.click('[data-hostname="another.example"]')
            self.assertEqual(page.evaluate('publicationContext.selectedHost'),'another.example')
            self.assertTrue(page.evaluate("document.querySelector('#sidebar-presentations').contains(document.querySelector('#publication-domain-tree'))"))
            self.assertFalse(page.evaluate("document.querySelector('#project-publication-panel').contains(document.querySelector('#publication-domain-tree'))"))
            page.evaluate("document.querySelector('#publication-page-select').value="+json.dumps(candidate['page_id'])+";document.querySelector('#publication-page-select').dispatchEvent(new Event('change'))")
            page.fill('#publication-page-markdown','SAVED THROUGH DATA FRAMEWORK');page.click('#publication-page-save')
            page.wait_js("document.querySelector('#publication-page-message').textContent==='Stránka je uložená v projektu.'",'native editorial save')
            page.click('[data-publication-view="preview"]');page.click('#publication-graph-preview');page.wait_js("publicationContext.graphPreview?.mode==='candidate'",'candidate graph')
            html=page.evaluate('publicationContext.graphPreview.html');self.assertIn('SAVED THROUGH DATA FRAMEWORK',html);self.assertNotIn('PRIVATE_STUDY',html)
            self.assertEqual(page.evaluate("document.querySelector('#publication-graph-frame').getAttribute('sandbox')"),'')
            page.click('[data-hostname="proofofidea.cz"]');page.wait_js("publicationContext.graphPreview?.hostname==='proofofidea.cz'",'isolated portal preview from domain tree')
            self.assertNotIn('SAVED THROUGH DATA FRAMEWORK',page.evaluate('publicationContext.graphPreview.html'))
            page.click('[data-hostname="another.example"]');page.wait_js("publicationContext.graphPreview?.hostname==='another.example'",'isolated page preview from domain tree')
            self.assertIn('SAVED THROUGH DATA FRAMEWORK',page.evaluate('publicationContext.graphPreview.html'))
            if not web:
                page.click('#publication-hold-preview');page.wait_js("publicationContext.graphPreview?.mode==='hold'",'separate private hold')
                self.assertIn('PRIVATE_STUDY',page.evaluate('publicationContext.graphPreview.html'))
            if web:
                self.page(True)
                allowed=page.evaluate("projectRequest('/v1/project-publication/pages/list',"+json.dumps(dict(project_id=self.pid,site_set_id=self.sid))+").then(()=>true).catch(()=>false)")
                self.assertFalse(allowed,'Network API must not bypass the whole-project local-only policy')
            self.assertEqual(page.exceptions,[])
    def test_local_editor_saves_data_and_previews_candidate_and_separate_hold(self):self.flow(False)
    def test_web_editor_cannot_access_local_only_hold(self):self.flow(True)

    def test_sidebar_hierarchy_generated_list_rules_and_confirmed_dns_change(self):
        from uuid import uuid4
        from tests.test_publication_domains import DomainTransport
        original,_=self.page();nested=dict(original,expected_head=self.head(),operation_id=str(uuid4()),page_id=str(uuid4()),slug='nested',hostname='nested.proofofidea.cz',title='Nested project')
        self.pages.save(nested)
        self.cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='a'*32,worker_name='publication',api_token='browser-secret-token-1234567'))
        transport=DomainTransport();self.cms.deployment.transport=transport
        with BrowserPage(node=self.node) as page:
            page.server.publication_cms=self.cms;page.wait_idle();page.evaluate('openRegisteredProject('+json.dumps(self.pid)+')');page.wait_idle();page.click('#presentations-tab');page.wait_idle();page.click('#sidebar-websites-open')
            page.wait_js('Boolean(publicationContext?.pageData)','publication tree')
            self.assertTrue(page.evaluate("document.querySelector('[data-hostname=\"proofofidea.cz\"]').parentElement.contains(document.querySelector('[data-hostname=\"nested.proofofidea.cz\"]'))"))
            page.click('[data-hostname="nested.proofofidea.cz"]');page.click('[data-publication-view="lists"]');page.click('#publication-list-add')
            page.fill('[aria-label="Nadpis seznamu"]','Projects assembled from data');page.click('#publication-list-save')
            page.wait_js("publicationContext.pageData.pages.some(p=>p.collections?.some(c=>c.title==='Projects assembled from data'))",'native dynamic list rules')
            page.click('[data-hostname="proofofidea.cz"]');page.click('[data-publication-view="dns"]')
            page.wait_js("publicationContext.dns?.state==='missing'",'missing Worker domain status')
            self.assertEqual(page.text('#publication-dns-badge'),'Neexistuje');self.assertIsNone(page.evaluate("document.querySelector('#publication-dns-form')"))
            self.assertFalse(any(c[0]!='GET' for c in transport.calls));page.click('#publication-domain-setup')
            page.wait_js("publicationContext.dns?.state==='ok'",'single-action Worker domain setup')
            self.assertEqual(page.text('#publication-dns-badge'),'OK');self.assertEqual(transport.domains[0]['service'],'publication')
            self.assertTrue(page.evaluate("document.querySelector('#publication-domain-setup').disabled"))
            from spikes.publication_cloudflare import CloudflareUnavailable
            original_request=transport._request
            def denied(*args,**kwargs):raise CloudflareUnavailable('HTTP 403')
            transport._request=denied;page.click('#publication-dns-load');page.wait_js("publicationContext.dns?.state==='permission-denied'",'explicit DNS permission state')
            self.assertEqual(page.text('#publication-dns-badge'),'Chybí oprávnění');self.assertTrue(page.evaluate("document.querySelector('#publication-domain-setup').disabled"))
            transport._request=original_request;page.click('#publication-dns-load');page.wait_js("publicationContext.dns?.state==='ok'",'DNS recovery after permissions restored')
            self.assertNotIn('browser-secret-token',page.evaluate('document.body.innerText'));self.assertEqual(page.exceptions,[])

    def test_one_publish_action_saves_draft_and_deploys_after_one_confirmation(self):
        candidate,_=self.page()
        self.cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='a'*32,
            worker_name='publication',api_token='browser-secret-token-1234567'))
        with BrowserPage(node=self.node) as page:
            page.server.publication_cms=self.cms;page.wait_idle();page.evaluate('openRegisteredProject('+json.dumps(self.pid)+')');page.wait_idle();page.click('#presentations-tab');page.wait_idle();page.click('#sidebar-websites-open')
            page.wait_js('Boolean(publicationContext?.pageData)','publication data')
            page.click('[data-hostname="another.example"]')
            page.fill('#publication-page-markdown','ONE ACTION SAVED DRAFT')
            page.evaluate("window.publicationConfirmations=[];window.confirm=message=>{window.publicationConfirmations.push(message);return true;}")
            self.assertTrue(page.evaluate("document.querySelector('#publication-primary-actions').contains(document.querySelector('#project-publication-save'))"))
            self.assertFalse(page.evaluate("document.querySelector('#publication-advanced').open"))
            self.assertTrue(page.visible('#publication-publish'))
            self.assertTrue(page.visible('#project-publication-save'))
            self.assertTrue(page.visible('#publication-graph-preview'))
            self.assertFalse(page.visible('#cms-generate-button'))
            page.click('#publication-publish')
            page.wait_js("document.querySelector('#publication-publish-state').textContent==='Publikováno'",'single confirmed publication')
            self.assertEqual(len(page.evaluate('window.publicationConfirmations')),1)
            self.assertTrue(self.service.status(self.pid)['releases'][0]['approved'])
            self.assertEqual(sum(call[0]=='deploy' for call in self.transport.calls),1)
            self.assertIn('ONE ACTION SAVED DRAFT',self.pages.preview(self.pid,self.sid,hostname='another.example')['html'])
            self.assertEqual(page.exceptions,[])

    def test_save_reload_and_preview_preserve_domain_page_and_tab(self):
        candidate,_=self.page()
        with BrowserPage(node=self.node) as page:
            page.server.publication_cms=self.cms;page.wait_idle();page.evaluate('openRegisteredProject('+json.dumps(self.pid)+')');page.wait_idle();page.click('#presentations-tab');page.wait_idle();page.click('#sidebar-websites-open')
            page.wait_js('Boolean(publicationContext?.pageData)','publication data')
            page.click('[data-hostname="another.example"]');page.click('[data-publication-view="lists"]')
            page.click('#publication-list-add');page.fill('[aria-label="Nadpis seznamu"]','Keep my selection');page.click('#project-publication-save')
            page.wait_js("!publicationContext.pageDirty && publicationContext.pageData.pages.some(p=>p.collections?.some(c=>c.title==='Keep my selection'))",'save without navigation')
            self.assertEqual(page.evaluate('publicationContext.selectedHost'),'another.example')
            self.assertEqual(page.evaluate('publicationContext.editPage.id'),candidate['page_id'])
            self.assertEqual(page.evaluate('publicationContext.currentView'),'lists')
            page.click('#project-publication-reload');page.wait_js("publicationContext?.pageData && publicationContext.selectedHost==='another.example'",'reload same domain')
            self.assertEqual(page.evaluate('publicationContext.currentView'),'lists')
            page.click('#publication-graph-preview');page.wait_js("publicationContext.graphPreview?.hostname==='another.example'",'preview same domain')
            self.assertEqual(page.evaluate('publicationContext.selectedHost'),'another.example')
            self.assertEqual(page.evaluate('publicationContext.currentView'),'preview')
            self.assertEqual(page.exceptions,[])
