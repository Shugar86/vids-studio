# Experimental export jobs

[English](jobs.md) · [Русский](../ru/jobs.md) · [Home](../../README.md)

**Status:** implemented and tested with isolated browser fixtures; live Google Vids export acceptance is still pending. Use current tool schemas for exact arguments.

The first recipe is `export_mp4`. It uses the attached Vids document, an explicitly
supplied writer lease, fresh accessibility snapshots, and the observed English
menu `File` → `Download d ►` → `MP4 video (.mp4) d`. It does not guess translated
labels, run user-provided JavaScript, or repeat an uncertain click.

## Preconditions and capability

Node 22.13.0 or later, `ffprobe`, and `ffmpeg` are required. The extension needs
`downloads` permission and the internal `export_trigger`,
`export_download_status`, and `export_preflight` capabilities. Reload the installed extension and
reconnect the client before testing an updated build.

Before `vids_job_start`, generate and securely retain a UUID `jobId`, UUID
`intentId`, and a random 32-byte base64url `jobToken`. Retain these **before sending
start**, so a lost response does not lose access. Supply the observed
`documentId`, `sessionId`, this task's current `controlToken`, and:

```json
{"kind":"export_mp4","automaticDownload":{"confirmed":true,"checkedAt":"<ISO timestamp>","source":"<how automatic saving in this profile was checked>"}}
```

`confirmed` is a user/operator attestation that downloads save automatically
without a system Save As dialog in this profile. It has no default. The timestamp
must be at most 15 minutes old and no more than five seconds in the future; the
driver checks it again immediately before the final click. The recipe never
changes browser download settings or opens/operates a system picker. Without the
attestation it stops before browser work. The caller must not invent it.

Before persisting a new intent or opening any menu, the runner requests fresh
`export_preflight` metadata from the exact attached session using its control
token. This internal read checks the live tab binding and its in-memory export
watch without CDP or waiting behind a screenshot. It can refresh a previously
matched download by ID without listing download history.
It has a three-second native deadline. An active `armed`/`downloading` watch
returns `EXPORT_WATCH_BUSY`; timeout, a missing field, or a mismatched attachment
stops the start without opening menus. Fast local `vids_status`/diagnostics are
not a substitute, and a late reply cannot resume a rejected start.

The final watch-arm guard still runs immediately before the MP4 click. A watch
whose trigger was sent or has an unknown outcome cannot be discarded to make
room for another export. Watch expiry or abandoning a job intent does not cancel
Google rendering, prove that the old export failed, or authorize a replay. Any
new intent still requires the documented reconciliation and its own fresh check.

The caller grants the job use of its supplied writer lease through the browser
steps. The job releases that lease before copying or probing local media. Ordinary
status/download observations refresh native lease activity during the bounded
wait. Another task's capability is never acquired or released.

Identical repeated start arguments with the same `jobId` and `jobToken` return
existing status without browser calls. A changed intent or document is rejected;
a second ID for the same intent is rejected. Job status/result/cancel require the
job capability. Raw job/control capabilities are not stored; only their hashes
are persisted. Keep capabilities out of logs and shared artifacts.

## State and completion evidence

| State | Meaning |
| --- | --- |
| `queued` | Durable intent saved; browser recipe has not begun. |
| `running` | Observing menus, dispatching a guarded step, or verifying a local file. |
| `waiting` | The trigger was sent; bounded download observation is in progress. |
| `succeeded` | A correlated complete download was copied, hashed, probed, and decoded. |
| `failed` | A known failure, including invalid media after browser completion. |
| `cancelled` | Further job work stopped; the `cancellation` field states what happened externally. |
| `needs_reconciliation` | Unknown action, unsupported/ambiguous UI or download evidence, missing watcher/session, or unavailable previous runner. |

Each mutation gets a durable `operationId` before dispatch and an immutable
initial receipt (`performed`, `not_performed`, or `unknown`). Late observations
append evidence; they do not rewrite an unknown receipt. An unknown export click
may still lead to success **only after separate correlated completion and local
verification evidence**. It is never clicked again.

Each menu target is freshly observed with an exact role/name match. Observation
is bounded to seven seconds and 12 attempts per menu. Download observation has
250–4000 ms backoff, at most ten minutes/180 reads. Native errors, unsupported
locales, or ambiguous evidence stop the recipe. Successful envelope receipt alone
is insufficient: native release must explicitly report `released: true`.

`vids_job_result` returns the private copied MP4 path, SHA-256, byte count, actual
duration, dimensions, stream types/codecs, profile, document, session, download ID,
correlation method, optional Page GUID and operation IDs. The source download remains intact. Input is an
owned, nonempty regular MP4 file, opened without following a final symlink, capped
at 2 GiB. Copying detects changes to source size/mtime/inode. The private copy is
then checked by ffprobe and fully decoded by ffmpeg with bounded process time
and a `file,pipe` protocol allowlist that excludes network media references.
Technical verification marks speech text, sound, motion, captions and viewer
clarity `not_checked`; it does not claim audiovisual review.

## Download attribution and verified limits

The watcher starts before the export click, bound to the exact session, tab,
frame and document. Check `provenance.correlation` in the result.

- `frame_and_document` matches the Page GUID and URL to a fresh Chrome download
  using its original or final redirect URL and full document referrer. Both the
  Page event and the browser download must report completion.
- `document_referrer` can match a fresh MP4 download without a Page event.
  Chrome must supply the exact editor referrer, including the document ID.
  This identifies the document but does not prove which frame started the download.

