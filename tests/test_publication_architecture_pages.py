# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import tempfile
from pathlib import Path
import unittest
from spikes.publication_editorial import render,revision,validate,image_links
from tests.test_publication_studies_audit import editorial


class ArchitecturePageTests(unittest.TestCase):
    def test_fragment_references_are_bounded_and_do_not_rewrite_attributes(self):
        html='<title>[Title](#editorial-image-1)</title><main><p title="[Attribute](#editorial-image-1)">[&lt;safe&gt;](#editorial-image-1) [Missing](#editorial-image-2)</p></main>'
        value=image_links(html,1)
        self.assertIn('<a href="#editorial-image-1">&lt;safe&gt;</a>',value)
        self.assertIn('title="[Attribute](#editorial-image-1)"',value)
        self.assertIn('<title>[Title](#editorial-image-1)</title>',value)
        self.assertIn('[Missing](#editorial-image-2)',value)

    def test_expansion_setting_is_optional_and_strict(self):
        validate(editorial());validate(dict(editorial(),expand_images=True))
        for value in (1,'yes',None,[]):
            with self.assertRaises(ValueError):validate(dict(editorial(),expand_images=value))

    def test_zoom_uses_pinned_image_and_no_script_in_both_modes(self):
        for preview in (False,True):
            with self.subTest(preview=preview),tempfile.TemporaryDirectory() as t:
                root=Path(t);host=root/'bridge.example';host.mkdir();path=host/'index.html';path.write_text('<html><head><title>Bridge</title></head><body class="shared-layout"><main><h1>Bridge</h1><p class="status">Concept</p><figure><img src="assets/frozen.png" alt="Diagram"><figcaption>Not to scale</figcaption></figure></main></body></html>')
                image=dict(src='https://bridge.example/assets/frozen.png',alt='Diagram <safe>',width=1800,height=900)
                page=dict(slug='bridge',hostname='bridge.example',path='/',title='Bridge',description='Concept only',status='Concept',editorial=dict(editorial(),expand_images=True),hero=image,images=[image])
                snapshot=dict(shared_content=dict(editorial_pages=[page],editorial_runtime_revision=revision()));render(root,snapshot,preview=preview);html=path.read_text()
                self.assertIn('<details class="editorial-image-zoom">',html);self.assertIn('tabindex="0" role="region"',html);self.assertIn('width="1800" height="900"',html);self.assertIn('Diagram &lt;safe&gt;',html);self.assertEqual(html.count('src="assets/frozen.png"'),2);self.assertNotIn('<script',html)
                self.assertEqual('Redakční stav:' in html,preview)
