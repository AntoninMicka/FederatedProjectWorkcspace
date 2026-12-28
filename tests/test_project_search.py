# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import tempfile
import shutil
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

from spikes.artifacts import Artifacts
from spikes.metadata import ValidationError
from spikes.project_creation import ProjectCreation
from spikes.project_search import ProjectSearch, SearchBudgetExceeded, extract, match, normalized
from spikes.storage import StaleIndex


class ProjectSearchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.base = Path(temp.name); self.node = self.base / 'node.json'
        self.creator = ProjectCreation(self.node)
        self.pid = self.creator.create('Search', self.base / 'project', str(uuid4()))['id']
        self.artifacts = Artifacts(self.node); self.ws = self.artifacts.workspace(self.pid)
        self.search = ProjectSearch(self.node)

    def save(self, title, body, id_=None):
        new = id_ is None; id_ = id_ or str(uuid4())
        self.artifacts.save(dict(project_id=self.pid, base_head=self.ws.git.head(), artifact_id=id_,
                                 title=title, body=body, new=new), str(uuid4()))
        return id_

    def test_body_unicode_location_and_unsaved_worktree(self):
        id_ = self.save('Doklad', 'První řádek\nPr\u030ci\u0301lis\u030c žluťoučký kůň.\n')
        result = self.search.search(self.pid, 'PŘÍLIŠ', filters={'fields': ['body']})
        row = result['results'][0]
        self.assertEqual(row['source']['artifact_id'], id_)
        self.assertEqual(row['privacy'], 'project')
        self.assertEqual(row['location']['line'], 2)
        self.assertEqual(row['location']['representation'], 'body')
        self.assertEqual(row['source']['commit_id'], self.ws.git.head())
        self.assertIn('Pr\u030ci\u0301lis\u030c', row['snippet'])
        opened = self.search.open_result(self.pid, row['proof'], row['field'], row['location'])
        self.assertIn('Pr\u030ci\u0301lis\u030c', opened['text'])
        self.assertEqual(opened['source'], row['source'])
        with self.assertRaises(ValidationError):
            self.search.open_result(str(uuid4()), row['proof'], row['field'], row['location'])
        # Uncommitted bytes cannot become search inputs.
        source = self.ws.git.root / row['source']['path']
        source.write_text('UNSAVED secret')
        self.assertEqual(self.search.search(self.pid, 'UNSAVED')['total'], 0)

    def test_casefold_expansion_offsets(self):
        found = match('Eine Straße', normalized('STRASSE')[0], 256)
        self.assertEqual((found['location']['start'], found['location']['end']), (5, 11))

    def test_pagination_filters_metadata_and_stale_cursor(self):
        self.save('B needle', 'one'); self.save('A needle', 'two')
        result = self.search.search(self.pid, 'needle', limit=1, filters={'kinds': ['document']})
        self.assertEqual(result['results'][0]['title'], 'A needle')
        second = self.search.search(self.pid, 'needle', limit=1, filters={'kinds': ['document']}, cursor=result['next_cursor'])
        self.assertEqual(second['results'][0]['title'], 'B needle')
        self.assertIsNone(second['next_cursor'])
        with self.assertRaises(StaleIndex):
            self.search.search(self.pid, 'other', limit=1, cursor=result['next_cursor'])
        self.save('C needle', 'three')
        with self.assertRaises(StaleIndex):
            self.search.search(self.pid, 'needle', limit=1, filters={'kinds': ['document']}, cursor=result['next_cursor'])
        self.assertEqual(self.search.search(self.pid, 'needle', filters={'kinds': ['source']})['total'], 0)
        self.assertEqual(self.search.search(self.pid, 'needle', filters={'fields': ['body']})['total'], 0)

    def test_head_drift_during_extraction_rejects_all_results(self):
        self.save('Needle', 'text')
        from spikes.project_search import extract as original
        changed = False
        def drift(*args):
            nonlocal changed
            if not changed:
                changed = True; self.save('New', 'text')
            return original(*args)
        with patch('spikes.project_search.extract', side_effect=drift):
            with self.assertRaises(StaleIndex):
                self.search.search(self.pid, 'needle')

    def test_many_documents_share_graph_validation_and_committed_reads_per_request(self):
        for i in range(8):
            self.save(f'Kamera {i}', 'kamera v podkladu')
        resolver = self.search.resolver
        original_scan = resolver.relations._scan
        elapsed = 0
        def slow_graph_scan():
            nonlocal elapsed
            elapsed += 6  # A whole-node scan is expensive even for a small project.
            return original_scan()
        with patch.object(resolver.relations, '_scan', side_effect=slow_graph_scan) as scans, \
                patch.object(resolver, '_snapshot', wraps=resolver._snapshot) as snapshots, \
                patch('spikes.project_search.time', SimpleNamespace(monotonic=lambda: elapsed)):
            result = self.search.search(self.pid, 'kamera')
            self.assertEqual(result['total'], 8)
            self.assertEqual(scans.call_count, 2)
            self.assertEqual(snapshots.call_count, 2)
            # A second request cannot inherit either authority or content cache.
            self.save('Nová kamera', 'kamera navíc')
            fresh = self.search.search(self.pid, 'kamera')
            self.assertEqual(fresh['total'], 9)
            self.assertEqual(scans.call_count, 4)
            self.assertEqual(snapshots.call_count, 4)
            row = fresh['results'][0]
            opened = self.search.open_result(self.pid, row['proof'], row['field'], row['location'])
            self.assertEqual(opened['source'], row['source'])
            self.assertEqual(scans.call_count, 6)
            self.assertEqual(snapshots.call_count, 6)

    def test_head_drift_while_opening_discards_batched_source(self):
        self.save('Kamera', 'kamera')
        row = self.search.search(self.pid, 'kamera')['results'][0]
        original_extract = extract
        def drift(*args):
            self.save('New', 'text')
            return original_extract(*args)
        with patch('spikes.project_search.extract', side_effect=drift):
            with self.assertRaises(ValueError):
                self.search.open_result(self.pid, row['proof'], row['field'], row['location'])

    def test_final_live_validation_counts_towards_time_budget(self):
        self.save('Kamera', 'kamera')
        resolver = self.search.resolver
        original_finish = resolver._finish
        elapsed = 0
        def slow_final_validation(context):
            nonlocal elapsed
            original_finish(context)
            elapsed += 31
        with patch.object(resolver, '_finish', side_effect=slow_final_validation), \
                patch('spikes.project_search.time', SimpleNamespace(monotonic=lambda: elapsed)):
            with self.assertRaises(SearchBudgetExceeded) as error:
                self.search.search(self.pid, 'kamera')
        self.assertEqual(error.exception.code, 'project_search_time_limit')

    def test_failed_search_does_not_keep_snapshot_or_authority(self):
        id_ = self.save('Kamera', 'původní kamera')
        with patch('spikes.project_search.extract', side_effect=RuntimeError('extraction interrupted')):
            with self.assertRaises(RuntimeError):
                self.search.search(self.pid, 'kamera')
        self.save('Kamera', 'nová kamera', id_)
        result = self.search.search(self.pid, 'nová kamera')
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['results'][0]['source']['commit_id'], self.ws.git.head())

    def test_missing_index_rebuild_and_restart(self):
        self.save('Needle', 'text')
        first = self.search.search(self.pid, 'needle')
        self.ws.index.path.unlink()
        second = ProjectSearch(self.node).search(self.pid, 'needle')
        self.assertEqual(first, second)
        self.assertEqual(second['index_status'], 'validated-snapshot')

    def test_validation(self):
        with self.assertRaises(ValidationError):
            self.search.open_result(self.pid, {}, [], {})
        for query in ('', ' ', 'x\0y', 'x' * 257):
            with self.assertRaises(ValidationError): self.search.search(self.pid, query)
        for options in ({'limit': True}, {'limit': 101}, {'filters': {'unknown': []}},
                        {'filters': {'fields': ['sql']}}, {'snippet_chars': 1}):
            with self.assertRaises(ValidationError): self.search.search(self.pid, 'text', **options)

    def test_extraction_coverage_and_no_script_content(self):
        source = {'path': 'artifacts/id/file.html'}
        text, coverage, kind = extract(b'<p>Hello</p><script>hidden</script>', source, {})
        self.assertEqual((text, coverage, kind), ('Hello', 'complete', 'extracted'))
        self.assertEqual(extract(b'image', {'path': 'x.png'}, {})[1], 'unsupported')
        self.assertEqual(extract(b'\xff', {'path': 'x.txt'}, {})[1], 'extraction-failed')
        self.assertEqual(extract(b'x' * (4 * 1024 * 1024 + 1), {'path': 'x.md'}, {})[1], 'limit-exceeded')
        self.assertEqual(extract(b'{broken', {'path': 'x.json'}, {})[:2], ('{broken', 'partial'))
        with patch('spikes.project_search.pdf_text', side_effect=ValueError):
            self.assertEqual(extract(b'%PDF-', {'path': 'x.pdf'}, {})[1], 'extraction-failed')
        with patch('spikes.project_search.pdf_text', return_value='PDF text'):
            self.assertEqual(extract(b'%PDF-', {'path': 'x.pdf'}, {})[:2], ('PDF text', 'partial'))


