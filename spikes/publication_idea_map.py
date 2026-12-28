# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Reviewed progressive enhancement of project-owned idea relationships."""
from html import escape
from pathlib import Path
import re
from spikes.metadata import require
from spikes.publication_release import digest

STATES={'idea':'Nápad','concept':'Koncept','critique':'Oponentura','experiment':'Experiment','market-validation':'Marketingový průzkum','proof':'Ověření','deferred':'Odloženo','rejected':'Zamítnuto'}
TYPES={'spawned':'Odvození','influenced':'Vliv','shares-technology':'Sdílená technologie','thematic':'Tematická vazba'}


def revision():return digest(Path(__file__).read_bytes())


def validate(value):
    require(isinstance(value,dict) and set(value)=={'nodes','edges'},'Invalid idea map')
    nodes=value['nodes'];edges=value['edges']
    require(isinstance(nodes,list) and 0<len(nodes)<=64 and isinstance(edges,list) and len(edges)<=128,'Idea map exceeds limits')
    ids=set()
    for node in nodes:
        require(isinstance(node,dict) and set(node)=={'id','title','idea_state','page_slug'},'Invalid idea node')
        require(isinstance(node['id'],str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}',node['id']) and node['id'] not in ids,'Invalid or duplicate idea identity');ids.add(node['id'])
        require(isinstance(node['title'],str) and 0<len(node['title'])<=200 and not any(ord(c)<32 for c in node['title']),'Invalid idea title')
        require(isinstance(node['idea_state'],str) and node['idea_state'] in STATES,'Invalid idea state')
        slug=node['page_slug'];require(slug is None or isinstance(slug,str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}',slug),'Invalid idea page')
    seen=set()
    for edge in edges:
        require(isinstance(edge,dict) and set(edge)=={'source','target','type','confirmed'},'Invalid idea edge')
        require(all(isinstance(edge[k],str) for k in ('source','target','type')),'Invalid idea edge text')
        require(edge['source'] in ids and edge['target'] in ids and edge['source']!=edge['target'] and edge['type'] in TYPES and type(edge['confirmed']) is bool,'Invalid idea relationship')
        key=(edge['source'],edge['target'],edge['type']);require(key not in seen,'Duplicate idea relationship');seen.add(key)


def validate_links(page,records,entities,*,check_privacy=False):
    if 'idea_map' not in page:return
    pages={p['slug']:p for p in records.values() if p['schema']=='fpw-publication-page-v1' and p['site_set_id']==page['site_set_id']}
    for node in page['idea_map']['nodes']:
        if node['page_slug'] is None:continue
        target=pages.get(node['page_slug'])
        require(target and target['disclosure']=='candidate' and (not check_privacy or entities[target['id']]['privacy'] in {'project','public'}),'Idea map target is missing or protected')


def projection(state,site):
    from spikes.publication_routing import url
    pages={p['slug']:p for p in state[4].values() if p['schema']=='fpw-publication-page-v1' and p['site_set_id']==site['id'] and p['disclosure']=='candidate'}
    result=[]
    for page in pages.values():
        if 'idea_map' not in page:continue
        validate_links(page,state[4],state[3],check_privacy=True);value=page['idea_map']
        nodes=[dict(n,url=url(pages[n['page_slug']]) if n['page_slug'] else None) for n in value['nodes']]
        result.append(dict(hostname=page['hostname'],path=page.get('path','/'),nodes=nodes,edges=value['edges']))
    return dict(idea_maps=result,idea_map_runtime_revision=revision()) if result else {}


def markup(value):
    nodes=value['nodes'];lookup={n['id']:n for n in nodes};positions={n['id']:(170+(i%3)*310,65+(i//3)*110) for i,n in enumerate(nodes)}
    height=max(280,((len(nodes)+2)//3)*110+20)
    opts=lambda items:''.join('<option value="'+k+'">'+v+'</option>' for k,v in items.items())
    out=['<section class="idea-map" aria-label="Mapa vztahů projektů"><h2>Mapa vztahů a nápadů</h2><p>Logický stav nápadu je oddělený od publikačního stavu. Přerušované vazby jsou redakční návrhy; tematická podobnost neznamená integraci.</p><div class="idea-controls" hidden><label>Stav nápadu <select data-idea-state><option value="">Všechny stavy</option>'+opts(STATES)+'</select></label><label>Typ vazby <select data-idea-type><option value="">Všechny vazby</option>'+opts(TYPES)+'</select></label><div class="idea-zoom"><button type="button" data-zoom="in" aria-label="Přiblížit mapu">+</button><button type="button" data-zoom="out" aria-label="Oddálit mapu">−</button><button type="button" data-zoom="reset">Obnovit pohled</button></div></div><p data-idea-selection aria-live="polite">Vyberte téma v mapě nebo v seznamu.</p>']
    out.append(f'<svg class="idea-canvas" hidden role="group" tabindex="0" aria-label="Mapa; šipky posouvají pohled, tlačítka mění měřítko" viewBox="0 0 960 {height}" data-height="{height}"><title>Vztahy projektů — seznam a odkazy následují pod mapou</title>')
    for e in value['edges']:
        x,y=positions[e['source']];xx,yy=positions[e['target']]
        out.append(f'<path data-edge="{e["source"]} {e["target"]}" data-type="{e["type"]}" d="M{x},{y} C{x},{(y+yy)//2} {xx},{(y+yy)//2} {xx},{yy}" fill="none" stroke="currentColor"'+(' stroke-dasharray="6 5"' if not e['confirmed'] else '')+'><title>'+escape(TYPES[e['type']]+(' — potvrzeno' if e['confirmed'] else ' — návrh'))+'</title></path>')
    for n in nodes:
        x,y=positions[n['id']]
        out.append(f'<g data-node="{n["id"]}" data-state="{n["idea_state"]}" role="button" tabindex="0" aria-label="{escape(n["title"],quote=True)}"><rect x="{x-140}" y="{y-30}" width="280" height="60" rx="18"/><text x="{x}" y="{y}" text-anchor="middle">'+escape(n['title'])+f'</text><text x="{x}" y="{y+20}" text-anchor="middle" class="idea-state-label">'+STATES[n['idea_state']]+'</text></g>')
    out.append('</svg><div class="idea-table-wrap"><table><caption>Témata a kanonické odkazy</caption><thead><tr><th>Téma</th><th>Stav nápadu</th><th>Stránka</th></tr></thead><tbody>')
    for n in nodes:
        out.append(f'<tr data-idea-row="{n["id"]}" data-state="{n["idea_state"]}"><th scope="row">'+escape(n['title'])+'</th><td>'+STATES[n['idea_state']]+'</td><td>'+('<a href="'+escape(n['url'],quote=True)+'">'+escape(n['url'])+'</a>' if n['url'] else 'Zatím bez samostatné stránky')+'</td></tr>')
    out.append('</tbody></table></div><h3>Vazby</h3><ul class="idea-edges">')
    for e in value['edges']:
        out.append(f'<li data-edge="{e["source"]} {e["target"]}" data-type="{e["type"]}">'+escape(lookup[e['source']]['title']+' → '+lookup[e['target']]['title']+' · '+TYPES[e['type']]+(' · potvrzeno' if e['confirmed'] else ' · návrh k ověření'))+'</li>')
    out.append('</ul><p data-idea-count aria-live="polite"></p></section>')
    return ''.join(out)


CSS='''.idea-map{margin-block:2rem}.idea-controls{display:flex;flex-wrap:wrap;gap:1rem;align-items:end}.idea-controls[hidden],.idea-map [hidden]{display:none!important}.idea-controls label{display:grid;gap:.3rem}.idea-controls select,.idea-controls button{font:inherit;background:#18232c;color:#f2f4f7;border:1px solid #71808e;border-radius:.4rem;padding:.5rem;min-height:44px}.idea-canvas{width:100%;height:auto;max-height:80vh;border:1px solid #71808e;border-radius:1rem;touch-action:pan-y;color:#86b4c6}.idea-canvas g{cursor:pointer}.idea-canvas rect{fill:#18232c;stroke:#9bd8f2}.idea-canvas text{fill:#f2f4f7;font:14px system-ui}.idea-canvas .idea-state-label{font-size:12px;fill:#bdd3df}.idea-map :focus-visible{outline:3px solid #d5ff8b;outline-offset:3px}.idea-table-wrap{overflow:auto}.idea-map table{width:100%;border-collapse:collapse}.idea-map td,.idea-map th{text-align:left;padding:.6rem;border-bottom:1px solid #52616e;overflow-wrap:anywhere}.idea-map td a{word-break:break-word}@media(max-width:600px){.idea-canvas,.idea-zoom{display:none!important}.idea-map table{font-size:.85rem}}'''
JS=r'''(()=>{for(const root of document.querySelectorAll('.idea-map')){const svg=root.querySelector('svg'),state=root.querySelector('[data-idea-state]'),type=root.querySelector('[data-idea-type]'),rows=[...root.querySelectorAll('[data-idea-row]')],nodes=[...svg.querySelectorAll('[data-node]')];root.querySelector('.idea-controls').hidden=false;svg.removeAttribute('hidden');let scale=1,x=0,y=0;const height=+svg.dataset.height;function view(){svg.setAttribute('viewBox',`${x} ${y} ${960/scale} ${height/scale}`)}function filter(){const visible=new Set(rows.filter(r=>!state.value||r.dataset.state===state.value).map(r=>r.dataset.ideaRow));for(const r of rows)r.hidden=!visible.has(r.dataset.ideaRow);for(const n of nodes)n.toggleAttribute('hidden',!visible.has(n.dataset.node));let count=0;for(const e of root.querySelectorAll('[data-edge]')){const pair=e.dataset.edge.split(' ');const show=pair.every(id=>visible.has(id))&&(!type.value||e.dataset.type===type.value);e.toggleAttribute('hidden',!show);if(show&&e.tagName==='LI')count++}root.querySelector('[data-idea-count]').textContent=`Zobrazeno ${visible.size} témat a ${count} vazeb.`}state.addEventListener('change',filter);type.addEventListener('change',filter);for(const n of nodes){function select(){const row=rows.find(r=>r.dataset.ideaRow===n.dataset.node);root.querySelector('[data-idea-selection]').textContent=[...row.cells].map(c=>c.textContent).join(' · ')}n.addEventListener('click',select);n.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select()}})}for(const b of root.querySelectorAll('[data-zoom]'))b.addEventListener('click',()=>{if(b.dataset.zoom==='reset'){scale=1;x=y=0}else scale=Math.max(.5,Math.min(3,scale*(b.dataset.zoom==='in'?1.25:.8)));view()});svg.addEventListener('keydown',e=>{const d=60/scale;if(e.key==='ArrowLeft')x-=d;else if(e.key==='ArrowRight')x+=d;else if(e.key==='ArrowUp')y-=d;else if(e.key==='ArrowDown')y+=d;else return;e.preventDefault();view()});let drag=null;svg.addEventListener('pointerdown',e=>{if(e.pointerType==='touch'||e.target.closest('[data-node]'))return;drag={px:e.clientX,py:e.clientY,x,y};svg.setPointerCapture(e.pointerId)});svg.addEventListener('pointermove',e=>{if(!drag)return;const rect=svg.getBoundingClientRect();x=drag.x-(e.clientX-drag.px)*960/(rect.width*scale);y=drag.y-(e.clientY-drag.py)*height/(rect.height*scale);view()});svg.addEventListener('pointerup',()=>drag=null);svg.addEventListener('pointercancel',()=>drag=null);filter()}})();'''


def render(output,snapshot,*,preview=False):
    shared=snapshot.get('shared_content',{});maps=shared.get('idea_maps',[])
    if not maps:return
    require(shared.get('idea_map_runtime_revision')==revision(),'Prepared idea map renderer changed')
    for value in maps:
        root=output/value['hostname'];target=root/value['path'].lstrip('/')/'index.html'
        require(target.is_file(),'Idea map page was not rendered')
        block='<style>'+CSS+'</style>'+markup(value)
        if not preview:
            (root/'idea-map.js').write_text(JS);block+='<script src="/idea-map.js" defer></script>'
        html=target.read_text();require('</main>' in html,'Idea map requires main content');target.write_text(html.replace('</main>',block+'</main>',1))
