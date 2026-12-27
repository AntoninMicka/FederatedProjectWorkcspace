# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from uuid import uuid4

from spikes.metadata import ValidationError
from spikes.publication_pages import PublicationPages
from spikes.publication_routing import address, scope_hosts, ROUTES_SCHEMA
from spikes.publication_shared import SharedContent, directory_parents
from tests import test_publication_pages as fixtures
from tests import test_publication_shared as shared_fixtures
from tests.test_publication_cms import Crash


class PageRoutingTests(unittest.TestCase):
    setUp=fixtures.PublicationPageTests.setUp
    head=fixtures.PublicationPageTests.head
    save=fixtures.PublicationPageTests.save
    source=fixtures.PublicationPageTests.source
    page=fixtures.PublicationPageTests.page
    configure=shared_fixtures.SharedContentTests.configure

    def move(self,page,**changes):
        req=dict(project_id=self.pid,site_set_id=self.sid,page_id=page['page_id'],expected_head=self.head(),
            hostname='proofofidea.cz',path='/home/dashboard/',aliases=[],keep_previous=True)
        req.update(changes)
        preview=self.pages.route_preview(req)
        req.update(operation_id=str(uuid4()),approved=True,preview_sha256=preview['preview_sha256'])
        return req,self.pages.relocate(req)

    def test_move_retains_identity_pins_metadata_and_replays_without_another_commit(self):
        page,_=self.page();before=self.service._snapshot(self.pid);old=before[4][page['page_id']]
        req,result=self.move(page);after=self.service._snapshot(self.pid)
        moved=after[4][page['page_id']]
        self.assertEqual(self.pages.relocate(req),result)
        self.assertEqual(self.head(),after[1])
        for key in ('id','markdown','source_pin','images','slug','status'):
            self.assertEqual(moved[key],old[key])
        self.assertEqual(after[3][page['page_id']],before[3][page['page_id']])
        self.assertEqual(moved['aliases'],[dict(hostname='another.example',path='/')])
        with self.assertRaises(ValidationError):self.pages.relocate(dict(req,operation_id=str(uuid4())))

    def test_nested_preview_alias_and_multiple_siblings_preserve_images_and_shared_layout(self):
        page,_=self.page();self.move(page)
        second=dict(page,expected_head=self.head(),operation_id=str(uuid4()),page_id=str(uuid4()),slug='hub',hostname='hub.example',markdown='SECOND NESTED PAGE',description='Hub summary')
        self.pages.save(second);self.move(second,path='/home/hub/')
        self.configure(layout='generic',defaults={})
        preview=self.service.preview(self.pid,self.sid,'proofofidea.cz',path='/home/dashboard/')
        self.assertIn('PUBLIC_CANDIDATE',preview['html'])
        self.assertNotIn('SECOND NESTED PAGE',preview['html'])
        self.assertIn('data:image/png;base64,',preview['html'])
        self.assertIn('shared-layout',preview['html'])
        self.assertNotIn('.fpw.invalid',preview['html'])
        # A stylesheet on the shared host must not change the page asset base.
        html=PublicationPages._combined({
            'page.example/nested/index.html':b'<html><head><link href="https://content.example/layout.css"></head><body><h1>Gallery</h1><img src="assets/image.png"></body></html>',
            'page.example/nested/assets/image.png':b'image-bytes',
            'content.example/layout.css':b'body{color:red}',
        },'candidate','page.example','/nested/')
        self.assertIn('src="data:image/png;base64,',html)
        self.assertNotIn('src="assets/',html)
        alias=self.service.preview(self.pid,self.sid,'another.example')
        self.assertIn('PUBLIC_CANDIDATE',alias['html'])
        urls=[i['url'] for i in SharedContent(self.service).list(self.pid,self.sid)['generated_items'][1]['payload']['items']]
        self.assertIn('https://proofofidea.cz/home/dashboard/',urls)
        self.assertIn('https://proofofidea.cz/home/hub/',urls)

    def test_collisions_reserved_paths_and_held_aliases_are_rejected(self):
        page,_=self.page();head=self.head()
        for path in ('/','/../','/UPPER/','/x//','/assets/','/foo/artifacts/','/x/?q=1'):
            with self.subTest(path=path),self.assertRaises(ValidationError):self.move(page,path=path)
        self.assertEqual(self.head(),head)
        self.move(page)
        held,_=self.page(True)
        with self.assertRaises(ValidationError):self.move(held,path='/home/dashboard/')
        req,_=self.move(held,hostname='study.example',path='/private/',aliases=[dict(hostname='held.example',path='/')])
        preview=self.service.preview(self.pid,self.sid,'proofofidea.cz')
        self.assertNotIn('held.example',{p['hostname'] for p in preview['pages']})
        self.assertNotIn('PRIVATE_STUDY',preview['html'])

    def test_repeated_moves_keep_direct_aliases_and_fresh_review(self):
        page,_=self.page();self.move(page)
        state=self.service._snapshot(self.pid);old=state[4][page['page_id']]
        self.move(page,path='/dashboard/',aliases=old['aliases'])
        route=self.service._inputs(self.pid,self.sid)[2]['page_routes'][0]
        self.assertEqual(route['path'],'/dashboard/')
        self.assertEqual({a['path'] for a in route['aliases']},{'/','/home/dashboard/'})
        self.assertEqual(scope_hosts(['another.example'],[route]),['another.example','proofofidea.cz'])

    def test_held_nested_preview_does_not_require_or_embed_public_root(self):
        held,_=self.page(True)
        self.move(held,path='/private/')
        private=self.pages.preview(self.pid,self.sid,'hold',hostname='proofofidea.cz',path='/private/')
        self.assertIn('PRIVATE_STUDY',private['html'])
        self.assertIn('data:image/png;base64,',private['html'])
        self.assertIn('PRIVATE_STUDY',Path(private['entry_file']).read_text())
        self.assertTrue(private['entry_file'].endswith('/private/index.html'))
        self.assertNotIn('.fpw.invalid',private['html'])
        public=self.service._inputs(self.pid,self.sid)[2]
        self.assertNotIn('page_routes',public)
        self.assertNotIn('study.example',self.cms._hostnames(public))

    def test_move_recovers_before_and_after_ref_update(self):
        page,_=self.page()
        for stage in ('before-ref','ref-updated','indexed'):
            with self.subTest(stage=stage):
                req=dict(project_id=self.pid,site_set_id=self.sid,page_id=page['page_id'],expected_head=self.head(),hostname='proofofidea.cz',
                    path='/'+stage+'/',aliases=[dict(hostname='another.example',path='/')],keep_previous=True)
                req.update(operation_id=str(uuid4()),approved=True,preview_sha256=self.pages.route_preview(req)['preview_sha256'])
                self.service.checkpoint=lambda current: (_ for _ in ()).throw(Crash()) if current==stage else None
                with self.assertRaises(Crash):self.pages.relocate(req)
                self.service.checkpoint=lambda current:None
                result=self.pages.relocate(req)
                self.assertEqual(self.pages.relocate(req),result)
                self.assertEqual(self.service._snapshot(self.pid)[4][page['page_id']]['path'],'/'+stage+'/')

    def test_scoped_build_expands_old_and_new_domains_and_pins_routing(self):
        page,_=self.page();self.move(page)
        scope=dict(hostname='proofofidea.cz',baseline_release_id=None)
        state,site,snapshot,digest,_=self.service._inputs(self.pid,self.sid,scope)
        self.assertEqual(snapshot['publication_scope']['hostnames'],['another.example','proofofidea.cz'])
        result=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=state[1],operation_id=str(uuid4()),input_digest=digest,publication_scope=scope,approved=True))
        release=next(r for r in result['records'] if r['schema']=='fpw-publication-release-v1')
        self.assertIn('proofofidea.cz/home/dashboard/index.html',release['asset_ids'])
        self.assertIn('another.example/_routes.json',release['asset_ids'])
        self.assertFalse(any('.fpw.invalid' in p for p in release['asset_ids']))
        preview=self.service.release_preview(self.pid,self.sid,release['id'],'another.example')
        self.assertIn('PUBLIC_CANDIDATE',preview['html'])

    def test_confirmed_publish_moves_both_hosts_and_directory_in_one_dispatch(self):
        from spikes.publication_workflow import PublicationWorkflow
        from spikes.publication_cloudflare import CloudflareUnknown
        page,_=self.page();self.configure(layout='generic',defaults={})
        self.cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='a'*32,worker_name='publication',api_token='x'*32))
        flow=PublicationWorkflow(self.service)
        def publish(host):
            request=dict(project_id=self.pid,site_set_id=self.sid,operation_id=str(uuid4()),expected_head=self.head(),
                **({'hostnames':host} if isinstance(host,list) else {'hostname':host}))
            preview=flow.prepare(request)
            confirm=dict(project_id=self.pid,site_set_id=self.sid,operation_id=request['operation_id'],preview_sha256=preview['preview_sha256'],approved=True)
            return preview,confirm
        initial,confirm=publish(['proofofidea.cz','another.example','content.example.cz','antoninmicka.cz'])
        flow.confirm(confirm)
        first=self.service._snapshot(self.pid)[4][initial['plan']['release_artifact_id']]
        before=dict(self.service._materialize_release(self.service._snapshot(self.pid),first)[2].contents)
        self.move(page)
        preview,confirm=publish('proofofidea.cz')
        self.assertEqual(preview['plan']['selected_hostnames'],['another.example','content.example.cz','proofofidea.cz'])
        release=self.service._snapshot(self.pid)[4][preview['plan']['release_artifact_id']]
        after=dict(self.service._materialize_release(self.service._snapshot(self.pid),release)[2].contents)
        self.assertEqual(after['antoninmicka.cz/index.html'],before['antoninmicka.cz/index.html'])
        self.assertIn('proofofidea.cz/home/dashboard/index.html',after)
        self.transport.fail=True
        with self.assertRaises(CloudflareUnknown):flow.confirm(confirm)
        self.assertEqual(flow.status(confirm)['state'],'completed')
        self.assertEqual(sum(call[0]=='deploy' for call in self.transport.calls),2)

    def test_move_reuses_only_derived_pngs_without_copying_or_reclassifying_sources(self):
        page,_=self.page();self.page(True)
        self.pages.save(dict(page,expected_head=self.head(),operation_id=str(uuid4()),page_id=str(uuid4()),slug='other-copy',hostname='b.example'))
        source_id=page['images'][0]['artifact_id']
        def generate():
            preview=self.service.preview(self.pid,self.sid,'proofofidea.cz')
            result=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),
                operation_id=str(uuid4()),input_digest=preview['input_digest'],approved=True))
            return next(r for r in result['records'] if r['schema']=='fpw-publication-release-v1')
        original=generate()
        old_image_id=min(aid for path,aid in original['asset_ids'].items() if path.endswith('.png'))
        self.assertNotEqual(old_image_id,source_id)
        old_png_paths={p for p in self.service._snapshot(self.pid)[2] if p.endswith('.png')}
        for path in ('/first/','/second/'):
            old_page=self.service._snapshot(self.pid)[4][page['page_id']]
            self.move(page,path=path,aliases=old_page.get('aliases',[]))
            release=generate();state=self.service._snapshot(self.pid)
            image_ids={aid for name,aid in release['asset_ids'].items() if name.startswith('proofofidea.cz/') and name.endswith('.png')}
            self.assertEqual(image_ids,{old_image_id})
            self.assertEqual(generate(),release,'Another build must preserve the exact immutable asset map')
            self.assertEqual({p for p in state[2] if p.endswith('.png')},old_png_paths)
            self.assertEqual(state[3][source_id]['privacy'],'project')
            self.assertEqual(state[4][original['id']],original)
            self.service.approve(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),
                release_artifact_id=release['id'],release_id=release['release_id'],approved=True))
            self.assertEqual(self.service._snapshot(self.pid)[3][source_id]['privacy'],'project')


