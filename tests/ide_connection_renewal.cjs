// SPDX-FileCopyrightText: 2026 Antonín Mička
// SPDX-License-Identifier: MPL-2.0
// Real extension command, HTTP and mailbox recovery; only the IDE API is replaced.
'use strict';
const fs = require('node:fs/promises');
const path = require('node:path');
const os = require('node:os');
const Module = require('node:module');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const bridge = require('../extensions/workspace-bridge/bridge');
(async () => {
  const input = JSON.parse(await fs.readFile(process.argv[2], 'utf8'));
  os.homedir = () => input.home;
  const mappings = {[input.session]: {repository: input.repository, editor_workspace: input.repository}};
  let saved = JSON.stringify({pairing: input.pairing, mappings});
  const root = path.join(input.storage, 'bridge-private', 'sessions', input.session);
  await bridge.safeDirectory(path.join(root, 'inbox'));
  const message = {message_id: crypto.randomUUID(), kind: 'message', task_id: null,
    body: 'Keep this pending message through connection renewal.',
    revision: input.snapshot.revision, repository_commit: input.snapshot.commit_id};
  const inbox = path.join(root, 'inbox', message.message_id + '.json');
  await bridge.atomic(inbox, JSON.stringify(message));
  const commands = new Map(), subscriptions = [], errors = [], notices = [];
  let accept = false, failStore = false;
  const vscode = {env: {}, StatusBarAlignment: {Left: 1}, Uri: {file: fsPath => ({fsPath})},
    workspace: {isTrusted: true, getConfiguration: () => ({get: () => false})},
    commands: {registerCommand: (name, fn) => {commands.set(name, fn); return {dispose(){}};}},
    window: {createOutputChannel: () => ({appendLine: text => errors.push(text), dispose(){}}),
      createStatusBarItem: () => ({show(){}, dispose(){}}), visibleTextEditors: [],
      showWarningMessage: async () => accept ? 'Prodloužit' : undefined,
      showInformationMessage: text => notices.push(text), showErrorMessage: text => errors.push(text)}};
  const load = Module._load;
  Module._load = function(name, ...args) {return name === 'vscode' ? vscode : load.call(this, name, ...args);};
  const extension = require('../extensions/workspace-bridge/extension');
  Module._load = load;
  const context = {subscriptions, globalStorageUri: {fsPath: input.storage},
    globalState: {get: name => name === 'connection' ? input.pairing.connection_id : undefined, update: async () => {}},
    secrets: {get: async () => saved, store: async (_key, value) => {
      if (failStore) {failStore = false; throw Error('interrupted SecretStorage write');}
      saved = value;
    }}};
  try {
    await extension.activate(context);
    assert.ok(commands.has('workspaceBridge.renew'));
    if (input.mode === 'ide') {
      assert.equal(JSON.parse(saved).pairing.expires_at, 100, 'autosync never renews by itself');
      assert.equal(JSON.parse(await bridge.read(path.join(root, 'STATUS.json'))).stale, true);
      await commands.get('workspaceBridge.renew')(); // cancel
      assert.equal(JSON.parse(saved).pairing.expires_at, 100);
      accept = true;
      failStore = true;
      await commands.get('workspaceBridge.renew')(); // server committed, local store interrupted
      assert.equal(JSON.parse(saved).pairing.expires_at, 100);
      const committed = await bridge.connectionRenewal(input.pairing);
      // Sync requested while renewal is in flight waits for the same owner.
      const requestRenewal = bridge.connectionRenewal;
      let entered, release;
      const waiting = new Promise(resolve => {entered = resolve;});
      const gate = new Promise(resolve => {release = resolve;});
      bridge.connectionRenewal = async (...args) => {
        if (args[2]) {entered(); await gate;}
        return requestRenewal(...args);
      };
      const renewing = commands.get('workspaceBridge.renew')();
      await waiting;
      const syncing = commands.get('workspaceBridge.sync')();
      release();
      await Promise.all([renewing, syncing]); // exact retry must not add another month
      bridge.connectionRenewal = requestRenewal;
      assert.equal(JSON.parse(saved).pairing.expires_at, committed.expires_at);
      assert.ok(errors.some(text => text.includes('interrupted SecretStorage write')));
      assert.ok(notices.some(text => text.startsWith('Připojení prodlouženo do')));
    }
    const config = JSON.parse(saved);
    assert.ok(config.pairing.expires_at * 1000 > Date.now());
    assert.equal(config.pairing.token, input.pairing.token);
    assert.equal(config.pairing.connection_id, input.pairing.connection_id);
    assert.deepEqual(config.mappings, mappings);
    const current = JSON.parse(await bridge.read(path.join(root, 'snapshot.json')));
    assert.equal(current.commit_id, input.snapshot.commit_id);
    assert.equal(JSON.parse(await bridge.read(path.join(root, 'STATUS.json'))).stale, false);
    assert.equal(await bridge.read(inbox), JSON.stringify(message));
    assert.equal(JSON.parse(await bridge.read(path.join(root, 'receipts', message.message_id + '.json'))).status, 'received');
    console.log(input.mode + ': same connection, assignment, mailbox and pending message recovered');
  } finally {
    for (const disposable of subscriptions) disposable.dispose();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
