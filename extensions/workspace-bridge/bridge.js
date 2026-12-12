// SPDX-FileCopyrightText: 2026 Antonín Mička
// SPDX-License-Identifier: MPL-2.0
'use strict';
const fs = require('node:fs/promises');
const path = require('node:path');
const http = require('node:http');
const https = require('node:https');
const crypto = require('node:crypto');
const os = require('node:os');
const {execFile} = require('node:child_process');
const {promisify} = require('node:util');
const exec = promisify(execFile);
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
async function git(root, ...args) {
  return (await exec('git', ['-C', root, ...args], {timeout: 5000, maxBuffer: 65536})).stdout.trim();
}
async function ruleFiles(root) {
  const result = await exec('git', ['-C', root, 'ls-files', '-z', '--', 'AGENTS.md', '**/AGENTS.md'],
    {timeout: 5000, maxBuffer: 65536});
  return result.stdout.split('\0').filter(Boolean);
}
async function outsideGit(root) {
  try { await git(root, 'rev-parse', '--show-toplevel'); }
  catch (error) { if (error.code === 128) return; throw error; }
  throw new Error('Komunikační soubory musí být mimo Git.');
}
async function safeDirectory(root) {
  await fs.mkdir(root, {recursive: true, mode: 0o700});
  if (path.resolve(root) !== await fs.realpath(root)) throw new Error('Symlink v komunikační cestě.');
  const stat = await fs.lstat(root);
  if (!stat.isDirectory()) throw new Error('Očekáván adresář.');
  if (process.platform !== 'win32' && (stat.mode & 0o077)) throw new Error('Adresář musí mít oprávnění 0700.');
  await outsideGit(root);
}
async function regular(file) {
  const stat = await fs.lstat(file);
  if (!stat.isFile() || stat.isSymbolicLink() || stat.nlink !== 1 || stat.size > 2 * 1024 * 1024)
    throw new Error('Nepodporovaný nebo příliš velký soubor.');
}
async function read(file) {
  await regular(file);
  return fs.readFile(file, 'utf8');
}
async function atomic(file, data) {
  await safeDirectory(path.dirname(file));
  const temporary = path.join(path.dirname(file), '.' + crypto.randomUUID() + '.tmp');
  try {
    const handle = await fs.open(temporary, 'wx', 0o600);
    try { await handle.writeFile(data); await handle.sync(); } finally { await handle.close(); }
    await fs.rename(temporary, file);
  } catch (error) {
    // An orphan temporary is never an authority; do not leave it behind.
    await fs.rm(temporary, {force: true}).catch(() => {});
    throw error;
  }
  if (process.platform !== 'win32') {
    const directory = await fs.open(path.dirname(file), 'r');
    try {await directory.sync();} finally {await directory.close();}
  }
}
// Extension–backend protocol (ADR 0060, contract K7); independent of the package version.
const BRIDGE_PROTOCOL = 1;
// Connection actions without a server-side write. A 'resource busy' answer to
// them may be repeated; writes repeat only when the server reports not-started.
const READ_ACTIONS = new Set(['status', 'extension-update', 'owner-queue', 'panel', 'queue', 'queue-document', 'document']);
function readOnly(route, body) {
  return route === '/v1/ide-bridge/connection/exchange' && READ_ACTIONS.has(body?.action);
}
const PAIRING_VERSIONS = [1, 2];
function validatePairing(pairing, allowExpired = false) {
  if (pairing && Number.isInteger(pairing.schema_version) && pairing.schema_version > Math.max(...PAIRING_VERSIONS))
    throw new Error(`Propojení vytvořil novější Workspace (schéma ${pairing.schema_version}, podporováno 1–${Math.max(...PAIRING_VERSIONS)}). Aktualizujte rozšíření.`);
  if (!pairing || !PAIRING_VERSIONS.includes(pairing.schema_version) || !/^[A-Za-z0-9_-]{43}$/.test(pairing.token)
      || !Number.isInteger(pairing.expires_at) || pairing.expires_at <= 0
      || (!allowExpired && pairing.expires_at * 1000 <= Date.now()))
    throw new Error('Neplatné nebo expirované propojení.');
  if (pairing.schema_version === 2 && (!UUID.test(pairing.connection_id) || typeof pairing.name !== 'string'))
    throw new Error('Neplatné připojení k Workspace.');
  if ((pairing.schema_version === 1 || pairing.session_id) &&
      (!UUID.test(pairing.session_id) || !UUID.test(pairing.project_id) || typeof pairing.repository !== 'string' || !pairing.repository))
    throw new Error('Neplatné propojení projektu.');
  const url = new URL(pairing.endpoint);
  if (url.username || url.password || url.search || url.hash || url.pathname !== '/' || !url.port
      || (url.protocol !== 'https:' && !(url.protocol === 'http:' && ['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname))))
    throw new Error('Nepovolená adresa Workspace.');
  return pairing;
}
async function repository(root, identity) {
  const actual = await fs.realpath(root);
  if (await fs.realpath(await git(actual, 'rev-parse', '--show-toplevel')) !== actual) throw new Error('Vyberte kořen Git repozitáře.');
  let remote = '';
  try { remote = await git(actual, 'remote', 'get-url', 'origin'); } catch (_) { /* local repository */ }
  if (identity !== actual && identity !== remote) throw new Error('Identita repozitáře nesouhlasí s propojením.');
  return {root: actual, commit: await git(actual, 'rev-parse', 'HEAD')};
}
async function discover(pairing, root = path.join(os.homedir(), '.local', 'state', 'federated-workspace', 'ide-discovery'), allowExpired = false) {
  validatePairing(pairing, allowExpired);
  // Web/TLS connections never consult local discovery or downgrade transport.
  if (new URL(pairing.endpoint).protocol !== 'http:') return pairing;
  const id = pairing.connection_id || pairing.session_id;
  let text;
  try {
    const stat = await fs.lstat(root);
    if (!stat.isDirectory() || stat.isSymbolicLink() || path.resolve(root) !== await fs.realpath(root)
        || (process.getuid && (stat.uid !== process.getuid() || (stat.mode & 0o077))))
      throw new Error('Neplatný adresář pro obnovení spojení.');
    await outsideGit(root);
    const file = path.join(root, id + '.json');
    await regular(file);
    const info = await fs.lstat(file);
    if (process.getuid && (info.uid !== process.getuid() || (info.mode & 0o077)))
      throw new Error('Neplatná oprávnění adresy Workspace.');
    text = await read(file);
  } catch (error) {
    if (error.code === 'ENOENT') return pairing; // compatibility with older desktop
    throw error;
  }
  const value = JSON.parse(text);
  if (value.id !== id || typeof value.endpoint !== 'string' || !/^[a-f0-9]{64}$/.test(value.signature))
    throw new Error('Neplatná adresa pro obnovení spojení.');
  const key = crypto.createHash('sha256').update(pairing.token).digest();
  const signature = crypto.createHmac('sha256', key).update(id + '\n' + value.endpoint).digest();
  if (!crypto.timingSafeEqual(signature, Buffer.from(value.signature, 'hex')))
    throw new Error('Podpis adresy Workspace nesouhlasí.');
  const url = new URL(value.endpoint);
  if (url.protocol !== 'http:' || url.hostname !== '127.0.0.1')
    throw new Error('Obnovení spojení vyžaduje lokální Workspace.');
  return validatePairing({...pairing, endpoint: value.endpoint}, allowExpired);
}
async function httpRequest(pairing, route, body, ca, attempt = 0) {
  pairing = await discover(pairing, undefined, route === '/v1/ide-bridge/connection/renewal');
  const url = new URL(route, pairing.endpoint);
  const data = JSON.stringify(body);
  return new Promise((resolve, reject) => {
    const transport = url.protocol === 'https:' ? https : http;
    const options = {method: 'POST', headers: {'Authorization': 'Bearer ' + pairing.token,
      'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(data),
      'X-Workspace-Bridge-Protocol': String(BRIDGE_PROTOCOL)}};
    if (ca) options.ca = ca;
    const req = transport.request(url, options, response => {
      let chunks = [], size = 0;
      response.on('data', chunk => {size += chunk.length; if (size > 4 * 1024 * 1024) req.destroy(new Error('Příliš velká odpověď.')); else chunks.push(chunk);});
      response.on('error', reject);
      response.on('end', () => {try {
        const text = Buffer.concat(chunks).toString('utf8');
        // This response is emitted before dispatch: replay cannot repeat a write.
        let busy = false, resourceBusy = false;
        if (response.statusCode === 503) {
          // Typed code first (K6); the text covers backends older than the code.
          try {
            const value = JSON.parse(text);
            busy = value.code === 'server_busy' || (value.code === undefined && value.error === 'server busy');
            // A held project/queue lock (ProjectBusy). Retry only a read or a
            // request the server reports as not started (ADR 0090).
            resourceBusy = !busy && value.error === 'resource busy';
            if (resourceBusy && (value.outcome === 'not-started' || readOnly(route, body))) busy = true;
          } catch (_) { /* other 503 */ }
        }
        if (busy && attempt < 3) {
          setTimeout(() => httpRequest(pairing, route, body, ca, attempt + 1).then(resolve, reject),
            250 * (2 ** attempt));
          return;
        }
        if (busy) throw Object.assign(new Error('Workspace je zaneprázdněný. Synchronizaci zkuste znovu za chvíli (503).'),
          {status: 503, busy: true});
        if (response.statusCode !== 200) {
          let reason='', staleReport=false;
          try {
            const value=JSON.parse(text);
            staleReport = response.statusCode === 422 && (value.code === 'stale_report'
              || value.code === undefined && typeof value.error === 'string'
              && (value.error === 'Wrong source revision'
                || value.error.split('; ').includes('Packet superseded')
                || value.error.includes('Working queue changed; publish a new packet')));
            if(typeof value.error==='string')reason=value.error.split(pairing.token).join('[credential]')
              .replace(/[\u0000-\u001f\u007f]/g,' ').slice(0,500);
          } catch (_) { /* Non-JSON error responses retain the HTTP status. */ }
          const error=new Error(`Workspace odmítl synchronizaci (${response.statusCode})${reason?': '+reason:'.'}`);
          error.status=response.statusCode;
          error.staleReport=staleReport;
          // Transient lock contention: last known state stays, no quarantine.
          error.busy=resourceBusy;
          throw error;
        }
        resolve(JSON.parse(text));
      } catch (error) { reject(error); }});
    });
    req.setTimeout(10000, () => req.destroy(new Error('Workspace neodpovídá.')));
    req.on('error', reject); req.end(data);
  });
}
// One transport owner per credential identity and backend lane. Mutations share
// the ide_queue lane and keep their FIFO; status and updater reads have their
// own backend lanes and no longer wait behind sync (AUDIT-B2-T2, A08).
// Retain ownership through response EOF and the existing pre-dispatch retries.
const requestQueues = new Map();
const READ_LANES = Object.freeze({status: 'ide_status', 'extension-update': 'ide_update', 'owner-queue': 'ide_status'});
function transportLane(route, body) {
  return route === '/v1/ide-bridge/connection/exchange' && Object.hasOwn(READ_LANES, body?.action)
    ? READ_LANES[body.action] : 'ide_queue';
}
function queuedRequest(pairing, route, body, ca) {
  const key = (pairing.connection_id || pairing.session_id) + ':' + transportLane(route, body);
  let state = requestQueues.get(key);
  if (!state) { state = {tail: Promise.resolve(), pending: 0}; requestQueues.set(key, state); }
  if (state.pending >= 32) return Promise.reject(new Error('Fronta požadavků Workspace je plná.'));
  state.pending++;
  let expired = false, timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => {
      expired = true;
      reject(new Error('Vypršel čas čekání ve frontě Workspace; požadavek nebyl odeslán.'));
    }, 5000);
  });
  const job = state.tail.then(() => {
    if (expired) return;
    clearTimeout(timer);
    return httpRequest(pairing, route, body, ca);
  });
  state.tail = job.catch(() => {}).finally(() => {
    clearTimeout(timer);
    if (--state.pending === 0) requestQueues.delete(key);
  });
  return Promise.race([job, timeout]);
}
function connectionRequest(pairing, body, ca) {
  return queuedRequest(pairing, '/v1/ide-bridge/connection/exchange', {...body, connection_id: pairing.connection_id}, ca);
}
async function connectionRenewal(pairing, ca, renew = false) {
  validatePairing(pairing, true);
  if (pairing.schema_version !== 2) throw Error('Prodloužení vyžaduje připojení k Workspace (schéma 2).');
  const body = {connection_id: pairing.connection_id, action: renew ? 'renew' : 'status',
    ...(renew ? {expected_expires_at: pairing.expires_at} : {})};
  const result = await queuedRequest(pairing, '/v1/ide-bridge/connection/renewal', body, ca);
  if (result.connection_id !== pairing.connection_id || !Number.isSafeInteger(result.expires_at)
      || result.expires_at < pairing.expires_at || (renew && result.expires_at * 1000 <= Date.now()))
    throw Error('Neplatná odpověď při obnovení připojení.');
  return {...pairing, expires_at: result.expires_at};
}
async function refreshConnection(pairing, ca) {
  // Reading server-side lease metadata never extends access automatically.
  if (pairing.schema_version !== 2 || pairing.expires_at * 1000 > Date.now()) return pairing;
  const current = await connectionRenewal(pairing, ca);
  if (current.expires_at * 1000 <= Date.now())
    throw Object.assign(Error('Platnost připojení vypršela. Použijte Workspace: Prodloužit připojení nebo obnovu ve Workspace.'),
      {code: 'CONNECTION_EXPIRED'});
  return current;
}
function request(pairing, body, ca) {
  return pairing.connection_id ? connectionRequest(pairing, {action: 'exchange', request: body}, ca)
    : queuedRequest(pairing, '/v1/ide-bridge/exchange', body, ca);
}
async function sync(root, pairing, repoRoot, ca, transport = request) {
  validatePairing(pairing);
  await repository(repoRoot, pairing.repository);
  await safeDirectory(root);
  for (const dir of ['inbox', 'receipts', 'rejections']) await safeDirectory(path.join(root, dir));
  const files = (await fs.readdir(path.join(root, 'inbox'))).filter(name => /^[0-9a-f-]{36}\.json$/.test(name)).sort();
  const messages = [];
  for (const name of files) {
    if (messages.length === 20) break;
    const message = JSON.parse(await read(path.join(root, 'inbox', name)));
    if (!UUID.test(message.message_id) || name !== message.message_id + '.json') throw new Error('Neshoda ID zprávy.');
    try {
      const rejection = JSON.parse(await read(path.join(root, 'rejections', name)));
      if (rejection.message_id !== message.message_id || rejection.message_sha256 !==
          crypto.createHash('sha256').update(JSON.stringify(message)).digest('hex'))
        throw new Error('Odmítnutá zpráva byla změněna; pro nové hlášení použijte nové UUID.');
      continue;
    } catch (error) { if (error.code !== 'ENOENT') throw error; }
    try {
      const receipt = JSON.parse(await read(path.join(root, 'receipts', name)));
      if (receipt.message_id === message.message_id) continue;
    } catch (error) { if (error.code !== 'ENOENT') throw error; }
    messages.push(message);
  }
  const send = messages => transport(pairing, {session_id: pairing.session_id, messages}, ca);
  let result, rejections = [];
  try { result = await send(messages); }
  catch (error) {
    if (!error.staleReport || !messages.length) throw error;
    // A batch may have partially succeeded. Replay exact UUIDs individually;
    // only an explicit stale rejection is terminal, never busy/unknown outcome.
    const receipts = [];
    for (const message of messages) {
      try {
        const delivered = await send([message]);
        if (delivered.session_id !== pairing.session_id || !Array.isArray(delivered.receipts))
          throw new Error('Nesouhlasí identita odpovědi.');
        receipts.push(...delivered.receipts);
      } catch (failure) {
        if (!failure.staleReport) throw failure;
        const rejection = {message_id: message.message_id, task_id: message.task_id,
          message_sha256: crypto.createHash('sha256').update(JSON.stringify(message)).digest('hex'),
          reason: failure.message, rejected_at: new Date().toISOString()};
        await atomic(path.join(root, 'rejections', message.message_id + '.json'), JSON.stringify(rejection));
        rejections.push(rejection);
      }
    }
    result = await send([]);
    result = {...result, receipts: [...receipts, ...result.receipts]};
  }
  if (result.session_id !== pairing.session_id || result.snapshot?.project_id !== pairing.project_id
      || result.repository !== pairing.repository || typeof result.snapshot.todo !== 'string'
      || !Array.isArray(result.receipts)) throw new Error('Nesouhlasí identita odpovědi.');
  for (const receipt of result.receipts) {
    if (!messages.some(m => m.message_id === receipt.message_id) || !['received', 'stale'].includes(receipt.status))
      throw new Error('Neočekávané potvrzení.');
    await atomic(path.join(root, 'receipts', receipt.message_id + '.json'), JSON.stringify(receipt, null, 2));
  }
  await atomic(path.join(root, 'SESSION.json'), JSON.stringify({session_id: pairing.session_id,
    connection_id: pairing.connection_id || null, project_id: pairing.project_id,
    repository: result.repository, revision: result.snapshot.revision}));
  await atomic(path.join(root, 'TODO.md'), result.snapshot.todo);
  await atomic(path.join(root, 'INSTRUCTIONS.md'),
    '# Instrukce\n\n' + result.instructions + '\n\nTODO je export připnuté revize. Neupravujte jej jako autoritativní plán.\n'
    + 'Zprávy zapisujte do inbox/<message_id>.json přes dočasný soubor a přejmenování.\n'
    + 'Doručení a lidská akceptace jsou oddělené. Přijetí ověřte v receipts/.\n'
    + 'Zahájení (progress bez checklistu) Workspace přijme automaticky; dokončení, checklist a dotazy posuzuje člověk.\n'
    + 'Povolené kind: progress (Probíhá), completed, clarification, message. task_id vyberte ze snapshot.json.\n'
    + 'message_id je nové UUID; revision je snapshot.revision; repository_commit je skutečný Git HEAD.\n'
    + 'Přihlašovací údaje do schránky nepatří.\n'
    + 'Fronta: queue.json a neměnné packets/<id>/manifest.json s AGENT.md. Navazující položky jsou pouze k prohlížení; postup určuje lidské přijetí ve Workspace.\n'
    + 'Pravidla a připnutý kontext: agent-context.json vzniká pouze explicitním předáním z panelu.\n');
  // The snapshot is published last. Recovery reruns the same immutable export.
  // Keep accepted snapshots within read()'s 2 MiB limit; indentation can add
  // hundreds of KiB to large plans without changing their content.
  await atomic(path.join(root, 'snapshot.json'), JSON.stringify(result.snapshot));
  await atomic(path.join(root, 'STATUS.json'), JSON.stringify({stale: result.stale,
    rejected_messages: rejections, synchronized_at: new Date().toISOString()}, null, 2));
  result.rejected_messages = rejections;
  return result;
}
module.exports = {discover, git, ruleFiles, outsideGit, safeDirectory, read, atomic, validatePairing, repository, request, connectionRequest, connectionRenewal, refreshConnection, sync};