class RoutingHelpersTests(unittest.TestCase):
    def test_address_normalization_and_url_tree(self):
        self.assertEqual(address(dict(hostname='home.example',path='/one/two/')),('home.example','/one/two/'))
        for hostname in ('UPPER.example','bad..example','-bad.example','bad.example:443'):
            with self.assertRaises(ValidationError):address(dict(hostname=hostname,path='/'))
        self.assertEqual(directory_parents(['https://home.example/','https://home.example/hub/','https://home.example/hub/room/','https://example/']),[3,0,1,None])
        self.assertEqual(directory_parents(['https://home.example','https://example']),[1,None])

    @unittest.skipUnless(shutil.which('node'),'Node.js required for Worker request tests')
    def test_worker_redirects_aliases_preserves_query_and_serves_nested_get_head(self):
        from spikes.publication_cloudflare import WORKER_SCRIPT
        table=dict(schema=ROUTES_SCHEMA,routes={'/':dict(page_id='p',hostname='home.example',path='/dashboard/'),
            '/dashboard/':dict(page_id='p',hostname='home.example',path='/dashboard/')})
        script=WORKER_SCRIPT.replace('__HOSTS__',json.dumps(['old.example','home.example']))
        harness=r'''
const calls=[];
const table=TABLE;
const env={ASSETS:{async fetch(req){const p=new URL(req.url).pathname;calls.push([p,req.method]);return p.endsWith('/_routes.json')?Response.json(table):p==='/home.example/dashboard/index.html'?new Response('PAGE',{headers:{'Content-Type':'text/html'}}):new Response('missing',{status:404});}}};
for(const [host,path,method] of [['old.example','/?x=1','GET'],['home.example','/dashboard','GET'],['home.example','/dashboard/','GET'],['home.example','/dashboard/','HEAD'],['home.example','/missing/','GET'],['home.example','/_routes.json','GET']]){
 const response=await worker.fetch(new Request('https://'+host+path,{method}),env);console.log(JSON.stringify({status:response.status,location:response.headers.get('Location')}));
}
console.log(JSON.stringify(calls));
'''.replace('TABLE',json.dumps(table))
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'worker.mjs';path.write_text(script.replace('export default {','const worker = {')+harness)
            done=subprocess.run(['node',str(path)],capture_output=True,text=True,timeout=10)
        self.assertEqual(done.returncode,0,done.stderr)
        rows=[json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual(rows[0],dict(status=308,location='https://home.example/dashboard/?x=1'))
        self.assertEqual([r['status'] for r in rows[:-1]],[308,308,200,200,404,404])
        self.assertIn(['/home.example/dashboard/index.html','HEAD'],rows[-1])
