# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
import unittest
from tests.browser_harness import BrowserPage,require_browser
from tests import test_publication_bulk as fixtures


@require_browser
class PublicationBulkBrowserTests(unittest.TestCase):
    def fixture(self):
        fixture=fixtures.PublicationBulkTests();fixture.setUp();self.addCleanup(fixture.doCleanups);return fixture

    def open(self,page,fixture):
        page.server.publication_cms=fixture.f.cms;page.wait_idle()
        page.evaluate('openRegisteredProject('+json.dumps(fixture.f.pid)+')');page.wait_idle();page.click('#presentations-tab');page.wait_idle();page.click('#sidebar-websites-open')
        page.wait_js('Boolean(publicationContext?.site)','site loaded')
        page.click('[data-publication-view="bulk"]');page.wait_js("Boolean(document.querySelector('#publication-bulk-domains input'))",'bulk selection')

    def test_native_bulk_check_cancel_and_one_confirmed_update(self):
        f=self.fixture();f.edit()
        with BrowserPage(node=f.f.node) as page:
            self.open(page,f)
            self.assertLess(page.evaluate("document.querySelector('#publication-bulk-domains input').getBoundingClientRect().width"),40)
            head=f.f.head();page.click('#publication-bulk-check')
            page.wait_js("document.querySelector('#publication-bulk-message').textContent.includes('Obsah porovnán')",'read-only comparison')
            self.assertEqual(f.f.head(),head)
            self.assertIn('K aktualizaci',page.text('#publication-bulk-domains'))
            page.click('#publication-bulk-changed')
            selected=page.evaluate('bulkSelected()');self.assertEqual(selected,sorted([f.page['hostname'],'content.example.cz']))
            page.dialog_answers=[False];page.click('#publication-bulk-update')
            page.wait_js("document.querySelector('#publication-bulk-message').textContent.includes('zrušena')",'cancel before deployment')
            self.assertFalse(any(c[0]=='deploy' for c in f.f.transport.calls))
            page.dialog_answers=[True];before=len(page.dialogs);page.click('#publication-bulk-update')
            page.wait_js("document.querySelector('#publication-bulk-message').textContent.includes('aktualizace dokončena')",'one combined release')
            self.assertEqual(len(page.dialogs)-before,1)
            self.assertEqual(sum(c[0]=='deploy' for c in f.f.transport.calls),1)
            page.click('#publication-bulk-check');page.wait_js("document.querySelector('#publication-bulk-message').textContent.includes('Obsah porovnán')",'updated comparison')
            self.assertNotIn('K aktualizaci',page.text('#publication-bulk-domains'))
            self.assertEqual(page.exceptions,[])

    def test_unknown_update_is_only_observed_after_reopen_not_redispatched(self):
        f=self.fixture();f.f.transport.fail=True
        with BrowserPage(node=f.f.node) as page:
            self.open(page,f);page.dialog_answers=[True];page.click('#publication-bulk-update')
            page.wait_js("!document.querySelector('#publication-bulk-resume').hidden",'unknown operation control')
            count=sum(c[0]=='deploy' for c in f.f.transport.calls);self.assertEqual(count,1)
            # Observation of an already-dispatched release is independent of
            # whether the current draft renderer can be used for a new build.
            f.f.cms.reviewed_sources.write_text('{}')
            page.click('#publication-bulk-resume')
            page.wait_js("document.querySelector('#publication-bulk-message').textContent.includes('ověřena')",'reconciliation observed original result')
            self.assertEqual(sum(c[0]=='deploy' for c in f.f.transport.calls),count)
            page.evaluate('publicationReset()')
            self.assertEqual(page.text('#publication-bulk-domains'),'')

    def test_check_keeps_write_revision_but_publish_refreshes_clean_editor(self):
        f=self.fixture()
        with BrowserPage(node=f.f.node) as page:
            self.open(page,f);page.wait_idle();original=page.evaluate('publicationContext.head')
            f.edit();current=f.f.head();self.assertNotEqual(original,current)
            page.evaluate('bulkLoad()')
            self.assertEqual(page.evaluate('publicationContext.head'),original)
            page.click('#publication-bulk-check')
            page.wait_js("document.querySelector('#publication-bulk-message').textContent.includes('Obsah porovnán')",'check current draft')
            self.assertEqual(page.evaluate('publicationContext.head'),original)
            page.click('#publication-bulk-none')
            page.evaluate("document.querySelector('#publication-bulk-domains input[value="+json.dumps(f.page['hostname'])+"]').click()")
            page.dialog_answers=[False]
            page.click('#publication-bulk-update')
            page.wait_js("document.querySelector('#publication-bulk-message').textContent.includes('zrušena')",'fresh editor prepares exact selected hosts')
            self.assertEqual(page.evaluate('publicationContext.head'),f.f.head())
            self.assertEqual(page.evaluate('bulkSelected()'),[f.page['hostname']])
            self.assertFalse(page.evaluate('publicationPanel.inert'))
            self.assertEqual(page.evaluate('publicationContext.pageData.pages.find(p=>p.id==='+json.dumps(f.page['page_id'])+').markdown'),'Updated bulk content')
            self.assertFalse(any(c[0]=='deploy' for c in f.f.transport.calls))

    def test_stale_dirty_editor_is_preserved_without_build_or_deployment(self):
        f=self.fixture()
        with BrowserPage(node=f.f.node) as page:
            self.open(page,f);original=page.evaluate('publicationContext.head')
            page.evaluate("(()=>{const e=document.querySelector('#project-publication-title');e.value='Unsaved local title';e.dispatchEvent(new Event('input',{bubbles:true}))})()")
            f.edit();current=f.f.head();page.click('#publication-bulk-update')
            page.wait_js("document.querySelector('#publication-bulk-message').textContent.includes('neuložené změny')",'actual dirty conflict')
            self.assertEqual(page.evaluate('publicationContext.head'),original)
            self.assertEqual(page.evaluate("document.querySelector('#project-publication-title').value"),'Unsaved local title')
            self.assertEqual(f.f.head(),current);self.assertFalse(page.dialogs)
            self.assertFalse(page.evaluate('publicationPanel.inert'))
            self.assertFalse(any(c[0]=='deploy' for c in f.f.transport.calls))

    def test_single_publication_refreshes_clean_editor_before_preparing(self):
        f=self.fixture()
        with BrowserPage(node=f.f.node) as page:
            self.open(page,f);original=page.evaluate('publicationContext.head')
            page.evaluate('publicationOpenHost('+json.dumps(f.page['hostname'])+')');page.wait_idle()
            f.edit();page.dialog_answers=[False];page.click('#publication-publish')
            page.wait_js("document.querySelector('#publication-publish-state').textContent==='Publikování zrušeno'&&!publicationContext.publishBusy",'single-host refresh and preview')
            self.assertNotEqual(page.evaluate('publicationContext.head'),original)
            self.assertEqual(page.evaluate('publicationContext.head'),f.f.head())
            self.assertEqual(page.evaluate('publicationContext.selectedHost'),f.page['hostname'])
            self.assertFalse(page.evaluate('publicationPanel.inert'))
            self.assertEqual(page.evaluate('publicationContext.pageData.pages.find(p=>p.id==='+json.dumps(f.page['page_id'])+').markdown'),'Updated bulk content')
            self.assertFalse(any(c[0]=='deploy' for c in f.f.transport.calls))
