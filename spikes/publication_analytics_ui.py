# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Anonymous traffic reports inside the existing publication workbench."""
HTML='''<section id="publication-view-analytics" role="tabpanel" hidden>
<h4>Návštěvnost</h4>
<label>Zdroj dat <select id="publication-analytics-source"><option value="cloudflare">Cloudflare Web Analytics</option><option value="d1">Vlastní měření D1</option></select></label>
<p id="publication-analytics-explanation"></p>
<p id="publication-analytics-status" role="status"></p>
<label>Web <select id="publication-analytics-host"></select></label>
<label>Od <input type="date" id="publication-analytics-start"></label><label>Do <input type="date" id="publication-analytics-end"></label>
<button type="button" id="publication-analytics-refresh">Načíst statistiky</button><button type="button" id="publication-analytics-export" disabled>CSV export</button>
<p id="publication-analytics-summary"></p><div id="publication-analytics-chart" role="img" aria-label="Denní návštěvnost"></div>
<div id="publication-analytics-tables"></div>
<details id="publication-analytics-settings"><summary>Nastavení měření</summary>
<p>Připojte vlastní D1 databázi se schématem návštěvnosti. Přístup zůstane na tomto uzlu. Uložení pouze připraví změnu; zapnutí i vypnutí se projeví po potvrzené publikaci webu.</p>
<label>D1 database ID <input id="publication-analytics-database" maxlength="36"></label>
<label>Měřené weby (prázdný výběr připraví vypnutí) <select id="publication-analytics-enabled" multiple></select></label>
<button type="button" id="publication-analytics-configure">Uložit připojení měření</button>
</details></section>'''

