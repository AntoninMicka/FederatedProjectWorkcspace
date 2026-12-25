# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
from pathlib import Path
import unittest
from uuid import uuid4

from spikes.metadata import ValidationError
from spikes.publication_migration import PublicationMigration
from tests import test_project_publication as project_fixtures
from tests.test_publication_cms import Crash


class PublicationMigrationTests(unittest.TestCase):
    setUp=project_fixtures.ProjectPublicationTests.setUp
    head=project_fixtures.ProjectPublicationTests.head
    save=project_fixtures.ProjectPublicationTests.save
    approve=project_fixtures.ProjectPublicationTests.approve

    def legacy(self):
        preview=self.cms.preview(dict(config=self.config,hostname='proofofidea.cz'))
        self.cms.generate(dict(operation_id=str(uuid4()),preview_sha256=preview['preview_sha256'],approved=True,config=self.config))
        self.cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='a'*32,worker_name='publication',api_token='x'*32))
        self.migration=PublicationMigration(self.service,reference_output=self.module/'dist/sites')
        self.new_sid=str(uuid4())
        preview=self.migration.preview(dict(project_id=self.pid,site_set_id=self.new_sid,expected_head=self.head()))
        self.request=dict(project_id=self.pid,site_set_id=self.new_sid,expected_head=self.head(),operation_id=str(uuid4()),
                          migration_sha256=preview['migration_sha256'],confirmed=True)
        return preview

    def cutover_request(self,receipt):
        release=next(r for r in self.service.status(self.pid)['releases'] if r['id']==receipt['release_artifact_id'])
        previous=self.sid;self.sid=self.new_sid
        self.approve(release);self.sid=previous
        scope=dict(project_id=self.pid,site_set_id=self.new_sid,migration_operation_id=self.request['operation_id'])
        preview=self.migration.cutover_preview(scope)
        return dict(scope,cutover_sha256=preview['cutover_sha256'],confirmed=True)

    def test_import_has_byte_parity_and_preserves_legacy_authority_and_permissions(self):
        preview=self.legacy();self.assertTrue(preview['plan']['byte_identical'])
        before=self.cms.config_path.read_bytes();mode=self.cms.config_path.stat().st_mode
        receipt=self.migration.import_config(self.request);head=self.head()
        self.assertEqual(self.migration.import_config(self.request),receipt);self.assertEqual(self.head(),head)
        self.assertIsNone(self.service._read_target())
        self.assertEqual(self.cms.config_path.read_bytes(),before);self.assertEqual(self.cms.config_path.stat().st_mode,mode)
        backup=Path(receipt['backup'])
        self.assertEqual((backup/'publication-sites.json').read_bytes(),before)
        self.assertEqual((backup/'publication-sites.json').stat().st_mode&0o777,mode&0o777)
        ws=self.service.artifacts.workspace(self.pid)
        self.assertNotIn(('x'*32).encode(),b''.join(ws.git.snapshot(ws.git.head()).values()))
        self.assertFalse(receipt['approved']);self.assertEqual(receipt['deployment'],'not-performed')

    def test_partial_import_replays_native_operations_without_duplicate_site_sets(self):
        self.legacy();fired=[]
        def checkpoint(stage):
            if stage=='migration-site-saved' and not fired:fired.append(True);raise Crash()
        self.service.checkpoint=checkpoint
        with self.assertRaises(Crash):self.migration.import_config(self.request)
        self.service.checkpoint=lambda stage:None
        receipt=self.migration.import_config(self.request)
        status=self.service.status(self.pid)
        self.assertEqual(sum(s['id']==self.new_sid for s in status['site_sets']),1)
        self.assertEqual(sum(r['id']==receipt['release_artifact_id'] for r in status['releases']),1)

    def test_source_change_after_preview_is_rejected_without_project_write(self):
        self.legacy();head=self.head()
        self.cms.config_path.write_text(json.dumps(dict(self.config,schema_version=2))+' ')
        with self.assertRaises(ValidationError):self.migration.import_config(self.request)
        self.assertEqual(self.head(),head)

    def test_unknown_legacy_operation_blocks_migration(self):
        self.legacy()
        with self.cms.deployment._database() as db:
            db.execute('INSERT INTO operations VALUES(?,?,?,?,NULL,NULL)',(str(uuid4()),'hash','{}','unknown'));db.commit()
        with self.assertRaises(ValidationError):self.migration.preview(dict(project_id=self.pid,site_set_id=self.new_sid,expected_head=self.head()))

    def test_cutover_requires_new_approval_and_never_deploys(self):
        self.legacy();receipt=self.migration.import_config(self.request)
        scope=dict(project_id=self.pid,site_set_id=self.new_sid,migration_operation_id=self.request['operation_id'])
        with self.assertRaises(ValidationError):self.migration.cutover_preview(scope)
        request=self.cutover_request(receipt);result=self.migration.cutover(request)
        self.assertEqual(result['mode'],'project');self.assertEqual(self.migration.cutover(request),result)
        with self.assertRaises(ValidationError):self.cms.preview(dict(config=self.config,hostname='proofofidea.cz'))
        self.assertFalse(any(c[0]=='deploy' for c in self.transport.calls))
        self.assertIsNone(self.cms.status()['config'])
        self.migration.rollback(dict(scope,confirmed=True))
        self.assertFalse(self.cms._project_mode())
        self.assertIn('html',self.cms.preview(dict(config=self.config,hostname='proofofidea.cz')))

    def test_crash_after_authority_replace_recovers_one_writer_without_new_effect(self):
        self.legacy();receipt=self.migration.import_config(self.request);request=self.cutover_request(receipt)
        self.service.checkpoint=lambda stage:(_ for _ in ()).throw(Crash()) if stage=='migration-authority-switched' else None
        with self.assertRaises(Crash):self.migration.cutover(request)
        with self.assertRaises(ValidationError):self.cms._project_mode()
        self.service.checkpoint=lambda stage:None
        self.assertEqual(self.migration.cutover(request)['mode'],'project')
        self.assertFalse(any(c[0]=='deploy' for c in self.transport.calls))

    def test_nonempty_registry_is_not_promoted_to_public_authority(self):
        self.legacy();(self.module/'data/registry.json').write_text('{"experiments":[{"visibility":"PUBLIC"}]}')
        with self.assertRaises(ValidationError):self.migration.preview(dict(project_id=self.pid,site_set_id=self.new_sid,expected_head=self.head()))

    def test_explicit_target_rebinding_preserves_completed_migration_authority(self):
        self.legacy();receipt=self.migration.import_config(self.request);self.migration.cutover(self.cutover_request(receipt))
        old=self.service._read_target()
        self.cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='a'*32,worker_name='publication',api_token='y'*32))
        result=self.service.target_configure(dict(project_id=self.pid,site_set_id=self.new_sid,
            allowed_hostnames=sorted(s['hostname'] for s in self.config['sites']),confirmed=True))
        self.assertEqual(result['target']['migration_id'],old['migration_id'])
        self.assertEqual(result['target']['revision'],old['revision']+1)
        self.assertTrue(self.cms._project_mode())
