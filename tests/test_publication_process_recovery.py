# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
from pathlib import Path
import subprocess
import sys
import unittest
from uuid import uuid4

from tests import test_project_publication as project_fixtures
from tests import test_publication_migration as migration_fixtures

ROOT=Path(__file__).resolve().parents[1]
CHILD=r'''
import json,os,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from spikes.publication_cms import PublicationCms
from spikes.project_publication import ProjectPublications
from spikes.publication_migration import PublicationMigration
p=json.loads(Path(sys.argv[2]).read_text());stage=sys.argv[3]
cms=PublicationCms(p['state'],reviewed_sources=p['reviewed'],module_roots=(p['module_parent'],))
service=ProjectPublications(p['node'],cms,checkpoint=lambda current:os._exit(73) if current==stage else None)
if p['action']=='generate':service.generate(p['request'])
else:PublicationMigration(service,reference_output=p['reference']).cutover(p['request'])
'''


class PublicationProcessRecoveryTests(unittest.TestCase):
    setUp=project_fixtures.ProjectPublicationTests.setUp
    head=project_fixtures.ProjectPublicationTests.head
    save=project_fixtures.ProjectPublicationTests.save
    approve=project_fixtures.ProjectPublicationTests.approve
    legacy=migration_fixtures.PublicationMigrationTests.legacy
    cutover_request=migration_fixtures.PublicationMigrationTests.cutover_request

    def kill_at(self,stage,action,request):
        payload=dict(node=str(self.node),state=str(self.cms.state_dir),reviewed=str(self.cms.reviewed_sources),
            module_parent=str(self.module.parent),action=action,request=request,reference=str(self.module/'dist/sites'))
        path=self.base/'child-request.json';path.write_text(json.dumps(payload))
        result=subprocess.run([sys.executable,'-c',CHILD,str(ROOT),str(path),stage],capture_output=True,timeout=30)
        self.assertEqual(result.returncode,73,result.stderr.decode())

    def test_real_process_exit_preserves_generation_across_all_persistent_boundaries(self):
        releases=[]
        for stage in ('project-input-prepared','project-release-materialized','before-ref','ref-updated','indexed'):
            with self.subTest(stage=stage):
                preview=self.service.preview(self.pid,self.sid,'proofofidea.cz')
                request=dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),
                    input_digest=preview['input_digest'],approved=True)
                self.kill_at(stage,'generate',request)
                result=self.service.generate(request)
                self.assertEqual(result,self.service.generate(request))
                releases.append(next(v['release_id'] for v in result['records'] if v['schema']=='fpw-publication-release-v1'))
        self.assertEqual(len(set(releases)),1)
        self.assertEqual(len(self.service.status(self.pid)['releases']),1)

    def test_real_process_exit_after_cutover_replace_recovers_single_authority(self):
        self.legacy();receipt=self.migration.import_config(self.request);request=self.cutover_request(receipt)
        self.kill_at('migration-authority-switched','cutover',request)
        from spikes.metadata import ValidationError
        with self.assertRaises(ValidationError):self.cms._project_mode()
        result=self.migration.cutover(request)
        self.assertEqual(result,self.migration.cutover(request))
        self.assertFalse(any(c[0]=='deploy' for c in self.transport.calls))
