# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import base64
import io
from pathlib import Path
import struct
import unittest
from unittest.mock import patch
from uuid import uuid4
import zipfile
import zlib

from spikes.metadata import ValidationError
from spikes.publication_background import Backgrounds,PATHS,SCRIPT_SHA256,package,settings
from spikes.publication_release import digest
from spikes.publication_shared import SharedContent
from spikes.project_publication import identifier
from tests import test_publication_pages as fixtures
from tests import test_publication_shared as shared_fixtures
from tests.test_publication_cms import Crash


def background_zip(extra=None,script=None,variant='lab-bg'):
    # Synthetic raster fixtures: a blank 1024x640 PNG and one-pixel GIF frame
    # within a 256x128 logical screen. Actual uploaded art is tested locally.
    def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
    png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1024,640,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+b'\0'*3072)*640))+chunk(b'IEND',b'')
    gif=base64.b64decode('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')
    gif=gif[:6]+struct.pack('<HH',256,128)+gif[10:]
    script=script if script is not None else (Path(__file__).parent/'data'/('publication-archiv-background.js' if variant=='archiv-bg' else 'publication-lab-background.js')).read_bytes()
    paths={p for p in PATHS if p.endswith('.gif')}|({variant+'.js','archiv-static.png'} if variant=='archiv-bg' else {'lab-bg.js','lab-static.png'})
    files={p:script if p.endswith('.js') else png if p.endswith('.png') else gif for p in paths}
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for path,raw in files.items():z.writestr(variant+'/'+path,raw)
        if extra:z.writestr(*extra)
    return stream.getvalue()


