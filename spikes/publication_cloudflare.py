# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Cloudflare Workers deployment adapter for one host-routed publication portal."""
from spikes.request_ownership import ProjectBusy, bounded_flock, bounded_project_requests
import base64
from contextlib import contextmanager
from datetime import date
import fcntl
import hashlib
import http.client
import json
import mimetypes
import os
from pathlib import Path
import re
import sqlite3
from spikes.sqlite_ownership import bounded_connect
import ssl
import stat
from urllib.parse import quote

from spikes.metadata import require, uuid
from spikes.publication_release import VerifiedRelease
from spikes.publication_analytics_worker import WORKER as ANALYTICS_WORKER


API_HOST = 'api.cloudflare.com'
PORTAL_ID = 'main'
MAX_RESPONSE = 4 * 1024 * 1024
MAX_ASSETS = 1000
MAX_ASSET_BYTES = 25 * 1024 * 1024
ACCOUNT_ID = re.compile(r'[0-9a-f]{32}')
WORKER_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,62}')
WORKER_SCRIPT = ANALYTICS_WORKER + r'''const HOSTS = new Set(__HOSTS__);
const WWW = new Map([
  ["www.proofofidea.cz", "proofofidea.cz"],
  ["www.antoninmicka.cz", "antoninmicka.cz"],
  ["www.tonymicka.cz", "tonymicka.cz"]
]);
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const hostname = url.hostname.toLowerCase();
    if (!HOSTS.has(hostname)) {
      const canonical = WWW.get(hostname);
      if (!canonical || !HOSTS.has(canonical))
        return new Response("Unknown host", {status: 404});
      url.hostname = canonical;
      url.protocol = "https:";
      return Response.redirect(url.href, 308);
    }
    const config=visitConfig(env,hostname);
    const analytics=await visitEndpoint(request,env,hostname,config);
    if(analytics)return analytics;
    if(request.method!=="GET"&&request.method!=="HEAD")return new Response("Method not allowed",{status:405});
    let path = url.pathname === "/" ? "/index.html" : url.pathname;
    if (!url.pathname.startsWith('/_') && !url.pathname.startsWith('/assets/') && (!url.pathname.split('/').pop().includes('.') || url.pathname.endsWith('/index.html'))) {
      const routeResponse = await env.ASSETS.fetch(new Request(new URL('/'+hostname+'/_routes.json',url.origin),{method:'GET'}));
      if (routeResponse.ok) {
        const table = await routeResponse.json();
        if (table.schema !== 'fpw-publication-routes-v1') return new Response('Invalid routing',{status:503});
        const lookup=url.pathname.endsWith('/index.html')?url.pathname.slice(0,-10):url.pathname.endsWith('/')?url.pathname:url.pathname+'/';
        const target=table.routes[lookup];
        if (target) {
          if (!HOSTS.has(target.hostname) || !/^\/(?:[a-z0-9][a-z0-9-]*\/)*$/.test(target.path)) return new Response('Invalid routing target',{status:503});
          if (hostname!==target.hostname || url.pathname!==target.path) {
            url.hostname=target.hostname;url.pathname=target.path;url.protocol='https:';
            return Response.redirect(url.href,308);
          }
          path=target.path+'index.html';
        }
      }
    }
    if (url.pathname === '/_routes.json') return new Response('Not found',{status:404});
    let assetHost = hostname;
    if (path.startsWith("/_shared/")) {
      const shared = path.match(/^\/_shared\/([^/]+)(\/(?:layout\.css|runtime\.js|bindings\.json|styles\/[0-9a-f]{64}\.css|artifacts\/[0-9a-f-]{36}\/latest\.json|assets\/[0-9a-f]{64}\.png))$/);
      if (!shared || !HOSTS.has(shared[1]))
        return new Response("Unknown shared asset", {status: 404});
      assetHost = shared[1];
      path = shared[2];
    }
    const assetUrl = new URL("/" + assetHost + path, url.origin);
    const assetHeaders=new Headers(request.headers);
    if(config&&request.method==='GET'&&(path==='/index.html'||path.endsWith('.html'))){assetHeaders.delete('If-None-Match');assetHeaders.delete('If-Modified-Since');}
    const response = await env.ASSETS.fetch(new Request(assetUrl, {method: request.method, headers: assetHeaders}));
    if (['/layout.css', '/runtime.js', '/bindings.json'].includes(path) || /^\/artifacts\/[0-9a-f-]{36}\/latest\.json$/.test(path)) {
      const headers = new Headers(response.headers);
      headers.set("Access-Control-Allow-Origin", "*");
      headers.set("Cache-Control", "no-store");
      headers.set("X-Content-Type-Options", "nosniff");
      return new Response(response.body, {status: response.status, headers});
    }
    if(config&&env.FPW_VISITS_DB&&request.method==='GET'&&assetHost===hostname&&response.status===200&&(response.headers.get('Content-Type')||'').toLowerCase().startsWith('text/html')){
      let injected=false;const collector='<script src="/_analytics/client.js" defer></script>';
      const transformed=new HTMLRewriter().on('body',{element(element){if(!injected){element.append(collector,{html:true});injected=true;}}}).onDocument({end(end){if(!injected)end.append(collector,{html:true});}}).transform(response);
      const headers=new Headers(transformed.headers);headers.set('Cache-Control','no-store');for(const name of ['ETag','Last-Modified','Content-Length'])headers.delete(name);
      return new Response(transformed.body,{status:transformed.status,headers});
    }
    return response;
  }
};
'''


