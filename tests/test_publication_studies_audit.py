# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import base64,copy,io,struct,unittest,zipfile,zlib,json,hashlib
from pathlib import Path
from uuid import uuid4
from spikes.publication_background import companions,laboratories
from spikes.publication_hall_profiles import COMPANIONS
from spikes.publication_editorial import validate
from tests import test_publication_pages as fixtures
from tests import test_publication_shared as shared_fixtures
from tests import test_publication_halls as hall_fixtures
from tests.test_publication_cms import Crash


def editorial(**kw):
    value=dict(stage='draft',idea_state='concept',origin='2026-01',updated='2026-12-27',verified=None,parent=None,cards=[],directory=False);value.update(kw);return value


def companion_bundle():
    def chunk(k,data):return struct.pack('>I',len(data))+k+data+struct.pack('>I',zlib.crc32(k+data)&0xffffffff)
    png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',544,368,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+b'\0'*1632)*368))+chunk(b'IEND',b'')
    gif=base64.b64decode('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7');out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for host,spec in COMPANIONS.items():
            prefix=host+'/hala-bg/';z.writestr(prefix+'hala-bg.js',(Path(__file__).parent/'data/publication-halls'/(host+'.js')).read_bytes());z.writestr(prefix+'hala.png',png)
            for path,x,y,w,h in spec['layers']:z.writestr(prefix+path,gif[:6]+struct.pack('<HH',w,h)+gif[10:])
    return out.getvalue()


class StudiesAuditTests(unittest.TestCase):
    def test_portfolio_cache_defers_header_but_inert_detail_freezes_it(self):
        import tempfile
        from spikes.publication_shared import SharedContent,LAYOUT_CSS
        from spikes.publication_pages import PublicationPages
        from spikes import publication_release as releases
        self.install()
        request,_=shared_fixtures.SharedContentTests.item(self,payload=dict(text='Unique frozen portfolio header',items=[]))
        self.configure(layout='generic',defaults={'header':[request['item_id']]})
        _,site,snapshot,_,_=self.service._inputs(self.pid,self.sid)
        with tempfile.TemporaryDirectory() as t:
            output=Path(t)/'sites';module=self.service._module()[2]
            self.service.cms._run(module,releases.encoded(site['config']),output,inputs=self.service._render_inputs(snapshot))
            SharedContent(self.service).render(output,snapshot,preview=True)
            self.assertNotIn('Unique frozen portfolio header',(output/'another.example/index.html').read_text())
            self.assertNotIn(LAYOUT_CSS,(output/'another.example/index.html').read_text())
            html=PublicationPages._combined(releases.files(output,self.service.cms._hostnames(snapshot)),'candidate','another.example')
            self.assertIn('Unique frozen portfolio header',html)
            self.assertIn(LAYOUT_CSS,html)
            self.assertNotIn('<script',html)

    def setUp(self):
        fixtures.PublicationPageTests.setUp(self)
        generator=fixtures.GENERATOR.replace("escape(x['markdown'])",'''('<h1>'+escape(x['title'])+'</h1><p class="status">'+escape(x['status'])+'</p>'+escape(x['markdown']))''')
        path=self.module/'src/publication_registry/sitegen.py';path.write_text(generator)
        data=json.loads(self.cms.reviewed_sources.read_text());data['runtime_files']['src/publication_registry/sitegen.py']=hashlib.sha256(path.read_bytes()).hexdigest();self.cms.reviewed_sources.write_text(json.dumps(data));self.save()

    head=fixtures.PublicationPageTests.head
    save=fixtures.PublicationPageTests.save
    source=fixtures.PublicationPageTests.source
    page=fixtures.PublicationPageTests.page
    configure=shared_fixtures.SharedContentTests.configure

    def install(self):
        self.configure(layout='generic',defaults={});req,_=self.page();req.update(expected_head=self.head(),operation_id=str(uuid4()),description='A meaningful summary',editorial=editorial(directory=True));self.pages.save(req);return req

    def test_batch_is_atomic_replayable_and_freezes_editorial_metadata(self):
        req=self.install();child=dict(req,page_id=str(uuid4()),slug='child',hostname='child.example',title='Child',editorial=editorial(parent='example'),source_artifact_id=None,images=[])
        parent=dict(req,editorial=editorial(cards=['child'],directory=True))
        fields=lambda r:{k:v for k,v in r.items() if k not in {'project_id','site_set_id','expected_head','operation_id'}}
        request=dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),pages=[fields(parent),fields(child)])
        def stop(stage):
            if stage=='ref-updated':raise Crash()
        self.service.checkpoint=stop
        with self.assertRaises(Crash):self.pages.save_many(request)
        self.service.checkpoint=lambda stage:None
        result=self.pages.save_many(request);self.assertEqual(result,self.pages.save_many(request));self.assertEqual(len(result['records']),2)
        preview=self.service.preview(self.pid,self.sid,'another.example');self.assertIn('Redakční stav: Návrh',preview['html']);self.assertIn('Poslední věcné ověření: nedoloženo',preview['html']);self.assertNotIn('<script',preview['html'])
        generated=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),input_digest=preview['input_digest'],approved=True));release=next(r for r in generated['records'] if r['schema']=='fpw-publication-release-v1');files=dict(self.service._materialize_release(self.service._snapshot(self.pid),release)[2].contents);html=files['another.example/index.html'].decode();self.assertNotIn('Redakční stav:',html);self.assertIn('og:description',html);self.assertIn('A meaningful summary',html);self.assertIn('study-browser.js',html)
        old=self.service.release_preview(self.pid,self.sid,release['id'],'another.example')['html'];change=dict(parent,expected_head=self.head(),operation_id=str(uuid4()),markdown='Changed');change.pop('editorial');self.pages.save(change);self.assertIn('editorial',self.service._snapshot(self.pid)[4][req['page_id']]);self.assertEqual(old,self.service.release_preview(self.pid,self.sid,release['id'],'another.example')['html'])

    def test_validation_hold_dates_and_batch_identity_are_closed(self):
        req=self.install();held,_=self.page(True);head=self.head()
        for value in [editorial(stage='published'),editorial(origin='2026-13'),editorial(updated='2026-02-31'),editorial(cards=['study'])]:
            with self.assertRaises(ValueError):self.pages.save(dict(req,expected_head=head,operation_id=str(uuid4()),editorial=value))
            self.assertEqual(self.head(),head)
        item={k:v for k,v in req.items() if k not in {'project_id','site_set_id','expected_head','operation_id'}}
        with self.assertRaises(ValueError):self.pages.save_many(dict(project_id=self.pid,site_set_id=self.sid,expected_head=head,operation_id=str(uuid4()),pages=[item,item]))

    def test_original_laboratory_bundle_stays_compatible_and_two_new_profiles_are_exact(self):
        self.assertEqual(len(laboratories(hall_fixtures.bundle())),8);groups=companions(companion_bundle());self.assertEqual(set(groups),set(COMPANIONS));self.assertIn('s5.gif',groups['tonymicka.cz']);self.assertNotIn('s5.gif',groups['brainstorm.proofofidea.cz'])
        with self.assertRaises(ValueError):laboratories(companion_bundle())
        with self.assertRaises(ValueError):companions(hall_fixtures.bundle())
