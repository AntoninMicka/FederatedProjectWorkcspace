# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Late reads must never replace a newer publication write revision."""
import json
import unittest
from tests.browser_harness import BrowserPage,require_browser
from tests import test_publication_bulk as fixtures


@require_browser
class PublicationRevisionBrowserTests(unittest.TestCase):
    def test_delayed_library_and_page_reads_cannot_roll_back_a_prepared_revision(self):
        fixture=fixtures.PublicationBulkTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        with BrowserPage(node=fixture.f.node) as page:
            page.server.publication_cms=fixture.f.cms;page.wait_idle()
            page.evaluate('openRegisteredProject('+json.dumps(fixture.f.pid)+')');page.wait_idle();page.click('#presentations-tab');page.wait_idle();page.click('#sidebar-websites-open');page.wait_idle()
            page.evaluate('window.revisionOriginalRequest=publicationRequest')
            for action,load in [('shared/list','sharedLoad()'),('pages/list','publicationLoadPages()')]:
                with self.subTest(action=action):
                    page.wait_idle();before=page.evaluate('publicationContext.head')
                    page.evaluate("(()=>{window.revisionRelease=null;window.revisionDone=false;window.revisionHeld=false;window.publicationRequest=async(action,body)=>{const data=await revisionOriginalRequest(action,body);if(action==="+json.dumps(action)+"&&!revisionHeld){revisionHeld=true;return new Promise(resolve=>{revisionRelease=()=>resolve(data);});}return data;};void "+load+".then(()=>{revisionDone=true;});})()")
                    page.wait_js('Boolean(revisionRelease)','late read captured')
                    page.dialog_answers=[False];page.click('#publication-publish')
                    page.wait_js("document.querySelector('#publication-publish-state').textContent==='Publikování zrušeno'&&!publicationContext.publishBusy&&publicationContext.head!=="+json.dumps(before),'new revision prepared')
                    prepared=page.evaluate('publicationContext.head');self.assertNotEqual(before,prepared)
                    page.evaluate('revisionRelease()');page.wait_js('revisionDone','delayed read returned')
                    self.assertEqual(page.evaluate('publicationContext.head'),prepared)
                    self.assertEqual(page.evaluate('activeProject.head'),prepared)
                    page.evaluate('window.publicationRequest=revisionOriginalRequest')
            self.assertFalse(any(c[0]=='deploy' for c in fixture.f.transport.calls))