class CloudflareUnavailable(RuntimeError):
    """Provider could not be read safely."""


class CloudflareRejected(CloudflareUnavailable):
    def __init__(self,status_code):
        self.status_code=status_code
        super().__init__('Cloudflare rejected the request with HTTP '+str(status_code))


class CloudflareUnknown(RuntimeError):
    """A mutation may have reached the provider and must not be retried."""


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode()


def analytics_bindings(config):
    if not config or not config['hosts']:return []
    return [dict(type='d1',name='FPW_VISITS_DB',database_id=config['database_id']),
            dict(type='plain_text',name='FPW_VISITS_CONFIG',text=json.dumps(dict(version=1,scope=config['project_id']+':'+config['site_set_id'],hosts=config['hosts'])))]


def _atomic_write(path, data):
    from spikes.publication_release import atomic_write
    return atomic_write(path, data)


class CloudflareTransport:
    """Small stdlib client for the documented Workers static-assets API."""
    def __init__(self, timeout=30):
        self.timeout = timeout

    def _request(self, method, path, token, *, value=None, body=None, content_type=None,
                 accepted=(200,), graphql=False):
        require(not graphql or method == 'POST' and path == '/graphql',
                'GraphQL responses require the analytics endpoint')
        headers = {'Authorization': 'Bearer ' + token, 'Accept': 'application/json'}
        if value is not None:
            body = _canonical(value); content_type = 'application/json'
        if content_type:
            headers['Content-Type'] = content_type
        connection = http.client.HTTPSConnection(
            API_HOST, 443, timeout=self.timeout, context=ssl.create_default_context())
        try:
            connection.request(method, '/client/v4' + path, body=body, headers=headers)
            response = connection.getresponse()
            if 300 <= response.status < 400:
                raise CloudflareUnavailable('Cloudflare redirect is forbidden')
            raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise CloudflareUnavailable('Cloudflare response exceeds 4 MiB')
            if response.status == 404:
                return None
            if response.status not in accepted:
                if response.status in {400,401,403,409,422}:raise CloudflareRejected(response.status)
                raise CloudflareUnavailable('Cloudflare rejected the request with HTTP '
                                             + str(response.status))
            try:
                envelope = json.loads(raw)
            except (UnicodeError, ValueError) as exc:
                raise CloudflareUnavailable('Cloudflare returned invalid JSON') from exc
            if graphql:
                # GraphQL has a different envelope from the REST API. Never
                # accept partial data alongside errors or expose provider text.
                if not isinstance(envelope, dict) or envelope.get('errors') or not isinstance(envelope.get('data'), dict):
                    raise CloudflareUnavailable('Cloudflare analytics query failed')
                return envelope['data']
            if not isinstance(envelope, dict) or envelope.get('success') is not True:
                raise CloudflareUnavailable('Cloudflare returned an unsuccessful response')
            return envelope.get('result')
        except (TimeoutError, OSError, http.client.HTTPException) as exc:
            raise CloudflareUnavailable('Cloudflare is unavailable') from exc
        finally:
            connection.close()

    @staticmethod
    def _path(binding, suffix=''):
        account = quote(binding['account_id'], safe='')
        worker = quote(binding['worker_name'], safe='')
        return f'/accounts/{account}/workers/scripts/{worker}{suffix}'

    def status(self, binding, token):
        worker = self._request('GET', self._path(binding).replace('/scripts/', '/workers/'), token)
        if worker is None:
            return {'exists': False, 'version_id': None, 'release_sha256': None,
                    'deployment_id': None}
        value = self._request('GET', self._path(binding, '/deployments'), token)
        deployments = value.get('deployments', []) if isinstance(value, dict) else []
        if not deployments:
            return {'exists': True, 'version_id': None, 'release_sha256': None,
                    'deployment_id': None}
        deployment = deployments[0]
        versions = deployment.get('versions', []) if isinstance(deployment, dict) else []
        active = next((item for item in versions if item.get('percentage') == 100), None)
        if not active:
            return {'exists': True, 'version_id': None, 'release_sha256': None,
                    'deployment_id': deployment.get('id'), 'drifted': True}
        version_id = active.get('version_id')
        require(isinstance(version_id, str) and bool(version_id),
                'Invalid Cloudflare active deployment version')
        detail = self._request('GET', self._path(binding).replace('/scripts/', '/workers/')
                               + '/versions/' + quote(version_id, safe=''), token)
        annotations = detail.get('annotations', {}) if isinstance(detail, dict) else {}
        tag = annotations.get('workers/tag') if isinstance(annotations, dict) else None
        return {'exists': True, 'version_id': version_id,
                'release_sha256': tag if isinstance(tag, str) else None,
                'deployment_id': deployment.get('id'), 'drifted': False}

    def published_asset(self, hostname, path):
        """Bounded HTTPS read of a previously verified Custom Domain; no redirects."""
        require(isinstance(path,str) and path.startswith('/') and not path.startswith('//')
                and '..' not in path.split('/'), 'Invalid published asset path')
        connection=http.client.HTTPSConnection(hostname,443,timeout=self.timeout,context=ssl.create_default_context())
        try:
            connection.request('GET',path,headers={'Accept-Encoding':'identity','Cache-Control':'no-cache'})
            response=connection.getresponse();raw=response.read(MAX_ASSET_BYTES+1)
            if response.status!=200 or len(raw)>MAX_ASSET_BYTES:
                raise CloudflareUnavailable('Published asset cannot be verified')
            return raw
        except (OSError,TimeoutError,http.client.HTTPException) as exc:
            raise CloudflareUnavailable('Published asset cannot be read') from exc
        finally:connection.close()

    @staticmethod
    def _assets(output, hostnames):
        if isinstance(output, VerifiedRelease):
            require(hostnames == output.manifest['hostnames'], 'Release hostnames changed')
            content = dict(output.contents)
        else:
            # Direct transport callers must still validate their whole file set.
            from spikes.publication_release import files
            content = files(output, sorted(hostnames))
        result = {}
        for path, data in sorted(content.items()):
            extension = Path(path).suffix.lstrip('.')
            digest = hashlib.sha256(base64.b64encode(data) + extension.encode()).hexdigest()[:32]
            result['/' + path] = {'hash': digest, 'size': len(data), 'data': data,
                                 'content_type': mimetypes.guess_type(path)[0] or 'application/octet-stream'}
        return result

    @staticmethod
    def _multipart(fields):
        boundary = 'fpw-' + os.urandom(18).hex()
        chunks = []
        for name, content_type, value in fields:
            chunks.extend([('--' + boundary + '\r\n').encode(),
                ('Content-Disposition: form-data; name="' + name + '"\r\n').encode(),
                ('Content-Type: ' + content_type + '\r\n\r\n').encode(), value, b'\r\n'])
        chunks.append(('--' + boundary + '--\r\n').encode())
        return b''.join(chunks), 'multipart/form-data; boundary=' + boundary

    def deploy(self, binding, token, output, hostnames, release_sha256, compatibility_date):
        assets = self._assets(output, hostnames)
        manifest = {path: {'hash': item['hash'], 'size': item['size']}
                    for path, item in assets.items()}
        session = self._request('POST', self._path(binding, '/assets-upload-session'), token,
                                value={'manifest': manifest})
        require(isinstance(session, dict) and isinstance(session.get('jwt'), str)
                and isinstance(session.get('buckets'), list), 'Invalid Cloudflare upload session')
        upload_token = session['jwt']
        completion = upload_token if not session['buckets'] else None
        by_hash = {item['hash']: item for item in assets.values()}
        for bucket in session['buckets']:
            require(isinstance(bucket, list) and all(item in by_hash for item in bucket),
                    'Invalid Cloudflare asset bucket')
            fields = [(digest, by_hash[digest]['content_type'],
                       base64.b64encode(by_hash[digest]['data'])) for digest in bucket]
            body, content_type = self._multipart(fields)
            uploaded = self._request('POST', f"/accounts/{binding['account_id']}/workers/assets/upload?base64=true",
                                     upload_token, body=body, content_type=content_type,
                                     accepted=(200, 201, 202))
            require(isinstance(uploaded, dict), 'Invalid Cloudflare asset upload response')
            if isinstance(uploaded.get('jwt'), str):
                completion = uploaded['jwt']
        require(isinstance(completion, str),
                'Cloudflare asset upload did not return a completion token')
        script = WORKER_SCRIPT.replace('__HOSTS__', json.dumps(hostnames))
        version = self._request('POST', self._path(binding).replace('/scripts/', '/workers/')
                                + '/versions', token, value={
            'main_module': 'main.js', 'compatibility_date': compatibility_date,
            'annotations': {'workers/tag': release_sha256,
                            'workers/message': 'Federated Workspace publication release'},
            'bindings': [{'type': 'assets', 'name': 'ASSETS'}] + analytics_bindings(binding.get('analytics')),
            'assets': {'jwt': completion},
            'modules': [{'name': 'main.js', 'content_type': 'application/javascript+module',
                         'content_base64': base64.b64encode(script.encode()).decode()}]})
        require(isinstance(version, dict) and isinstance(version.get('id'), str),
                'Invalid Cloudflare Worker version response')
        deployment = self._request('POST', self._path(binding, '/deployments'), token, value={
            'strategy': 'percentage',
            'versions': [{'percentage': 100, 'version_id': version['id']}],
            'annotations': {'workers/message': 'Federated Workspace publication release'}})
        require(isinstance(deployment, dict) and isinstance(deployment.get('id'), str),
                'Invalid Cloudflare deployment response')
        return {'version_id': version['id'], 'deployment_id': deployment['id']}


