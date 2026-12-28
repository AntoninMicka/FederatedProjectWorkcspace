# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Project-owned websites, data selections and exact release controls."""
HTML='''<section id="project-publication-panel" hidden>
<h3>Webové stránky</h3><p id="project-publication-status" role="status" aria-live="polite"></p>
<label>Publikační celek <select id="project-publication-select"></select></label>
<div class="form-actions"><button id="project-publication-new" type="button">Nový celek</button><button id="project-publication-reload" type="button">Znovu načíst</button><button id="project-publication-save" type="button">Uložit konfiguraci</button></div>
<label>Název celku <input id="project-publication-title" maxlength="200"></label>
<details id="publication-pages"><summary>Stránky, obrázky a náhled celého webu</summary>
<p>Obsah vzniká z projektových dat. Návrhové adresy zde nezakládají veřejné domény.</p>
<div class="form-actions"><button id="publication-pages-load" type="button">Načíst obsahové stránky</button><button id="publication-graph-preview" type="button">Náhled celého webu</button><button id="publication-hold-preview" type="button" hidden>Soukromá revize pozastavených stránek</button></div>
<label>Obsahová stránka <select id="publication-page-select"></select></label>
<div class="form-actions"><button id="publication-page-new" type="button">Nová stránka</button><button id="publication-page-save" type="button">Uložit stránku</button></div>
<label>Název <input id="publication-page-title" maxlength="200"></label>
<label>Identifikátor stránky <input id="publication-page-slug" maxlength="63"></label>
<label>Návrhová adresa <input id="publication-page-hostname" maxlength="253"></label>
<label>Umístění <select id="publication-page-placement"><option value="page">Samostatná stránka</option><option value="home">Doplnění úvodní stránky</option><option value="profile">Doplnění profilu</option><option value="timeline">Doplnění časové osy</option></select></label>
<label>Krátký popis pro společný seznam <input id="publication-page-description" maxlength="512"></label>
<label>Stav projektu <input id="publication-page-status" maxlength="512"></label>
<p id="publication-page-disclosure"></p>
<label>Text stránky (Markdown) <textarea id="publication-page-markdown" rows="18" maxlength="131072"></textarea></label>
<label>Související stránky <select id="publication-page-related" multiple></select></label>
<label>Přidat obrázek z projektových zdrojů <select id="publication-page-image-source"></select></label>
<button id="publication-page-image-add" type="button">Přidat obrázek do výběru</button><div id="publication-page-images"></div>
<p id="publication-page-message" role="status" aria-live="polite"></p>
<div id="publication-graph-result" hidden><p id="publication-graph-summary"></p><iframe id="publication-graph-frame" sandbox title="Neveřejný náhled datově řízeného webu" style="width:100%;height:780px;border:1px solid #bfcdc9"></iframe></div>
</details>

<details id="project-publication-catalog"><summary>Výběr veřejných projektových výstupů</summary>
<p>Výstup a příznak public samy neopravňují k internetovému zveřejnění. Správce zdroje musí potvrdit přesná veřejná pole pro tento celek.</p>
<button id="project-publication-candidates" type="button">Načíst dostupné veřejné výstupy</button>
<label>Výstup <select id="project-publication-source"></select></label>
<pre id="project-publication-source-pin"></pre>
<label>Název položky <input id="project-publication-source-name" maxlength="128"></label>
<label>Veřejný popis <textarea id="project-publication-source-description" maxlength="4096"></textarea></label>
<label>Veřejná HTTPS adresa <input id="project-publication-source-url" type="url"></label>
<label>Druh <select id="project-publication-source-kind"><option value="realized">Realizovaný projekt</option><option value="sandbox">Sandbox</option></select></label>
<label><input id="project-publication-source-confirm" type="checkbox"> Jako správce zdroje schvaluji přesná uvedená pole a revizi k veřejnému použití tímto celkem.</label>
<button id="project-publication-source-approve" type="button">Potvrdit veřejný rozsah</button>
<button id="project-publication-source-add" type="button">Přidat schválenou položku na vybranou doménu</button>
<ul id="project-publication-selected"></ul></details>
<button id="project-publication-reference" type="button">Použít původní obsah a vzhled pro proofofidea.cz</button>
<p id="project-publication-reference-note" hidden>Původní předloha zachovává přesný obsah hlavní stránky. Další schválené projekty lze samostatně přidat do katalogu.</p>
<div id="project-publication-editor-slot"></div>
<label>Vydání <select id="project-publication-releases"></select></label>
<label><input id="project-publication-approve-confirm" type="checkbox"> Schvaluji přesné vybrané vydání a jeho soubory k veřejné publikaci.</label>
<div class="form-actions"><button id="project-publication-approve" type="button">Schválit vydání</button>
<button id="project-publication-target" type="button">Přiřadit celek stávajícímu portálu (správce)</button>
<button id="project-publication-cancel-prepared" type="button" hidden>Zrušit neodeslanou připravenou operaci</button>
<button id="project-publication-operational" type="button">Načíst stav Cloudflare</button></div>
<div class="form-actions" id="project-publication-cleanup-row"><button id="project-publication-cleanup" type="button">Uvolnit místo po nepoužitých vydáních</button></div>
</section>'''

CSS='''#project-publication-panel{max-width:100%;padding:12px 0}
#project-publication-panel label{display:block;margin:12px 0}
#project-publication-panel input,#project-publication-panel select,#project-publication-panel textarea{padding:9px;max-width:100%}
#project-publication-panel input,#project-publication-panel textarea{width:100%}
#project-publication-panel input[type="checkbox"]{width:auto}
#project-publication-panel textarea{resize:vertical}
#project-publication-panel pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:260px;overflow:auto}'''

