# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Editorial provenance and accessible discovery over native publication pages."""
from datetime import date
from html import escape,unescape
from pathlib import Path
import re,struct
from spikes.metadata import require
from spikes.publication_release import digest
from spikes.publication_routing import url

STAGES={'draft':'Návrh','review':'K revizi','approved':'Autorsky schváleno'}
STATES={'':'Neuvedeno','idea':'Nápad','concept':'Koncept','critique':'Oponentura','experiment':'Experiment','market-validation':'Marketingový průzkum','proof':'Ověření','deferred':'Odloženo','rejected':'Zamítnuto'}
KEYS={'stage','idea_state','origin','updated','verified','parent','cards','directory'}


def revision():return digest(Path(__file__).read_bytes())


def image_links(html,count):
    """Resolve only bounded image references in rendered main text, never attributes."""
    def main(match):
        parts=re.split(r'(<[^>]*>)',match[2])
        def link(m):
            return '<a href="#editorial-image-'+m[2]+'">'+escape(unescape(m[1]))+'</a>' if int(m[2])<=count else m[0]
        for i in range(0,len(parts),2):
            parts[i]=re.sub(r'\[([^\[\]<>]{1,500})\]\(#editorial-image-([1-9][0-9]{0,2})\)',link,parts[i])
        return match[1]+''.join(parts)+match[3]
    return re.sub(r'(<main\b[^>]*>)(.*?)(</main>)',main,html,count=1,flags=re.S)


