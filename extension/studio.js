import {PROFILE} from './profile.js';
import {fail, parseVidsUrl, safeError} from './helpers.js';

const enabledKey = 'vidsStudioAutomaticConnections';
const origin = {origins: ['https://docs.google.com/*']};
const documentPattern = /^[A-Za-z0-9_-]{1,256}$/;
const requestPattern = /^[A-Za-z0-9_-]{8,128}$/;
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

/** The broker checks the operator's enrollment before issuing any open request. */
export function createStudioConnection(chromeApi, fleet) {
  let port = null;
  let retry = null;
  let queue = Promise.resolve();
  let ready = false;
  let connecting = null;
  let generation = 0;
  const storage = chromeApi.storage.local;

  async function editor(tabId, expected, check) {
    const deadline = Date.now() + 45000;
    while (Date.now() < deadline) {
      check();
      const tab = await chromeApi.tabs.get(tabId);
      const location = parseVidsUrl(tab.url);
      if (location && expected && location.documentId !== expected)
        fail('DOCUMENT_CHANGED', 'The studio tab changed documents during navigation.');
      if (location && tab.status === 'complete') return tab;
      await sleep(200);
    }
    fail('STUDIO_NAVIGATION_TIMEOUT', 'The editor did not finish opening. Check sign-in and access in the studio tab.');
  }

  async function openEditor(documentId, check) {
    const {sessions} = await fleet.status();
    const matches = sessions.filter(s => s.documentId === documentId);
    if (matches.length > 1) fail('AMBIGUOUS_ATTACHMENT', 'Multiple sessions are attached to this document.');
    if (matches.length) return {documentId, sessionId: matches[0].sessionId};
    const documentUrl = 'https://docs.google.com/videos/d/' + documentId;
    const existing = (await chromeApi.tabs.query({url: documentUrl + '/*'}))
      .filter(t => parseVidsUrl(t.url)?.documentId === documentId && !t.incognito);
    if (existing.length > 1) fail('AMBIGUOUS_ATTACHMENT', 'Several tabs contain this editor. Connect the intended tab once.');
    check();
    const tab = existing[0] || await chromeApi.tabs.create({url: documentUrl + '/edit', active: false});
    return attach(await editor(tab.id, documentId, check), check);
  }

  async function attach(tab, check) {
    check();
    const documentId = parseVidsUrl(tab.url)?.documentId;
    const {status} = await fleet.attach(tab);
    const session = status.sessions.find(s => s.tabId === tab.id && s.documentId === documentId);
    if (!session) fail('DOCUMENT_CHANGED', 'The requested editor changed while attaching.');
    return {documentId, sessionId: session.sessionId};
  }

  async function handle(request, check) {
    if (request.action === 'open' && documentPattern.test(request.documentId || '') &&
        typeof request.documentId === 'string') return openEditor(request.documentId, check);
    if (request.action !== 'create' || request.documentId !== undefined)
      fail('INVALID_ARGUMENT', 'Expected an exact document ID for open, or create without a URL.');
    const key = 'studioCreate:' + request.requestId;
    const receipt = (await storage.get(key))[key];
    if (receipt) {
      if (receipt.documentId) return openEditor(receipt.documentId, check);
      throw Object.assign(new Error('This creation already started. Inspect its tab before trying a different intent.'),
        {code: 'STUDIO_CREATE_UNCERTAIN', outcome: 'unknown'});
    }
    await storage.set({[key]: {startedAt: Date.now()}});
    check();
    try {
      const tab = await chromeApi.tabs.create({url: 'https://vids.new/', active: false});
      await storage.set({[key]: {tabId: tab.id}});
      const loaded = await editor(tab.id, null, check);
      const documentId = parseVidsUrl(loaded.url).documentId;
      await storage.set({[key]: {documentId}});
      return await attach(loaded, check);
    } catch (error) {
      // From the first tabs.create call onward Google may already have created a document.
      throw Object.assign(new Error('Inspect the studio tab before retrying. ' + safeError(error).message),
        {code: 'STUDIO_CREATE_UNCERTAIN', outcome: 'unknown'});
    }
  }

  function bind(current, browserInstanceId) {
    port = current;
    function check() {
      if (port !== current) fail('STUDIO_DISCONNECTED', 'The studio connection has ended.');
    }
    current.onMessage.addListener(request => {
      if (request?.type === 'studio_ready') { ready = true; return; }
      if (request?.type !== 'studio_request' || typeof request.requestId !== 'string' ||
          !requestPattern.test(request.requestId)) return;
      queue = queue.then(async () => {
        check();
        let reply;
        try {
          const result = await handle(request, check);
          reply = {ok: true, result};
        } catch (error) {
          reply = {ok: false, error: {...safeError(error), outcome: error.outcome || 'not_performed'}};
        }
        check();
        current.postMessage({v: 2, type: 'studio_result', requestId: request.requestId, ...reply});
      }).catch(() => { /* Native retains the uncertain intent after a disconnect. */ });
    });
    current.onDisconnect.addListener(() => {
      void chromeApi.runtime.lastError;
      if (port !== current) return;
      port = null;
      ready = false;
      retry = setTimeout(() => void start().catch(() => {}), 2000);
    });
    current.postMessage({v: 2, type: 'studio_hello', browserInstanceId,
      runtime: {extension: {profileId: PROFILE.id, version: PROFILE.version, buildId: PROFILE.buildId, protocol: PROFILE.extensionProtocol}}});
  }

  async function startNow(epoch) {
    const enabled = (await storage.get(enabledKey))[enabledKey] === true;
    if (!enabled || !(await chromeApi.permissions.contains(origin))) return;
    const {browserInstanceId} = await fleet.status();
    if (epoch !== generation || port) return;
    bind(chromeApi.runtime.connectNative(PROFILE.nativeHostName), browserInstanceId);
  }

  function start() {
    if (!connecting) connecting = startNow(generation).finally(() => { connecting = null; });
    return connecting;
  }

  async function settings(enabled) {
    if (enabled !== undefined) {
      if (enabled && !(await chromeApi.permissions.contains(origin)))
        fail('PERMISSION_REQUIRED', 'Grant the Google Docs site permission to enable automatic studio connections.');
      if (!enabled) {
        ++generation;
        clearTimeout(retry);
        const prior = port;
        port = null;
        ready = false;
        prior?.disconnect();
      }
      await storage.set({[enabledKey]: enabled});
      if (enabled) await start();
    }
    return {studioEnabled: (await storage.get(enabledKey))[enabledKey] === true, studioConnected: ready};
  }
  chromeApi.permissions.onRemoved?.addListener(change => {
    if (change.origins?.includes(origin.origins[0])) void settings(false).catch(() => {});
  });
  return {start, settings};
}