JS=r'''
const analyticsPane=document.querySelector('#publication-view-analytics');document.querySelector('.publication-domain-workbench').append(analyticsPane);
const analyticsEl=id=>document.querySelector('#publication-analytics-'+id);
const analyticsTab=document.createElement('button');analyticsTab.type='button';analyticsTab.role='tab';analyticsTab.dataset.publicationView='analytics';analyticsTab.setAttribute('aria-selected','false');analyticsTab.textContent='Návštěvnost';
analyticsTab.addEventListener('click',()=>{publicationView('analytics');analyticsLoad().catch(analyticsError);});document.querySelector('#publication-workspace-tabs').append(analyticsTab);
let analyticsGeneration=0;
function analyticsError(error){analyticsEl('status').textContent=error.message||String(error);analyticsEl('export').disabled=true;analyticsEl('summary').textContent='';analyticsEl('tables').replaceChildren();analyticsEl('chart').replaceChildren();}
function analyticsCurrent(ctx,generation){return publicationContext===ctx&&analyticsGeneration===generation;}
async function analyticsLoad(){
 const ctx=publicationScope(),generation=++analyticsGeneration;if(!ctx.site)return;
 let status;try{status=await publicationRequest('analytics/status',{site_set_id:ctx.site.id});}catch(error){if(analyticsCurrent(ctx,generation))throw error;return;}if(!analyticsCurrent(ctx,generation))return;
 ctx.analyticsStatus=status;ctx.analyticsReport=null;analyticsEl('export').disabled=true;
 const selected=analyticsEl('host').value;analyticsEl('host').replaceChildren(new Option('Všechny weby',''));
 analyticsEl('enabled').replaceChildren();for(const host of status.hosts){analyticsEl('host').append(new Option(host,host));analyticsEl('enabled').append(new Option(host,host,false,status.enabled_hosts.includes(host)));}
 analyticsEl('host').value=status.hosts.includes(selected)?selected:'';analyticsEl('database').value=status.database_id||'';
 analyticsEl('settings').hidden=analyticsSource()!=='d1'||!(ctx.status.can_deploy&&ctx.status.can_approve);
 const date=new Date(),format=d=>{const p=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:analyticsSource()==='cloudflare'?'UTC':'Europe/Prague',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(d).map(x=>[x.type,x.value]));return p.year+'-'+p.month+'-'+p.day;};
 if(!analyticsEl('end').value)analyticsEl('end').value=format(date);if(!analyticsEl('start').value)analyticsEl('start').value=format(new Date(date.getTime()-29*86400000));
 await analyticsReport();
}
function analyticsSource(){return analyticsEl('source').value;}
function analyticsRequest(){const ctx=publicationScope();return {source:analyticsSource(),site_set_id:ctx.site.id,start:analyticsEl('start').value,end:analyticsEl('end').value,hostname:analyticsEl('host').value||null};}
function analyticsTable(title,columns,rows){const block=document.createElement('section'),heading=document.createElement('h5');heading.textContent=title;block.style.overflowX='auto';block.append(heading);const table=document.createElement('table'),thead=document.createElement('thead'),tr=document.createElement('tr');for(const [,label]of columns){const th=document.createElement('th');th.textContent=label;tr.append(th);}thead.append(tr);table.append(thead);const body=document.createElement('tbody');for(const row of rows){const tr=document.createElement('tr');for(const [key]of columns){const td=document.createElement('td');td.textContent=String(row[key]);tr.append(td);}body.append(tr);}table.append(body);block.append(table);return block;}
async function analyticsReport(){
 const ctx=publicationScope(),generation=++analyticsGeneration;ctx.analyticsReport=null;
 const native=analyticsSource()==='cloudflare';analyticsEl('settings').hidden=native||!(ctx.status.can_deploy&&ctx.status.can_approve);
 analyticsEl('explanation').textContent=native?'Nativní souhrny Cloudflare Web Analytics: návštěvy, zobrazení stránek, země, zařízení a odkazující weby. Data mohou být vzorkovaná; návštěvy nejsou unikátní lidé. Čtení nevyžaduje D1 ani nové publikování. Sběr spravujete v Cloudflare Web Analytics.':'Vlastní anonymní součty D1. Relace se odhadují v rámci karty a dne; nejsou to unikátní lidé. Stejná stránka se v téže kartě a dni znovu nezapočte.';
analyticsEl('export').disabled=true;analyticsEl('summary').textContent='';analyticsEl('tables').replaceChildren();analyticsEl('chart').replaceChildren();analyticsEl('status').textContent='Načítám…';
 const request=analyticsRequest();let data;try{data=await publicationRequest('analytics/report',request);}catch(error){if(analyticsCurrent(ctx,generation))throw error;return;}if(!analyticsCurrent(ctx,generation))return;
 const labels={unconfigured:'Měření není připojené.',disabled:'Měření není nastavené.',unavailable:'Statistiky jsou nyní nedostupné.',empty:'Za vybrané období nejsou zaznamenaná data.',current:'Data načtena.'};
 analyticsEl('status').textContent=(data.message||labels[data.state]||data.state)+(native?'':' Nastavení měření se projeví až potvrzenou publikací; prázdná statistika sama nedokládá aktivní sběr.');
 if(!['current','empty'].includes(data.state))return;
 ctx.analyticsReport={request,data};analyticsEl('export').disabled=false;const visitsLabel=native?'Návštěvy':'Relace';analyticsEl('summary').textContent=visitsLabel+': '+data.totals.visits+(native?' · Zobrazení stránek: ':' · Započtená otevření stránek: ')+data.totals.pageviews+' · Období: '+request.start+' – '+request.end+' · Časové pásmo: '+data.timezone;
 if(native&&data.truncated_groups?.length)analyticsEl('status').textContent+=' Podrobné přehledy obsahují pouze nejčetnější položky; celkový součet je samostatný.';
 if(native&&data.excluded_hosts?.length)analyticsEl('status').textContent+=' Mimo přiřazený publikační cíl: '+data.excluded_hosts.join(', ')+'.';
 const chart=analyticsEl('chart'),maximum=Math.max(1,...data.daily.map(r=>Math.max(r.visits,r.pageviews)));
 for(const row of data.daily){const line=document.createElement('div');line.style.display='flex';line.style.flexWrap='wrap';line.style.gap='.5rem';const day=document.createElement('span');day.textContent=row.day;line.append(day);for(const [key,label,color]of [['visits',visitsLabel.toLowerCase(),'#557b46'],['pageviews','otevření','#426c9b']]){const bar=document.createElement('span');bar.style.display='inline-block';bar.style.width=(row[key]/maximum*180)+'px';bar.style.minWidth='2px';bar.style.background=color;bar.style.height='1rem';bar.title=label+': '+row[key];line.append(bar);}const count=document.createElement('span');count.textContent=row.visits+' / '+row.pageviews;line.append(count);chart.append(line);}
 analyticsEl('tables').append(analyticsTable('Weby',[['hostname','Web'],['visits',visitsLabel],['pageviews','Otevření']],data.domains),analyticsTable('Stránky',[['hostname','Web'],['path','Cesta'],['pageviews','Otevření']],data.pages),analyticsTable('Denní součty',[['day','Den'],['visits',visitsLabel],['pageviews','Otevření']],data.daily));
 if(native)for(const [key,title,label]of [['countries','Země','Země'],['devices','Zařízení','Typ zařízení'],['referrers','Odkazující weby','Web (prázdný = bez odkazu)']])analyticsEl('tables').append(analyticsTable(title,[['value',label],['visits','Návštěvy'],['pageviews','Zobrazení']],data[key]||[]));
}
analyticsEl('source').addEventListener('change',()=>analyticsLoad().catch(analyticsError));
analyticsEl('refresh').addEventListener('click',()=>analyticsLoad().catch(analyticsError));analyticsEl('host').addEventListener('change',()=>analyticsReport().catch(analyticsError));
analyticsEl('configure').addEventListener('click',async()=>{try{const ctx=publicationScope();if(!ctx.analyticsStatus)throw Error('Nejprve načtěte nastavení.');const hosts=[...analyticsEl('enabled').selectedOptions].map(o=>o.value);if(!window.confirm('Uložit měření vybraných webů? Veřejné zapnutí nebo vypnutí potom vyžaduje potvrzenou publikaci.'))return;
 const result=await publicationRequest('analytics/configure',{site_set_id:ctx.site.id,database_id:analyticsEl('database').value.trim(),hosts,expected_revision:ctx.analyticsStatus.revision,operation_id:crypto.randomUUID(),confirmed:true});if(publicationContext!==ctx)return;await analyticsLoad();analyticsEl('status').textContent=result.message;
 }catch(error){analyticsError(error);}});
analyticsEl('export').addEventListener('click',async()=>{try{const ctx=publicationScope(),report=ctx.analyticsReport;if(!report)return;const generation=analyticsGeneration,result=await publicationRequest('analytics/export',report.request);if(!analyticsCurrent(ctx,generation))return;const blob=new Blob(['\ufeff'+result.csv],{type:'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=result.filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(error){analyticsError(error);}});
'''