def validate(value):
    require(isinstance(value,dict) and KEYS<=set(value)<=KEYS|{'comparison','expand_images'},'Invalid editorial metadata')
    if 'expand_images' in value:require(type(value['expand_images']) is bool,'Invalid image expansion setting')
    require(isinstance(value['stage'],str) and value['stage'] in STAGES and isinstance(value['idea_state'],str) and value['idea_state'] in STATES,'Invalid editorial state')
    require(value['origin'] is None or isinstance(value['origin'],str) and re.fullmatch(r'\d{4}-(?:0[1-9]|1[0-2])',value['origin']),'Idea origin must have month precision')
    if value['origin'] is not None:require(int(value['origin'][:4])>0,'Invalid idea origin year')
    for key in ('updated','verified'):
        require(value[key] is None or isinstance(value[key],str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',value[key]),'Invalid editorial date')
        if value[key] is not None:
            try:date.fromisoformat(value[key])
            except ValueError:require(False,'Invalid editorial calendar date')
    def slug(s):return isinstance(s,str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}',s)
    require(value['parent'] is None or slug(value['parent']),'Invalid editorial parent')
    require(isinstance(value['cards'],list) and len(value['cards'])<=32 and all(slug(s) for s in value['cards']) and len(set(value['cards']))==len(value['cards']),'Invalid editorial cards')
    require(type(value['directory']) is bool,'Invalid editorial directory')
    table=value.get('comparison')
    if table is not None:
        require(isinstance(table,dict) and set(table)=={'caption','headers','rows'},'Invalid comparison table')
        require(isinstance(table['caption'],str) and 0<len(table['caption'])<=300 and '\0' not in table['caption'] and isinstance(table['headers'],list) and 1<=len(table['headers'])<=8 and all(isinstance(v,str) and 0<len(v)<=200 and '\0' not in v for v in table['headers']),'Invalid comparison headings')
        require(isinstance(table['rows'],list) and 1<=len(table['rows'])<=32 and all(isinstance(row,list) and len(row)==len(table['headers']) and all(isinstance(v,str) and len(v)<=1000 and '\0' not in v for v in row) for row in table['rows']),'Invalid comparison rows')



def validate_links(page,records,entities,*,privacy=False):
    if 'editorial' not in page:return
    e=page['editorial'];pages={p['slug']:p for p in records.values() if p['schema']=='fpw-publication-page-v1' and p['site_set_id']==page['site_set_id']}
    for slug in e['cards']+([e['parent']] if e['parent'] else []):
        target=pages.get(slug)
        require(slug!=page['slug'] and target and target['disclosure']=='candidate','Editorial target is missing or held')
        if privacy:require(entities[target['id']]['privacy'] in {'project','public'},'Protected editorial target')


def projection(service,state,site):
    pages=[p for p in state[4].values() if p['schema']=='fpw-publication-page-v1' and p['site_set_id']==site['id'] and p['disclosure']=='candidate']
    if not any('editorial' in p for p in pages):return {}
    result=[]
    for p in pages:
        validate_links(p,state[4],state[3],privacy=True)
        require(state[3][p['id']]['privacy'] in {'project','public'} and service._readable(state[3][p['id']]),'Protected editorial page')
        item=dict(slug=p['slug'],hostname=p['hostname'],path=p.get('path','/'),title=p['title'],status=p['status'],description=p.get('description',''),placement=p['placement'],editorial=p.get('editorial'),hero=None)
        item['images']=[]
        if p['images']:
            from spikes.publication_pages import PublicationPages
            for image in p['images']:
                raw=PublicationPages(service)._raw(state,image['pin']);w,h=struct.unpack('>II',raw[16:24])
                value=dict(src=url(p)+'assets/'+digest(raw)+'.png',alt=image['alt'],width=w,height=h)
                item['images'].append(value)
                if item['hero'] is None or image['role']=='hero':item['hero']=value
        result.append(item)
    return dict(editorial_pages=result,editorial_runtime_revision=revision())


def cards(items,title,directory=False):
    states=''.join('<option value="'+k+'">'+v+'</option>' for k,v in STATES.items() if k)
    years=sorted({i['editorial']['origin'][:4] for i in items if i['editorial'] and i['editorial']['origin']},reverse=True)
    out=['<section class="editorial-browser" data-editorial-browser><h2>'+escape(title)+'</h2><div class="editorial-filters" hidden><label>Hledat <input type="search" data-search aria-label="Hledat v katalogu"></label><label>Stav <select data-state><option value="">Všechny stavy</option>'+states+'</select></label><label>Rok vzniku <select data-year><option value="">Všechny roky</option>'+''.join('<option>'+y+'</option>' for y in years)+'</select></label></div><p data-result-count aria-live="polite"></p><ul class="'+('editorial-directory' if directory else 'editorial-cards')+'">']
    for i in items:
        e=i['editorial'] or {};origin=e.get('origin') or '';state=e.get('idea_state','');link=url(i)
        out.append('<li data-editorial-item data-origin="'+origin+'" data-state="'+state+'">')
        if not directory and i['hero']:
            h=i['hero'];out.append('<a href="'+escape(link,quote=True)+'"><img src="'+escape(h['src'],quote=True)+'" alt="'+escape(h['alt'],quote=True)+'" width="'+str(h['width'])+'" height="'+str(h['height'])+'" loading="lazy" decoding="async"></a>')
        out.append('<h3><a href="'+escape(link,quote=True)+'">'+escape(i['title'])+'</a></h3><p>'+escape(i['description'])+'</p><p class="editorial-dates">'+escape((STATES[state] if state else i['status'])+(' · '+origin if origin else ''))+'</p></li>')
    return ''.join(out)+'</ul></section>'


CSS='''.editorial-image-zoom{margin-block:1rem}.editorial-image-zoom summary{cursor:pointer}.editorial-zoom-viewport{max-width:100%;overflow:auto;border:1px solid #71808e}.shared-layout .editorial-zoom-viewport img{max-width:none;width:auto;height:auto}.shared-layout>header,.shared-layout>footer,.shared-layout>.shared-directory{background:rgba(11,13,16,.96);padding-inline:1rem;border-radius:.75rem}.shared-layout main{background:rgba(11,13,16,.96);border:1px solid #252b33;border-radius:1rem;padding:clamp(1.1rem,3vw,2.5rem);margin-block:1.5rem;overflow-wrap:anywhere}.editorial-review{border:1px dashed #8bd3ff;padding:.5rem}.editorial-cards{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:1rem}.editorial-cards li{background:#12161b;border:1px solid #52616e;border-radius:.75rem;padding:1rem}.editorial-cards img{width:100%;height:auto}.editorial-cards h3,.editorial-directory h3{margin:.5rem 0}.editorial-directory{list-style:none;padding:0}.editorial-directory li{border-bottom:1px solid #52616e;padding:.75rem 0}.editorial-directory p{margin:.25rem 0}.editorial-filters{display:flex;flex-wrap:wrap;gap:1rem}.editorial-filters[hidden],.editorial-browser [hidden]{display:none!important}.editorial-filters label{display:grid;gap:.3rem;min-width:0;max-width:100%;flex:1 1 12rem}.editorial-filters input,.editorial-filters select{font:inherit;color:#f2f4f7;background:#12161b;border:1px solid #71808e;border-radius:.4rem;padding:.5rem;min-height:44px;min-width:0;width:100%;max-width:100%}.shared-layout :focus-visible{outline:3px solid #d5ff8b;outline-offset:3px}.editorial-table-wrap{overflow:auto}.editorial-table-wrap table{border-collapse:collapse;min-width:40rem}.editorial-table-wrap th,.editorial-table-wrap td{text-align:left;padding:.6rem;border-bottom:1px solid #71808e}.editorial-dates,.editorial-parent{font-size:.92em}'''
JS=r'''(()=>{for(const root of document.querySelectorAll('[data-editorial-browser]')){root.querySelector('.editorial-filters').hidden=false;const q=root.querySelector('[data-search]'),state=root.querySelector('[data-state]'),year=root.querySelector('[data-year]'),items=[...root.querySelectorAll('[data-editorial-item]')];function filter(){let count=0;for(const item of items){const show=(!q.value||item.textContent.toLocaleLowerCase('cs').includes(q.value.toLocaleLowerCase('cs')))&&(!state.value||item.dataset.state===state.value)&&(!year.value||item.dataset.origin.startsWith(year.value));item.hidden=!show;if(show)count++}root.querySelector('[data-result-count]').textContent=`Zobrazeno ${count} položek.`}for(const control of [q,state,year]){control.addEventListener('input',filter);control.addEventListener('change',filter)}filter()}})();'''


def render(output,snapshot,*,preview=False):
    shared=snapshot.get('shared_content',{});pages=shared.get('editorial_pages',[])
    if not pages:return
    require(shared.get('editorial_runtime_revision')==revision(),'Prepared editorial renderer changed')
    by_slug={p['slug']:p for p in pages}
    for p in pages:
        path=output/p['hostname']/p['path'].lstrip('/')/'index.html'
        require(path.is_file(),'Editorial page was not rendered');html=path.read_text();e=p['editorial'];prefix='';suffix='';dates_block=''
        if e:
            if e['parent']:
                parent=by_slug[e['parent']];prefix+='<nav class="editorial-parent" aria-label="Nadřazená stránka"><a href="'+escape(url(parent),quote=True)+'">'+escape(parent['title'])+'</a></nav>'
            if preview:prefix+='<p class="editorial-review">Redakční stav: '+STAGES[e['stage']]+'. Náhled není veřejné schválení.</p>'
            dates=[]
            if e['origin']:dates.append('Vznik nápadu: '+e['origin'])
            if e['updated']:dates.append('Aktualizace textu: '+e['updated'])
            if e['origin'] or e['verified']:dates.append('Poslední věcné ověření: '+(e['verified'] or 'nedoloženo'))
            if dates:dates_block+='<p class="editorial-dates">'+escape(' · '.join(dates))+'</p>'
            if e['cards']:
                selected=[by_slug[s] for s in e['cards']];selected.sort(key=lambda i:((i['editorial'] or {}).get('origin') or '',i['title']),reverse=True)
                suffix+=cards(selected,'Samostatné studie')
            if e.get('comparison'):
                table=e['comparison'];suffix+='<div class="editorial-table-wrap" tabindex="0" role="region" aria-label="'+escape(table['caption'],quote=True)+'"><table><caption>'+escape(table['caption'])+'</caption><thead><tr>'+''.join('<th scope="col">'+escape(v)+'</th>' for v in table['headers'])+'</tr></thead><tbody>'+''.join('<tr>'+''.join(('<th scope="row">'+escape(v)+'</th>') if index==0 else '<td>'+escape(v)+'</td>' for index,v in enumerate(row))+'</tr>' for row in table['rows'])+'</tbody></table></div>'
            if e['directory']:suffix+='<details><summary>Všechny projekty a studie</summary>'+cards([i for i in pages if i['slug']!=p['slug'] and i['placement']=='page'],'Katalog projektů a studií',True)+'</details>'
        html=re.sub(r'(<main\b[^>]*>)',lambda m:m[0]+prefix,html,count=1);html=html.replace('</main>',suffix+'</main>',1)
        if dates_block:html=re.sub(r'(<p class="status">.*?</p>)',lambda m:m[0]+dates_block,html,count=1,flags=re.S)
        if e and e['origin'] and p['description']:html=re.sub(r'(<h1>.*?</h1>)',lambda m:m[0]+'<p class="editorial-perex">'+escape(p['description'])+'</p>',html,count=1,flags=re.S)

        for index,image in enumerate(p['images'],1):
            relative='assets/'+image['src'].rsplit('/',1)[1]
            pattern=r'<img\b[^>]*src="'+re.escape(relative)+r'"[^>]*>'
            def dimensions(match):
                tag=match[0]
                if not re.search(r'\bwidth=',tag):tag=tag[:-1]+' width="'+str(image['width'])+'" height="'+str(image['height'])+'">'
                if e and e.get('expand_images'):
                    if not re.search(r'\bid=',tag):tag=tag[:-1]+' id="editorial-image-'+str(index)+'">'
                    label=escape('Zvětšit obrázek: '+image['alt'],quote=True)
                    tag+='<details class="editorial-image-zoom"><summary>'+label+'</summary><div class="editorial-zoom-viewport" tabindex="0" role="region" aria-label="'+label+'"><img src="'+escape(relative,quote=True)+'" alt="'+escape(image['alt'],quote=True)+'" width="'+str(image['width'])+'" height="'+str(image['height'])+'" loading="lazy"></div></details>'
                return tag
            html=re.sub(pattern,dimensions,html)
        if e and e.get('expand_images'):html=image_links(html,len(p['images']))
        description=p['description'] or p['status'];meta='<meta name="description" content="'+escape(description,quote=True)+'">';html=re.sub(r'<meta\b[^>]*name="description"[^>]*>',lambda m:meta,html,count=1)
        tags={'og:title':p['title'],'og:description':description,'og:url':url(p),'og:type':'article'}
        if p['hero']:tags['og:image']=p['hero']['src']
        html=re.sub(r'<link\b[^>]*rel=[\"\']canonical[\"\'][^>]*>','',html,flags=re.I)
        html=html.replace('</head>','<link rel="canonical" href="'+escape(url(p),quote=True)+'"><style>'+CSS+'</style>'+''.join('<meta property="'+k+'" content="'+escape(v,quote=True)+'">' for k,v in tags.items())+'</head>',1)
        if suffix and not preview:
            (output/p['hostname']/'study-browser.js').write_text(JS);html=html.replace('</body>','<script src="/study-browser.js" defer></script></body>',1)
        path.write_text(html)
