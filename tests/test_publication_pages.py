# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import base64,hashlib,json,unittest
from pathlib import Path
from uuid import uuid4
from spikes.metadata import ValidationError
from spikes.publication_pages import PublicationPages
from spikes.project_publication import ProjectPublications,now
from spikes.source_import import Sources
from tests import test_project_publication as fixtures

PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl6AAAAAElFTkSuQmCC')
GENERATOR=r'''
import argparse,json,shutil
from html import escape
from pathlib import Path
p=argparse.ArgumentParser()
for key in ('registry','sites','template','output','catalog-projection','portfolio-json','portfolio-assets'):p.add_argument('--'+key)
a=p.parse_args();out=Path(a.output);sites=json.loads(Path(a.sites).read_text());graph=json.loads(Path(a.portfolio_json).read_text()) if a.portfolio_json else None
pages=[] if graph is None else graph['pages']
hosts=([s['hostname'] for s in sites['sites']] if graph is None or graph['mode']=='candidate' else [])+[x['hostname'] for x in pages if x['placement']=='page']
for host in set(hosts):
 html='<!doctype html><html><head><style>body{color:black}</style></head><body><main>'+''.join(escape(x['markdown']) for x in pages if x['hostname']==host)
 for page in pages:
  if page['hostname']!=host:continue
  for image in page['images']:
   target=out/host/image['path'];target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(Path(a.portfolio_assets)/image['path'],target);html+='<img src="'+image['path']+'" alt="'+escape(image['alt'])+'">'
 html+='</main></body></html>';target=out/host/'index.html';target.parent.mkdir(parents=True,exist_ok=True);target.write_text(html)
'''
class PublicationPageTests(unittest.TestCase):
    head=fixtures.ProjectPublicationTests.head
    save=fixtures.ProjectPublicationTests.save
    def setUp(self):
        fixtures.ProjectPublicationTests.setUp(self)
        path=self.module/'src/publication_registry/sitegen.py';path.write_text(GENERATOR)
        data=json.loads(self.cms.reviewed_sources.read_text());data['runtime_files']['src/publication_registry/sitegen.py']=hashlib.sha256(path.read_bytes()).hexdigest();self.cms.reviewed_sources.write_text(json.dumps(data));self.save()
        self.pages=PublicationPages(self.service)
    def source(self,name,raw,privacy='project'):
        id_=str(uuid4());Sources(self.node).import_source(dict(project_id=self.pid,artifact_id=id_,base_head=self.head(),filename=name,title=name,description='User source',tags=[],privacy=privacy,created_at=now(),content=base64.b64encode(raw).decode(),sha256=hashlib.sha256(raw).hexdigest(),source_url=None,source_author=None,source_created_at=None,source_revision='provided-test'),str(uuid4()));return id_
    def page(self,hold=False):
        source=self.source('source.md',b'PRIVATE_STUDY' if hold else b'PUBLIC_CANDIDATE','local-only' if hold else 'project')
        image=self.source('image.png',PNG,'local-only' if hold else 'project')
        req=dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),page_id=str(uuid4()),slug='study' if hold else 'example',hostname='study.example' if hold else 'another.example',title='Private study' if hold else 'Data-driven page',status='Design study',markdown='PRIVATE_STUDY' if hold else 'PUBLIC_CANDIDATE',images=[dict(artifact_id=image,alt='Diagram',caption='Design visualization',role='hero')],related=[],disclosure='hold' if hold else 'candidate',placement='page',source_artifact_id=source)
        result=self.pages.save(req);return req,result
    def test_native_data_drives_preview_and_is_not_automatically_published(self):
        req,result=self.page();self.assertEqual(self.pages.save(req),result)
        preview=self.pages.preview(self.pid,self.sid,hostname='another.example')
        self.assertTrue(preview['preview_only']);self.assertTrue(Path(preview['entry_file']).is_file());self.assertIn('another.example/index.html',{p['path'] for p in preview['files']});self.assertIn('data:image/png;base64,',preview['html'])
        self.assertIn('PUBLIC_CANDIDATE',preview['html']);self.assertNotIn('<script>',preview['html'])
        normal=self.service.preview(self.pid,self.sid,'another.example');self.assertIn('PUBLIC_CANDIDATE',normal['html'])
    def test_hold_is_excluded_and_web_boundary_does_not_disclose_it(self):
        self.page();req,_=self.page(True)
        preview=self.pages.preview(self.pid,self.sid);self.assertNotIn('PRIVATE_STUDY',preview['html']);self.assertFalse(any('study.example' in f['path'] for f in preview['files']))
        held=self.pages.preview(self.pid,self.sid,'hold');self.assertIn('PRIVATE_STUDY',held['html']);self.assertEqual(len(held['pages']),1)
        web=PublicationPages(ProjectPublications(self.node,self.cms,boundary='private-network'))
        self.assertEqual(len(web.list(self.pid,self.sid)['pages']),1)
        with self.assertRaises(ValidationError):web.preview(self.pid,self.sid,'hold')
        req=dict(req,expected_head=self.head(),operation_id=str(uuid4()),disclosure='candidate')
        with self.assertRaises(ValidationError):self.pages.save(req)
    def test_changed_source_privacy_hides_derived_page_from_web(self):
        req,_=self.page();ws,_,files,entities,_,_=self.service._snapshot(self.pid);aid=req['source_artifact_id'];meta=dict(entities[aid],privacy='local-only')
        ws.apply({f'artifacts/{aid}/metadata.json':json.dumps(meta).encode()},author_name='owner',author_email='owner@example.test',message='Restrict source')
        web=PublicationPages(ProjectPublications(self.node,self.cms,boundary='private-network'));self.assertEqual(web.list(self.pid,self.sid)['pages'],[])
        with self.assertRaises(ValidationError):web.preview(self.pid,self.sid)
    def test_stale_edit_and_generic_forgery_are_rejected(self):
        req,result=self.page();changed=dict(req,operation_id=str(uuid4()),title='Changed')
        with self.assertRaises(ValidationError):self.pages.save(changed)
        value=dict(result['records'][0],id=str(uuid4()))
        with self.assertRaises(ValidationError):self.service.artifacts.workspace(self.pid).apply(self.service._record_changes(value),author_name='fake',author_email='fake@example.test',message='Forge')

    def test_edit_preserves_metadata_and_duplicate_hosts_cannot_overwrite_roots(self):
        req,result=self.page();meta=self.service._snapshot(self.pid)[3][req['page_id']]
        changed=dict(req,expected_head=self.head(),operation_id=str(uuid4()),markdown='Edited project data')
        self.pages.save(changed);self.assertEqual(self.service._snapshot(self.pid)[3][req['page_id']],meta)
        self.assertIn('Edited project data',self.pages.preview(self.pid,self.sid,hostname='another.example')['html'])
        collision=dict(changed,expected_head=self.head(),operation_id=str(uuid4()),page_id=str(uuid4()),slug='collision',hostname='proofofidea.cz')
        with self.assertRaises(ValidationError):self.pages.save(collision)

    def test_generated_list_rules_are_native_data_and_do_not_grant_publication(self):
        req,_=self.page();rule=dict(id='projects',title='Related data',source='pages',kind='all',sort='title',limit=10,layout='cards',include=[])
        changed=dict(req,expected_head=self.head(),operation_id=str(uuid4()),collections=[rule]);result=self.pages.save(changed)
        self.assertEqual(result['records'][0]['collections'],[rule]);self.assertEqual(self.pages.save(changed),result)
        bad=dict(changed,expected_head=self.head(),operation_id=str(uuid4()),collections=[dict(rule,limit=1000)])
        with self.assertRaises(ValidationError):self.pages.save(bad)

    def test_site_set_can_declare_an_arbitrary_proposed_domain_without_provider_effect(self):
        import copy
        config=copy.deepcopy(self.config);config['sites'][0]['hostname']='independent.example';config['sites'][0]['presentation']='standard'
        self.save(config=config);self.assertEqual(self.service.status(self.pid)['site_sets'][0]['config']['sites'][0]['hostname'],'independent.example')
        self.assertFalse(self.cms.deployment.binding_path.exists())


    def test_candidate_pages_generate_exact_unapproved_release_and_changes_block_approval(self):
        req,_=self.page();self.page(True)
        preview=self.service.preview(self.pid,self.sid,'another.example')
        result=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=preview['expected_head'],operation_id=str(uuid4()),input_digest=preview['input_digest'],approved=True))
        release=next(r for r in result['records'] if r['schema']=='fpw-publication-release-v1')
        self.assertIn('another.example',release['manifest']['hostnames']);self.assertNotIn('study.example',release['manifest']['hostnames'])
        snapshot=next(r for r in result['records'] if r['schema']=='fpw-publication-input-v1')['snapshot']
        self.assertIn('portfolio_asset_pins',snapshot);self.assertNotIn('portfolio_assets',snapshot)
        self.assertFalse(any(r['approved'] for r in self.service.status(self.pid)['releases']))
        exact=self.service.release_preview(self.pid,self.sid,release['id'],'another.example');self.assertIn('data:image/png;base64,',exact['html']);self.assertNotIn('PRIVATE_STUDY',exact['html'])
        self.pages.save(dict(req,expected_head=self.head(),operation_id=str(uuid4()),markdown='Changed after generation'))
        approval=dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),release_artifact_id=release['id'],release_id=release['release_id'],approved=True)
        with self.assertRaises(ValidationError):self.service.approve(approval)

    def test_native_candidate_release_approval_reclassifies_only_rendered_assets(self):
        req,_=self.page();held,_=self.page(True);preview=self.service.preview(self.pid,self.sid,'another.example')
        result=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=preview['expected_head'],operation_id=str(uuid4()),input_digest=preview['input_digest'],approved=True))
        release=next(r for r in result['records'] if r['schema']=='fpw-publication-release-v1')
        self.service.approve(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),release_artifact_id=release['id'],release_id=release['release_id'],approved=True))
        state=self.service._snapshot(self.pid)
        self.assertTrue(all(state[3][a]['privacy']=='public' for a in release['asset_ids'].values()))
        self.assertEqual(state[3][req['source_artifact_id']]['privacy'],'project');self.assertEqual(state[3][held['source_artifact_id']]['privacy'],'local-only')

    def test_graph_build_recovers_pinned_assets_without_import_or_public_approval(self):
        from tests.test_publication_cms import Crash
        self.page();preview=self.service.preview(self.pid,self.sid,'another.example');request=dict(project_id=self.pid,site_set_id=self.sid,expected_head=preview['expected_head'],operation_id=str(uuid4()),input_digest=preview['input_digest'],approved=True)
        self.service.checkpoint=lambda stage: (_ for _ in ()).throw(Crash()) if stage=='project-input-prepared' else None
        with self.assertRaises(Crash):self.service.generate(request)
        self.service.checkpoint=lambda stage:None;result=self.service.generate(request);head=self.head()
        self.assertEqual(self.service.generate(request),result);self.assertEqual(self.head(),head)
        self.assertFalse(any(r['approved'] for r in self.service.status(self.pid)['releases']))

    def test_exact_graph_release_reaches_existing_deployer_with_candidate_routing(self):
        from tests.test_publication_cms import FakeCloudflare
        self.page();self.page(True);preview=self.service.preview(self.pid,self.sid,'another.example')
        result=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=preview['expected_head'],operation_id=str(uuid4()),input_digest=preview['input_digest'],approved=True));release=next(r for r in result['records'] if r['schema']=='fpw-publication-release-v1')
        self.service.approve(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),release_artifact_id=release['id'],release_id=release['release_id'],approved=True))
        self.cms.deployment_configure(dict(portal_id='main',provider='cloudflare',account_id='a'*32,worker_name='publication',api_token='x'*32));transport=FakeCloudflare();self.cms.deployment.transport=transport
        self.service.target_configure(dict(project_id=self.pid,site_set_id=self.sid,allowed_hostnames=release['manifest']['hostnames'],confirmed=True))
        scope=dict(project_id=self.pid,site_set_id=self.sid,release_artifact_id=release['id']);plan=self.service.deployment('preview',scope)
        self.service.deployment('confirm',dict(scope,operation_id=str(uuid4()),preview_sha256=plan['preview_sha256'],approved=True))
        call=next(c for c in transport.calls if c[0]=='deploy');self.assertIn('another.example',call[4]);self.assertNotIn('study.example',call[4]);self.assertEqual(call[5],release['release_id'])


    def test_preview_html_contains_only_selected_host_content_and_styles(self):
        files={'portal.example/index.html':b'<html><head><style>.portal-only{color:red}</style></head><body><h1>PORTAL BODY</h1></body></html>',
               'hub.example/index.html':b'<html><head><style>.hub-only{color:blue}</style></head><body><h1>HUB BODY</h1><a href="https://panel.example/">Related panel link</a></body></html>',
               'panel.example/index.html':b'<html><head><style>.panel-only{color:green}</style></head><body><h1>PANEL BODY</h1></body></html>'}
        html=PublicationPages._combined(files,'candidate','hub.example')
        self.assertIn('HUB BODY',html);self.assertIn('.hub-only',html);self.assertNotIn('PORTAL BODY',html);self.assertNotIn('PANEL BODY',html);self.assertNotIn('.portal-only',html);self.assertNotIn('.panel-only',html)
        self.assertNotIn(':has(',html);self.assertIn('Related panel link',html);self.assertNotIn('href="https://panel.example/"',html)

    def test_pooled_images_follow_the_configured_release_budget(self):
        import copy
        from unittest.mock import patch
        from spikes import publication_release as releases
        req,_=self.page();state,site=self.service._site(self.pid,self.sid)
        state=list(state);state[3]=dict(state[3]);state[4]=dict(state[4]);original=state[4][req['page_id']]
        for index in range(1,5):
            value=copy.deepcopy(original);value.update(id=str(uuid4()),slug='budget-'+str(index),hostname='budget-'+str(index)+'.example')
            state[4][value['id']]=value;state[3][value['id']]=dict(state[3][original['id']],id=value['id'])
        counter=iter(range(5))
        def raw(*args):
            # Distinct six-MiB assets, with the original PNG dimensions/header.
            return PNG+bytes([next(counter)])*(6*1024*1024-len(PNG))
        # Three source pages total 18 MiB, which fits the native 25-MiB release.
        first=list(state);first[4]={k:v for k,v in state[4].items() if v.get('schema')!='fpw-publication-page-v1' or v['slug'] in {original['slug'],'budget-1','budget-2'}}
        with patch.object(releases,'MAX_RELEASE',25*1024*1024),patch.object(self.pages,'_raw',side_effect=lambda *args:PNG if args[1]==original['source_pin'] else raw()):
            self.assertEqual(len(self.pages.projection(tuple(first),site,'candidate')[2]),3)
        counter=iter(range(5))
        with patch.object(releases,'MAX_RELEASE',25*1024*1024),patch.object(self.pages,'_raw',side_effect=lambda *args:PNG if args[1]==original['source_pin'] else raw()):
            with self.assertRaises(ValidationError):self.pages.projection(tuple(state),site,'candidate')
        counter=iter(range(5))
        with patch.object(releases,'MAX_RELEASE',64*1024*1024),patch.object(self.pages,'_raw',side_effect=lambda *args:PNG if args[1]==original['source_pin'] else raw()):
            self.assertEqual(len(self.pages.projection(tuple(state),site,'candidate')[2]),5)
