# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
from uuid import uuid4
from spikes.artifacts import Artifacts
from tests.ui_flow_case import UiFlowCase, require_browser


@require_browser
class ProjectSearchBrowserTests(UiFlowCase):
    def test_search_highlight_open_empty_and_preserve_draft(self):
        artifacts = Artifacts(self.node); id_ = str(uuid4())
        artifacts.save(dict(project_id=self.project_id, artifact_id=id_,
            base_head=artifacts.workspace(self.project_id).git.head(), title='Podklad mostu',
            body='První řádek\nNosnost mostu je dvanáct tun.\n', new=True), str(uuid4()))
        page = self.start(configure_search=False, configure_ollama=False)
        page.evaluate(f'openRegisteredProject({json.dumps(self.project_id)})')
        page.wait_js('activeProject?.id', 'project open'); page.wait_idle()
        page.evaluate(f"openArtifactEditor(currentArtifacts.find(item=>item.id==={json.dumps(id_)}))")
        page.wait_js("!document.querySelector('#artifact-editor-view').hidden", 'document editor')
        page.fill('#artifact-editor-form [name=body]', 'Rozepsaný neuložený dokument')
        page.evaluate("document.querySelector('#chat-draft').value='Rozpracované zadání'")
        page.evaluate('openProjectSearch()')
        page.fill('#project-search-query', 'DVANÁCT')
        page.fill('#project-search-field', 'body')
        page.click('#project-search-submit')
        page.wait_js("document.querySelectorAll('#project-search-results li').length===1", 'search result')
        self.assertEqual(page.evaluate("document.querySelector('#project-search-results mark').textContent"), 'dvanáct')
        page.click('#project-search-results button')
        page.wait_js("!document.querySelector('#project-search-source').hidden", 'exact source')
        self.assertEqual(page.evaluate("document.querySelector('#project-search-source-text mark').textContent"), 'dvanáct')
        self.assertIn('dvanáct', page.evaluate("document.querySelector('#project-search-source-text').textContent"))
        page.fill('#project-search-query', 'nenalezitelný výraz')
        page.click('#project-search-submit')
        page.wait_js("document.querySelector('#project-search-status').textContent.includes('Žádná shoda')", 'empty search')
        page.click('#project-search-close')
        self.assertEqual(page.evaluate("document.querySelector('#chat-draft').value"), 'Rozpracované zadání')
        self.assertFalse(page.evaluate("document.querySelector('#project-search-dialog').open"))
        self.assertEqual(page.evaluate("document.querySelector('#artifact-editor-form [name=body]').value"), 'Rozepsaný neuložený dokument')

    def test_pagination_keeps_original_query_and_filters(self):
        artifacts = Artifacts(self.node); ws = artifacts.workspace(self.project_id)
        for number in range(21):
            artifacts.save(dict(project_id=self.project_id, artifact_id=str(uuid4()), base_head=ws.git.head(),
                title=f'Needle {number:02}', body='Obsah', new=True), str(uuid4()))
        page = self.start(configure_search=False, configure_ollama=False)
        page.evaluate(f'openRegisteredProject({json.dumps(self.project_id)})'); page.wait_idle()
        page.evaluate('openProjectSearch()'); page.fill('#project-search-query', 'needle')
        page.click('#project-search-submit')
        page.wait_js("document.querySelectorAll('#project-search-results li').length===20", 'first page')
        page.fill('#project-search-query', 'edited pending query')
        page.click('#project-search-next')
        page.wait_js("document.querySelectorAll('#project-search-results li').length===1", 'second page')
        self.assertIn('Needle 20', page.text('#project-search-results'))
        page.click('#project-search-previous')
        page.wait_js("document.querySelectorAll('#project-search-results li').length===20", 'previous page')
        self.assertIn('Needle 00', page.text('#project-search-results'))
        self.assertEqual(page.exceptions, [])

    def test_web_login_search_and_open(self):
        from tests.browser_harness import BrowserPage
        artifacts = Artifacts(self.node)
        artifacts.save(dict(project_id=self.project_id, artifact_id=str(uuid4()),
            base_head=artifacts.workspace(self.project_id).git.head(), title='Webový podklad',
            body='Česká nalezená pasáž', new=True), str(uuid4()))
        page = self.stack.enter_context(BrowserPage(node=self.node, web=True))
        page.wait_idle(); page.fill('#access-key', page.access_key)
        page.evaluate("document.querySelector('#login-form').requestSubmit()")
        page.wait_js("document.body.classList.contains('authenticated')", 'authenticated web'); page.wait_idle()
        page.evaluate(f'openRegisteredProject({json.dumps(self.project_id)})'); page.wait_idle()
        page.evaluate('openProjectSearch()'); page.fill('#project-search-query', 'nalezená')
        page.click('#project-search-submit')
        page.wait_js("document.querySelectorAll('#project-search-results li').length===1", 'web search')
        page.click('#project-search-results button')
        page.wait_js("!document.querySelector('#project-search-source').hidden", 'web source')
        self.assertEqual(page.evaluate("document.querySelector('#project-search-source-text mark').textContent"), 'nalezená')
        self.assertEqual(page.exceptions, [])