The watcher queries only the matched download ID. The download must complete
with an existing file at an absolute MP4 path, including on Windows. The watcher
keeps URLs in memory and never selects a file by name or recency alone. Missing
or origin-only referrers cannot establish a match. With a matching Page GUID
they trigger `EXPORT_REFERRER_UNVERIFIED`. Without one the watch can time out.
Ambiguous matches, revoked sessions and interrupted downloads require review.
The event buffer holds at most 64 entries for ten seconds. Up to 32 watches
can be retained. Completed watches ignore subsequent exports.

The real isolated Chromium integration test loads the **actual watcher** in a
small MV3 extension, with a disposable profile and locally served HTTP, redirect
and blob fixtures. The fake document explicitly uses `referrer=unsafe-url` to
provide full document referrers. The disposable profile is configured for
automatic saving; no `Page.setDownloadBehavior`/`Browser.setDownloadBehavior`
override is issued. It checks real GUID/download-ID/path correlation without
contacting Google or touching the user's Chrome profile. This proves the browser
mechanism **under those conditions**, not the current Google Vids export response.

**Live Google Vids export acceptance is pending extension reload and an authorized
export smoke test.** Google may use empty/origin-only referrers, a new download
route, another UI language, or different event behavior; those cases stop for
reconciliation. The Page download events are deprecated CDP events, so future
Chrome compatibility also needs validation. The independently observed live
English menu establishes only menu labels; it did not trigger an export.

**Avoid concurrent manual or other-tab downloads from the same document.**
Chrome does not map a Page GUID directly to a download ID. Two downloads can
share the same referrer, and in some cases even the same URL. The watcher
rejects detected conflicts but cannot guarantee unique attribution in that case.

## Cancellation and recovery

`vids_job_cancel({jobId, jobToken})` atomically requests cancellation from the
latest stored state. A queued job releases its supplied lease without clicking.
Once an export has been sent, cancel means stop further steps, not cancel Google
rendering or the browser transfer. The runner continues bounded read-only outcome
observation; an unknown result stays unresolved. Cancellation during local
verification yields `cancelled` with the completed local result/evidence retained
in status, not a silent `succeeded` result.

A restart never resumes or replays work. Ordinary `vids_job_status` is read-only;
a nonlocal unfinished runner is reported as `needs_reconciliation`, because
process identity alone cannot prove it stopped. The job ID and secret capability
retained before start remain usable after a lost response or restart.

Recovery requires a **new native writer token**, different from the hash retained
for the previous runner. First inspect/reconcile the old native outcome, release
that lease, and acquire a fresh writer lease for the exact document. Merely reusing
the previous token is rejected. This native capability change fences a delayed
old socket dispatch; a durable runner epoch separately fences stale DB updates.
The job owner explicitly supplies the fresh token, and recovery consumes/releases
only that token.

* `vids_job_status` may include
  `inspectDownload: {sessionId, controlToken}`. The session must be the original
  watched session, with a fresh writer lease for the same document. It observes
  the surviving watch once. A completed file may be verified after release;
  otherwise new evidence records why the outcome remains unresolved. No UI
  action is repeated. Repeating recovery needs another freshly acquired lease.
* If the watcher is lost or the previous result cannot be established, inspect
  the current document and existing downloads, complete native reconciliation,
  then call `vids_job_cancel` with
  `acknowledgeUnknown: {sessionId, controlToken, evidence}`. A fresh writer lease
  for the exact original document and an explicit description of what was checked
  are required. This abandons the old **intent** and releases its reservation;
  the original unknown receipts remain. It does not claim the external export
  was canceled or failed. Any subsequent export requires a new explicit intent
  and ID, never a replay of the abandoned one.

## Storage and checks

The default store is
`$XDG_STATE_HOME/vids-studio-jobs/<profile>/jobs.sqlite` (or
`~/.local/state/vids-studio-jobs/<profile>/jobs.sqlite`). Construction is lazy:
an unsafe/unavailable store affects only job calls, not diagnostics or control.
Ancestors and database identity/permissions are checked, directories are 0700,
and the database/results are 0600 owned regular files. SQLite transactions and
FULL synchronization protect updates. One unsettled job reserves a document per
profile; the native coordinator additionally arbitrates document control across
profiles. Local verification holds no browser lease.

The store is capped at 500 jobs. Terminal records and their private copies are
pruned after seven days on the next start; unresolved records are never evicted
to bypass a reservation. Retain needed results elsewhere before expiry. Explicit
recovery can settle an unresolved record without inventing an external outcome.

Run `node --test tests/jobs.test.mjs tests/export-watch.test.mjs tests/export-preflight.integration.test.mjs`. Tests include
real small MP4 probe/decode, a real isolated Chromium watcher, fresh fleet/MCP
preflight with a lost native reply and zero menu clicks, reversed download
event order, redirects/blob, foreign/missing referrer, ambiguity/revocation,
unknown receipts, caller-retained lost-response recovery, fresh lease fencing,
atomic cross-process cancellation, cancellation during verification, unsafe
stores/media, bounded waits, and no browser replay.

The owner of a stopped original export may retire its local intent with `vids_job_cancel({jobId, jobToken, acknowledgeFenced: {evidence}})`. It requires a confirmed fence for that document’s original attachment, no outstanding commands, and no later recovery attempt. The external download outcome remains unknown. This operation sends no browser input.