class SharedSearchTests(unittest.TestCase):
    def test_publication_receipt_loss_during_search_cannot_release_cached_output(self):
        from tests.test_project_relation_outputs import OutputResolverTests
        fixture = OutputResolverTests('runTest'); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        fixture.relation(fixture.a, fixture.b, 'depends_on')
        output = fixture.save(fixture.b, 'Publikovaná kamera')
        _, operation_id, _ = fixture.publish(fixture.b, output)
        ws = fixture.artifacts.workspace(fixture.b)
        head = ws.git.head()
        original_extract = extract
        removed = False
        def lose_receipt(*args):
            nonlocal removed
            if not removed:
                removed = True
                with ws.journal.lock(), ws.journal.connect() as db:
                    db.execute('DELETE FROM operations WHERE id=?', (operation_id,))
            return original_extract(*args)
        with patch('spikes.project_search.extract', side_effect=lose_receipt):
            with self.assertRaises(ValueError):
                ProjectSearch(fixture.node).search(fixture.a, 'kamera')
        self.assertTrue(removed)
        self.assertEqual(ws.git.head(), head)

    def test_explicit_pin_and_revocation(self):
        from tests.test_cross_references import ReferenceTests
        from spikes.reporting_schema import digest, encoded
        fixture = ReferenceTests('runTest'); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        service = ProjectSearch(fixture.node)
        result = service.search(fixture.target, 'původní', filters={'fields': ['body']})
        self.assertEqual(result['total'], 1)
        row = result['results'][0]
        self.assertEqual(row['source'], fixture.pin)
        self.assertEqual(row['proof']['reference_id'], fixture.reference_id)
        fixture.change_source(body='New content without the old word')
        pinned = service.search(fixture.target, 'původní', filters={'fields': ['body']})
        self.assertEqual(pinned['total'], 1)
        opened = service.open_result(fixture.target, row['proof'], row['field'], row['location'])
        self.assertTrue(opened['newer'])
        self.assertIn('původní', opened['text'])
        preview = fixture.service.revoke_preview(fixture.source, fixture.share_id)
        fixture.service.revoke(preview, str(uuid4()), digest(encoded(preview)), confirm=True)
        revoked = service.search(fixture.target, 'původní', filters={'fields': ['body']})
        self.assertEqual(revoked['total'], 0)
        with self.assertRaises(ValueError):
            service.open_result(fixture.target, row['proof'], row['field'], row['location'])
        self.assertNotIn(fixture.source_id, str(revoked))

    def test_derived_direction_and_denied_recipient(self):
        from tests.test_project_relations import RelationLifecycleTests
        from spikes.administration import AccessDenied
        fixture = RelationLifecycleTests('runTest'); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        ws = fixture.artifacts.workspace(fixture.b)
        artifact = str(uuid4())
        fixture.artifacts.save(dict(project_id=fixture.b, base_head=ws.git.head(), artifact_id=artifact,
            title='Child', body='unique inherited needle', new=True), str(uuid4()))
        fixture.active()
        search = ProjectSearch(fixture.node)
        rows = search.search(fixture.a, 'unique inherited needle')['results']
        self.assertEqual(rows[0]['source']['artifact_id'], artifact)
        self.assertEqual(rows[0]['source']['project_id'], fixture.b)
        self.assertTrue(rows[0]['proof']['authorization']['path'])
        with self.assertRaises(AccessDenied):
            ProjectSearch(fixture.node, allowed_projects=[fixture.b]).search(fixture.a, 'needle')

    def test_local_only_is_absent_outside_node(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        base = Path(temp.name); node = base / 'node.json'
        creator = ProjectCreation(node); pid = creator.create('Private', base / 'project', str(uuid4()))['id']
        artifacts = Artifacts(node); ws = artifacts.workspace(pid)
        artifacts.save(dict(project_id=pid, base_head=ws.git.head(), artifact_id=str(uuid4()),
                            title='Hidden needle', body='private needle', new=True), str(uuid4()), privacy='local-only')
        service = ProjectSearch(node)
        self.assertEqual(service.search(pid, 'needle')['total'], 1)
        external = service.search(pid, 'needle', boundary='external-provider')
        self.assertEqual(external['total'], 0)
        self.assertNotIn('Hidden', str(external))

    @unittest.skipUnless(shutil.which('pdftotext'), 'Poppler is not installed')
    def test_real_pdf_text(self):
        from tests.test_artifact_preview import pdf_bytes
        self.assertEqual(extract(pdf_bytes(), {'path': 'scan.pdf'}, {})[1], 'extraction-failed')
        stream = b'BT /F1 12 Tf 10 60 Td (Searchable PDF needle) Tj ET'
        objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
                   b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
                   b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 100] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>',
                   b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream',
                   b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
        raw = b'%PDF-1.4\n'; offsets = []
        for number, obj in enumerate(objects, 1):
            offsets.append(len(raw)); raw += str(number).encode() + b' 0 obj\n' + obj + b'\nendobj\n'
        xref = len(raw)
        raw += b'xref\n0 6\n0000000000 65535 f \n'
        raw += b''.join(f'{offset:010} 00000 n \n'.encode() for offset in offsets)
        raw += f'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
        text, status, representation = extract(raw, {'path': 'x.pdf'}, {})
        self.assertEqual(status, 'partial')
        self.assertEqual(representation, 'extracted')
        self.assertIn('Searchable PDF needle', text)
