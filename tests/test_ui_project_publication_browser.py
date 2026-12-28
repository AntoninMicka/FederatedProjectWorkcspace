# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

from spikes.project_creation import ProjectCreation
from spikes.publication_cms import PublicationCms
from tests.browser_harness import BrowserPage, require_browser
from tests.test_publication_cms import cms_module, FakeCloudflare


@require_browser
class ProjectPublicationBrowserTests(unittest.TestCase):
    def run_flow(self,web):
        with tempfile.TemporaryDirectory(prefix='publication browser ') as temp:
            base=Path(temp);node=base/'node.json'
            pid=ProjectCreation(node).create('Publication UI',str(base/'project'),str(uuid4()))['id']
            module,reviewed,config=cms_module(base)
            with BrowserPage(node=node,web=web) as page:
                cms=PublicationCms(page.server.chat_service.state_dir,reviewed_sources=reviewed,module_roots=(base,))
                page.server.publication_cms=cms
                transport=FakeCloudflare();cms.deployment.transport=transport
                cms.configure(dict(module_id='cz.proofofidea.publication-experiment-registry',enabled=True))
                page.wait_idle()
                if web:
                    page.fill('#access-key',page.access_key);page.evaluate("document.querySelector('#login-form').requestSubmit()")
                    page.wait_js("document.body.classList.contains('authenticated')",'login');page.wait_idle()
                self.assertEqual(page.exceptions,[])
                self.assertFalse(page.evaluate("document.querySelector('#settings-cms-panel').contains(document.querySelector('#cms-editor'))"))
                self.assertTrue(page.evaluate("document.querySelector('#outputs-overview-panel').contains(document.querySelector('#cms-editor'))"))
                page.evaluate('openRegisteredProject('+json.dumps(pid)+')');page.wait_idle()
                page.click('#presentations-tab');page.wait_idle()
                page.click('#sidebar-websites-open')
                page.wait_js("publicationContext?.status?.module_ready",'project publication module')
                page.click('#project-publication-new')
                page.fill('#project-publication-title','Project-owned websites')
                self.assertEqual(page.evaluate('cmsConfig.sites.length'),0)
                page.fill('#publication-domain-new-name','proofofidea.cz');page.click('#publication-domain-new')
                page.click('#project-publication-reference')
                self.assertEqual(page.evaluate("cmsConfig.sites.find(s=>s.hostname==='proofofidea.cz').presentation"),'proof-of-idea-original')
                page.fill('#cms-title','Project-owned profile')
                page.click('#cms-preview-button')
                page.wait_js("publicationContext?.preview?.input_digest",'exact project preview')
                self.assertEqual(page.evaluate("document.querySelector('#cms-preview-frame').getAttribute('sandbox')"),'')
                self.assertTrue(page.evaluate("document.querySelector('#project-publication-editor-slot').contains(document.querySelector('#cms-editor'))"))
                self.assertFalse(page.evaluate("document.querySelector('#project-publication-editor-slot').contains(document.querySelector('#cms-deployment-form'))"))
                page.click('#cms-confirm');page.click('#cms-generate-button')
                page.wait_js("document.querySelector('#project-publication-releases').options.length===1 && Boolean(publicationContext.reviewedReleaseId)",'exact project release preview')
                self.assertFalse(page.evaluate("publicationContext.releases[0].approved"))
                page.click('[data-publication-view="deploy"]')
                page.click('#project-publication-approve-confirm');page.click('#project-publication-approve')
                page.wait_js("publicationContext.releases[0].approved",'native public approval')
                self.assertFalse(cms.config_path.exists(),'Project generation must not become legacy node configuration')
                self.assertFalse(cms.deployment.binding_path.exists(),'Public approval is not provider configuration or deployment')
                cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='a'*32,worker_name='publication',api_token='x'*32))
                page.evaluate('window.confirm=()=>true')
                page.click('#project-publication-target');page.wait_idle()
                page.click('#project-publication-operational');page.wait_idle()
                page.click('#cms-deployment-preview-button')
                page.wait_js('Boolean(publicationContext.plan?.preview_sha256)','exact external plan')
                self.assertFalse(any(c[0]=='deploy' for c in transport.calls))
                page.click('#cms-deployment-confirm')
                page.wait_js("!document.querySelector('#cms-deployment-run').disabled",'explicit deployment confirmation')
                page.click('#cms-deployment-run');page.wait_idle()
                self.assertTrue(any(c[0]=='deploy' for c in transport.calls))
                requests=[r for r in page.api.requests if 'path' in r]
                self.assertTrue(any(r['path']=='/v1/project-publication/generate' for r in requests))
                self.assertFalse(any(r['path']=='/v1/publication-cms/generate' for r in requests))
                self.assertEqual(page.exceptions,[])
                original_site=page.evaluate('publicationContext.site.id')
                original_release=page.evaluate('publicationContext.reviewedReleaseId')
                page.click('#project-publication-new');page.fill('#project-publication-title','Second presentation')
                page.fill('#publication-domain-new-name','second.example');page.click('#publication-domain-new')
                page.click('#project-publication-save')
                page.wait_js("document.querySelector('#project-publication-select').options.length===2",'saved presentation selector')
                page.evaluate("document.querySelector('#project-publication-select').value="+json.dumps(original_site)+";document.querySelector('#project-publication-select').dispatchEvent(new Event('change'))")
                page.wait_js('publicationContext.reviewedReleaseId==='+json.dumps(original_release),'stored release after presentation switch')
                self.assertEqual(page.evaluate('publicationContext.site.title'),'Project-owned websites')
                other=ProjectCreation(node).create('Another project',str(base/'other'),str(uuid4()))['id']
                page.evaluate('openRegisteredProject('+json.dumps(other)+')');page.wait_idle()
                self.assertIsNone(page.evaluate('publicationContext'))
                self.assertTrue(page.evaluate("document.querySelector('#project-publication-panel').hidden"))

    def test_desktop_project_editor_preview_generation_and_public_approval(self):self.run_flow(False)
    def test_https_project_editor_preview_generation_and_public_approval(self):self.run_flow(True)
