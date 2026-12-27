# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Resumable import of declarative site-graph data using native project writers."""
import json
from pathlib import Path
from uuid import UUID,uuid5

from spikes.metadata import require,uuid
from spikes.source_import import Sources
from spikes.publication_pages import PublicationPages
from spikes import publication_release as releases


class SiteGraphImport:
    def __init__(self,service):self.service=service

    def apply(self,plan,operation_id):
        require(isinstance(plan,dict) and set(plan)=={'schema','project_id','site_set_id','expected_head','sources','pages'}
            and plan['schema']=='fpw-site-graph-import-v1','Unsupported site graph import plan')
        uuid(operation_id);pid=plan['project_id'];uuid(pid);uuid(plan['site_set_id'])
        self.service._authorize(pid,write=True)
        require(isinstance(plan['sources'],list) and 0<=len(plan['sources'])<=128 and isinstance(plan['pages'],list) and 0<len(plan['pages'])<=32,'Import size exceeds limits')
        raw=releases.encoded(plan);require(len(raw)<=32*1024*1024,'Import plan exceeds limits')
        root=self.service.cms._root()/'publication-graph-imports';root.mkdir(mode=0o700,exist_ok=True)
        require(root.resolve()==root,'Unsafe graph import journal')
        path=root/(operation_id+'.json');digest=releases.digest(raw)
        def save(value):releases.atomic_write(path,releases.encoded(value))
        child=lambda name:str(uuid5(UUID(operation_id),name))
        with self.service.cms._writer():
            if path.exists():
                intent=json.loads(releases.read_file(path,40*1024*1024));require(intent['sha256']==digest and intent['actor']==self.service.user_id,'Import operation belongs to another request')
            else:
                require(self.service._snapshot(pid)[1]==plan['expected_head'],'Import preview is stale')
                intent=dict(schema='fpw-site-graph-import-intent-v1',sha256=digest,actor=self.service.user_id,plan=plan,steps={});save(intent)
                self.service.checkpoint('site-graph-import-prepared')
            if intent.get('receipt'):return intent['receipt']
            head=plan['expected_head']
            chunks=[plan['sources'][i:i+20] for i in range(0,len(plan['sources']),20)]
            for index,chunk in enumerate(chunks):
                key='sources' if len(chunks)==1 else 'sources-'+str(index)
                if key not in intent['steps']:
                    requests=[]
                    for item in chunk:
                        require('project_id' not in item and 'base_head' not in item,'Source scope belongs to the import')
                        requests.append(dict(item,project_id=pid,base_head=head))
                    receipt=Sources(self.service.node).import_sources(requests,child(key),author_id=self.service.user_id,importer_name='workspace-native-import',checkpoint=self.service.checkpoint)
                    intent['steps'][key]=receipt;save(intent);self.service.checkpoint('site-graph-sources-imported')
                head=intent['steps'][key]['commit_id']
            pages=PublicationPages(self.service)
            for i,page in enumerate(plan['pages']):
                key='page-'+str(i)
                if key not in intent['steps']:
                    require(not {'project_id','site_set_id','expected_head','operation_id'}&set(page),'Page scope belongs to the import')
                    request=dict(page,project_id=pid,site_set_id=plan['site_set_id'],expected_head=head,operation_id=child(key))
                    result=pages.save(request);intent['steps'][key]=result;save(intent);self.service.checkpoint('site-graph-page-imported')
                head=intent['steps'][key]['commit_id']
            intent['receipt']=dict(project_id=pid,site_set_id=plan['site_set_id'],commit_id=head,operation_id=operation_id,
                source_count=len(plan['sources']),page_count=len(plan['pages']),public_approval=False,cutover=False,deployment=False)
            save(intent);return intent['receipt']


def main(argv=None):
    import argparse
    from spikes.project_publication import ProjectPublications
    from spikes.publication_cms import PublicationCms
    parser=argparse.ArgumentParser(description='Import a reviewed site graph as private project data; never publishes')
    parser.add_argument('--node',required=True,type=Path);parser.add_argument('--state',required=True,type=Path)
    parser.add_argument('--plan',required=True,type=Path);parser.add_argument('--operation-id',required=True);parser.add_argument('--confirm',action='store_true')
    args=parser.parse_args(argv);require(args.confirm,'Explicit import confirmation is required')
    plan=json.loads(releases.read_file(args.plan,32*1024*1024));service=ProjectPublications(args.node,PublicationCms(args.state))
    print(json.dumps(SiteGraphImport(service).apply(plan,args.operation_id),indent=2));return 0


if __name__=='__main__':raise SystemExit(main())
