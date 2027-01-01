# SPDX-FileCopyrightText: 2027 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Network event ordering during browser navigation."""
import unittest

from tests.browser_harness import BrowserPage


class NavigationTests(unittest.TestCase):
    def test_reload_retires_only_requests_from_the_replaced_document(self):
        page = BrowserPage()

        def event(method, **params):
            page._event({'method': method, 'params': params})

        event('Page.frameNavigated', frame={'loaderId': 'old'})
        event('Network.requestWillBeSent', requestId='telemetry', loaderId='old')
        event('Network.requestWillBeSent', requestId='worker', loaderId='')
        event('Network.requestWillBeSent', requestId='document', loaderId='new')
        event('Page.frameNavigated', frame={'loaderId': 'child', 'parentId': 'main'})
        event('Page.frameNavigated', frame={'loaderId': 'old'})
        self.assertEqual(set(page.inflight), {'telemetry', 'worker', 'document'})

        event('Page.frameNavigated', frame={'loaderId': 'new'})
        self.assertEqual(set(page.inflight), {'worker', 'document'})
        event('Network.loadingFailed', requestId='telemetry')
        event('Network.loadingFinished', requestId='document')
        self.assertEqual(set(page.inflight), {'worker'})
        event('Network.loadingFailed', requestId='worker')
        self.assertFalse(page.inflight)
