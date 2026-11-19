import test from 'node:test';
import assert from 'node:assert/strict';
import {randomBytes, randomUUID} from 'node:crypto';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {setTimeout as sleep} from 'node:timers/promises';
import {fileURLToPath} from 'node:url';
import {launchFullChainFixture} from './fleet-chain-fixture.mjs';
import {PROFILE} from '../server/runtime.mjs';

const python = process.env.VIDS_STUDIO_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const helper = fileURLToPath(new URL('../native/studio.py', import.meta.url));
const identity = label => ({ownerLabel: label, bindingId: randomUUID(), intentId: randomUUID(),
  bindingToken: randomBytes(32).toString('hex')});

async function call(client, name, args) {
  const reply = await client.callTool({name: 'vids_' + name, arguments: args});
  const envelope = JSON.parse(reply.content[0].text);
  if (reply.isError) throw Object.assign(new Error(envelope.error.message), {code: envelope.error.code});
  return envelope.result ?? envelope;
}

async function ready(client, tool, args) {
  for (let i = 0; i < 80; i++) {
    try {
      const result = await call(client, tool, args);
      if (result.state === 'ready') return result;
      assert.equal(result.state, 'pending');
    } catch (err) {
      if (err.code !== 'STUDIO_OFFLINE') throw err;
    }
    await sleep(150);
  }
  throw new Error('Studio receipt did not become ready');
}

test('two MCP clients open, hand off and create one episode through the opted-in browser', async () => {
  const chain = await launchFullChainFixture({count: 2, studio: true});
  try {
    const [a, b] = chain.clients;
    const {context, worker} = chain.browserFixture;
    const doc = chain.sessions[0].documentId;
    const config = await promisify(execFile)(python, [helper, 'enable', '--profile', PROFILE.id,
      '--document', doc, '--allow-create'], {env: chain.env});
    assert.equal(JSON.parse(config.stdout).ok, true);
    await worker.evaluate(() => fixtureStudio.settings(true));
    const opened = await ready(a, 'studio_open', {requestId: randomUUID(), documentId: doc});
    const sessionId = opened.sessionId, expectedDocumentId = opened.documentId;
    assert.equal(expectedDocumentId, doc);
    const target = {sessionId, expectedDocumentId};
    const first = identity('first studio editor'), second = identity('second studio editor');
    await call(a, 'studio_claim', {...target, ...first});
    const acquire = (client, owner) => call(client, 'acquire_control', {...target,
      bindingId: owner.bindingId, bindingToken: owner.bindingToken, ownerLabel: owner.ownerLabel});
    const {controlToken} = await acquire(a, first);
    const firstLease = {sessionId, controlToken};
    assert.ok((await call(a, 'observe', firstLease)).nodes.length);
    await assert.rejects(call(b, 'studio_claim', {...target, ...second}), {code:'CONTROL_BUSY'});
    await call(a, 'release_control', firstLease);
    await call(b, 'studio_claim', {...target, ...second});
    await assert.rejects(acquire(a, first));
    await assert.rejects(call(a, 'observe', firstLease));
    const next = await acquire(b, second);
    assert.ok((await call(b, 'observe', {sessionId,controlToken:next.controlToken})).nodes.length);
    await call(b, 'release_control', {sessionId,controlToken:next.controlToken});
    await call(b, 'release_binding', {sessionId,bindingId:second.bindingId,bindingToken:second.bindingToken});

    const createdId = 'studio_created_fixture';
    const url = 'https://docs.google.com/videos/d/' + createdId + '/edit';
    let creates = 0;
    await context.route('https://vids.new/**', route => {
      creates++;
      return route.fulfill({contentType:'text/html',body:'<script>location.replace('+JSON.stringify(url)+')</script>'});
    });
    await context.route(url, route => route.fulfill({contentType:'text/html',body:'<title>New studio episode</title>'}));
    const create = {requestId: randomUUID()};
    const receipt = await ready(b, 'studio_create', create);
    assert.equal(receipt.documentId, createdId);
    assert.deepEqual(await ready(b, 'studio_create', create), receipt);
    assert.equal(creates, 1);
    const resumed = await ready(a, 'studio_open', {requestId:randomUUID(), documentId:createdId});
    assert.equal(resumed.sessionId, receipt.sessionId);
    chain.check();
  } finally {
    await chain.close();
  }
});
