# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Project publication UI reuses the existing domain/section editor."""
HTML='''<section id="project-publication-panel" hidden>
<h3>Webové stránky</h3><p id="project-publication-status" role="status" aria-live="polite"></p>
<label>Publikační celek <select id="project-publication-select"></select></label>
<div class="form-actions"><button id="project-publication-new" type="button">Nový celek</button><button id="project-publication-reload" type="button">Znovu načíst</button><button id="project-publication-save" type="button">Uložit konfiguraci</button></div>
<label>Název celku <input id="project-publication-title" maxlength="200"></label>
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
openRegisteredProject=async function(...args){if(publicationContext?.dirty&&!window.confirm('Opustit neuložené změny webového celku?'))return false;publicationReset();return publicationOriginalOpen(...args);};
const publicationOriginalSettings=openSettings;
openSettings=function(...args){publicationReset();return publicationOriginalSettings(...args);};
function publicationScope(){if(!publicationContext||activeProject?.id!==publicationContext.pid)throw Error('Znovu otevřete weby správného projektu.');return publicationContext;}
async function publicationRequest(action,body={}){
 const ctx=publicationScope();const result=await projectRequest('/v1/project-publication/'+action,{project_id:ctx.pid,...body},120000);
 if(publicationContext!==ctx||activeProject?.id!==ctx.pid)throw Error('Projekt se změnil; starý výsledek nebyl přenesen.');return result;
}
function publicationMessage(error){publicationStatus.textContent=error.message||String(error);}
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
 if(!activeProject)throw Error('Nejprve otevřete projekt.');publicationReset();
 publicationContext={pid:activeProject.id,site:null,preview:null,dirty:false,status:null,head:activeProject.head};
 if(!await navigateMainTab(document.querySelector('#outputs-overview-tab'))){publicationReset();return;}publicationPanel.hidden=false;publicationStatus.textContent='Načítám publikační celek projektu…';
 const result=await publicationRequest('status');const ctx=publicationScope();ctx.status=result;ctx.head=result.expected_head;
 const select=document.querySelector('#project-publication-select');select.replaceChildren();
 for(const site of result.site_sets){const o=document.createElement('option');o.value=site.id;o.textContent=site.title;select.append(o);}
 for(const id of ['project-publication-new','project-publication-save'])document.getElementById(id).disabled=!result.can_edit||!result.module_ready;
 for(const id of ['project-publication-approve','project-publication-approve-confirm'])document.getElementById(id).disabled=!result.can_approve;
 document.querySelector('#project-publication-target').hidden=!result.can_deploy;
 document.querySelector('#cms-deployment-run').hidden=!result.can_deploy;
 if(result.site_sets.length)publicationShow(result.site_sets[0]);
 publicationRenderReleases(result.releases);if(document.querySelector('#project-publication-releases').options.length)await publicationViewRelease();publicationStatus.textContent=result.module_ready?'Konfiguraci a vydání vlastní tento projekt.':'Povolte kompatibilní modul v Nastavení → Weby.';
}
function publicationRenderReleases(releases){
 publicationScope().reviewedReleaseId=null;document.querySelector('#project-publication-approve-confirm').checked=false;
 const select=document.querySelector('#project-publication-releases');const previous=select.value;select.replaceChildren();
 publicationScope().releases=releases;
 for(const r of releases.filter(r=>r.site_set_id===publicationScope().site?.id)){
  const o=document.createElement('option');o.value=r.id;o.textContent=`${r.release_id} · ${r.approved?'schválené':'bez veřejného schválení'}`;select.append(o);
 }if([...select.options].some(o=>o.value===previous))select.value=previous;
}
async function publicationReloadReleases(){const result=await publicationRequest('status');publicationScope().head=result.expected_head;publicationRenderReleases(result.releases);if(document.querySelector('#project-publication-releases').options.length)await publicationViewRelease();}
function publicationRelease(){const ctx=publicationScope(),rid=document.querySelector('#project-publication-releases').value;const r=ctx.releases.find(r=>r.id===rid);if(!r)throw Error('Nejprve vytvořte a vyberte vydání.');return r;}
async function publicationViewRelease(){
 const ctx=publicationScope(),r=publicationRelease();ctx.reviewedReleaseId=null;document.querySelector('#project-publication-approve-confirm').checked=false;
 document.querySelector('#project-publication-approve').disabled=true;document.querySelector('#project-publication-approve-confirm').disabled=true;
 const result=await publicationRequest('release-preview',{site_set_id:ctx.site.id,release_artifact_id:r.id,hostname:cmsHostname.value});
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
document.querySelector('#project-publication-select').addEventListener('change',event=>{
 const site=publicationScope().status.site_sets.find(s=>s.id===event.target.value);if(site){publicationShow(site);publicationRenderReleases(publicationScope().releases);if(document.querySelector('#project-publication-releases').options.length)publicationViewRelease().catch(publicationMessage);}
});
publicationPanel.addEventListener('input',event=>{if(publicationContext&&(event.target.closest('#cms-editor')||event.target.id==='project-publication-title')&&!event.target.matches('#cms-confirm,#cms-deployment-confirm')){publicationContext.dirty=true;publicationContext.preview=null;document.querySelector('#project-publication-approve-confirm').checked=false;}});
publicationPanel.addEventListener('change',event=>{if(publicationContext&&event.target.closest('#cms-editor')&&!event.target.matches('#cms-confirm,#cms-deployment-confirm')){publicationContext.dirty=true;publicationContext.preview=null;}});
document.addEventListener('click',event=>{
 const button=event.target.closest('button');if(!button)return;
 if(!publicationContext){if(['cms-preview-button','cms-generate-button','cms-deployment-preview-button','cms-deployment-run'].includes(button.id)){event.preventDefault();event.stopImmediatePropagation();}return;}
 const id=button.id;if(['cms-add-domain','cms-remove-domain'].includes(id)){publicationContext.dirty=true;publicationContext.preview=null;}if(!['cms-preview-button','cms-generate-button','cms-deployment-preview-button','cms-deployment-run'].includes(id))return;
 event.preventDefault();event.stopImmediatePropagation();button.disabled=true;
 (async()=>{
  const ctx=publicationScope();
  if(id==='cms-preview-button'){
   if(ctx.dirty)await publicationSave();
   const result=await publicationRequest('preview',{site_set_id:ctx.site.id,hostname:cmsHostname.value});ctx.preview=result;
   cmsPreview={request:{config:structuredClone(cmsConfig),hostname:cmsHostname.value},result};
   document.querySelector('#cms-preview-frame').srcdoc=result.html;document.querySelector('#cms-request-preview').textContent=JSON.stringify({input_digest:result.input_digest,project_id:ctx.pid,site_set_id:ctx.site.id},null,2);
   document.querySelector('#cms-preview').hidden=false;document.querySelector('#cms-confirm').checked=false;document.querySelector('#cms-generate-button').disabled=true;
   publicationStatus.textContent='Izolovaný náhled je připraven; vydání ještě nevzniklo.';
  }else if(id==='cms-generate-button'){
   if(!ctx.preview||!document.querySelector('#cms-confirm').checked)throw Error('Potvrďte aktuální náhled.');
   if(!ctx.generationAttempt)ctx.generationAttempt={site_set_id:ctx.site.id,expected_head:ctx.preview.expected_head,operation_id:crypto.randomUUID(),input_digest:ctx.preview.input_digest,approved:true};
   const result=await publicationRequest('generate',ctx.generationAttempt);ctx.head=result.commit_id;activeProject.head=result.commit_id;ctx.generationAttempt=null;
   await publicationReloadReleases();publicationStatus.textContent='Přesné vydání je uložené v projektu. Veřejné schválení je samostatný krok.';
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
 const result=await publicationRequest('target/configure',{site_set_id:ctx.site.id,allowed_hostnames:cmsConfig.sites.map(s=>s.hostname).sort(),confirmed:true});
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
'''
