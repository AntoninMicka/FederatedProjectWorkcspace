# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Page addresses, deterministic renderer staging and immutable host routing."""
from copy import deepcopy
from html import escape
import json
import re
import shutil
from pathlib import Path

from spikes.metadata import require
from spikes.publication_release import encoded, digest

ROUTES_FILE = '_routes.json'
ROUTES_SCHEMA = 'fpw-publication-routes-v1'


def address(value):
    require(isinstance(value, dict) and set(value) == {'hostname', 'path'}, 'Invalid page address')
    host, path = value['hostname'], value['path']
    require(isinstance(host, str) and len(host) <= 253 and '.' in host
            and all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', p) for p in host.split('.')),
            'Invalid page address hostname')
    require(isinstance(path, str) and len(path) <= 512 and
            (path == '/' or re.fullmatch(r'/(?:[a-z0-9][a-z0-9-]{0,62}/)+', path)),
            'Page paths must use lowercase segments and a trailing slash')
    require(not set(path.split('/')) & {'assets', 'styles', 'artifacts'}, 'Reserved page path')
    return host, path


def addresses(page):
    return [dict(hostname=page['hostname'], path=page.get('path', '/')), *page.get('aliases', [])]


def validate_page(page):
    require(isinstance(page.get('aliases', []), list), 'Invalid page aliases')
    values = addresses(page)
    require(isinstance(page.get('aliases', []), list) and len(values) <= 33, 'Too many page aliases')
    keys = [address(v) for v in values]
    require(len(keys) == len(set(keys)), 'Duplicate page address')
    require(page['placement'] == 'page' or (page.get('path', '/') == '/' and not page.get('aliases')),
            'Only standalone pages can have paths and aliases')


def validate_pages(site, pages):
    """Include held pages in collision checks, never in the public projection."""
    occupied = {(s['hostname'], '/'): None for s in site['config']['sites']}
    slugs = set()
    for page in pages:
        validate_page(page)
        require(page['slug'] not in slugs, 'Duplicate page slug')
        slugs.add(page['slug'])
        if page['placement'] != 'page':
            require(page['hostname'] in {s['hostname'] for s in site['config']['sites']}, 'Unknown root page')
            continue
        for value in addresses(page):
            key = address(value)
            require(key not in occupied, 'Page address collides with another page or root presentation')
            occupied[key] = page['id']
    for page in pages:
        if page['placement'] != 'page':
            continue
        for value in addresses(page):
            require(value['path']=='/' or (value['hostname'],'/') in occupied,
                    'A nested page needs a domain root presentation or root alias')


def projection(pages):
    standalone = [p for p in pages if p['placement'] == 'page']
    if not any(p.get('path', '/') != '/' or p.get('aliases') for p in standalone):
        return []
    return [dict(page_id=p['id'], slug=p['slug'], hostname=p['hostname'], path=p.get('path', '/'),
                 aliases=p.get('aliases', [])) for p in standalone]


def hosts(routes):
    return {a['hostname'] for p in routes for a in addresses(p)}


def revision():
    return digest(Path(__file__).read_bytes())


def url(page):
    return 'https://' + page['hostname'] + page.get('path', '/')


def renderer_inputs(snapshot):
    """Adapt the existing one-page-per-host module without modifying its checkout.

    Nested pages get deterministic staging hosts for this isolated renderer call.
    They never enter a release, provider plan, source record or public link.
    """
    routes = snapshot.get('page_routes', [])
    if not routes:
        return snapshot, {}
    require(snapshot.get('page_routing_revision') == revision(), 'Prepared page routing renderer changed')
    result = deepcopy(snapshot)
    mapping = {}
    by_slug = {p['slug']: p for p in routes}
    for page in result['portfolio_projection']['pages']:
        route = by_slug.get(page['slug'])
        if route and route['path'] != '/':
            stage = 'page-' + route['page_id'] + '.fpw.invalid'
            require(stage not in {s['hostname'] for s in snapshot['config']['sites']}|hosts(routes), 'Page staging hostname collides with a declared domain')
            mapping[stage] = route
            page['hostname'] = stage
            if result['portfolio_projection']['mode']=='hold' and result['portfolio_projection']['entry_host']==route['hostname']:
                result['portfolio_projection']['entry_host']=stage
            # Catalogue selections remain scoped to the real publishing host.
            for item in result.get('catalog_projection', []):
                if route['hostname'] in item.get('hostnames', []):
                    item['hostnames'] = [*item['hostnames'], stage]
    return result, mapping


