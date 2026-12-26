# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from spikes.resource_limits import load_limits, MIB
from spikes import publication_release as releases
from spikes import metadata
from tests.fixtures import source


class ResourceLimitsTests(unittest.TestCase):
    def test_defaults_and_explicit_legacy_limits(self):
        self.assertEqual(load_limits({}).project_snapshot_bytes, 256*MIB)
        self.assertEqual(load_limits({}).publication_release_bytes, 64*MIB)
        old=load_limits(dict(FPW_PROJECT_SNAPSHOT_MIB='64',FPW_PUBLICATION_RELEASE_MIB='25'))
        self.assertEqual((old.project_snapshot_bytes,old.publication_release_bytes),(64*MIB,25*MIB))
        high=load_limits(dict(FPW_PROJECT_SNAPSHOT_MIB='1024',FPW_PUBLICATION_RELEASE_MIB='256'))
        self.assertEqual((high.project_snapshot_bytes,high.publication_release_bytes),(1024*MIB,256*MIB))

    def test_invalid_settings_and_inconsistent_limits_fail_closed(self):
        for key in ('FPW_PROJECT_SNAPSHOT_MIB','FPW_PUBLICATION_RELEASE_MIB'):
            for value in ('','0','-1','1.5',' 256','256 ','1e3','2048','yes',None):
                with self.subTest(key=key,value=value),self.assertRaisesRegex(ValueError,key):
                    load_limits({key:value})
        with self.assertRaisesRegex(ValueError,'must not exceed'):
            load_limits(dict(FPW_PROJECT_SNAPSHOT_MIB='64',FPW_PUBLICATION_RELEASE_MIB='128'))

    def test_all_consumers_read_one_startup_policy_and_file_limits_stay_separate(self):
        env={k:v for k,v in os.environ.items() if k not in {'FPW_PROJECT_SNAPSHOT_MIB','FPW_PUBLICATION_RELEASE_MIB'}}
        env.update(FPW_PROJECT_SNAPSHOT_MIB='128',FPW_PUBLICATION_RELEASE_MIB='48')
        code='''import json
from spikes import metadata,storage,publication_release as release,publication_cloudflare as provider
print(json.dumps([metadata.MAX_SNAPSHOT,storage.MAX_SNAPSHOT,release.MAX_RELEASE,metadata.MAX_FILE,release.MAX_ASSET_BYTES,provider.MAX_ASSET_BYTES]))
'''
        result=subprocess.run([sys.executable,'-c',code],env=env,capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(result.stdout),[128*MIB,128*MIB,48*MIB,16*MIB,25*MIB,25*MIB])
        env['FPW_PROJECT_SNAPSHOT_MIB']='unlimited'
        failed=subprocess.run([sys.executable,'-c',code],env=env,capture_output=True,text=True)
        self.assertNotEqual(failed.returncode,0)
        self.assertIn('FPW_PROJECT_SNAPSHOT_MIB',failed.stderr)

    def test_snapshot_validation_accepts_exact_limit_and_rejects_smaller_policy(self):
        files=source();size=sum(map(len,files.values()))
        with patch.object(metadata,'MAX_SNAPSHOT',size):
            self.assertEqual(len(metadata.validate_snapshot(files)),1)
        with patch.object(metadata,'MAX_SNAPSHOT',size-1):
            with self.assertRaisesRegex(ValueError,'Snapshot exceeds limits'):
                metadata.validate_snapshot(files)

    def test_release_aggregate_limit_does_not_change_manifest_identity_or_per_file_limit(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'example.cz').mkdir()
            (root/'example.cz/index.html').write_bytes(b'1234')
            (root/'example.cz/image.png').write_bytes(b'5678')
            with patch.object(releases,'MAX_RELEASE',8):
                files=releases.files(root,['example.cz'])
                manifest=releases.build_manifest('a'*64,files,['example.cz'],'b'*64)
            with patch.object(releases,'MAX_RELEASE',7):
                with self.assertRaisesRegex(ValueError,'Publication release exceeds limits'):
                    releases.files(root,['example.cz'])
                with self.assertRaisesRegex(ValueError,'Invalid manifest size'):
                    releases.build_manifest('a'*64,files,['example.cz'],'b'*64)
            with patch.object(releases,'MAX_RELEASE',16):
                self.assertEqual(manifest,releases.build_manifest('a'*64,files,['example.cz'],'b'*64))
                with self.assertRaisesRegex(ValueError,'oversized publication file'):
                    releases.read_file(root/'example.cz/image.png',maximum=3)
            oversized=root/'oversized.png'
            with oversized.open('wb') as handle:handle.truncate(releases.MAX_ASSET_BYTES+1)
            with self.assertRaisesRegex(ValueError,'oversized publication file'):
                releases.read_file(oversized)
