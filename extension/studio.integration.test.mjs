import test from 'node:test';
import assert from 'node:assert/strict';
import {setTimeout as delay} from 'node:timers/promises';
import {launchFleetFixture} from './fleet-fixture.mjs';

test('a studio broker creates one background editor and hands the same tab to the next request', {timeout:30000}, async () => {
  const f = await launchFleetFixture({count:1,studio:true});
  try {
    const documentId = 'studio_fixture_new';
    const url = 'https://docs.google.com/videos/d/' + documentId + '/edit';
    await f.context.route(url, route => route.fulfill({contentType:'text/html', body:'<title>New episode</title>'}));
    let starts = 0;
    await f.context.route('https://vids.new/**', route => {
      starts++;
      return route.fulfill({contentType:'text/html', body:'<script>location.replace('+JSON.stringify(url)+')</script>'});
    });
    await f.worker.evaluate(() => fixtureStudio.settings(true));
    const port = (await f.drain()).find(x => x.messages.some(m => m.type === 'studio_hello'));
    assert.ok(port);
    async function action(requestId, args) {
      await f.deliver(port.id,{type:'studio_request',requestId,...args});
      for (let i=0;i<110;i++) {
        const row=(await f.drain()).find(x=>x.id===port.id);
        const reply=row?.messages.find(m=>m.type==='studio_result' && m.requestId===requestId);
        if(reply) { assert.equal(reply.ok,true,JSON.stringify(reply.error)); return reply.result; }
        await delay(50);
      }
      assert.fail('No response from the studio test port');
    }
    const fresh = await action('create_001',{action:'create'});
    assert.equal(fresh.documentId,documentId);
    assert.deepEqual(await action('create_001',{action:'create'}),fresh);
    assert.deepEqual(await action('new_chat_001',{action:'open',documentId}),fresh);
    assert.deepEqual(await action('old_show_001',{action:'open',documentId:f.sessions[0].documentId}),
      {documentId:f.sessions[0].documentId,sessionId:f.sessions[0].sessionId});
    assert.equal(starts,1);
    assert.deepEqual(await f.activeTabs(),f.activeBefore);
  } finally { await f.close(); }
});