def materialize(output, snapshot, mapping):
    routes = snapshot.get('page_routes', [])
    if not routes:
        return
    replacements = {}
    for stage, route in mapping.items():
        source = output / stage
        destination = output / route['hostname'] / route['path'].strip('/')
        require(source.is_dir(), 'Staged page is missing')
        for file in source.rglob('*'):
            if file.is_dir():continue
            target=destination/file.relative_to(source)
            require(not target.exists(), 'Routed page destination collides')
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(file,target)
        shutil.rmtree(source)
        replacements['https://' + stage + '/'] = url(route)
        replacements['../' + stage + '/index.html'] = url(route)
    for html in output.rglob('*.html'):
        text = html.read_text()
        # Rewrite generated link attributes only, never prose or source Markdown.
        def link(match):
            value = match[1]
            for old, new in sorted(replacements.items(), key=lambda item: -len(item[0])):
                if value == old or value.startswith(old + '#'):
                    return 'href="' + escape(new + value[len(old):], quote=True) + '"'
            return match[0]
        html.write_text(re.sub(r'href="([^"]*)"', link, text))
    tables = {}
    for route in routes:
        canonical = dict(page_id=route['page_id'], hostname=route['hostname'], path=route['path'])
        page_file = output / route['hostname'] / route['path'].strip('/') / 'index.html'
        require(page_file.is_file(), 'Canonical page was not rendered')
        text = page_file.read_text()
        text = re.sub(r'<link\b[^>]*rel=["\']canonical["\'][^>]*>', '', text, flags=re.I)
        page_file.write_text(text.replace('</head>', '<link rel="canonical" href="' + escape(url(route), quote=True) + '"></head>', 1))
        for a in addresses(route):
            tables.setdefault(a['hostname'], {})[a['path']] = canonical
    for host, table in tables.items():
        root = output / host
        root.mkdir(parents=True, exist_ok=True)
        (root / ROUTES_FILE).write_bytes(encoded(dict(schema=ROUTES_SCHEMA, routes=table)))
        if not (root / 'index.html').exists():
            target = table.get('/')
            if target is None and snapshot['portfolio_projection']['mode']=='hold':
                target=next(iter(table.values()))
            require(target is not None, 'A nested page needs a domain root presentation')
            (root / 'index.html').write_text('<!doctype html><html lang="cs"><head><meta charset="utf-8"><title>Přesměrování</title></head><body><a href="'
                + escape(url(target), quote=True) + '">Pokračovat na hlavní adresu stránky</a></body></html>')


def scope_hosts(selected, routes, baseline=None):
    """The same page's old/new hosts must be replaced in one exact release."""
    groups = {}
    for route in routes:
        groups.setdefault(route['page_id'], set()).update(a['hostname'] for a in addresses(route))
    if baseline:
        for path, raw in baseline.contents:
            if path.endswith('/' + ROUTES_FILE):
                data = json.loads(raw)
                require(data.get('schema') == ROUTES_SCHEMA, 'Unknown baseline routing schema')
                for target in data['routes'].values():
                    groups.setdefault(target['page_id'], set()).update((path.split('/')[0], target['hostname']))
    result = set(selected)
    while True:
        expanded = result | set().union(*(g for g in groups.values() if g & result), set())
        if expanded == result:
            return sorted(result)
        result = expanded


def changed(selected, routes, baseline=None):
    current={}
    previous={}
    for route in routes:
        for a in addresses(route):
            if a['hostname'] in selected:
                current[(a['hostname'],a['path'])]=(route['page_id'],route['hostname'],route['path'])
    if baseline:
        for path,raw in baseline.contents:
            if path.split('/')[0] in selected and path.endswith('/'+ROUTES_FILE):
                for route_path,target in json.loads(raw)['routes'].items():
                    previous[(path.split('/')[0],route_path)]=(target['page_id'],target['hostname'],target['path'])
    return current!=previous


def resolve_preview(files, hostname, path='/'):
    address(dict(hostname=hostname, path=path))
    raw = files.get(hostname + '/' + ROUTES_FILE)
    if raw:
        data = json.loads(raw)
        require(data.get('schema') == ROUTES_SCHEMA, 'Unknown preview routing schema')
        target = data['routes'].get(path)
        if target:
            hostname, path = target['hostname'], target['path']
    key = hostname + path + 'index.html'
    require(key in files, 'Preview page is unavailable')
    return hostname, path, key
