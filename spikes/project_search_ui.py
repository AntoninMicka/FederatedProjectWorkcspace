# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Shared desktop/web project search; independent read-only dialog preserves drafts."""

HTML = r'''
<dialog id="project-search-dialog" aria-labelledby="project-search-title">
<h2 id="project-search-title">Hledání v podkladech</h2>
<button id="project-search-close" type="button">Zavřít hledání</button>
<p>Uložené podklady projektu a oprávněné sdílené zdroje. Rozepsané změny se neprohledávají.</p>
<section aria-label="Dotaz a filtry" class="project-search-controls">
<label>Hledaný text <input id="project-search-query" type="search" maxlength="256"></label>
<label>Kde hledat <select id="project-search-field"><option value="">V obsahu i metadatech</option><option value="body">Obsah</option><option value="title">Název</option><option value="metadata">Metadata</option></select></label>
<label>Druh <select id="project-search-kind"><option value="">Všechny</option><option value="document">Dokumenty</option><option value="source">Zdroje</option><option value="snapshot">Snapshoty</option></select></label>
<label>Štítek <input id="project-search-tag" type="text" maxlength="256"></label>
<button id="project-search-submit" type="button">Vyhledat</button>
</section>
<p id="project-search-status" role="status" aria-live="polite"></p>
<details><summary>Pokrytí hledání</summary><p id="project-search-coverage">Po vyhledání uvidíte pokrytí formátů. Obrázky se hledají jen podle metadat; OCR se neprovádí.</p></details>
<ol id="project-search-results" aria-label="Výsledky hledání"></ol>
<nav aria-label="Stránky výsledků"><button id="project-search-previous" type="button" disabled>Předchozí</button><button id="project-search-next" type="button" disabled>Další</button></nav>
<section id="project-search-source" hidden aria-label="Nalezené místo">
<h3 id="project-search-source-title"></h3><p id="project-search-source-status" role="status"></p>
<pre id="project-search-source-text" tabindex="0"></pre>
<details id="project-search-body-details"><summary>Obsah zdroje</summary><pre id="project-search-source-body"></pre></details>
</section>
</dialog>
'''

CSS = r'''
#project-search-dialog {width:min(960px,92vw);max-height:90vh;overflow:auto;}
.project-search-controls {display:flex;flex-wrap:wrap;gap:12px;align-items:end;}
.project-search-controls label {display:flex;flex-direction:column;gap:4px;}
#project-search-results li {margin:12px 0;padding:8px;border-bottom:1px solid var(--border,#888);}
#project-search-results pre,#project-search-source pre {white-space:pre-wrap;overflow-wrap:anywhere;}
#project-search-source {border-top:1px solid var(--border,#888);margin-top:16px;}
#project-search-source-text {max-height:45vh;overflow:auto;}
'''