class BackgroundTests(unittest.TestCase):
    setUp=fixtures.PublicationPageTests.setUp
    head=fixtures.PublicationPageTests.head
    save=fixtures.PublicationPageTests.save
    configure=shared_fixtures.SharedContentTests.configure

    def install(self):
        self.configure(layout='generic',defaults={})
        raw=background_zip();self.background=Backgrounds(self.service)
        request=dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),package_base64=base64.b64encode(raw).decode(),package_sha256=digest(raw))
        receipt=self.background.import_package(request);self.assertEqual(receipt,self.background.import_package(request))
        assets={path:identifier(self.sid,'lab-background:'+path+':'+digest(data)) for path,data in package(raw).items()}
        select=dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),hostname='proofofidea.cz',settings=dict(scale=2,dim=.72,parallax=.2),assets=assets)
        receipt=self.background.select(select);self.assertEqual(receipt,self.background.select(select));return select

    def generate(self):
        preview=self.service.preview(self.pid,self.sid,'proofofidea.cz')
        result=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),input_digest=preview['input_digest'],approved=True))
        return next(v for v in result['records'] if v['schema']=='fpw-publication-release-v1')

    def test_pinned_assets_host_scope_inert_preview_and_exact_release(self):
        selected=self.install()
        preview=self.service.preview(self.pid,self.sid,'proofofidea.cz')
        self.assertIn('lab-background-host',preview['html']);self.assertIn('data:image/png;base64,',preview['html']);self.assertNotIn('<script',preview['html'])
        other=next(s['hostname'] for s in self.config['sites'] if s['hostname']!='proofofidea.cz')
        self.assertNotIn('lab-background-host',self.service.preview(self.pid,self.sid,other)['html'])
        self.pages.save(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),page_id=str(uuid4()),slug='cache-fixture',hostname='cache.example',title='Cache fixture',status='Concept',markdown='Cache fixture',images=[],related=[],disclosure='candidate',placement='page',source_artifact_id=None))
        cached=self.pages.preview(self.pid,self.sid,hostname='proofofidea.cz')
        cached_html=Path(cached['entry_file']).read_text()
        self.assertIn('url("lab-bg/lab-static.png")',cached_html)
        self.assertIn('data:image/png;base64,',cached['html'])
        release=self.generate();state=self.service._snapshot(self.pid);_,_,materialized=self.service._materialize_release(state,release);files=dict(materialized.contents)
        self.assertEqual(digest(files['proofofidea.cz/lab-bg/lab-bg.js']),SCRIPT_SHA256)
        self.assertIn('proofofidea.cz/lab-bg/controls.js',files)
        self.assertFalse(any('/lab-bg/' in p and not p.startswith('proofofidea.cz/') for p in files))
        self.assertIn(b'data-scale="2"',files['proofofidea.cz/index.html'])
        self.service.approve(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),release_artifact_id=release['id'],release_id=release['release_id'],approved=True))
        self.assertTrue(all(self.service._snapshot(self.pid)[3][aid]['privacy']=='project' for aid in selected['assets'].values()))

    def test_rejects_unreviewed_script_bad_paths_invalid_settings_and_foreign_host(self):
        for data in [background_zip(script=b'alert(1)'),background_zip(('lab-bg/../evil.js',b'evil'))]:
            with self.assertRaises(ValueError):package(data)
        for value in [dict(scale=0,dim=.72,parallax=.2),dict(scale=True,dim=.72,parallax=.2),dict(scale=2,dim=float('nan'),parallax=.2)]:
            with self.assertRaises(ValueError):settings(value)
        selected=self.install();head=self.head()
        with self.assertRaises(ValidationError):self.background.select(dict(selected,expected_head=head,operation_id=str(uuid4()),hostname='unrelated.example'))
        self.assertEqual(head,self.head())

    def test_crash_replay_disable_and_old_release_preview_remain_frozen(self):
        selected=self.install();release=self.generate()
        before=self.service.release_preview(self.pid,self.sid,release['id'],'proofofidea.cz')['html']
        disable=dict(selected,expected_head=self.head(),operation_id=str(uuid4()),assets={})
        def stop(stage):
            if stage=='ref-updated':raise Crash()
        self.service.checkpoint=stop
        with self.assertRaises(Crash):self.background.select(disable)
        self.service.checkpoint=lambda stage:None
        result=self.background.select(disable);self.assertEqual(result,self.background.select(disable))
        self.assertNotIn('backgrounds',self.service._snapshot(self.pid)[4][identifier(self.sid,'shared-library')])
        self.assertNotIn('lab-background-host',self.service.preview(self.pid,self.sid,'proofofidea.cz')['html'])
        self.assertEqual(before,self.service.release_preview(self.pid,self.sid,release['id'],'proofofidea.cz')['html'])

    def test_changed_settings_block_old_approval_and_generic_config_preserves_background(self):
        selected=self.install();release=self.generate()
        self.background.select(dict(selected,expected_head=self.head(),operation_id=str(uuid4()),settings=dict(scale=2,dim=.8,parallax=.2)))
        with self.assertRaises(ValidationError):self.service.approve(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),release_artifact_id=release['id'],release_id=release['release_id'],approved=True))
        lib=self.service._snapshot(self.pid)[4][identifier(self.sid,'shared-library')]
        self.configure(layout='generic',defaults={'navigation':[]})
        self.assertEqual(lib['backgrounds'],self.service._snapshot(self.pid)[4][lib['id']]['backgrounds'])

    def test_source_privacy_can_be_restricted_but_blocks_new_previews(self):
        import json
        selected=self.install();state=self.service._snapshot(self.pid);aid=selected['assets']['lab-static.png']
        meta=dict(state[3][aid],privacy='local-only')
        state[0].apply({f'artifacts/{aid}/metadata.json':json.dumps(meta).encode()},author_name='owner',author_email='owner@example.test',message='Restrict background source')
        self.assertEqual(self.service._snapshot(self.pid)[3][aid]['privacy'],'local-only')
        with self.assertRaises(ValidationError):self.service.preview(self.pid,self.sid,'proofofidea.cz')

    def test_plain_prose_does_not_enable_a_background(self):
        from spikes.publication_background import inert
        text='<html><body>Text about data-lab-background</body></html>'
        self.assertEqual(inert(text,{},'example.cz'),text)
        text='<style data-lab-background>body{background:url("/archiv-bg/archiv-static.png")}</style><p>/lab-bg/lab-static.png</p>'
        converted=inert(text,{'example.cz/archiv-bg/archiv-static.png':b'archive'},'example.cz')
        self.assertIn('data:image/png;base64,',converted)
        self.assertIn('<p>/lab-bg/lab-static.png</p>',converted)
        relative=text.replace('/archiv-bg/archiv-static.png','../../archiv-bg/archiv-static.png')
        self.assertIn('data:image/png;base64,',inert(relative,{'example.cz/archiv-bg/archiv-static.png':b'archive'},'example.cz'))

    def test_scoped_library_build_preserves_background_host_baseline(self):
        selected=self.install();baseline=self.generate()
        self.background.select(dict(selected,expected_head=self.head(),operation_id=str(uuid4()),settings=dict(scale=2,dim=.9,parallax=.2)))
        state=self.service._snapshot(self.pid);lib=state[4][identifier(self.sid,'shared-library')]
        scope=dict(hostnames=[lib['hostname']],baseline_release_id=baseline['release_id'])
        _,_,_,input_digest,_=self.service._inputs(self.pid,self.sid,scope)
        result=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),input_digest=input_digest,publication_scope=scope,approved=True))
        release=next(v for v in result['records'] if v['schema']=='fpw-publication-release-v1');state=self.service._snapshot(self.pid)
        old=dict(self.service._materialize_release(state,baseline)[2].contents)
        new=dict(self.service._materialize_release(state,release)[2].contents)
        self.assertEqual({p:raw for p,raw in old.items() if p.startswith('proofofidea.cz/')},{p:raw for p,raw in new.items() if p.startswith('proofofidea.cz/')})

    def add_archive(self):
        raw=background_zip(variant='archiv-bg');assets=package(raw)
        self.background.import_package(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),package_base64=base64.b64encode(raw).decode(),package_sha256=digest(raw)))
        selected=dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),hostname='antoninmicka.cz',settings=dict(scale=2,dim=.74,parallax=.2),assets={p:identifier(self.sid,'lab-background:'+p+':'+digest(data)) for p,data in assets.items()})
        self.background.select(selected)
        return assets

    def test_archive_variant_coexists_without_changing_lab_site_bytes(self):
        from spikes.publication_background import profile
        self.install();baseline=self.generate();state=self.service._snapshot(self.pid)
        old=dict(self.service._materialize_release(state,baseline)[2].contents)
        assets=self.add_archive()
        release=self.generate();state=self.service._snapshot(self.pid);new=dict(self.service._materialize_release(state,release)[2].contents)
        self.assertEqual({p:r for p,r in old.items() if p.startswith('proofofidea.cz/')},{p:r for p,r in new.items() if p.startswith('proofofidea.cz/')})
        self.assertIn(b'window.ArchivBg',new['antoninmicka.cz/archiv-bg/controls.js'])
        self.assertEqual(new['antoninmicka.cz/archiv-bg/archiv-bg.js'],assets['archiv-bg.js'])
        self.assertIn('data:image/png;base64,',self.service.release_preview(self.pid,self.sid,release['id'],'antoninmicka.cz')['html'])
        mixed=dict(assets);mixed['lab-bg.js']=mixed.pop('archiv-bg.js')
        with self.assertRaises(ValueError):profile(mixed)
        with self.assertRaises(ValueError):package(background_zip(variant='archiv-bg',script=(Path(__file__).parent/'data/publication-lab-background.js').read_bytes()))
