# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import base64
import io
from pathlib import Path
import struct
import unittest
import zipfile
import zlib
from uuid import uuid4
from spikes.publication_background import Backgrounds,laboratories,settings,validate
from spikes.publication_hall_profiles import HALLS
from spikes.publication_release import digest
from spikes.project_publication import identifier
from tests import test_publication_background as fixtures
from tests.test_publication_cms import Crash


def bundle(extra=None,bad_script=False):
    def chunk(k,data):return struct.pack('>I',len(data))+k+data+struct.pack('>I',zlib.crc32(k+data)&0xffffffff)
    png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',544,368,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+b'\0'*1632)*368))+chunk(b'IEND',b'')
    gif=base64.b64decode('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as z:
        for name,value in HALLS.items():
            prefix='laboratore/'+name+'/hala-bg/'
            z.writestr(prefix+'hala-bg.js',b'alert(1)' if bad_script else (Path(__file__).parent/'data/publication-halls'/(name+'.js')).read_bytes());z.writestr(prefix+'hala.png',png)
            for path,x,y,w,h in value['layers']:z.writestr(prefix+path,gif[:6]+struct.pack('<HH',w,h)+gif[10:])
        if extra:z.writestr(*extra)
    return stream.getvalue()


class HallTests(unittest.TestCase):
    setUp=fixtures.BackgroundTests.setUp
    head=fixtures.BackgroundTests.head
    save=fixtures.BackgroundTests.save
    configure=fixtures.BackgroundTests.configure
    install=fixtures.BackgroundTests.install
    generate=fixtures.BackgroundTests.generate
    add_archive=fixtures.BackgroundTests.add_archive

    def install_halls(self):
        self.install();self.add_archive()
        for name in HALLS:
            self.pages.save(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),page_id=str(uuid4()),slug=name+'-hall',hostname=name+'.proofofidea.cz',title=name,status='Concept',markdown='Public hall fixture',images=[],related=[],disclosure='candidate',placement='page',source_artifact_id=None))
        self.pages.save(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),page_id=str(uuid4()),slug='hall-detail',hostname='smart-home.proofofidea.cz',path='/detail/',title='Detail',status='Concept',markdown='Nested hall fixture',images=[],related=[],disclosure='candidate',placement='page',source_artifact_id=None))
        baseline=self.generate();raw=bundle();self.background=Backgrounds(self.service)
        req=dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),package_base64=base64.b64encode(raw).decode(),package_sha256=digest(raw));receipt=self.background.import_laboratories(req);self.assertEqual(receipt,self.background.import_laboratories(req))
        backgrounds={name+'.proofofidea.cz':dict(settings=dict(scale='auto',dim=.6,x=.72),assets={p:identifier(self.sid,'lab-background:'+name+'/'+p+':'+digest(data)) for p,data in assets.items()}) for name,assets in laboratories(raw).items()}
        return baseline,dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),backgrounds=backgrounds)

    def test_batch_crash_replay_frozen_history_host_scope_and_nested_fallback(self):
        baseline,req=self.install_halls();before=self.service.release_preview(self.pid,self.sid,baseline['id'],'smart-home.proofofidea.cz')['html']
        def stop(stage):
            if stage=='ref-updated':raise Crash()
        self.service.checkpoint=stop
        with self.assertRaises(Crash):self.background.select_many(req)
        self.service.checkpoint=lambda stage:None
        receipt=self.background.select_many(req);self.assertEqual(receipt,self.background.select_many(req));release=self.generate();state=self.service._snapshot(self.pid);files=dict(self.service._materialize_release(state,release)[2].contents);old=dict(self.service._materialize_release(state,baseline)[2].contents)
        for host in ['proofofidea.cz','antoninmicka.cz','tonymicka.cz']:
            self.assertEqual({k:v for k,v in files.items() if k.startswith(host+'/')},{k:v for k,v in old.items() if k.startswith(host+'/')})
        for name,value in HALLS.items():
            host=name+'.proofofidea.cz';self.assertEqual(digest(files[host+'/hala-bg/hala-bg.js']),value['sha256']);self.assertIn(b'data-scale="auto"',files[host+'/index.html']);self.assertIn(b'data-dim="0.6"',files[host+'/index.html'])
        preview=self.service.preview(self.pid,self.sid,'smart-home.proofofidea.cz','/detail/');self.assertIn('data:image/png;base64,',preview['html']);self.assertNotIn('<script',preview['html'])
        self.assertIn(b'/hala-bg/hala-bg.js',files['smart-home.proofofidea.cz/detail/index.html']);self.assertNotIn('hala-bg',before);self.assertEqual(before,self.service.release_preview(self.pid,self.sid,baseline['id'],'smart-home.proofofidea.cz')['html'])

    def test_validation_rejects_bad_bundle_settings_and_atomic_foreign_selection(self):
        for raw in [bundle(bad_script=True),bundle(('laboratore/evil/hala-bg/a.js',b'bad')),bundle(('laboratore/appsteward/hala-bg/../a.js',b'bad'))]:
            with self.assertRaises(ValueError):laboratories(raw)
        for value in [dict(scale=True,dim=.6,x=.72),dict(scale='auto',dim=float('nan'),x=.72),dict(scale='auto',dim=.6,x=2)]:
            with self.assertRaises(ValueError):settings(value)
        with self.assertRaises(ValueError):settings(dict(scale=2,dim=.6,parallax=0),dict(kind='hall'))
        with self.assertRaises(ValueError):validate({'smart-home.proofofidea.cz':dict(settings=dict(scale='auto',dim=.6,x=.72),assets={'hala-bg.js':{}})})
        _,req=self.install_halls();req['backgrounds']['foreign.example']=req['backgrounds'].pop('audio.proofofidea.cz');head=self.head()
        with self.assertRaises(ValueError):self.background.select_many(req)
        self.assertEqual(self.head(),head)
