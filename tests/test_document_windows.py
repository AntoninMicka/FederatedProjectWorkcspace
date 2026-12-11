# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
import unittest
from uuid import uuid4

from spikes.desktop import document_window_url, request_policy
from tests.ui_flow_case import UiFlowCase, require_browser


class DocumentWindowPolicyTests(unittest.TestCase):
    def test_only_local_document_windows_are_allowed(self):
        origin = 'http://127.0.0.1:1234'
        self.assertTrue(document_window_url(origin + '/#document?project=one', origin))
        self.assertEqual(request_policy(origin + '/#document?project=one', '', 'GET', origin), 'allow')
        self.assertEqual(request_policy(origin + '/#document?project=one', origin, 'POST', origin), 'block')
        for url in ['https://example.com/#document?', origin + '/v1/projects#document?',
                    origin + '/?token=secret#document?', origin + '/#install-ide-bridge?nonce=x',
                    'http://user@127.0.0.1:1234/#document?']:
            self.assertFalse(document_window_url(url, origin), url)


@require_browser
class DocumentPaneBrowserTests(UiFlowCase):
    def test_desktop_panes_and_window_project_selection(self):
        self.panes_flow(web=False)

    def test_web_panes_and_window_project_selection(self):
        self.panes_flow(web=True)

    def panes_flow(self, *, web):
        from spikes.artifacts import Artifacts
        from spikes.projects import Projects
        from spikes.project_creation import ProjectCreation
        from pathlib import Path
        artifacts = Artifacts(self.node)
        ids = [str(uuid4()), str(uuid4())]
        for identifier, title, body in zip(ids, ['První', 'Druhý'], ['LEVÝ TEXT', 'PRAVÝ TEXT']):
            artifacts.save(dict(project_id=self.project_id, artifact_id=identifier, new=True,
                base_head=Projects(self.node).repository(self.project_id).head(), title=title, body=body), str(uuid4()))
        second = ProjectCreation(self.node).create('Jiný projekt',
            str(Path(self.node).parent / 'other'), str(uuid4()))['id']
        from tests.browser_harness import BrowserPage
        page = self.stack.enter_context(BrowserPage(node=self.node, web=web))
        page.wait_idle()
        if web:
            page.fill('#access-key', page.access_key)
            page.evaluate("document.querySelector('#login-form').requestSubmit()")
            page.wait_js("document.body.classList.contains('authenticated')")
            page.wait_idle()
        page.evaluate('openRegisteredProject(' + json.dumps(self.project_id) + ')')
        page.wait_js('activeProject?.id===' + json.dumps(self.project_id))
        page.wait_idle()
        page.evaluate('openPreview(' + json.dumps(ids[0]) + ')')
        page.wait_js("document.querySelector('#preview-content').textContent.includes('LEVÝ TEXT')")
        page.evaluate('openSecondaryDocument(' + json.dumps(ids[1]) + ')')
        page.wait_js("document.querySelector('#document-secondary-content').textContent.includes('PRAVÝ TEXT')")
        self.assertIn('LEVÝ TEXT', page.text('#preview-content'))
        page.evaluate("window.open=(url,target,features)=>{window.testDocumentUrl=url;window.testWindowFeatures=features;return null;}")
        page.click('#document-new-window')
        self.assertIn('artifact=' + ids[0], page.evaluate('window.testDocumentUrl'))
        self.assertIn('noopener', page.evaluate('window.testWindowFeatures'))
        page.evaluate('location.hash=new URL(window.testDocumentUrl).hash;restoreDocumentWindow()')
        page.wait_idle()
        page.evaluate('openRegisteredProject(' + json.dumps(second) + ')')
        page.wait_js('activeProject?.id===' + json.dumps(second))
        self.assertTrue(page.evaluate("document.querySelector('#document-secondary').hidden"))
        self.assertEqual('Jiný projekt', page.text('#project-title'))