JS=r'''
let publicationContext=null,publicationCandidates=[];
const publicationPanel=document.querySelector('#project-publication-panel');
const publicationStatus=document.querySelector('#project-publication-status');
const publicationSlot=document.querySelector('#project-publication-editor-slot');
function publicationReset(){
 publicationContext=null;publicationCandidates=[];publicationPanel.hidden=true;
 publicationSlot.append(cmsEditor);cmsEditor.hidden=true;cmsStatus.textContent='';invalidateCmsPreview();
}
const publicationOriginalOpen=openRegisteredProject;
openRegisteredProject=async function(...args){if((publicationContext?.dirty||publicationContext?.pageDirty)&&!window.confirm('Opustit neuložené změny webového celku?'))return false;publicationReset();return publicationOriginalOpen(...args);};
const publicationOriginalSettings=openSettings;
openSettings=function(...args){publicationReset();return publicationOriginalSettings(...args);};
function publicationScope(){if(!publicationContext||activeProject?.id!==publicationContext.pid)throw Error('Znovu otevřete weby správného projektu.');return publicationContext;}
async function publicationRequest(action,body={}){
 const ctx=publicationScope(),request=structuredClone({project_id:ctx.pid,...body}),deadline=Date.now()+120000;
 const domainAction=action.startsWith('domains/')||['preview','release-preview','pages/preview','publish/prepare'].includes(action);
 const checkScope=()=>{
  if(publicationContext!==ctx||activeProject?.id!==ctx.pid||request.site_set_id&&ctx.site?.id!==request.site_set_id)throw Error('Projekt nebo publikační celek se změnil; starý výsledek nebyl přenesen.');
  if(domainAction&&request.hostname&&ctx.selectedHost!==request.hostname)throw Error('Vybraná doména se změnila.');
  if(domainAction&&request.path!==undefined&&request.path!==publicationRoutePath())throw Error('Vybraná stránka se změnila.');
  if(['pages/route-preview','pages/relocate'].includes(action)&&request.page_id!==ctx.editPage?.id)throw Error('Vybraná stránka se změnila.');
 };
 let result;
 for(let attempt=0;;attempt++){
  checkScope();
  try{result=await projectRequest('/v1/project-publication/'+action,request,Math.max(1,deadline-Date.now()));break;}
  catch(error){
   const notStarted=error?.status===503&&(error.outcome==='not-started'||error.code==='server_busy'&&error.message==='server busy'&&!error.outcome);
   if(!notStarted)throw error;
   if(attempt>=3||Date.now()+[250,500,1000][attempt]>=deadline){error.message='Server je stále obsazený. Tento požadavek nebyl spuštěn; zkuste jej po dokončení běžící operace.';throw error;}
   await new Promise(resolve=>setTimeout(resolve,[250,500,1000][attempt]));
  }
 }
 // The work continues on the server after its first answer; this only observes it.
 const observeUntil=Date.now()+900000;let failures=0;
 while(result?.state==='running'&&typeof result.job==='string'){
  checkScope();const job=result.job;
  if(Date.now()>=observeUntil)throw Object.assign(Error('Operace na serveru stále běží. Její stav ověřte později.'),{outcome:'unknown'});
  await new Promise(resolve=>setTimeout(resolve,1000));
  try{result=await projectRequest('/v1/project-publication/publish/progress',{project_id:ctx.pid,job},30000);failures=0;}
  catch(error){const lost=error?.status===408||error instanceof TypeError||error?.status===503&&error.outcome!=='unknown';if(!lost||++failures>10)throw error;result={state:'running',job};}
  if(result?.state==='absent')throw Object.assign(Error('Běh operace na serveru skončil bez doloženého výsledku. Obnovte stav publikování.'),{outcome:'unknown'});
 }
 checkScope();return result;
}
// Reuse a preparation whose answer was lost; the user still confirms its plan.
async function publicationPrepare(budget,sid,head,selection){
 const found=(await budget.step('dohledání přípravy','publish/pending',{site_set_id:sid})).preparation;
 const stored=found?.request,same=stored&&JSON.stringify([stored.hostname,stored.hostnames])===JSON.stringify([selection.hostname,selection.hostnames]);
 const operation_id=same?stored.operation_id:crypto.randomUUID();
 const preview=await budget.step('příprava vydání','publish/prepare',{site_set_id:sid,operation_id,expected_head:same?stored.expected_head:head,...selection});
 return {operation_id,preview};
}
document.querySelector('#project-publication-cleanup').addEventListener('click',async()=>{
 const button=document.querySelector('#project-publication-cleanup');button.disabled=true;
 try{
  const preview=await publicationRequest('cleanup/preview'),plan=preview.plan,size=bytes=>(bytes/1048576).toLocaleString('cs-CZ',{maximumFractionDigits:1})+' MiB';
  if(!plan.items.length){publicationMessage(Error('Není co uklidit. Všechna uložená vydání jsou používaná nebo nová.'));return;}
  const previews=plan.items.filter(i=>i.store==='publication-graph-previews').length;
  if(!window.confirm('Odstranit z tohoto počítače '+(plan.items.length-previews)+' nepoužitých vydání a '+previews+' starých náhledů? Uvolní se '+size(plan.total_bytes)+'.\n\nPublikovaný web, nasazená vydání, rozpracované publikování a historie projektu zůstanou beze změny.'))return;
  const result=await publicationRequest('cleanup/confirm',{preview_sha256:preview.preview_sha256,approved:true});
  publicationMessage(Error('Uvolněno '+size(result.freed_bytes)+'.'));
 }catch(error){publicationMessage(error);}finally{button.disabled=false;}
});
// One user action has one working-time budget. A step is never cut short after it
// started; an exhausted budget only refuses the next one and names what finished.
function publicationBudget(total=900000){
 let used=0;const done=[];
 const run=async(label,work)=>{
  if(used>=total)throw Error('Časový limit akce vypršel. Dokončeno: '+(done.join(', ')||'nic')+'. Nespuštěno: '+label+'.');
  const started=Date.now();
  try{const result=await work();done.push(label);return result;}finally{used+=Date.now()-started;}
 };
 return {run,step:(label,action,body)=>run(label,()=>publicationRequest(action,body))};
}
function publicationMessage(error){publicationStatus.textContent=error.message||String(error);}
let publicationRefreshLocks=0;
async function publicationCurrentForPublish(ctx){
 const sid=ctx.site?.id,head=ctx.head,pid=ctx.pid,hostname=ctx.selectedHost;
 const status=await publicationRequest('status');
 if(publicationContext!==ctx||activeProject?.id!==pid||ctx.site?.id!==sid||ctx.selectedHost!==hostname)return null;
 if(ctx.head!==head)throw Error('Během kontroly skončila jiná operace. Spusťte aktualizaci znovu.');
 if(status.expected_head===head)return ctx;
 if(ctx.dirty||ctx.pageDirty||ctx.sharedDirty)throw Error('Projekt má novější revizi a editor obsahuje neuložené změny. Rozpracovaný text zůstává zachovaný; před znovunačtením jej uchovejte.');
 const selected=ctx.bulkSelected?ctx.bulkSelected.slice():null;
 publicationRefreshLocks++;publicationPanel.inert=true;
 const loading=openProjectPublications(),fresh=publicationContext;
 if(fresh!==ctx)fresh.publishBusy=true;
 try{
  await loading;
  if(publicationContext!==fresh||activeProject?.id!==pid||fresh.site?.id!==sid||fresh.selectedHost!==hostname){fresh.publishBusy=false;return null;}
  fresh.bulkSelected=selected;fresh.bulkSiteSet=sid;return fresh;
 }catch(error){fresh.publishBusy=false;throw error;}
 finally{publicationRefreshLocks--;publicationPanel.inert=publicationRefreshLocks>0;}
}
function publicationShow(site){
 const ctx=publicationScope();ctx.site=structuredClone(site);ctx.preview=null;ctx.dirty=false;
 document.querySelector('#project-publication-title').value=site.title;cmsConfig=structuredClone(site.config);
 cmsHostname.replaceChildren();for(const item of cmsConfig.sites){const o=document.createElement('option');o.value=item.hostname;o.textContent=item.hostname;cmsHostname.append(o);}
 publicationSlot.append(cmsEditor);cmsEditor.hidden=false;renderCmsSite();
 document.querySelector('#project-publication-approve-confirm').checked=false;publicationRenderSelections();publicationReferenceState();
 for(const field of cmsEditor.querySelectorAll('input,textarea,select,button'))if(field.id!=='cms-hostname')field.disabled=!ctx.status.can_edit;
 document.querySelector('#cms-preview-button').disabled=!ctx.status.can_edit||!ctx.status.module_ready;
 document.querySelector('#cms-generate-button').disabled=true;
}
function publicationReferenceState(){
 const ctx=publicationScope(),site=cmsConfig?.sites.find(s=>s.hostname==='proofofidea.cz');
 document.querySelector('#project-publication-reference').disabled=!ctx.status.can_edit||!site;
 document.querySelector('#project-publication-reference-note').hidden=site?.presentation!=='proof-of-idea-original';
}
document.querySelector('#project-publication-reference').addEventListener('click',()=>{
 const ctx=publicationScope();saveCmsSiteForm();const site=cmsConfig.sites.find(s=>s.hostname==='proofofidea.cz');if(!site)return;
 site.presentation='proof-of-idea-original';site.sections=['profile'];ctx.site.config=structuredClone(cmsConfig);ctx.dirty=true;ctx.preview=null;
 cmsHostname.value=site.hostname;renderCmsSite();invalidateCmsPreview();publicationReferenceState();
 publicationStatus.textContent='Původní předloha je vybraná. Uložte celek a vytvořte nové vydání; produkční web se nezměnil.';
});
function publicationRenderSelections(){
 const list=document.querySelector('#project-publication-selected');list.replaceChildren();
 for(const [index,item] of publicationScope().site.catalog.entries()){
  const row=document.createElement('li'),remove=document.createElement('button');row.textContent=`${item.source_project_id} · ${item.selection_id} · ${item.hostnames.join(', ')} `;
  remove.type='button';remove.textContent='Odebrat výběr';remove.addEventListener('click',()=>{publicationScope().site.catalog.splice(index,1);publicationScope().dirty=true;publicationScope().preview=null;invalidateCmsPreview();publicationRenderSelections();});row.append(remove);list.append(row);
 }
}
async function openProjectPublications(){
 if(!activeProject)throw Error('Nejprve otevřete projekt.');const previousPosition=publicationContext?.pid===activeProject.id?{siteId:publicationContext.site?.id,hostname:publicationContext.selectedHost,pageId:publicationContext.selectedPageId,view:publicationContext.currentView}:null;publicationReset();
 publicationContext={pid:activeProject.id,site:null,preview:null,dirty:false,status:null,head:activeProject.head};
 if(!await navigateMainTab(document.querySelector('#outputs-overview-tab'))){publicationReset();return;}publicationPanel.hidden=false;publicationStatus.textContent='Načítám publikační celek projektu…';
 const result=await publicationRequest('status');const ctx=publicationScope();ctx.status=result;ctx.head=result.expected_head;
 const select=document.querySelector('#project-publication-select');select.replaceChildren();
 for(const site of result.site_sets){const o=document.createElement('option');o.value=site.id;o.textContent=site.title;select.append(o);}
 for(const id of ['project-publication-new','project-publication-save'])document.getElementById(id).disabled=!result.can_edit||!result.module_ready;
 for(const id of ['project-publication-approve','project-publication-approve-confirm'])document.getElementById(id).disabled=!result.can_approve;
 document.querySelector('#project-publication-target').hidden=!result.can_deploy;
 document.querySelector('#cms-deployment-run').hidden=!result.can_deploy;
 if(result.site_sets.length){const site=result.site_sets.find(s=>s.id===previousPosition?.siteId)||result.site_sets[0];publicationShow(site);select.value=site.id;if(previousPosition?.siteId===site.id){ctx.selectedHost=previousPosition.hostname;ctx.selectedPageId=previousPosition.pageId;ctx.currentView=previousPosition.view||'content';}}
 publicationRenderReleases(result.releases);if(document.querySelector('#project-publication-releases').options.length)await publicationViewRelease().catch(publicationMessage);publicationStatus.textContent=result.module_ready?'Konfiguraci a vydání vlastní tento projekt.':'Povolte kompatibilní modul v nastavení publikačního modulu.';if(ctx.site)await publicationLoadPages();
}
function publicationRenderReleases(releases){
 publicationScope().reviewedReleaseId=null;document.querySelector('#project-publication-approve-confirm').checked=false;
 const select=document.querySelector('#project-publication-releases');const previous=select.value;select.replaceChildren();
 publicationScope().releases=releases;
 for(const r of releases.filter(r=>r.site_set_id===publicationScope().site?.id)){
  const o=document.createElement('option');o.value=r.id;o.textContent=`${r.release_id} · ${r.approved?'schválené':'bez veřejného schválení'}`;select.append(o);
 }if([...select.options].some(o=>o.value===previous))select.value=previous;
}
async function publicationReloadReleases(){const result=await publicationRequest('status');publicationRenderReleases(result.releases);if(document.querySelector('#project-publication-releases').options.length)await publicationViewRelease();}
function publicationRelease(){const ctx=publicationScope(),rid=document.querySelector('#project-publication-releases').value;const r=ctx.releases.find(r=>r.id===rid);if(!r)throw Error('Nejprve vytvořte a vyberte vydání.');return r;}
async function publicationViewRelease(){
 const ctx=publicationScope(),r=publicationRelease();ctx.previewDisplayMode='release';ctx.reviewedReleaseId=null;if(!r.manifest.hostnames.includes(ctx.selectedHost))throw Error('Vybrané vydání neobsahuje tuto doménu.');document.querySelector('#project-publication-approve-confirm').checked=false;
 document.querySelector('#project-publication-approve').disabled=true;document.querySelector('#project-publication-approve-confirm').disabled=true;
 const result=await publicationRequest('release-preview',{site_set_id:ctx.site.id,release_artifact_id:r.id,hostname:ctx.selectedHost,path:publicationRoutePath()});
 document.querySelector('#cms-preview-frame').srcdoc=result.html;document.querySelector('#cms-request-preview').textContent=JSON.stringify({release_id:result.release_id,assets:result.assets},null,2);
 document.querySelector('#cms-preview').hidden=false;document.querySelector('#cms-generate-button').disabled=true;
 ctx.preview=null;ctx.reviewedReleaseId=result.release_id;
 document.querySelector('#project-publication-approve').disabled=!ctx.status.can_approve;document.querySelector('#project-publication-approve-confirm').disabled=!ctx.status.can_approve;
}
document.querySelector('#project-publication-releases').addEventListener('change',()=>publicationViewRelease().catch(publicationMessage));
async function publicationSave(){
 const ctx=publicationScope();if(!ctx.site)throw Error('Vytvořte nebo vyberte publikační celek.');saveCmsSiteForm();
 const result=await publicationRequest('save',{site_set_id:ctx.site.id,expected_head:ctx.head,operation_id:crypto.randomUUID(),title:document.querySelector('#project-publication-title').value,config:structuredClone(cmsConfig),catalog:ctx.site.catalog});
 ctx.head=result.commit_id;activeProject.head=result.commit_id;ctx.dirty=false;
 const site=result.records.find(r=>r.schema==='fpw-publication-site-set-v1');if(site){
  ctx.site=site;ctx.status.site_sets=ctx.status.site_sets.filter(s=>s.id!==site.id).concat([site]);
  const select=document.querySelector('#project-publication-select');select.replaceChildren();
  for(const item of ctx.status.site_sets){const o=document.createElement('option');o.value=item.id;o.textContent=item.title;select.append(o);}select.value=site.id;
 }
 publicationReferenceState();publicationStatus.textContent='Konfigurace je uložena v projektovém Gitu.';return result;
}
for(const id of ['project-websites-open','sidebar-websites-open'])document.getElementById(id).addEventListener('click',()=>openProjectPublications().catch(publicationMessage));
document.querySelector('#project-publication-reload').addEventListener('click',()=>openProjectPublications().catch(publicationMessage));
document.querySelector('#project-publication-save').addEventListener('click',()=>publicationSave().catch(publicationMessage));
document.querySelector('#project-publication-new').addEventListener('click',()=>{
 const ctx=publicationScope();publicationShow({id:crypto.randomUUID(),title:'Webové stránky projektu',config:structuredClone(ctx.status.default_config),catalog:[]});ctx.dirty=true;
});
document.querySelector('#project-publication-select').addEventListener('change',async event=>{
 const site=publicationScope().status.site_sets.find(s=>s.id===event.target.value);if(site){publicationShow(site);await publicationLoadPages().catch(publicationMessage);publicationRenderReleases(publicationScope().releases);if(document.querySelector('#project-publication-releases').options.length)publicationViewRelease().catch(publicationMessage);}
});
publicationPanel.addEventListener('input',event=>{if(publicationContext&&(event.target.closest('#cms-editor')||event.target.id==='project-publication-title')&&!event.target.matches('#cms-confirm,#cms-deployment-confirm')){publicationContext.dirty=true;publicationContext.preview=null;document.querySelector('#project-publication-approve-confirm').checked=false;}});
publicationPanel.addEventListener('change',event=>{if(publicationContext&&event.target.closest('#cms-editor')&&!event.target.matches('#cms-confirm,#cms-deployment-confirm')){publicationContext.dirty=true;publicationContext.preview=null;}});
document.addEventListener('click',event=>{
 const button=event.target.closest('button');if(!button)return;
 if(!publicationContext){if(['cms-preview-button','cms-generate-button','cms-deployment-preview-button','cms-deployment-run'].includes(button.id)){event.preventDefault();event.stopImmediatePropagation();}return;}
 const id=button.id;if(['cms-add-domain','cms-remove-domain'].includes(id)){publicationContext.dirty=true;publicationContext.preview=null;}if(!['cms-preview-button','cms-generate-button','cms-deployment-preview-button','cms-deployment-run'].includes(id))return;
 event.preventDefault();event.stopImmediatePropagation();button.disabled=true;
 (async()=>{
  const ctx=publicationScope();if(ctx.pageDirty)throw Error('Nejprve uložte změny obsahové stránky nebo seznamů.');
  if(id==='cms-preview-button'){
   if(ctx.pageData?.pages.some(p=>p.hostname===ctx.selectedHost&&p.disclosure==='hold')){document.querySelector('#publication-hold-preview').click();return;}
   if(ctx.dirty)await publicationSave();
   const result=await publicationRequest('preview',{site_set_id:ctx.site.id,hostname:ctx.pageData?.pages.some(p=>p.hostname===ctx.selectedHost&&p.disclosure==='hold')?cmsHostname.value:ctx.selectedHost||cmsHostname.value});ctx.previewDisplayMode='candidate';ctx.preview=result;
   cmsPreview={request:{config:structuredClone(cmsConfig),hostname:cmsHostname.value},result};
   document.querySelector('#cms-preview-frame').srcdoc=result.html;document.querySelector('#cms-request-preview').textContent=JSON.stringify({input_digest:result.input_digest,project_id:ctx.pid,site_set_id:ctx.site.id},null,2);
   document.querySelector('#cms-preview').hidden=false;document.querySelector('#cms-confirm').checked=false;document.querySelector('#cms-generate-button').disabled=true;
   publicationStatus.textContent='Izolovaný náhled je připraven; vydání ještě nevzniklo.';
  }else if(id==='cms-generate-button'){
   if(!ctx.preview||!document.querySelector('#cms-confirm').checked)throw Error('Potvrďte aktuální náhled.');
   if(!ctx.generationAttempt)ctx.generationAttempt={site_set_id:ctx.site.id,expected_head:ctx.preview.expected_head,operation_id:crypto.randomUUID(),input_digest:ctx.preview.input_digest,approved:true};
   const result=await publicationRequest('generate',ctx.generationAttempt);ctx.head=result.commit_id;activeProject.head=result.commit_id;ctx.generationAttempt=null;
   const created=result.records.find(r=>r.schema==='fpw-publication-release-v1');await publicationReloadReleases();if(created){document.querySelector('#project-publication-releases').value=created.id;await publicationViewRelease();}publicationStatus.textContent='Přesné vydání je uložené v projektu. Veřejné schválení je samostatný krok.';
  }else if(id==='cms-deployment-preview-button'){
   const r=publicationRelease();ctx.deployScope={site_set_id:ctx.site.id,release_artifact_id:r.id};ctx.plan=await publicationRequest('deployment/preview',ctx.deployScope);cmsDeploymentPreview=ctx.plan;ctx.deployAttempt=null;
   document.querySelector('#cms-deployment-request-preview').textContent=JSON.stringify(ctx.plan,null,2);document.querySelector('#cms-deployment-preview').hidden=false;
   document.querySelector('#cms-deployment-confirm').checked=false;document.querySelector('#cms-deployment-run').disabled=true;
  }else{
   if(!ctx.plan||!document.querySelector('#cms-deployment-confirm').checked)throw Error('Potvrďte přesný externí plán.');
   if(!ctx.deployAttempt)ctx.deployAttempt={...ctx.deployScope,operation_id:crypto.randomUUID(),preview_sha256:ctx.plan.preview_sha256,approved:true};
   await publicationRequest('deployment/confirm',ctx.deployAttempt);ctx.deployAttempt=null;publicationStatus.textContent='Externí operace dokončena; načtěte její aktuální stav.';
  }
 })().catch(publicationMessage).finally(()=>{if(id!=='cms-generate-button'&&id!=='cms-deployment-run')button.disabled=false;});
},true);
document.querySelector('#project-publication-approve').addEventListener('click',async()=>{try{
 const ctx=publicationScope(),r=publicationRelease();if(ctx.dirty)throw Error('Nejprve uložte změny a vytvořte nové vydání.');
 if(ctx.reviewedReleaseId!==r.release_id)throw Error('Nejprve zobrazte přesné soubory vybraného vydání.');
 if(!document.querySelector('#project-publication-approve-confirm').checked)throw Error('Potvrďte přesné veřejné vydání.');
 const result=await publicationRequest('approve',{site_set_id:ctx.site.id,expected_head:ctx.head,operation_id:crypto.randomUUID(),release_artifact_id:r.id,release_id:r.release_id,approved:true});ctx.head=result.commit_id;activeProject.head=result.commit_id;
 await publicationReloadReleases();publicationStatus.textContent='Přesné vydání je schválené. Deployment nebyl proveden.';
}catch(e){publicationMessage(e);}});
document.querySelector('#project-publication-target').addEventListener('click',async()=>{try{
 const ctx=publicationScope();if(!ctx.site)throw Error('Nejprve uložte celek.');
 if(!window.confirm('Přiřadit tento publikační celek existujícímu portálu main na tomto uzlu? DNS ani veřejný obsah se nezmění.'))return;
 const result=await publicationRequest('target/configure',{site_set_id:ctx.site.id,allowed_hostnames:[...new Set([...cmsConfig.sites.map(s=>s.hostname),...(ctx.pageData?.pages||[]).filter(p=>p.disclosure==='candidate').map(p=>p.hostname)])].sort(),confirmed:true});
 publicationStatus.textContent=result.target.mode==='legacy'?'Připraveno; autoritu převede až samostatně potvrzená migrace.':'Celek je přiřazen portálu. Žádný deployment neproběhl.';
}catch(e){publicationMessage(e);}});
document.querySelector('#project-publication-operational').addEventListener('click',async()=>{try{
 const ctx=publicationScope(),r=publicationRelease();const result=await publicationRequest('deployment/status',{site_set_id:ctx.site.id,release_artifact_id:r.id});fillCmsDeploymentStatus(result);
 document.querySelector('#cms-deployment-preview-button').hidden=!ctx.status.can_deploy||!result.configured||result.state==='unavailable';
 ctx.pending=result.pending_operation||null;document.querySelector('#project-publication-cancel-prepared').hidden=!ctx.pending||ctx.pending.state!=='prepared';
 if(ctx.pending){
  document.querySelector('#cms-deployment-request-preview').textContent=JSON.stringify(ctx.pending,null,2);document.querySelector('#cms-deployment-preview').hidden=false;
  if(ctx.pending.state==='prepared'){
   ctx.deployScope={site_set_id:ctx.site.id,release_artifact_id:r.id};ctx.plan={preview_sha256:ctx.pending.preview_sha256,plan:ctx.pending.plan};cmsDeploymentPreview=ctx.plan;
   ctx.deployAttempt={...ctx.deployScope,operation_id:ctx.pending.operation_id,preview_sha256:ctx.pending.preview_sha256,approved:true};
  }
 }

}catch(e){publicationMessage(e);}});
document.querySelector('#project-publication-cancel-prepared').addEventListener('click',async()=>{try{
 const ctx=publicationScope(),r=publicationRelease();if(!ctx.pending||ctx.pending.state!=='prepared')throw Error('Nejdříve ověřte neodeslaný stav operace.');
 if(!window.confirm('Zrušit tuto připravenou operaci, která nebyla odeslána provideru?'))return;
 await publicationRequest('deployment/cancel',{site_set_id:ctx.site.id,release_artifact_id:r.id,operation_id:ctx.pending.operation_id,confirmed:true});
 ctx.pending=null;ctx.plan=null;ctx.deployAttempt=null;cmsDeploymentPreview=null;document.querySelector('#project-publication-cancel-prepared').hidden=true;document.querySelector('#cms-deployment-preview').hidden=true;
 publicationStatus.textContent='Neodeslaná operace byla zrušena; Cloudflare nebyl změněn.';
}catch(e){publicationMessage(e);}});
async function publicationLoadCandidates(){const result=await publicationRequest('candidates',{site_set_id:publicationScope().site.id});publicationCandidates=result.items;
 const select=document.querySelector('#project-publication-source');select.replaceChildren();for(const [i,item] of result.items.entries()){const o=document.createElement('option');o.value=String(i);o.textContent=item.title;select.append(o);}publicationFillCandidate();}
function publicationCandidate(){const c=publicationCandidates[Number(document.querySelector('#project-publication-source').value)];if(!c)throw Error('Nejprve načtěte dostupné veřejné výstupy.');return c;}
function publicationFillCandidate(){if(!publicationCandidates.length){document.querySelector('#project-publication-source-pin').textContent='Žádný dostupný veřejně klasifikovaný výstup.';return;}const c=publicationCandidate();document.querySelector('#project-publication-source-pin').textContent=JSON.stringify({scope:'catalog-projection-only',source_project_id:c.source_project_id,artifact_id:c.source_artifact_id,commit_id:c.source.commit_id,sha256:c.source.sha256},null,2);document.querySelector('#project-publication-source-name').value=c.approvals[0]?.projection.name||c.title;document.querySelector('#project-publication-source-description').value=c.approvals[0]?.projection.description||'';document.querySelector('#project-publication-source-url').value=c.approvals[0]?.projection.url||'';document.querySelector('#project-publication-source-confirm').checked=false;}
document.querySelector('#project-publication-candidates').addEventListener('click',()=>publicationLoadCandidates().catch(publicationMessage));
document.querySelector('#project-publication-source').addEventListener('change',publicationFillCandidate);
document.querySelector('#project-publication-source-approve').addEventListener('click',async()=>{try{
 const ctx=publicationScope(),c=publicationCandidate();if(!document.querySelector('#project-publication-source-confirm').checked)throw Error('Potvrďte přesný veřejný rozsah.');
 const approved=await publicationRequest('public-selection',{project_id:c.source_project_id,expected_head:c.source_head,operation_id:crypto.randomUUID(),source_artifact_id:c.source_artifact_id,recipient_project_id:ctx.pid,site_set_id:ctx.site.id,
 projection:{name:document.querySelector('#project-publication-source-name').value,description:document.querySelector('#project-publication-source-description').value,url:document.querySelector('#project-publication-source-url').value,kind:document.querySelector('#project-publication-source-kind').value,updated:new Date().toISOString()}});
 if(c.source_project_id===ctx.pid){ctx.head=approved.commit_id;activeProject.head=approved.commit_id;}
 await publicationLoadCandidates();publicationStatus.textContent='Zdroj nativně schválil přesný veřejný rozsah pro tento celek.';
}catch(e){publicationMessage(e);}});
document.querySelector('#project-publication-source-add').addEventListener('click',()=>{try{
 const ctx=publicationScope(),c=publicationCandidate(),a=c.approvals[0];if(!a)throw Error('Chybí konkrétní veřejný souhlas správce zdroje.');
 const selected=ctx.site.catalog.find(x=>x.source_project_id===c.source_project_id&&x.selection_id===a.id);if(selected){selected.authorization=c.authorization;selected.hostnames=[...new Set([...selected.hostnames,cmsHostname.value])];}else ctx.site.catalog.push({source_project_id:c.source_project_id,selection_id:a.id,authorization:c.authorization,hostnames:[cmsHostname.value]});ctx.dirty=true;ctx.preview=null;publicationRenderSelections();
}catch(e){publicationMessage(e);}});
function publicationPageMessage(error){document.querySelector('#publication-page-message').textContent=error.message||String(error);const list=document.querySelector('#publication-list-message');if(list)list.textContent=error.message||String(error);}
async function publicationLoadPages(){
 const ctx=publicationScope();if(!ctx.site)return;const sid=ctx.site.id,head=ctx.head,generation=(ctx.pageLoadGeneration||0)+1;ctx.pageLoadGeneration=generation;
 const data=await publicationRequest('pages/list',{site_set_id:sid});
 if(publicationContext!==ctx||ctx.site?.id!==sid||ctx.head!==head||ctx.pageLoadGeneration!==generation||ctx.pageDirty)return;
 if(data.expected_head!==head)throw Error('Revize projektu se od načtení editoru změnila. Znovu načtěte webový celek; rozpracovaný text nejprve uchovejte.');
 ctx.pageData=data;
 const select=document.querySelector('#publication-page-select');select.replaceChildren();for(const page of data.pages){const option=new Option(page.title+(page.disclosure==='hold'?' — soukromá revize':''),page.id);select.append(option);}
 document.querySelector('#publication-hold-preview').hidden=!data.pages.some(p=>p.disclosure==='hold');
 const sources=document.querySelector('#publication-page-image-source');sources.replaceChildren();for(const item of data.image_sources)sources.append(new Option(item.title,item.id));
 const selected=data.pages.find(p=>p.id===ctx.selectedPageId)||data.pages.find(p=>p.hostname===ctx.selectedHost);if(selected)publicationShowPage(selected);
 document.querySelector('#publication-page-message').textContent=`Obsahové stránky: ${data.pages.length}. Výběr nevytváří veřejné schválení.`;
}
function publicationShowPage(page){
 const ctx=publicationScope();ctx.editPage=structuredClone(page);document.querySelector('#publication-page-description').value=page.description||'';
 for(const field of ['title','slug','hostname','status','placement','markdown'])document.querySelector('#publication-page-'+field).value=page[field];
 document.querySelector('#publication-page-disclosure').textContent=page.disclosure==='hold'?'Pozastaveno pro soukromou revizi. Tato stránka není součástí běžného kandidáta.':'Redakční kandidát. Dosud není schválený pro veřejné zveřejnění.';
 const related=document.querySelector('#publication-page-related');related.replaceChildren();for(const item of ctx.pageData?.pages||[]){if(item.id===page.id||item.disclosure==='hold'&&page.disclosure!=='hold')continue;const option=new Option(item.title,item.slug);option.selected=page.related.includes(item.slug);related.append(option);}
 publicationRenderPageImages();
}
function publicationRenderPageImages(){
 const list=document.querySelector('#publication-page-images');list.replaceChildren();
 for(const [index,image] of publicationScope().editPage.images.entries()){
  const box=document.createElement('fieldset'),legend=document.createElement('legend');legend.textContent=(publicationScope().pageData?.image_sources.find(i=>i.id===image.pin.artifact_id)?.title||'Vybraný obrázek');box.append(legend);
  for(const [field,label] of [['alt','Alternativní text'],['caption','Popisek']]){const wrap=document.createElement('label'),input=document.createElement('input');wrap.textContent=label;input.value=image[field];input.maxLength=2048;input.addEventListener('input',()=>{image[field]=input.value;});wrap.append(input);box.append(wrap);}
  const role=document.createElement('select');role.append(new Option('Hlavní obrázek','hero'),new Option('Galerie','gallery'));role.value=image.role;role.addEventListener('change',()=>image.role=role.value);box.append(role);
  const remove=document.createElement('button');remove.type='button';remove.textContent='Odebrat z výběru';remove.addEventListener('click',()=>{publicationScope().editPage.images.splice(index,1);publicationScope().pageDirty=true;publicationRenderPageImages();});box.append(remove);list.append(box);
 }
}
document.querySelector('#publication-pages-load').addEventListener('click',()=>publicationLoadPages().catch(publicationPageMessage));
document.querySelector('#publication-page-select').addEventListener('change',event=>{const page=publicationScope().pageData.pages.find(p=>p.id===event.target.value);if(page)publicationShowPage(page);});
document.querySelector('#publication-page-new').addEventListener('click',()=>publicationShowPage({id:crypto.randomUUID(),title:'Nová stránka',slug:'nova-stranka',hostname:'preview.example.test',status:'Návrh',placement:'page',markdown:'# Nová stránka',disclosure:'candidate',images:[],related:[],source_pin:null}));
document.querySelector('#publication-page-image-add').addEventListener('click',()=>{const ctx=publicationScope(),id=document.querySelector('#publication-page-image-source').value;if(!ctx.editPage||!id)return;ctx.editPage.images.push({pin:{artifact_id:id},alt:'Popište obsah obrázku',caption:'Návrh k revizi',role:'gallery'});ctx.pageDirty=true;publicationRenderPageImages();});
async function publicationSavePage(){
 const ctx=publicationScope(),page=ctx.editPage;if(!page)throw Error('Vyberte nebo vytvořte stránku.');
 const request={description:document.querySelector('#publication-page-description').value,site_set_id:ctx.site.id,page_id:page.id,expected_head:ctx.head,operation_id:crypto.randomUUID(),disclosure:page.disclosure,source_artifact_id:page.source_pin?.artifact_id||null,collections:page.collections||[],images:page.images.map(i=>({artifact_id:i.pin.artifact_id,alt:i.alt,caption:i.caption,role:i.role})),related:[...document.querySelector('#publication-page-related').selectedOptions].map(o=>o.value)};
 for(const field of ['title','slug','hostname','status','placement','markdown'])request[field]=document.querySelector('#publication-page-'+field).value;
 const result=await publicationRequest('pages/save',request);ctx.head=result.commit_id;activeProject.head=result.commit_id;ctx.pageDirty=false;ctx.selectedHost=request.hostname;ctx.selectedPageId=request.page_id;await publicationLoadPages();document.querySelector('#publication-page-message').textContent='Stránka je uložená v projektu.';const message=document.querySelector('#publication-list-message');if(message)message.textContent='Pravidla seznamů jsou uložená v projektu.';
}
document.querySelector('#publication-page-save').addEventListener('click',()=>publicationSavePage().catch(publicationPageMessage));
for(const [id,mode] of [['publication-graph-preview','candidate'],['publication-hold-preview','hold']])document.getElementById(id).addEventListener('click',async()=>{try{
 const ctx=publicationScope();if(ctx.dirty||ctx.pageDirty)await publicationSave();document.querySelector('#publication-page-message').textContent='Sestavuji web z připnutých projektových dat…';
 const heldSelection=ctx.pageData?.pages.some(p=>p.hostname===ctx.selectedHost&&p.disclosure==='hold');
 if(mode==='hold'&&!heldSelection){const selected=ctx.pageData.pages.find(p=>p.disclosure==='hold');if(!selected)throw Error('Není pozastavená stránka.');publicationOpenHost(selected.hostname);return;}
 if(mode==='candidate'&&heldSelection){queueMicrotask(()=>document.querySelector('#publication-hold-preview').click());return;}
 const result=mode==='candidate'?await publicationRequest('preview',{site_set_id:ctx.site.id,hostname:heldSelection?cmsHostname.value:ctx.selectedHost||cmsHostname.value,path:publicationRoutePath()}):await publicationRequest('pages/preview',{site_set_id:ctx.site.id,mode,path:publicationRoutePath(),hostname:ctx.pageData?.pages.some(p=>p.hostname===ctx.selectedHost&&p.disclosure==='hold')?ctx.selectedHost:undefined});ctx.graphPreview=result;ctx.previewDisplayMode=mode;
 if(mode==='candidate'){ctx.reviewedReleaseId=null;document.querySelector('#project-publication-approve-confirm').checked=false;ctx.preview=result;cmsPreview={request:{config:structuredClone(cmsConfig),hostname:ctx.selectedHost},result};document.querySelector('#cms-preview-frame').srcdoc=result.html;document.querySelector('#cms-preview').hidden=false;document.querySelector('#cms-confirm').checked=false;document.querySelector('#cms-generate-button').disabled=true;document.querySelector('#cms-request-preview').textContent=JSON.stringify({input_digest:result.input_digest,files:result.files},null,2);}else{ctx.preview=null;cmsPreview=null;document.querySelector('#cms-preview').hidden=true;}
 document.querySelector('#publication-graph-frame').hidden=mode==='candidate';
 document.querySelector('#publication-graph-frame').srcdoc=result.html;document.querySelector('#publication-graph-result').hidden=false;
 document.querySelector('#publication-graph-summary').textContent=`Vydání: ${result.pages.length} webů, ${result.files.length} souborů. Náhled zobrazuje jen vybranou doménu; další otevřete vlevo.`;
 document.querySelector('#publication-page-message').textContent=mode==='hold'?'Samostatná soukromá revize; není součástí kandidáta vydání.':'Náhled je připravený. Nic nebylo nasazeno.';
}catch(e){publicationPageMessage(e);}});

'''

from spikes.publication_workspace_ui import HTML as WORKSPACE_HTML, CSS as WORKSPACE_CSS, JS as WORKSPACE_JS
HTML += WORKSPACE_HTML
CSS += WORKSPACE_CSS
JS += WORKSPACE_JS

from spikes.publication_routing_ui import JS as ROUTING_JS
JS += ROUTING_JS

from spikes.publication_shared_ui import HTML as SHARED_HTML, JS as SHARED_JS
HTML += SHARED_HTML
JS += SHARED_JS

from spikes.publication_analytics_ui import HTML as ANALYTICS_HTML, JS as ANALYTICS_JS
HTML += ANALYTICS_HTML
JS += ANALYTICS_JS

from spikes.publication_bulk_ui import HTML as BULK_HTML, JS as BULK_JS
HTML += BULK_HTML
JS += BULK_JS
