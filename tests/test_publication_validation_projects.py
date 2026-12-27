# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import io
from pathlib import Path
import unittest
import zipfile
from spikes.publication_background import check_assets, CONCEPT_HALL_SHA256
from spikes.publication_release import digest
from spikes.publication_editorial import validate as editorial
from spikes.publication_idea_map import validate as idea_map
from tests.test_publication_halls import bundle
from tests.test_publication_studies_audit import editorial as fields


class ValidationProjectTests(unittest.TestCase):
    def test_static_concept_room_requires_reviewed_script_and_png(self):
        script=Path('tests/data/publication-concept-hall.js').read_bytes()
        self.assertEqual(digest(script),CONCEPT_HALL_SHA256)
        with zipfile.ZipFile(io.BytesIO(bundle())) as z:png=z.read('laboratore/audio/hala-bg/hala.png')
        assets={'hala-bg.js':script,'hala.png':png}
        self.assertTrue(check_assets(assets)['concept'])
        for bad in (dict(assets,**{'hala-bg.js':script+b'alert(1)'}),dict(assets,**{'hala.png':b'not png'}),dict(assets,**{'unexpected.gif':b'x'})):
            with self.assertRaises(ValueError):check_assets(bad)

    def test_market_validation_is_distinct_from_technical_proof(self):
        editorial(fields(idea_state='market-validation',verified=None))
        value=dict(nodes=[dict(id='validation',title='Marketingový průzkum',idea_state='market-validation',page_slug=None)],edges=[])
        idea_map(value)
        value['nodes'][0]['idea_state']='unconfirmed-product'
        with self.assertRaises(ValueError):idea_map(value)
