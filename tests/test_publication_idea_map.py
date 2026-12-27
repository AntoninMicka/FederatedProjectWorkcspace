# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
import copy
import unittest
from uuid import uuid4
from tests import test_publication_pages as fixtures
from tests import test_publication_shared as shared_fixtures
from tests.test_publication_cms import Crash
from spikes.publication_idea_map import validate
from spikes.metadata import ValidationError


def graph():return dict(nodes=[dict(id='parent',title='Parent <safe>',idea_state='experiment',page_slug='example'),dict(id='idea',title='A new idea',idea_state='concept',page_slug=None)],edges=[dict(source='parent',target='idea',type='thematic',confirmed=False)])


class IdeaMapTests(unittest.TestCase):
    setUp=fixtures.PublicationPageTests.setUp
    head=fixtures.PublicationPageTests.head
    save=fixtures.PublicationPageTests.save
    source=fixtures.PublicationPageTests.source
    page=fixtures.PublicationPageTests.page
    configure=shared_fixtures.SharedContentTests.configure

    def install(self):
        self.configure(layout='generic',defaults={});req,_=self.page();req.update(expected_head=self.head(),operation_id=str(uuid4()),idea_map=graph());result=self.pages.save(req);return req,result

    def test_native_map_frozen_release_inert_preview_preservation_and_crash_replay(self):
        req,result=self.install();self.assertEqual(result,self.pages.save(req))
        preview=self.service.preview(self.pid,self.sid,'another.example');self.assertIn('Témata a kanonické odkazy',preview['html']);self.assertNotIn('<script',preview['html']);self.assertIn('Parent &lt;safe&gt;',preview['html'])
        generated=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),input_digest=preview['input_digest'],approved=True));release=next(r for r in generated['records'] if r['schema']=='fpw-publication-release-v1');files=dict(self.service._materialize_release(self.service._snapshot(self.pid),release)[2].contents)
        self.assertIn(b'/idea-map.js',files['another.example/index.html']);self.assertIn('another.example/idea-map.js',files);self.assertFalse(any(k.endswith('/idea-map.js') and not k.startswith('another.example/') for k in files))
        frozen=self.service.release_preview(self.pid,self.sid,release['id'],'another.example')['html']
        changed=dict(req,expected_head=self.head(),operation_id=str(uuid4()),markdown='New text');changed.pop('idea_map')
        def fail(stage):
            if stage=='ref-updated':raise Crash()
        self.service.checkpoint=fail
        with self.assertRaises(Crash):self.pages.save(changed)
        self.service.checkpoint=lambda stage:None
        self.pages.save(changed);self.assertEqual(self.service._snapshot(self.pid)[4][req['page_id']]['idea_map'],graph())
        self.assertEqual(self.service.release_preview(self.pid,self.sid,release['id'],'another.example')['html'],frozen)
        self.pages.save(dict(changed,expected_head=self.head(),operation_id=str(uuid4()),idea_map=None))
        self.assertNotIn('idea_map',self.service._snapshot(self.pid)[4][req['page_id']])
        self.assertEqual(self.service.release_preview(self.pid,self.sid,release['id'],'another.example')['html'],frozen)

    def test_protected_missing_targets_and_invalid_graph_fail_without_commit(self):
        self.configure(layout='generic',defaults={});req,_=self.page();held,_=self.page(True)
        for slug in ('study','does-not-exist'):
            value=graph();value['nodes'][0]['page_slug']=slug;head=self.head()
            with self.assertRaises(ValidationError):self.pages.save(dict(req,expected_head=head,operation_id=str(uuid4()),idea_map=value))
            self.assertEqual(self.head(),head)
        for change in ('duplicate','dangling','type','state','extra'):
            v=graph()
            if change=='duplicate':v['nodes'].append(copy.deepcopy(v['nodes'][0]))
            if change=='dangling':v['edges'][0]['target']='missing'
            if change=='type':v['edges'][0]['confirmed']='yes'
            if change=='state':v['nodes'][0]['idea_state']='published'
            if change=='extra':v['nodes'][0]['url']='javascript:alert(1)'
            with self.subTest(change=change),self.assertRaises(ValueError):validate(v)

    def test_graph_change_invalidates_old_approval(self):
        req,_=self.install();preview=self.service.preview(self.pid,self.sid,'another.example')
        generated=self.service.generate(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),input_digest=preview['input_digest'],approved=True));release=next(r for r in generated['records'] if r['schema']=='fpw-publication-release-v1')
        value=graph();value['edges'][0]['confirmed']=True
        self.pages.save(dict(req,expected_head=self.head(),operation_id=str(uuid4()),idea_map=value))
        with self.assertRaises(ValidationError):self.service.approve(dict(project_id=self.pid,site_set_id=self.sid,expected_head=self.head(),operation_id=str(uuid4()),release_artifact_id=release['id'],release_id=release['release_id'],approved=True))
