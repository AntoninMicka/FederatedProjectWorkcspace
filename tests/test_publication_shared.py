# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import json
import unittest
from uuid import uuid4
from spikes.metadata import ValidationError
from spikes.publication_shared import SharedContent, LOADER
from spikes.publication_schema import schema
from spikes import publication_release as releases
from tests import test_project_publication as fixtures
from tests import test_publication_pages as page_fixtures


class SharedContentTests(unittest.TestCase):
    setUp=page_fixtures.PublicationPageTests.setUp
    head=fixtures.ProjectPublicationTests.head
    save=fixtures.ProjectPublicationTests.save
    generate=fixtures.ProjectPublicationTests.generate
    approve=fixtures.ProjectPublicationTests.approve
    source=page_fixtures.PublicationPageTests.source
    page=page_fixtures.PublicationPageTests.page

    def test_domain_tree_uses_nearest_listed_parent_and_label_boundaries(self):
        from spikes.publication_shared import directory_parents
        hosts=['room.home.example.cz','other.cz','example.cz','home.example.cz','notexample.cz','missing.co.uk']
        self.assertEqual(directory_parents(hosts),[3,None,None,2,None,None])
        item=dict(kind='list',payload=dict(text='Directory',items=[dict(label=h,url='https://'+h+'/',description='<script>unsafe</script>') for h in hosts]))
        html=SharedContent.static(item,tree=True)
        self.assertIn('aria-label="Hlavní domény"',html)
        self.assertIn('aria-label="Poddomény"',html)
        self.assertEqual(html.count('<a href='),len(hosts))
        self.assertNotIn('<script>',html)

    def item(self,**changes):
        request=dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),item_id=str(uuid4()),title='Navigation',kind='header',versioned=True,payload=dict(text='Shared heading',items=[dict(label='Home',url='https://proofofidea.cz/',description='')]))
        request.update(changes);result=SharedContent(self.service).save(request)
        return request,result

    def configure(self,aid=None,**changes):
        req=dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),hostname='content.example.cz',bindings={} if aid is None else {'proofofidea.cz':{'header':[aid]}})
        req.update(changes);return SharedContent(self.service).configure(req)

    def update(self,request,**changes):
        return dict(request,expected_head=self.head(),operation_id=str(uuid4()),**changes)

    def test_native_history_replay_stale_and_fixed_mode(self):
        req,result=self.item();shared=SharedContent(self.service)
        self.assertEqual(shared.save(req),result)
        changed=self.update(req,title='Second heading');second=shared.save(changed)['records'][0]
        self.assertEqual(second['revision'],2);self.assertEqual(second['history'],[{k:result['records'][0][k] for k in ('revision','title','payload')}])
        with self.assertRaises(ValidationError):shared.save(dict(changed,operation_id=str(uuid4())))
        with self.assertRaises(ValidationError):shared.save(self.update(req,versioned=False))
        req,_=self.item(versioned=False);value=shared.save(self.update(req,title='Replacement'))['records'][0]
        self.assertEqual(value['history'],[]);self.assertEqual(value['revision'],2)

    def test_preview_static_release_dynamic_and_changes_require_new_approval(self):
        req,_=self.item();self.configure(req['item_id'])
        preview=self.service.preview(self.pid,self.sid,'proofofidea.cz')
        self.assertIn('Shared heading',preview['html'])
        _,_,release=self.generate();state=self.service._snapshot(self.pid)
        _,_,materialized=self.service._materialize_release(state,release);files=dict(materialized.contents)
        html=files['proofofidea.cz/index.html'].decode()
        self.assertIn('data-shared-url="/_shared/content.example.cz/artifacts/'+req['item_id']+'/latest.json"',html)
        self.assertIn('src="/_shared/content.example.cz/runtime.js"',html);self.assertNotIn('Shared heading',html)
        self.assertIn(b"cache:'no-store'",files['content.example.cz/runtime.js'])
        public=json.loads(files['content.example.cz/artifacts/'+req['item_id']+'/latest.json'])
        self.assertEqual(public['payload']['text'],'Shared heading');self.assertNotIn('history',public)
        self.assertIn('Shared heading',self.service.release_preview(self.pid,self.sid,release['id'],'proofofidea.cz')['html'])
        SharedContent(self.service).save(self.update(req,title='Edited'))
        with self.assertRaisesRegex(ValidationError,'Shared library changed'):self.approve(release)

    def test_content_only_update_preserves_all_website_bytes(self):
        req,_=self.item();self.configure(req['item_id']);_,_,baseline=self.generate()
        old=dict(self.service._materialize_release(self.service._snapshot(self.pid),baseline)[2].contents)
        SharedContent(self.service).save(self.update(req,payload=dict(text='Latest live heading',items=[])))
        scope=dict(hostname='content.example.cz',baseline_release_id=baseline['release_id'])
        state,_,_,identity,_=self.service._inputs(self.pid,self.sid,scope)
        result=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=state[1],operation_id=str(uuid4()),input_digest=identity,publication_scope=scope,approved=True))
        new=next(v for v in result['records'] if v['schema']==schema('release'))
        files=dict(self.service._materialize_release(self.service._snapshot(self.pid),new)[2].contents)
        for path,raw in old.items():
            if not path.startswith('content.example.cz/'):self.assertEqual(raw,files[path])
        self.assertIn(b'Latest live heading',files['content.example.cz/artifacts/'+req['item_id']+'/latest.json'])
        self.approve(new)

    def test_library_only_release_updates_runtime_styles_and_bindings_preserving_two_pages(self):
        from unittest.mock import patch
        import spikes.publication_shared as shared
        self.page();self.configure(layout='generic');_,_,baseline=self.generate()
        old=dict(self.service._materialize_release(self.service._snapshot(self.pid),baseline)[2].contents)
        header,_=self.item(payload=dict(text='One shared change',items=[]))
        self.configure(layout='generic',defaults=dict(header=[header['item_id']],navigation=[]))
        scope=dict(hostname='content.example.cz',baseline_release_id=baseline['release_id'])
        with patch.object(shared,'LOADER',shared.LOADER+'\n// updated implementation'),patch.object(shared,'LAYOUT_CSS',shared.LAYOUT_CSS+'\nbody{font-size:20px}'):
            state,_,_,identity,_=self.service._inputs(self.pid,self.sid,scope)
            result=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=state[1],operation_id=str(uuid4()),input_digest=identity,publication_scope=scope,approved=True))
            release=next(v for v in result['records'] if v['schema']==schema('release'))
            files=dict(self.service._materialize_release(self.service._snapshot(self.pid),release)[2].contents)
            self.approve(release)
        for path,raw in old.items():
            if not path.startswith('content.example.cz/'):self.assertEqual(files[path],raw,path)
        config=json.loads(files['content.example.cz/bindings.json'])
        for host in ('proofofidea.cz','another.example'):
            self.assertEqual(config['bindings'][host]['header'],[header['item_id']])
            self.assertEqual(config['bindings'][host]['navigation'],[])
            self.assertIn(b'data-shared-library="content.example.cz"',files[host+'/index.html'])
            preview=self.service.release_preview(self.pid,self.sid,release['id'],host)['html']
            self.assertIn('One shared change',preview)
            self.assertNotIn('data-shared-kind="list"',preview)
        for name in ('runtime.js','layout.css','bindings.json'):
            self.assertNotEqual(old['content.example.cz/'+name],files['content.example.cz/'+name])

    def test_scoped_page_includes_matching_css_without_overwriting_shared_baseline(self):
        from unittest.mock import patch
        from spikes.publication_shared import LAYOUT_CSS,layout_asset
        self.configure(layout='generic')
        with patch('spikes.publication_shared.LAYOUT_CSS',':root{color-scheme:light}body{color:black}'):
            _,_,baseline=self.generate()
            old=dict(self.service._materialize_release(self.service._snapshot(self.pid),baseline)[2].contents)
        scope=dict(hostname='proofofidea.cz',baseline_release_id=baseline['release_id'])
        state,_,_,identity,_=self.service._inputs(self.pid,self.sid,scope)
        result=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=state[1],operation_id=str(uuid4()),input_digest=identity,publication_scope=scope,approved=True))
        release=next(v for v in result['records'] if v['schema']==schema('release'))
        files=dict(self.service._materialize_release(self.service._snapshot(self.pid),release)[2].contents)
        dependency='content.example.cz/'+layout_asset()
        self.assertNotIn(dependency,old)
        self.assertEqual(files[dependency],LAYOUT_CSS.encode())
        self.assertIn(('/_shared/'+dependency).encode(),files['proofofidea.cz/index.html'])
        self.assertIn(b'<details class="shared-directory">',files['proofofidea.cz/index.html'])
        for path,raw in old.items():
            if not path.startswith('proofofidea.cz/'):
                self.assertEqual(files[path],raw,path)
        altered=json.loads(json.dumps(release))
        next(a for a in altered['manifest']['assets'] if a['path']==dependency)['size']+=1
        with self.assertRaisesRegex(ValidationError,'Single-domain publication changed another website'):
            self.service._current(self.service._snapshot(self.pid),altered)
        self.approve(release)
        # A later library-only refresh must retain versions still used by pages.
        scope=dict(hostname='content.example.cz',baseline_release_id=release['release_id'])
        state,_,_,identity,_=self.service._inputs(self.pid,self.sid,scope)
        result=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=state[1],operation_id=str(uuid4()),input_digest=identity,publication_scope=scope,approved=True))
        library=next(v for v in result['records'] if v['schema']==schema('release'))
        refreshed=dict(self.service._materialize_release(self.service._snapshot(self.pid),library)[2].contents)
        for path,raw in files.items():
            if not path.startswith('content.example.cz/') or '/styles/' in path:
                self.assertEqual(refreshed[path],raw,path)
        self.approve(library)

    def test_invalid_bindings_urls_logo_privacy_and_generic_forgery(self):
        req,result=self.item();self.configure(req['item_id'])
        for changes in [dict(hostname='proofofidea.cz'),dict(bindings={'unknown.example':{'header':[req['item_id']]}}),dict(bindings={'proofofidea.cz':{'footer':[req['item_id']]}})]:
            with self.assertRaises(ValidationError):self.configure(**changes)
        for url in ('javascript:alert(1)','http://example.test/','https://user:pass@example.test/'):
            with self.assertRaises(ValidationError):self.item(payload=dict(text='Unsafe',items=[dict(label='X',url=url,description='')]))
        aid=self.source('logo.png',page_fixtures.PNG,'local-only')
        with self.assertRaises(ValidationError):self.item(kind='logo',payload=dict(artifact_id=aid,alt='Logo',url=''))
        value=dict(result['records'][0],title='Forgery')
        with self.assertRaises(ValidationError):self.service.artifacts.workspace(self.pid).apply(self.service._record_changes(value),author_name='Fake',author_email='fake@example.test',message='Forge shared item')

    def test_png_is_pinned_and_draft_history_is_not_public(self):
        aid=self.source('logo.png',page_fixtures.PNG);req,_=self.item(kind='logo',payload=dict(artifact_id=aid,alt='Company',url='https://proofofidea.cz/'))
        self.configure(bindings={'proofofidea.cz':{'logo':[req['item_id']]}})
        _,_,release=self.generate();files=dict(self.service._materialize_release(self.service._snapshot(self.pid),release)[2].contents)
        public=json.loads(files['content.example.cz/artifacts/'+req['item_id']+'/latest.json'])
        self.assertNotIn(aid,json.dumps(public));self.assertIn('https://content.example.cz/assets/',public['payload']['src'])
        self.assertEqual(page_fixtures.PNG,files['content.example.cz/assets/'+releases.digest(page_fixtures.PNG)+'.png'])


    def test_existing_header_and_footer_are_replaced_without_duplicate_sections(self):
        import tempfile
        from pathlib import Path
        header,_=self.item();footer,_=self.item(kind='footer',title='Footer',payload=dict(text='Shared footer',items=[]))
        self.configure(bindings={'proofofidea.cz':{'header':[header['item_id']],'footer':[footer['item_id']]}})
        state,site=self.service._site(self.pid,self.sid)
        shared=SharedContent(self.service)
        snapshot=dict(context=dict(project_id=self.pid),shared_content=shared.projection(state,site))
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);page=root/'proofofidea.cz'/'index.html';page.parent.mkdir()
            page.write_text('<html><body><header>Old header</header><main>Page</main><footer>Old footer</footer></body></html>')
            shared.render(root,snapshot,preview=True);html=page.read_text()
            self.assertEqual(html.count('<header'),1);self.assertEqual(html.count('<footer'),1)
            self.assertNotIn('Old header',html);self.assertNotIn('Old footer',html)
            self.assertIn('Shared heading',html);self.assertIn('Shared footer',html)

    def test_reader_cannot_write_and_crash_replay_is_idempotent(self):
        from tests import test_project_relation_resolver as fixtures2
        from spikes.administration import AccessDenied
        from spikes.project_publication import ProjectPublications
        from tests.test_publication_cms import Crash
        _,_,uid=fixtures2.HierarchyResolverTests.member(self,{self.pid:'reader'})
        req,_=self.item()
        reader=SharedContent(ProjectPublications(self.node,self.cms,user_id=uid))
        self.assertEqual(len(reader.list(self.pid,self.sid)['items']),1)
        with self.assertRaises(AccessDenied):reader.save(self.update(req))
        changed=self.update(req,title='After crash')
        def stop(point):
            if point=='ref-updated':raise Crash()
        self.service.checkpoint=stop
        try:SharedContent(self.service).save(changed)
        except Crash:pass
        self.service.checkpoint=lambda _:None
        result=SharedContent(self.service).save(changed)
        self.assertEqual(result,SharedContent(self.service).save(changed))
        self.assertEqual(result['records'][0]['revision'],2)

    def test_generated_directory_uses_descriptions_and_excludes_hold_and_content(self):
        from spikes.publication_shared import generated_id
        page,_=self.page();self.page(True);page=dict(page,description='A clear description',expected_head=self.head(),operation_id=str(uuid4()));self.pages.save(page)
        self.configure()
        shared=SharedContent(self.service);before=self.head();data=shared.list(self.pid,self.sid)
        self.assertEqual(self.head(),before,'Reading generated items must not write the project')
        directory=next(v for v in data['generated_items'] if v['id']==generated_id(self.sid,'directory'))
        self.assertEqual(next(v for v in directory['payload']['items'] if v['url']=='https://another.example/')['description'],'A clear description')
        self.assertNotIn('study.example',json.dumps(directory));self.assertNotIn('content.example.cz',json.dumps(directory))
        self.assertTrue(any(v['url']=='https://proofofidea.cz/' for v in directory['payload']['items']))
        with self.assertRaisesRegex(ValidationError,'read-only'):self.item(item_id=directory['id'],kind='list')
        self.pages.save(dict(page,description='Changed description',expected_head=self.head(),operation_id=str(uuid4())))
        changed=next(v for v in shared.list(self.pid,self.sid)['generated_items'] if v['id']==directory['id'])
        self.assertNotEqual(directory['payload'],changed['payload']);self.assertEqual(directory['id'],changed['id'])

    def test_generic_layout_inherits_common_elements_and_domain_can_override_them(self):
        from spikes.publication_shared import generated_id
        page,_=self.page();header,_=self.item();self.configure(layout='generic',defaults={'header':[header['item_id']]},bindings={'another.example':{'header':[]}})
        root=self.service.preview(self.pid,self.sid,'proofofidea.cz')['html'];child=self.service.preview(self.pid,self.sid,'another.example')['html']
        self.assertIn('class="shared-layout"',root);self.assertIn('Shared heading',root);self.assertNotIn('Shared heading',child)
        self.assertIn('PUBLIC_CANDIDATE',child);self.assertIn('Weby a poddomény',child)
        self.assertIn('proofofidea.cz',SharedContent(self.service).list(self.pid,self.sid)['items'][0]['used_by'])
        self.assertNotIn('another.example',SharedContent(self.service).list(self.pid,self.sid)['items'][0]['used_by'])
        _,_,release=self.generate();files=dict(self.service._materialize_release(self.service._snapshot(self.pid),release)[2].contents)
        from spikes.publication_shared import layout_asset
        self.assertIn(('/_shared/content.example.cz/'+layout_asset()).encode(),files['another.example/index.html'])
        self.assertNotIn(b'body{color:black}',files['another.example/index.html'])
        self.assertIn(b'PUBLIC_CANDIDATE',files['another.example/index.html'])
        directory=json.loads(files['content.example.cz/artifacts/'+generated_id(self.sid,'directory')+'/latest.json'])
        self.assertTrue(directory['payload']['items'])
        exact=self.service.release_preview(self.pid,self.sid,release['id'],'another.example')['html']
        self.assertIn('.shared-layout',exact);self.assertIn('class="shared-layout"',exact);self.assertIn('Weby a poddomény',exact)

    def test_layout_and_defaults_validation_and_legacy_requests_preserve_new_settings(self):
        header,_=self.item();self.configure(layout='generic',defaults={'header':[header['item_id']]})
        self.configure(bindings={'proofofidea.cz':{}})
        lib=SharedContent(self.service).list(self.pid,self.sid)['library']
        self.assertEqual(lib['layout'],'generic');self.assertEqual(lib['defaults']['header'],[header['item_id']])
        for fields in (dict(layout='unknown'),dict(layout=[]),dict(defaults={'footer':[header['item_id']]}),dict(defaults={'unknown':[]})):
            with self.assertRaises(ValidationError):self.configure(**fields)

    def test_generated_content_update_keeps_published_page_html_unchanged(self):
        from spikes.publication_shared import generated_id
        page,_=self.page();self.configure(layout='generic');_,_,baseline=self.generate()
        old=dict(self.service._materialize_release(self.service._snapshot(self.pid),baseline)[2].contents)
        self.pages.save(dict(page,description='New public description',expected_head=self.head(),operation_id=str(uuid4())))
        scope=dict(hostname='content.example.cz',baseline_release_id=baseline['release_id']);state,_,_,identity,_=self.service._inputs(self.pid,self.sid,scope)
        result=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=state[1],operation_id=str(uuid4()),input_digest=identity,publication_scope=scope,approved=True))
        release=next(v for v in result['records'] if v['schema']==schema('release'))
        files=dict(self.service._materialize_release(self.service._snapshot(self.pid),release)[2].contents)
        self.assertEqual(old['another.example/index.html'],files['another.example/index.html'])
        self.assertIn(b'New public description',files['content.example.cz/artifacts/'+generated_id(self.sid,'directory')+'/latest.json'])
        self.approve(release)

    def test_selected_root_content_excludes_old_template_and_preserves_nested_cards(self):
        from spikes.publication_shared import selected_article
        html='<p>Old presentation</p><article id="root"><h2>Title</h2><article class="card">Nested card</article><p>Text</p></article><p>Other content</p>'
        selected=selected_article(html,'root');self.assertIn('Nested card',selected);self.assertNotIn('Old presentation',selected);self.assertNotIn('Other content',selected)
        with self.assertRaises(ValidationError):selected_article(html,'missing')
        req,_=self.page();self.configure(layout='generic')
        with self.assertRaises(ValidationError):self.configure(layout='generic',content_pages={'proofofidea.cz':req['page_id']})

    def test_publishing_dependent_page_requires_existing_shared_files(self):
        header,_=self.item();self.configure(header['item_id'],layout='generic')
        with self.assertRaisesRegex(ValidationError,'shared library'):
            self.service._inputs(self.pid,self.sid,dict(hostname='proofofidea.cz',baseline_release_id=None))
        _,_,baseline=self.generate()
        self.service._inputs(self.pid,self.sid,dict(hostname='proofofidea.cz',baseline_release_id=baseline['release_id']))
        other,_=self.item(title='Unpublished shared header')
        self.configure(other['item_id'],layout='generic')
        with self.assertRaisesRegex(ValidationError,'shared library'):
            self.service._inputs(self.pid,self.sid,dict(hostname='proofofidea.cz',baseline_release_id=baseline['release_id']))
