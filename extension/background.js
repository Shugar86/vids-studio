import {createFleetDriver} from './fleet.js';
import {createStudioConnection} from './studio.js';
import {safeError} from './helpers.js';

const fleet = createFleetDriver(chrome);
const studio = createStudioConnection(chrome, fleet);
const startStudio = () => void studio.start().catch(() => {});
chrome.runtime.onStartup.addListener(startStudio);
startStudio();

chrome.debugger.onEvent.addListener(fleet.onDebuggerEvent);
chrome.debugger.onDetach.addListener(fleet.onDebuggerDetach);
chrome.tabs.onUpdated.addListener(fleet.onTabUpdated);
chrome.tabs.onRemoved.addListener(fleet.onTabRemoved);

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  // Only our popup can change studio opt-in, reveal a manual pairing code,
  // or disconnect a selected session.
  if (sender.id !== chrome.runtime.id || sender.url !== chrome.runtime.getURL('popup.html')) return false;
  const action = async () => {
    if (['status', 'studio_on', 'studio_off'].includes(message?.type)) {
      const settings = await studio.settings(message.type === 'status' ? undefined : message.type === 'studio_on');
      const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
      return {...await fleet.status(tab?.id), ...settings};
    }
    if (message?.type === 'disconnect') return fleet.detach(message.sessionId);
    if (message?.type === 'pairing') return fleet.pairing(message.sessionId);
    if (message?.type === 'attach') {
      const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
      return fleet.attach(tab);
    }
    throw new Error('Unknown popup action');
  };
  void action().then(result => sendResponse({ok: true, result}), error => sendResponse({ok: false, error: safeError(error)}));
  return true;
});
