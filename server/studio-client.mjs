import {execFile} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {PROFILE} from './runtime.mjs';

const helper = fileURLToPath(new URL('../native/studio.py', import.meta.url));

// The native broker retains a receipt keyed by requestId before opening a tab.
// An interrupted response must be recovered using the same requestId.
export async function studioRequest(action, args) {
  const python = process.env.VIDS_STUDIO_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
  const payload = {profileId: PROFILE.id, action, ...args};
  return new Promise(resolve => {
    const unavailable = () => resolve({ok: false, error: {
      code: 'STUDIO_UNAVAILABLE', outcome: 'unknown',
      message: 'Could not read the studio receipt. Retry with the same requestId.',
    }});
    const child = execFile(python, [helper, 'request'], {
      timeout: 10000, windowsHide: true, maxBuffer: 65536,
    }, (err, stdout) => {
      try {
        const reply = JSON.parse(stdout);
        if (reply.ok === false && reply.error?.code) return resolve(reply);
        if (!err && reply.ok === true && reply.result) return resolve(reply);
        unavailable();
      } catch { unavailable(); }
    });
    child.stdin.on('error', unavailable);
    child.stdin.end(JSON.stringify(payload));
  });
}