class PublicationDeployment:
    """Node-local binding, credentials and irreversible operation journal."""
    def __init__(self, state_dir, release_resolver, transport=None, *, checkpoint=lambda stage: None, plan_context=None):
        self.state_dir = Path(state_dir).absolute()
        self.release_resolver = release_resolver
        self.transport = transport or CloudflareTransport()
        self.checkpoint = checkpoint
        self.plan_context = plan_context

    def _root(self):
        info = self.state_dir.lstat()
        require(self.state_dir.resolve() == self.state_dir and stat.S_ISDIR(info.st_mode)
                and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700,
                'Deployment state directory requires owned mode 0700 without symlinks')
        return self.state_dir

    @property
    def binding_path(self):
        return self._root() / 'publication-deployment-binding.json'

    @property
    def database_path(self):
        return self._root() / 'publication-deployments.sqlite'

    def _database(self):
        fd = os.open(self.database_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        info = os.fstat(fd); os.close(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                and info.st_nlink == 1 and not info.st_mode & 0o077,
                'Unsafe publication deployment store')
        db = bounded_connect(self.database_path, timeout=30)
        db.execute('PRAGMA synchronous=FULL')
        db.execute('CREATE TABLE IF NOT EXISTS credentials ('
                   'portal_id TEXT PRIMARY KEY, secret TEXT NOT NULL, revision INTEGER NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS publication_target (portal_id TEXT PRIMARY KEY, value_json TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS publication_analytics (portal_id TEXT PRIMARY KEY, value_json TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS analytics_receipts (operation_id TEXT PRIMARY KEY, request_json TEXT NOT NULL, receipt_json TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS operations ('
                   'operation_id TEXT PRIMARY KEY, request_sha256 TEXT NOT NULL, '
                   'request_json TEXT NOT NULL, state TEXT NOT NULL, receipt_json TEXT, error TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS domain_operations (operation_id TEXT PRIMARY KEY, request_json TEXT NOT NULL, state TEXT NOT NULL, receipt_json TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS cancellations (operation_id TEXT PRIMARY KEY, receipt_json TEXT NOT NULL)')
        db.commit()
        return db

    @contextmanager
    def _writer(self):
        fd = os.open(self._root() / 'publication-deployments.lock',
                     os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                    and info.st_nlink == 1 and not info.st_mode & 0o077,
                    'Unsafe publication deployment lock')
            bounded_flock(fd, fcntl.LOCK_EX, resource='CMS deployment'); yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN); os.close(fd)

    def _binding(self):
        fd = os.open(self.binding_path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                    and info.st_nlink == 1 and not info.st_mode & 0o077,
                    'Unsafe publication deployment binding')
            raw = os.read(fd, 65537)
        finally:
            os.close(fd)
        require(len(raw) <= 65536, 'Deployment binding exceeds size limit')
        value = json.loads(raw)
        require(isinstance(value, dict) and set(value) == {
            'schema_version', 'portal_id', 'provider', 'account_id', 'worker_name',
            'credential_revision'} and value['schema_version'] == 1
            and value['portal_id'] == PORTAL_ID and value['provider'] == 'cloudflare'
            and isinstance(value['account_id'], str) and ACCOUNT_ID.fullmatch(value['account_id'])
            and isinstance(value['worker_name'], str) and WORKER_NAME.fullmatch(value['worker_name'])
            and type(value['credential_revision']) is int and value['credential_revision'] >= 1,
            'Invalid publication deployment binding')
        return value

    def analytics_config(self, binding=None):
        binding=binding or self._binding()
        with self._database() as db:
            row=db.execute('SELECT value_json FROM publication_analytics WHERE portal_id=?',(PORTAL_ID,)).fetchone()
        if row:
            analytics=json.loads(row[0])
            if all(analytics[k]==binding[k] for k in ('account_id','worker_name')):return analytics
        return None

    def _credential(self, binding):
        with self._database() as db:
            row = db.execute('SELECT secret,revision FROM credentials WHERE portal_id=?',
                             (binding['portal_id'],)).fetchone()
        require(row is not None and row[1] == binding['credential_revision'],
                'Cloudflare credential is unavailable or changed')
        return row[0]

    def configure(self, request):
        require(isinstance(request, dict) and set(request) == {
            'portal_id', 'provider', 'account_id', 'worker_name', 'api_token'}
            and request['portal_id'] == PORTAL_ID and request['provider'] == 'cloudflare'
            and isinstance(request['account_id'], str) and ACCOUNT_ID.fullmatch(request['account_id'])
            and isinstance(request['worker_name'], str) and WORKER_NAME.fullmatch(request['worker_name'])
            and isinstance(request['api_token'], str) and request['api_token'].strip() == request['api_token']
            and 20 <= len(request['api_token']) <= 4096
            and not any(char in request['api_token'] for char in '\0\r\n'),
            'Invalid Cloudflare publication binding')
        with self._writer(), self._database() as db:
            pending = db.execute("SELECT 1 FROM operations WHERE state IN ('prepared','dispatching','unknown') UNION ALL SELECT 1 FROM domain_operations WHERE state IN ('prepared','dispatching','unknown') LIMIT 1").fetchone()
            require(not pending, 'Resolve the unknown deployment before changing its binding')
            row = db.execute('SELECT revision FROM credentials WHERE portal_id=?', (PORTAL_ID,)).fetchone()
            revision = (row[0] + 1) if row else 1
            db.execute('INSERT INTO credentials VALUES(?,?,?) ON CONFLICT(portal_id) DO UPDATE SET '
                       'secret=excluded.secret,revision=excluded.revision',
                       (PORTAL_ID, request['api_token'], revision)); db.commit()
            binding = {'schema_version': 1, 'portal_id': PORTAL_ID, 'provider': 'cloudflare',
                       'account_id': request['account_id'], 'worker_name': request['worker_name'],
                       'credential_revision': revision}
            _atomic_write(self.binding_path, _canonical(binding) + b'\n')
        return {'configured': True, 'binding': binding,
                'message': 'Cloudflare připojení bylo uloženo pouze na tomto uzlu.'}

    @staticmethod
    def _summary(provider, release_sha256, hostnames):
        if not provider['exists']:
            state = 'missing'
        elif provider.get('drifted'):
            state = 'drifted'
        elif not provider.get('version_id'):
            state = 'partial'
        elif provider.get('release_sha256') == release_sha256:
            state = 'current'
        else:
            state = 'outdated'
        return {'state': state, 'release_sha256': release_sha256,
                'provider_release_sha256': provider.get('release_sha256'),
                'version_id': provider.get('version_id'),
                'deployment_id': provider.get('deployment_id'),
                'domains': [{'hostname': hostname, 'content': state,
                             'custom_domain': 'unmanaged'} for hostname in hostnames]}

    def _unsettled(self):
        with self._database() as db:
            return frozenset(row[0] for row in db.execute(
                "SELECT operation_id FROM operations WHERE state IN ('dispatching','unknown')"))

    def _reconcile(self, provider, *, observed=None):
        """Caller owns the writer. ``observed`` limits the effect to operations
        already dispatched before the provider was read."""
        with self._database() as db:
            rows = db.execute("SELECT operation_id,request_json FROM operations "
                              "WHERE state IN ('dispatching','unknown') ORDER BY rowid").fetchall()
            for operation_id, raw in rows:
                if observed is not None and operation_id not in observed:
                    continue
                request = json.loads(raw)
                if provider.get('release_sha256') == request['release_sha256']:
                    receipt = {'operation_id': operation_id, 'state': 'completed',
                               'release_sha256': request['release_sha256'],
                               'version_id': provider.get('version_id'),
                               'deployment_id': provider.get('deployment_id'),
                               'reconciled': True, 'content_observed_current': True,
                               'operation_effect_proven': False}
                    db.execute("UPDATE operations SET state='completed',receipt_json=?,error=NULL "
                               "WHERE operation_id=? AND state IN ('dispatching','unknown')",
                               (json.dumps(receipt, sort_keys=True), operation_id))
            db.commit()

    def _has_pending(self):
        with self._database() as db:
            return db.execute("SELECT 1 FROM operations WHERE state IN ('prepared','dispatching','unknown') UNION ALL SELECT 1 FROM domain_operations WHERE state IN ('prepared','dispatching','unknown') LIMIT 1").fetchone() is not None

    def _has_unknown(self):
        with self._database() as db:
            return db.execute("SELECT 1 FROM operations WHERE state IN ('dispatching','unknown') LIMIT 1").fetchone() is not None

    def connection_status(self):
        """Read provider connectivity without consulting any local release or renderer."""
        # Nothing is written here, so the network wait owns no lock.
        try:
            binding=self._binding()
        except FileNotFoundError:
            return dict(configured=False,state='unconfigured',binding=None,message='Cloudflare připojení zatím není nastavené.')
        public={key:binding[key] for key in ('portal_id','provider','account_id','worker_name')}
        try:
            provider=self.transport.status(binding,self._credential(binding))
            return dict(configured=True,state='connected' if provider['exists'] else 'missing',binding=public,
                provider=provider,message='Připojení ke Cloudflare funguje.' if provider['exists'] else 'Cloudflare je dostupný; zadaný Worker nebyl nalezen.')
        except (CloudflareUnavailable,ValueError,OSError,sqlite3.Error):
            return dict(configured=True,state='unavailable',binding=public,message='Připojení ke Cloudflare nyní nelze ověřit. Zkontrolujte síť a oprávnění tokenu.')

    def status(self):
        """Observe the provider without a lock; own the writer only to record it."""
        try:
            binding = self._binding()
        except FileNotFoundError:
            return {'configured': False, 'binding': None, 'state': 'unavailable',
                    'message': 'Cloudflare deployment zatím není připojený.', 'domains': []}
        try:
            release_sha256, hostnames, _ = self.release_resolver()
            observed = self._unsettled()
            provider = self.transport.status(binding, self._credential(binding))
            if observed:
                try:
                    with bounded_project_requests(), self._writer():
                        # A result that belongs to a changed connection proves nothing.
                        if self._binding() == binding:
                            self._reconcile(provider, observed=observed)
                except ProjectBusy:
                    pass  # A running deployment records its own outcome.
            result = self._summary(provider, release_sha256, hostnames)
            if self._has_unknown():
                result['state'] = 'unknown'
            elif self._has_pending():
                result['state'] = 'prepared'
            return {'configured': True,
                    'binding': {key: binding[key] for key in ('portal_id', 'provider', 'account_id', 'worker_name')},
                    **result, 'message': 'Stav byl načten přímo z Cloudflare.'}
        except (CloudflareUnavailable, ValueError, OSError, sqlite3.Error):
            unknown = self._has_unknown()
            return {'configured': True,
                    'binding': {key: binding[key] for key in ('portal_id', 'provider', 'account_id', 'worker_name')},
                    'state': 'unknown' if unknown else 'unavailable', 'domains': [],
                    'message': ('Výsledek deploymentu je neznámý a Cloudflare jej nyní nelze ověřit.'
                                if unknown else
                                'Skutečný stav Cloudflare nyní nelze bezpečně načíst.')}

    def preview(self, request):
        require(request == {}, 'Invalid deployment preview request')
        binding = self._binding(); secret = self._credential(binding)
        release_sha256, hostnames, _ = self.release_resolver()
        provider = self.transport.status(binding, secret)
        summary = self._summary(provider, release_sha256, hostnames)
        require(summary['state'] != 'missing',
                'Cloudflare Worker must be created separately before deployment')
        require(summary['state'] != 'drifted',
                'Cloudflare Worker traffic is split or drifted; reconcile it first')
        plan = {'schema_version': 1, 'portal_id': PORTAL_ID, 'provider': 'cloudflare',
                'account_id': binding['account_id'], 'worker_name': binding['worker_name'],
                'credential_revision': binding['credential_revision'],
                'release_sha256': release_sha256, 'hostnames': hostnames,
                'action': 'create-worker-version-and-deploy',
                'traffic_percentage': 100,
                'compatibility_date': date.today().isoformat(),
                'worker_script_sha256': hashlib.sha256(
                    WORKER_SCRIPT.replace('__HOSTS__', json.dumps(hostnames)).encode()).hexdigest(),
                'expected_version_id': summary.get('version_id'),
                'expected_deployment_id': summary.get('deployment_id'),
                'custom_domains': 'unchanged', 'dns': 'unchanged'}
        if self.plan_context is not None:
            plan['context'] = self.plan_context()
        analytics=self.analytics_config(binding)
        if analytics:
            require(self.plan_context is not None and all(plan['context'].get(k)==analytics[k] for k in ('project_id','site_set_id')),'Analytics belongs to another publication target')
            plan['analytics']=analytics
        return {'preview_sha256': hashlib.sha256(_canonical(plan)).hexdigest(),
                'plan': plan, 'current': summary}

    def deploy(self, request):
        require(isinstance(request, dict) and set(request) == {
            'operation_id', 'preview_sha256', 'approved'} and request['approved'] is True,
            'Invalid or unconfirmed deployment request')
        uuid(request['operation_id'])
        with self._writer():
            with self._database() as db:
                existing = db.execute('SELECT request_json,state,receipt_json FROM operations '
                                      'WHERE operation_id=?', (request['operation_id'],)).fetchone()
            if existing:
                original = json.loads(existing[0])
                if self.plan_context is not None:
                    require(original['plan'].get('context') == self.plan_context(), 'Deployment project authority changed')
                require(all(original.get(key) == request[key]
                            for key in ('operation_id', 'preview_sha256', 'approved')),
                        'Deployment operation ID belongs to another request')
                if existing[1] == 'completed':
                    return json.loads(existing[2])
                require(existing[1] not in {'abandoned','failed'}, 'Deployment operation was cancelled before dispatch')
                if existing[1] != 'prepared':
                    raise CloudflareUnknown('Deployment outcome is unknown; refresh provider status')
            require(existing is not None or not self._has_pending(), 'Resolve the unknown deployment before starting another')
            preview = self.preview({}); plan = preview['plan']
            if existing:
                plan['compatibility_date'] = original['plan']['compatibility_date']
                preview['preview_sha256'] = hashlib.sha256(_canonical(plan)).hexdigest()
            self.checkpoint('deployment-plan-ready')
            require(request['preview_sha256'] == preview['preview_sha256'],
                    'Deployment preview is stale or binding changed')
            stored = {**request, 'release_sha256': plan['release_sha256'], 'plan': plan}
            raw = json.dumps(stored, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
            digest = hashlib.sha256(raw.encode()).hexdigest()
            binding = self._binding(); secret = self._credential(binding)
            release_sha256, hostnames, output = self.release_resolver()
            require(release_sha256 == plan['release_sha256'] and hostnames == plan['hostnames']
                    and all(binding[key] == plan[key] for key in ('account_id', 'worker_name', 'credential_revision')),
                    'Deployment inputs or binding changed after preview')
            analytics=self.analytics_config(binding)
            require(analytics==plan.get('analytics'),'Analytics binding changed after preview')
            if analytics:binding=dict(binding,analytics=analytics)
            if self.plan_context is not None:
                require(plan.get('context') == self.plan_context(), 'Publication authority changed after preview')
            require(isinstance(output, VerifiedRelease), 'Deployment requires an immutable publication snapshot')
            require(output.manifest['routing_sha256'] == plan['worker_script_sha256'],
                    'Deployment routing differs from the approved release')
            self.checkpoint('deployment-snapshot-ready')
            with self._database() as db:
                if not existing:
                    added = db.execute('INSERT INTO operations SELECT ?,?,?,?,NULL,NULL WHERE NOT EXISTS '
                                       '(SELECT 1 FROM cancellations WHERE operation_id=?)',
                               (request['operation_id'], digest, raw, 'prepared', request['operation_id'])); db.commit()
                    require(added.rowcount == 1, 'Deployment operation was cancelled before dispatch')
                self.checkpoint('deployment-prepared')
                if self.plan_context is not None:
                    require(plan.get('context') == self.plan_context(), 'Publication authority changed before dispatch')
                changed = db.execute("UPDATE operations SET state='dispatching' "
                                     "WHERE operation_id=? AND state='prepared'",
                                     (request['operation_id'],))
                require(changed.rowcount == 1, 'Deployment state changed before dispatch'); db.commit()
                try:
                    provider_receipt = self.transport.deploy(
                        binding, secret, output, hostnames, release_sha256,
                        plan['compatibility_date'])
                except Exception as exc:
                    db.execute("UPDATE operations SET state='unknown',error=? "
                               "WHERE operation_id=? AND state='dispatching'",
                               ('Cloudflare mutation outcome is unknown', request['operation_id'])); db.commit()
                    raise CloudflareUnknown(
                        'Cloudflare deployment outcome is unknown; do not retry automatically') from exc
                receipt = {'operation_id': request['operation_id'], 'state': 'completed',
                           'release_sha256': release_sha256, **provider_receipt,
                           'hostnames': hostnames, 'custom_domains': 'unchanged', 'dns': 'unchanged'}
                db.execute("UPDATE operations SET state='completed',receipt_json=? "
                           "WHERE operation_id=? AND state='dispatching'",
                           (json.dumps(receipt, ensure_ascii=False, sort_keys=True),
                            request['operation_id'])); db.commit()
                return receipt

    def pending(self, scope):
        with self._database() as db:
            rows=db.execute("SELECT request_json,state FROM operations WHERE state IN ('prepared','dispatching','unknown') ORDER BY rowid").fetchall()
        for raw,state in rows:
            request=json.loads(raw);context=request.get('plan',{}).get('context',{})
            if all(context.get(k)==v for k,v in scope.items()):
                return dict(operation_id=request['operation_id'],preview_sha256=request['preview_sha256'],state=state,plan=request['plan'])
        return None

    def request_cancel(self, operation_id, actor_id):
        """Durably cancel an operation unless it was already dispatched.

        One SQLite transaction competes with the dispatch claim, so neither a
        lock nor the provider is waited for. An operation without a row yet is
        stopped by the stored cancellation when it tries to insert one.
        """
        uuid(operation_id);uuid(actor_id)
        with self._database() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT state FROM operations WHERE operation_id=?',(operation_id,)).fetchone()
            require(row is None or row[0] in {'prepared','abandoned'},'Dispatched publication requires reconciliation')
            receipt=dict(operation_id=operation_id,state='abandoned',dispatched=False,cancelled_by=actor_id)
            db.execute('INSERT OR IGNORE INTO cancellations VALUES(?,?)',(operation_id,json.dumps(receipt)))
            db.execute("UPDATE operations SET state='abandoned',receipt_json=? WHERE operation_id=? AND state='prepared'",
                       (json.dumps(receipt),operation_id));db.commit()
            return receipt

    def cancelled(self, operation_id):
        if not self.database_path.exists(): return False
        with self._database() as db:
            return db.execute('SELECT 1 FROM cancellations WHERE operation_id=?',(operation_id,)).fetchone() is not None

    def cancel_prepared(self, operation_id, scope, actor_id):
        uuid(operation_id);uuid(actor_id)
        with self._database() as db:
            # Competes with the dispatch claim in SQLite instead of the writer.
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT request_json,state,receipt_json FROM operations WHERE operation_id=?',(operation_id,)).fetchone()
            require(row is not None,'Deployment operation is unavailable')
            request=json.loads(row[0]);context=request.get('plan',{}).get('context',{})
            require(all(context.get(k)==v for k,v in scope.items()),'Deployment operation belongs to another project release')
            if row[1]=='abandoned':return json.loads(row[2])
            require(row[1]=='prepared','Only a prepared operation with no dispatched effect can be cancelled')
            receipt=dict(operation_id=operation_id,state='abandoned',dispatched=False,cancelled_by=actor_id)
            db.execute("UPDATE operations SET state='abandoned',receipt_json=? WHERE operation_id=? AND state='prepared'",
                       (json.dumps(receipt),operation_id));db.commit()
            return receipt

    def _put_project_target(self,value):
        # Caller holds the target lock. One SQLite commit is the authority transition.
        with self._database() as db:
            db.execute('INSERT INTO publication_target VALUES(?,?) ON CONFLICT(portal_id) DO UPDATE SET value_json=excluded.value_json',
                       (PORTAL_ID,json.dumps(value,ensure_ascii=False,sort_keys=True)));db.commit()


def read_project_target(state_dir):
    path=Path(state_dir)/'publication-deployments.sqlite'
    if not path.exists():
        require(not (Path(state_dir)/'publication-deployment-binding.json').exists(),
                'The authoritative deployment store is missing; restore node-local state')
        return None
    require(path.absolute()==path.resolve(),'Unsafe publication authority store')
    info=path.stat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid() and info.st_nlink==1 and not info.st_mode&0o077,
            'Unsafe publication authority store')
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='publication_target'").fetchone():return None
        row=db.execute('SELECT value_json FROM publication_target WHERE portal_id=?',(PORTAL_ID,)).fetchone()
    if not row:return None
    value=json.loads(row[0]);require(isinstance(value,dict) and value.get('schema')=='fpw-publication-project-target-v1'
        and value.get('mode') in {'legacy','project'},'Publication authority requires recovery')
    return value
