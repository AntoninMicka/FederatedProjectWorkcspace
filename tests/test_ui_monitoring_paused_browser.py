# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""A source stopped by an unknown intake must not look like a running one."""
import json
import unittest

from tests.browser_harness import BrowserPage
from tests import test_monitoring_blocks as fixture


class PausedIntakeBrowserTests(unittest.TestCase):
    def test_source_shows_pause_reason_and_releases_it_directly(self):
        b = fixture.BlockTests('test_shared_blocks_usage_and_atomic_validation'); b.setUp(); self.addCleanup(b.doCleanups)
        b.activate()
        def crash(url, **kwargs): raise TimeoutError('interrupted')
        b.service.fetcher = crash; b.service.tick(b.f.project)
        source = json.dumps(b.specs[0]['id'])
        with BrowserPage(node=b.f.node) as page:
            page.server.monitoring = b.monitoring; b.monitoring._composable_runtime = b.service
            page.wait_idle(); page.evaluate('openRegisteredProject(' + json.dumps(b.f.project) + ')'); page.wait_idle()
            page.evaluate('monitoringOpen()'); page.wait_js('Boolean(blockCatalog?.blocks?.length)', 'monitoring catalog')
            page.evaluate(f"blockTab='source';blockSelectedId={source};renderMonitoringBlocks()")
            text = "document.querySelector('#monitoring-block-content').textContent"
            shown = page.evaluate(text)
            self.assertIn('sběr stojí', shown); self.assertIn('skončila s neznámým výsledkem', shown)
            self.assertNotIn('sběr zapnutý', shown)
            page.dialog_answers = [True]
            page.evaluate("[...document.querySelectorAll('#monitoring-block-content button')]"
                          ".find(b=>b.textContent==='Uzavřít neznámý příjem a povolit další kontrolu').click()")
            page.wait_js(f"!blockCatalog.blocks.find(b=>b.id==={source}).runtime.paused", 'released intake')
            self.assertIn('sběr zapnutý', page.evaluate(text))


if __name__ == '__main__':
    unittest.main()
