# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""One selection, read-only comparison and one confirmed multi-host release."""
HTML='''<section id="publication-view-bulk" role="tabpanel" hidden>
<h4>Hromadná správa webů</h4>
<p>Vyberte weby a společnou knihovnu. Kontrola porovná jejich obsah a kód publikace s aktivním vydáním. Aktualizace připraví jedno společné vydání; ostatní weby zachová.</p>
<div class="form-actions"><button type="button" id="publication-bulk-all">Vybrat vše</button><button type="button" id="publication-bulk-none">Zrušit výběr</button><button type="button" id="publication-bulk-changed">Vybrat k aktualizaci</button></div>
<div id="publication-bulk-domains"></div>
<div class="form-actions"><button type="button" id="publication-bulk-check">Zkontrolovat vybrané</button><button type="button" id="publication-bulk-update">Aktualizovat vybrané</button><button type="button" id="publication-bulk-resume" hidden>Ověřit rozpracovanou akci</button></div>
<p id="publication-bulk-message" role="status" aria-live="polite"></p>
</section>'''

JS=r'''
const bulkEl=id=>document.querySelector('#publication-bulk-'+id);
document.querySelector('.publication-domain-workbench').append(document.querySelector('#publication-view-bulk'));
const bulkTab=document.createElement('button');bulkTab.type='button';bulkTab.role='tab';bulkTab.dataset.publicationView='bulk';bulkTab.setAttribute('aria-selected','false');bulkTab.textContent='Hromadné akce';bulkTab.addEventListener('click',()=>{publicationView('bulk');bulkLoad().catch(bulkError);});document.querySelector('#publication-workspace-tabs').append(bulkTab);
const bulkLabels={unverified:'Neověřeno',current:'Aktuální obsah',outdated:'K aktualizaci',unpublished:'Dosud nevydáno',unavailable:'Nedostupné',unknown:'Stav neověřen'};
let bulkGeneration=0;
const bulkResetPublication=publicationReset;publicationReset=function(){bulkResetPublication();bulkGeneration++;bulkEl('domains').replaceChildren();bulkEl('message').textContent='';bulkEl('resume').hidden=true;};
function bulkError(error){bulkEl('message').textContent=error.message||String(error);}
function bulkSelected(){return [...bulkEl('domains').querySelectorAll('input:checked')].map(e=>e.value).sort();}
function bulkScope(ctx,sid,generation){return publicationContext===ctx&&activeProject?.id===ctx.pid&&ctx.site?.id===sid&&(generation===undefined||generation===bulkGeneration);}
async function bulkLoad(){
 const ctx=publicationScope(),sid=ctx.site?.id,generation=++bulkGeneration;if(!sid)return;
 const previous=ctx.bulkSiteSet===sid?ctx.bulkSelected||null:null;bulkEl('domains').replaceChildren();bulkEl('message').textContent='Načítám weby…';
 const pending=await publicationRequest('publish/pending',{site_set_id:sid});if(!bulkScope(ctx,sid,generation))return;bulkEl('resume').hidden=!pending.attempt;if(pending.attempt)ctx.publishAttempt=ctx.publishAttempt||pending.attempt;
 const data=await publicationRequest('bulk/list',{site_set_id:sid});if(!bulkScope(ctx,sid,generation))return;
 ctx.bulkInventory=data;ctx.bulkRows=null;ctx.bulkSiteSet=sid;
 bulkEl('domains').replaceChildren();
 for(const row of data.domains){const label=document.createElement('label'),input=document.createElement('input'),state=document.createElement('span');input.type='checkbox';input.value=row.hostname;input.checked=!previous||previous.includes(row.hostname);input.addEventListener('change',()=>{ctx.bulkSelected=bulkSelected();});state.dataset.bulkState=row.hostname;state.textContent=' — Neověřeno';label.append(input,document.createTextNode(' '+row.hostname+(row.kind==='library'?' · knihovna':'')),state);bulkEl('domains').append(label);}
 ctx.bulkSelected=bulkSelected();bulkEl('update').disabled=!ctx.status.can_approve||!ctx.status.can_deploy;bulkEl('check').disabled=!ctx.status.can_approve||!ctx.status.can_deploy;
 bulkEl('resume').hidden=!data.pending;
 bulkEl('message').textContent=data.pending?'Čeká dříve potvrzená akce pro: '+data.pending_selection.join(', ')+'. Ověřte její stav.':'Vyberte weby a spusťte kontrolu.';
}
for(const [id,checked]of [['all',true],['none',false]])bulkEl(id).addEventListener('click',()=>{for(const input of bulkEl('domains').querySelectorAll('input'))input.checked=checked;publicationScope().bulkSelected=bulkSelected();});
bulkEl('changed').addEventListener('click',()=>{const ctx=publicationScope();if(!ctx.bulkRows)return;const changed=new Set(ctx.bulkRows.filter(r=>['outdated','unpublished'].includes(r.state)).map(r=>r.hostname));for(const input of bulkEl('domains').querySelectorAll('input'))input.checked=changed.has(input.value);ctx.bulkSelected=bulkSelected();});
async function bulkCheck(){
 const ctx=publicationScope(),sid=ctx.site.id,selected=bulkSelected(),generation=++bulkGeneration;
 if(!selected.length)throw Error('Vyberte alespoň jeden web.');if(ctx.dirty||ctx.pageDirty||ctx.sharedDirty)throw Error('Nejprve uložte rozpracované změny.');
 ctx.bulkRows=null;bulkEl('message').textContent='Kontroluji vybrané weby…';bulkEl('check').disabled=true;
 for(const state of bulkEl('domains').querySelectorAll('[data-bulk-state]'))state.textContent=' — Neověřeno';
 try{const data=await publicationRequest('bulk/check',{site_set_id:sid,expected_head:ctx.bulkInventory?.expected_head||ctx.head,hostnames:selected});if(!bulkScope(ctx,sid,generation))return;
 ctx.bulkRows=data.domains;for(const row of data.domains){const state=[...bulkEl('domains').querySelectorAll('[data-bulk-state]')].find(e=>e.dataset.bulkState===row.hostname);if(state)state.textContent=' — '+(bulkLabels[row.state]||row.state)+(row.changed_files===null?'':' ('+row.changed_files+' změněných souborů)');}
 bulkEl('message').textContent=data.message;bulkEl('resume').hidden=!data.pending;
 }catch(error){if(bulkScope(ctx,sid,generation))throw error;}finally{if(bulkScope(ctx,sid))bulkEl('check').disabled=false;}
}
bulkEl('check').addEventListener('click',()=>bulkCheck().catch(bulkError));
async function bulkRefresh(ctx,sid){
 if(!bulkScope(ctx,sid))return false;
 if(ctx.dirty||ctx.pageDirty||ctx.sharedDirty){await bulkLoad();return bulkScope(ctx,sid);}
 const selected=ctx.bulkSelected;await openProjectPublications();
 const fresh=publicationContext;if(!fresh||fresh.pid!==ctx.pid||fresh.site?.id!==sid)return false;
 fresh.bulkSelected=selected;fresh.bulkSiteSet=sid;await bulkLoad();return publicationContext===fresh;
}
function bulkPendingControls(ctx,state){if(publicationContext!==ctx)return;bulkEl('resume').hidden=false;document.querySelector('#publication-publish-cancel').hidden=state!=='prepared';document.querySelector('#publication-publish-close').hidden=state!=='unknown';}
async function bulkObserve(){
 const ctx=publicationScope(),sid=ctx.site.id;const pending=ctx.publishAttempt?{attempt:ctx.publishAttempt}:await publicationRequest('publish/pending',{site_set_id:sid});if(!bulkScope(ctx,sid))return;
 const attempt=pending.attempt;if(!attempt){bulkEl('resume').hidden=true;bulkEl('message').textContent='Žádná rozpracovaná akce.';return;}
 ctx.publishAttempt=attempt;const result=await publicationRequest('publish/status',attempt);if(!bulkScope(ctx,sid))return;
 if(['completed','closed-unverified'].includes(result.state)){ctx.publishAttempt=null;try{if(!await bulkRefresh(ctx,sid))return;}catch(error){if(publicationContext?.pid!==ctx.pid||publicationContext?.site?.id!==sid)return;}bulkEl('message').textContent=result.state==='completed'?'Předchozí aktualizace byla ověřena.':'Předchozí akce byla uzavřena jako neověřená. Nová aktualizace vyžaduje nové potvrzení.';return;}
 bulkPendingControls(ctx,result.state);bulkEl('message').textContent=result.state==='prepared'?'Dříve potvrzená akce čeká na dokončení. Použijte Aktualizovat vybrané pro její obnovení.':'Výsledek je neověřený. Použijte Ověřit rozpracovanou akci; nasazení se automaticky neopakuje.';
}
bulkEl('resume').addEventListener('click',()=>bulkObserve().catch(bulkError));
bulkEl('update').addEventListener('click',async()=>{
 const ctx=publicationScope(),sid=ctx.site?.id,button=bulkEl('update');if(!sid||ctx.publishBusy)return;ctx.publishBusy=true;button.disabled=true;document.querySelector('#publication-publish').disabled=true;
 try{
  const inventory=await publicationRequest('bulk/list',{site_set_id:sid});if(!bulkScope(ctx,sid))return;
  if(ctx.publishAttempt||inventory.pending){ctx.publishAttempt=ctx.publishAttempt||inventory.pending;const result=await publicationRequest('publish/status',ctx.publishAttempt);if(!bulkScope(ctx,sid))return;
   if(['completed','closed-unverified'].includes(result.state)){ctx.publishAttempt=null;if(!await bulkRefresh(ctx,sid))return;bulkEl('message').textContent='Předchozí akce je uzavřená. Novou aktualizaci spusťte samostatně.';return;}
   if(result.state!=='prepared'){bulkPendingControls(ctx,result.state);throw Error('Předchozí akce je neověřená. Nové nasazení nebylo spuštěno.');}
   if(!window.confirm('Dokončit dříve potvrzenou akci pro '+(inventory.pending_selection||[]).join(', ')+'? Původní výběr zůstane zachovaný.'))return;
  }else{
   const selected=bulkSelected();if(!selected.length)throw Error('Vyberte alespoň jeden web.');
   if(ctx.head!==inventory.expected_head)throw Error('Projekt se změnil v jiném okně. Použijte Znovu načíst před aktualizací; rozpracovaný text zůstává zachovaný.');
   bulkEl('message').textContent='Ukládám a připravuji společné vydání…';await publicationSave();if(!bulkScope(ctx,sid))return;
   const operation_id=crypto.randomUUID(),preview=await publicationRequest('publish/prepare',{site_set_id:sid,operation_id,expected_head:ctx.head,hostnames:selected});if(!bulkScope(ctx,sid))return;
   ctx.head=preview.expected_head;activeProject.head=ctx.head;const plan=preview.plan,attempt={site_set_id:sid,operation_id,preview_sha256:preview.preview_sha256,approved:true};
   if(!window.confirm('Aktualizovat společně tyto weby?\n\n'+plan.selected_hostnames.join('\n')+'\n\n'+plan.files+' souborů. Ostatní weby zůstanou v poslední publikované podobě. DNS se nemění.'+(plan.activate_project?'\nSpráva portálu se převede do projektu se zálohou původního nastavení.':''))){await publicationRequest('publish/cancel',attempt);await bulkLoad();bulkEl('message').textContent='Aktualizace zrušena před nasazením.';return;}
   ctx.publishAttempt=attempt;
  }
  bulkEl('message').textContent='Aktualizuji společné vydání…';await publicationRequest('publish/confirm',ctx.publishAttempt);if(!bulkScope(ctx,sid))return;
  ctx.publishAttempt=null;if(!await bulkRefresh(ctx,sid))return;bulkEl('message').textContent='Společná aktualizace dokončena. Stav obsahu můžete znovu zkontrolovat.';
 }catch(error){if(bulkScope(ctx,sid)){bulkError(error);if(ctx.publishAttempt){try{const current=await publicationRequest('publish/status',ctx.publishAttempt);bulkPendingControls(ctx,current.state);}catch(ignored){bulkEl('resume').hidden=false;}}}}
 finally{ctx.publishBusy=false;if(bulkScope(ctx,sid)){button.disabled=false;document.querySelector('#publication-publish').disabled=!ctx.status.can_approve||!ctx.status.can_deploy;}}
});
'''
