# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Explicit, previewed page moves and typed alias controls."""
JS=r'''
const routingPane=document.createElement('details');routingPane.id='publication-routing';
function routingNode(tag,properties={},text=''){const node=document.createElement(tag);Object.assign(node,properties);node.textContent=text;return node;}
function routingInput(title,id,value,properties={}){const label=routingNode('label',{},title),input=routingNode('input',{id,value,...properties});label.append(input);routingPane.append(label);return input;}
routingPane.append(routingNode('summary',{},'Přesunout stránku a spravovat další adresy'),routingNode('p',{},'Jedna hlavní adresa, další adresy přesměrovávají na stejnou stránku. Změna se nejprve uloží do projektu.'));
routingInput('Doména','publication-route-host','',{maxLength:253}).setAttribute('list','publication-route-domains');routingPane.append(routingNode('datalist',{id:'publication-route-domains'}));
routingInput('Cesta','publication-route-path','/',{maxLength:512,placeholder:'/dashboard/'});
const routingKeep=routingNode('label'),routingCheck=routingNode('input',{id:'publication-route-keep',type:'checkbox',checked:true});routingKeep.append(routingCheck,document.createTextNode(' Zachovat původní adresu jako přesměrování'));routingPane.append(routingKeep);
routingPane.append(routingNode('h4',{},'Další adresy'),routingNode('div',{id:'publication-route-aliases'}),routingNode('button',{id:'publication-route-add',type:'button'},'Přidat adresu'),routingNode('button',{id:'publication-route-apply',type:'button'},'Zkontrolovat a uložit adresy'));
const routingMessage=routingNode('p',{id:'publication-route-message'});routingMessage.setAttribute('role','status');routingPane.append(routingMessage);
document.querySelector('#publication-view-content').append(routingPane);
function publicationAliasRow(alias={hostname:'',path:'/'}){
 const row=document.createElement('fieldset'),legend=document.createElement('legend');legend.textContent='Přesměrování';row.append(legend);
 for(const [key,labelText] of [['hostname','Doména aliasu'],['path','Cesta aliasu']]){const label=document.createElement('label'),input=document.createElement('input');label.textContent=labelText;input.dataset.routeField=key;input.setAttribute('aria-label',labelText);input.value=alias[key];input.maxLength=key==='hostname'?253:512;label.append(input);row.append(label);}
 const remove=document.createElement('button');remove.type='button';remove.textContent='Odebrat adresu';remove.addEventListener('click',()=>row.remove());row.append(remove);document.querySelector('#publication-route-aliases').append(row);
}
const routingShowPage=publicationShowPage;
publicationShowPage=function(page){
 routingShowPage(page);const ctx=publicationScope();routingPane.hidden=page.placement!=='page';
 document.querySelector('#publication-route-host').value=page.hostname;document.querySelector('#publication-route-path').value=page.path||'/';document.querySelector('#publication-route-keep').checked=true;
 document.querySelector('#publication-route-aliases').replaceChildren();for(const alias of page.aliases||[])publicationAliasRow(alias);
 const domains=document.querySelector('#publication-route-domains');domains.replaceChildren();for(const host of new Set([...cmsConfig.sites.map(s=>s.hostname),...(ctx.pageData?.pages||[]).map(p=>p.hostname)]))domains.append(new Option(host,host));
 document.querySelector('#publication-route-message').textContent='Hlavní adresa: https://'+page.hostname+(page.path||'/');
 for(const el of routingPane.querySelectorAll('input,button'))el.disabled=!ctx.status.can_edit;
 const exists=ctx.pageData?.pages.some(p=>p.id===page.id);document.querySelector('#publication-route-apply').disabled=!exists||!ctx.status.can_edit;
 document.querySelector('#publication-page-hostname').readOnly=Boolean(exists&&page.placement==='page');
};
document.querySelector('#publication-route-add').addEventListener('click',()=>publicationAliasRow());
document.querySelector('#publication-route-apply').addEventListener('click',async()=>{
 const ctx=publicationScope(),button=document.querySelector('#publication-route-apply'),message=document.querySelector('#publication-route-message');button.disabled=true;
 try{
  const selected=ctx.editPage?.id;const hostname=document.querySelector('#publication-route-host').value.trim(),path=document.querySelector('#publication-route-path').value.trim(),keep_previous=document.querySelector('#publication-route-keep').checked;
  const aliases=[...document.querySelector('#publication-route-aliases').children].map(row=>Object.fromEntries([...row.querySelectorAll('[data-route-field]')].map(input=>[input.dataset.routeField,input.value.trim()])));
  if(ctx.dirty||ctx.pageDirty)await publicationSave();
  const page=ctx.editPage;if(!page||page.id!==selected)throw Error('Vyberte uloženou stránku.');
  const request={site_set_id:ctx.site.id,page_id:page.id,expected_head:ctx.head,hostname,path,aliases,keep_previous};
  const preview=await publicationRequest('pages/route-preview',request),plan=preview.plan;
  if(!window.confirm('Uložit hlavní adresu https://'+plan.after.hostname+plan.after.path+'?\n\nPřesměrování: '+plan.aliases.length+'\nDotčené domény: '+plan.affected_hostnames.join(', ')+'\nRuční odkazy ke kontrole: '+plan.manual_links.length+'\n\nObsah a historie zůstanou zachované. Tímto se nic nepublikuje.'))return;
  const result=await publicationRequest('pages/relocate',{...request,operation_id:crypto.randomUUID(),preview_sha256:preview.preview_sha256,approved:true});
  ctx.head=result.commit_id;activeProject.head=ctx.head;ctx.selectedHost=plan.after.hostname;ctx.selectedPageId=page.id;
  await publicationLoadPages();message.replaceChildren(document.createTextNode('Adresy jsou uložené. Publikace zahrne všechna související přesměrování.'));
  for(const item of plan.manual_links){const line=document.createElement('p');line.textContent='Ruční odkaz zkontrolujte ve stránce: '+item.title;message.append(line);}
 }catch(error){message.textContent=error.message||String(error);}finally{button.disabled=!ctx.status.can_edit;}
});
function publicationRoutePath(){const ctx=publicationScope(),p=ctx.pageData?.pages.find(p=>p.id===ctx.selectedPageId);return p?.hostname===ctx.selectedHost?p.path||'/':'/';}
function publicationPathTree(host){
 const ctx=publicationScope(),root=document.createElement('ul');root.className='publication-tree-pages';const branches=new Map([['/',root]]);
 const rows=(ctx.pageData?.pages||[]).flatMap(page=>[{page,hostname:page.hostname,path:page.path||'/',alias:false},...(page.aliases||[]).map(a=>({...a,page,alias:true}))]).filter(r=>r.hostname===host).sort((a,b)=>a.path.localeCompare(b.path));
 for(const item of rows){let parent=root,prefix='/';const segments=item.path.split('/').filter(Boolean);
  for(const segment of segments.slice(0,-1)){prefix+=segment+'/';if(!branches.has(prefix)){const li=document.createElement('li'),nested=document.createElement('ul'),label=document.createElement('span');label.textContent=segment+'/';li.append(label,nested);parent.append(li);branches.set(prefix,nested);}parent=branches.get(prefix);}
  const li=document.createElement('li'),choose=document.createElement('button');choose.type='button';choose.dataset.pageId=item.page.id;choose.dataset.pagePath=item.path;choose.textContent=(item.alias?'↪ ':'')+item.path+' · '+item.page.title+(item.page.disclosure==='hold'?' · soukromé':'');
  choose.setAttribute('aria-current',String(ctx.selectedPageId===item.page.id&&ctx.selectedHost===host));choose.addEventListener('click',()=>publicationOpenHost(item.page.hostname,item.page.id));li.append(choose);parent.append(li);if(segments.length){const nested=document.createElement('ul');li.append(nested);branches.set(item.path,nested);}
 }
 return root;
}
'''
