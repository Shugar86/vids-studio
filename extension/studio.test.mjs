import assert from 'node:assert/strict';
import test from 'node:test';
import {createStudioConnection} from './studio.js';

function fixture() {
  const values = {}, sessions = [], inputs = [], ports = [], tabs = [];
  let allowed = false, onRemoved;
  const newDocument = 'fixture_new';
  const url = id => 'https://docs.google.com/videos/d/' + id + '/edit';
  const chromeApi = {
    permissions: {contains: async () => allowed, onRemoved: {addListener(fn) { onRemoved = fn; }}},
    storage: {local: {get: async key => ({[key]: values[key]}),
      set: async object => { Object.assign(values, object); }}},
    tabs: {
      create: async args => {
        inputs.push(args);
        const tab = {url: args.url === 'https://vids.new/' ? url(newDocument) : args.url,
          id: tabs.length + 1, status: 'complete'};
        tabs.push(tab); return tab;
      },
      get: async id => { const t = tabs.find(t => t.id === id); if (!t) throw new Error('Tab closed'); return t; },
      query: async ({url: pattern}) => tabs.filter(t => t.url.startsWith(pattern.slice(0,-1))),
    },
    runtime: {connectNative: () => {
      let receive, reply;
      const port = {
        onMessage: {addListener(fn) { receive = fn; }},
        onDisconnect: {addListener() {}},
        disconnect() { port.closed = true; },
        postMessage(msg) { if (msg.type === 'studio_hello') port.hello = msg; else reply(msg); },
        async act(req) {
          const result = new Promise(resolve => {reply = resolve;});
          receive({type:'studio_request',requestId:'request_123',...req});
          return result;
        },
      };
      ports.push(port); return port;
    }},
  };
  const fleet = {status: async () => ({browserInstanceId:'studio-test', sessions}),
    attach: async ({url: page, id}) => {
      const session = {sessionId: 'session_' + id, documentId: page.split('/')[5], tabId: id};
      sessions.push(session); return {status: {sessions}, pairing:{ticket:'fixture-sensitive'}};
    }};
  return {studio:createStudioConnection(chromeApi, fleet), inputs, ports, sessions, values, url,
    grant() { allowed = true; },
    revoke() { allowed = false; onRemoved({origins:['https://docs.google.com/*']}); },
    closeAfterCreate() { chromeApi.tabs.get = async () => { throw new Error('Tab closed while navigating'); }; }};
}

test('studio needs both the popup opt-in and Chrome permission; manual connections are preserved', async () => {
  const f = fixture();
  await f.studio.start();
  assert.equal(f.ports.length, 0);
  await assert.rejects(f.studio.settings(true), {code:'PERMISSION_REQUIRED'});
  f.grant();
  await f.studio.settings(true);
  assert.equal(f.ports[0].hello.browserInstanceId,'studio-test');
  f.sessions.push({documentId:'chosen',sessionId:'manually-connected',tabId:44});
  assert.deepEqual((await f.ports[0].act({action:'open',documentId:'chosen'})).result,
    {sessionId:'manually-connected',documentId:'chosen'});
  assert.equal(f.inputs.length, 0);
  assert.equal((await f.studio.settings(false)).studioEnabled,false);
  assert.equal(f.sessions.length,1);
});

test('studio opens an exact editor in a background tab and rejects ambiguous or malformed targets', async () => {
  const f = fixture(); f.grant(); await f.studio.settings(true);
  const port = f.ports[0];
  assert.equal((await port.act({action:'open',documentId:'https://example.com'})).error.code,'INVALID_ARGUMENT');
  const opened = await port.act({action:'open',documentId:'chosen'});
  assert.deepEqual(f.inputs,[{url:f.url('chosen'),active:false}]);
  assert.deepEqual(opened.result,{documentId:'chosen',sessionId:'session_1'});
  f.sessions.push({...f.sessions[0],tabId:7,sessionId:'another'});
  assert.equal((await port.act({action:'open',documentId:'chosen'})).error.code,'AMBIGUOUS_ATTACHMENT');
});

test('replaying episode creation returns the same document; an unresolved earlier creation stays unresolved', async () => {
  const f = fixture(); f.grant(); await f.studio.settings(true);
  const port = f.ports[0];
  const a = await port.act({action:'create'});
  assert.deepEqual(a.result,{documentId:'fixture_new',sessionId:'session_1'});
  assert.deepEqual((await port.act({action:'create'})).result,a.result);
  f.values['studioCreate:old_intent'] = {tabId:999};
  assert.equal((await port.act({action:'create',requestId:'old_intent'})).error.code,'STUDIO_CREATE_UNCERTAIN');
  assert.equal(f.inputs.length,1);
});

test('Chrome host permission revocation immediately closes an active port and disables startup', async () => {
  const f = fixture(); f.grant(); await f.studio.settings(true);
  f.revoke();
  assert.equal(f.ports[0].closed, true);
  assert.deepEqual(await f.studio.settings(), {studioEnabled:false,studioConnected:false});
  f.grant(); await f.studio.start();
  assert.equal(f.ports.length, 1);
});

test('loss of the create tab is unknown and replay never creates a second document', async () => {
  const f = fixture(); f.grant(); await f.studio.settings(true); f.closeAfterCreate();
  const port = f.ports[0];
  for (let attempt=0; attempt<2; attempt++) {
    const reply = await port.act({action:'create'});
    assert.equal(reply.error.code,'STUDIO_CREATE_UNCERTAIN');
    assert.equal(reply.error.outcome,'unknown');
  }
  assert.equal(f.inputs.length,1);
});