JS = r'''
function updateProjectSearchTool(){
 const allowed=document.querySelector('#chat-mode').value==='orchestration'&&document.querySelector('#task-action').value==='answer'&&document.querySelector('#chat-run-adapter').value==='ollama'&&document.querySelector('#task-output-kind').value==='conversation';
 document.querySelector('#task-project-search').disabled=!allowed;
 document.querySelector('#task-project-search-status').textContent=allowed?'Volitelné · nejvýše 2 dotazy · bez webového hledání.':'Pro tuto volbu není nástroj podporovaný. Podporuje Úkol / Odpovědět / konverzační výstup s Ollamou.';
}
for(const id of ['chat-mode','task-action','chat-run-adapter','task-output-kind'])document.querySelector('#'+id).addEventListener('change',updateProjectSearchTool);
updateProjectSearchTool();
let projectSearchGeneration=0,projectSearchSession=null;
const projectSearchDialog=document.querySelector('#project-search-dialog');
const projectSearchStatus=document.querySelector('#project-search-status');
function searchHighlight(node,text,start,end){
 node.replaceChildren();const chars=Array.from(text),mark=document.createElement('mark');
 node.append(document.createTextNode(chars.slice(0,start).join('')));
 mark.textContent=chars.slice(start,end).join('');node.append(mark,document.createTextNode(chars.slice(end).join('')));
 return mark;
}
function projectSearchCurrent(session,generation){return projectSearchDialog.open&&projectSearchSession===session&&activeProject?.id===session.projectId&&projectSearchGeneration===generation;}
function openProjectSearch(){
 if(!activeProject)return;
 projectSearchGeneration++;projectSearchSession=null;
 document.querySelector('#project-search-results').replaceChildren();
 document.querySelector('#project-search-source').hidden=true;
 for(const name of ['previous','next'])document.querySelector('#project-search-'+name).disabled=true;
 projectSearchStatus.textContent='Zadejte text. Hledání neukládá ani nemění editor.';
 document.querySelector('#project-search-coverage').textContent='Obrázky a nepodporované formáty: pouze metadata. PDF vyžaduje textovou vrstvu; bez OCR.';
 projectSearchDialog.showModal();document.querySelector('#project-search-query').focus();
}
document.querySelector('#open-project-search').onclick=openProjectSearch;
document.querySelector('#project-search-close').onclick=()=>projectSearchDialog.close();
projectSearchDialog.addEventListener('close',()=>{projectSearchGeneration++;projectSearchSession=null;});
document.querySelector('#project-search-query').addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();runProjectSearch();}});
document.querySelector('#project-search-submit').onclick=()=>runProjectSearch();
async function runProjectSearch(cursor=null,page=0,restart=true){
 if(!activeProject)return;
 let session=projectSearchSession;
 if(restart||!session){
  const filters={},field=document.querySelector('#project-search-field').value,kind=document.querySelector('#project-search-kind').value,tag=document.querySelector('#project-search-tag').value.trim();
  if(field)filters.fields=[field];if(kind)filters.kinds=[kind];if(tag)filters.tags=[tag];
  session={projectId:activeProject.id,head:activeProject.head,query:document.querySelector('#project-search-query').value,filters,cursors:[null]};
  projectSearchSession=session;
 }
 const generation=++projectSearchGeneration;
 document.querySelector('#project-search-results').replaceChildren();document.querySelector('#project-search-source').hidden=true;
 for(const name of ['previous','next'])document.querySelector('#project-search-'+name).disabled=true;
 projectSearchStatus.textContent='Hledám v uložených podkladech…';
 try{
  const result=await projectRequest('/v1/projects/search',{project_id:session.projectId,query:session.query,filters:session.filters,limit:20,snippet_chars:320,cursor,expected_head:session.head},120000);
  if(!projectSearchCurrent(session,generation))return;
  projectSearchStatus.textContent=result.total?`Nalezeno ${result.total} podkladů · stránka ${page+1}.`:'Žádná shoda v prohledaném rozsahu.';
  const labels={complete:'text pokryt',partial:'částečné pokrytí',unsupported:'jen metadata: nepodporovaný formát',unavailable:'nedostupný podklad','extraction-failed':'text nelze extrahovat','limit-exceeded':'text přesahuje limit'};
  document.querySelector('#project-search-coverage').textContent=(result.complete?'Textové pokrytí je úplné v povoleném rozsahu. ':'Pokrytí je částečné. ')+Object.entries(result.coverage_counts).map(([key,count])=>`${labels[key]||key}: ${count}`).join(' · ')+' · Obrázky bez OCR; PDF nemusí pokrývat obrazové stránky.';
  for(const row of result.results){
   const li=document.createElement('li'),button=document.createElement('button'),snippet=document.createElement('pre'),origin=document.createElement('p');
   button.type='button';button.textContent=row.title;button.onclick=()=>openProjectSearchResult(session,row);
   searchHighlight(snippet,row.snippet,row.highlight.start,row.highlight.end);
   origin.textContent=`${row.source.project_id} · ${row.source.commit_id} · ${row.field==='body'?'obsah':row.field==='title'?'název':'metadata'} · řádek ${row.location.line}`;
   li.append(button,origin,snippet);document.querySelector('#project-search-results').append(li);
  }
  const previous=document.querySelector('#project-search-previous'),next=document.querySelector('#project-search-next');
  previous.disabled=page===0;previous.onclick=()=>runProjectSearch(session.cursors[page-1],page-1,false);
  next.disabled=!result.next_cursor;if(result.next_cursor)session.cursors[page+1]=result.next_cursor;
  next.onclick=()=>runProjectSearch(result.next_cursor,page+1,false);
 }catch(error){if(projectSearchCurrent(session,generation)){projectSearchStatus.textContent='Hledání se nezdařilo: '+error.message;document.querySelector('#project-search-coverage').textContent='Pokrytí nebylo ověřeno.';}}
}
async function openProjectSearchResult(session,row){
 const generation=++projectSearchGeneration,viewer=document.querySelector('#project-search-source');
 viewer.hidden=true;projectSearchStatus.textContent='Ověřuji zdroj a oprávnění…';
 try{
  const result=await projectRequest('/v1/projects/search/open',{project_id:session.projectId,proof:row.proof,field:row.field,location:row.location},120000);
  if(!projectSearchCurrent(session,generation))return;
  document.querySelector('#project-search-source-title').textContent=result.title;
  document.querySelector('#project-search-source-status').textContent=`Uložená revize ${result.source.commit_id}`+(result.newer?' · Zdroj má novější obsah; zobrazuje se nalezená revize.':'');
  const mark=searchHighlight(document.querySelector('#project-search-source-text'),result.text,result.location.start,result.location.end);
  document.querySelector('#project-search-source-body').textContent=result.body||'';
  document.querySelector('#project-search-body-details').hidden=result.body===null;
  viewer.hidden=false;mark.scrollIntoView({block:'center'});document.querySelector('#project-search-source-text').focus({preventScroll:true});
  projectSearchStatus.textContent='Nalezené místo · pouze pro čtení. Rozepsaný editor zůstává zachovaný.';
 }catch(error){if(projectSearchCurrent(session,generation))projectSearchStatus.textContent='Zdroj nelze otevřít: '+error.message;}
}
'''
