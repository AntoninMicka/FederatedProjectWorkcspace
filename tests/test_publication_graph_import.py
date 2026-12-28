# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import base64,hashlib,unittest
from uuid import uuid4
from spikes.publication_graph_import import SiteGraphImport
from spikes.project_publication import now
from tests import test_publication_pages as fixtures
from tests.test_publication_cms import Crash
class GraphImportTests(unittest.TestCase):
    head=fixtures.PublicationPageTests.head
    save=fixtures.PublicationPageTests.save
    setUp=fixtures.PublicationPageTests.setUp
    def test_native_chunked_import_recovers_and_replays_without_duplicates(self):
        sources=[];created=now()
        for i in range(21):
            raw=('Original data '+str(i)).encode();sources.append(dict(artifact_id=str(uuid4()),filename=f'source-{i}.md',title=f'Source {i}',description='Provided data',tags=[],privacy='project',created_at=created,content=base64.b64encode(raw).decode(),sha256=hashlib.sha256(raw).hexdigest(),source_url=None,source_author=None,source_created_at=None,source_revision='provided'))
        page=dict(page_id=str(uuid4()),slug='data',hostname='data.example',title='Data graph',status='Draft',markdown='Content from data',images=[],related=[],disclosure='candidate',placement='page',source_artifact_id=sources[0]['artifact_id'])
        plan=dict(schema='fpw-site-graph-import-v1',project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),sources=sources,pages=[page]);operation=str(uuid4());seen=[]
        def checkpoint(stage):
            if stage=='site-graph-sources-imported' and not seen:seen.append(True);raise Crash()
        self.service.checkpoint=checkpoint
        with self.assertRaises(Crash):SiteGraphImport(self.service).apply(plan,operation)
        self.service.checkpoint=lambda stage:None
        result=SiteGraphImport(self.service).apply(plan,operation);head=self.head()
        self.assertEqual(SiteGraphImport(self.service).apply(plan,operation),result);self.assertEqual(self.head(),head)
        self.assertEqual(result['source_count'],21);self.assertFalse(result['deployment'])
        state=self.service._snapshot(self.pid);imported=[v for v in state[3].values() if v['kind']=='source'];self.assertEqual(len(imported),21)
        self.assertTrue(all(v['import']['importer']['name']=='workspace-native-import' for v in imported))
