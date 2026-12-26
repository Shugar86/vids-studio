# Parallel work · 0.5

[Русский](../ru/parallel.md) · [Architecture](architecture.md) · [Testing](testing.md)

Several Codex and Claude chats can work in their own explicitly attached videos. Each tab has a driver, native process, local transport address and command queue. Attaching another video preserves existing connections. One document ID has one owner, including across the two profiles.

```mermaid
flowchart LR
    C[Codex / Claude chats] --> M[Independent MCP clients]
    M --> B[Task-to-document binding]
    B --> N[Native host per session]
    N --> T[Driver for its tab]
    N <--> R[(Shared registry and limits)]
    R --> P[Local monitor]
    M --> E[Separate export runners]
    E --> V[Shared MP4 verification queue]
```

## Studio mode

Studio is optional. For manual pairing, skip this section. To let a chat open a specific video without a pairing code, run the following in the installation directory. Replace `DOCUMENT_ID` with the ID after `/videos/d/` in its URL. For Claude Code, use `--profile claude`. On Windows use `.\.venv\Scripts\python.exe` instead of `python3`.

```sh
python3 native/studio.py enable --profile codex --document DOCUMENT_ID
```

Turn on Studio in the extension and grant the optional site-wide `https://docs.google.com/*` permission. The local service checks the enrolled IDs for this profile. Add `--allow-create` to the command **only if you also want new episodes**. Each `enable` sets the creation policy for the whole profile. Newly created episodes join the list.

Switch Studio off in the popup to stop new assignments. Use `python3 native/studio.py disable --profile codex` to disable the local policy. This preserves the enrolled IDs for later use.

Use `vids_studio_open(documentId, requestId)` for an enrolled video, or `vids_studio_create(requestId)` for a new episode. Save a fresh request UUID before each intended operation. Poll with that same UUID until the receipt is ready. Pass its document and session to `vids_studio_claim` with the task’s own binding credentials and intent UUID. Use normal acquire/observe/edit/release tools afterward. To hand off, the first client settles its work and releases control. The second claims the same document with its own credentials; an active control lease or a manual binding remains protected. After an interrupted creation, recover its receipt before starting another episode.

## Connect 5–10 videos

1. Update **all three layers** of the selected profile from one build: MCP, native host and extension. For two clients, build both profiles from the same canonical source. Reload the extension card during a suitable pause; reconnecting alone does not load new JavaScript. Do not interrupt another task's unsettled command.
2. Open the intended document and attach it through the popup. Repeat for other documents. The extension does not automatically select or attach unrelated tabs.
3. Give each chat the link to **its** video and that attachment's popup pairing code. The agent establishes a private binding and obtains its control token. Describe the desired result and authorized media in the task.
4. Run `bun run monitor` from either profile and open its printed local URL, including the private fragment. One panel covers both profiles.
5. Start with five tasks and watch actual capacity, memory and recovery. Ten attachments do not require the computer to perform ten captures or decodes simultaneously.

The panel listens only on loopback, validates Host/Origin and protects requests with a private capability. Do not publish its URL. It does not collect screenshots or take tab control. Opening it does not require switching the working Chrome window.

## Adaptive capacity

The person sets an upper bound; the shared governor determines current admission from measurements. Capture, upload/export and ordinary commands have separate limits within the overall budget. An unknown outcome retains its slot until confirmed settlement or fencing. This can reduce available concurrency; releasing it on a timer would invent free capacity.

One slot is reserved for ordinary browser commands: captures and uploads/exports together may occupy at most the current limit minus one. At a limit of one, new heavy work waits. If resource pressure lowers the limit below already occupied capacity, new commands wait too; the governor neither erases unresolved work nor exceeds the budget to invent a reserve. Status and diagnostics remain available.

Linux measures CPU, available memory and memory pressure: admission starts at two commands, ramps up gradually with headroom and decreases quickly under pressure. Unsupported Windows/macOS counters remain unknown; admission currently falls back to two browser commands and one local decode. The governor does not close existing tabs or stop other chats, so it cannot guarantee prevention of every OOM or shared GPU-process failure.

Local MP4 verification uses a separate, conservatively bounded queue covering copying, ffprobe and FFmpeg. A slot is released after the actual child process exits. A crash leaves an unsettled marker; neither its age nor a PID authorizes automatic deletion.

Global or per-video pause prevents new input, captures, uploads and export triggers; accessibility observations, status/diagnostics and existing download checks remain available. It does not cancel already-dispatched input or Google generation. A recent heartbeat does not establish completion of an external effect.

## Limits and acceptance

- Tasks, active model processes, attachments and concurrent commands are different counts. The panel does not substitute one for another.
- Sessions are logically isolated. Tabs in one Chrome share browser/GPU processes and memory. Separate browser processes with separate user-data directories reduce the impact of a browser crash; multiple profiles inside one browser do not provide that boundary. All still share machine RAM/GPU and Google quota.
- Google authentication and limits are shared by the account. An upper operation limit of fifty is configurable, but does not promise fifty heavy concurrent edits on any computer. The limit governs admitted commands, not the number of attached chats.
- Codex or Claude must continue their own task; the panel does not make an idle chat work. A separate export runner continues an existing export but does not write and edit the next video independently.
- The person's input in other apps is not used. Editing the same document manually requires a handoff.
- Keep the task's private `bindingToken` until its binding is released. Reconnecting or waiting for a TTL cannot recover a lost token; there is no automatic reassignment or force takeover.

Normal CI checks ten actual Chrome targets, ten MCP processes and ten native hosts on local pages, including a stalled screenshot and targeted detach. This is not acceptance against Google's live Vids UI.

An additional opt-in run uses actual Codex models and existing authentication, consuming account usage:

```sh
node scripts/parallel_smoke.mjs --run-agents --count 5 --report /absolute/private/acceptance.json
```

Choose 10 for a larger run. Temporary browser and working directories are created; live user browsers and documents are not used. The report distinguishes actual model processes from local fixture scope. It does not prove live generation, video quality or Google quota.

## Monitor preview

Synthetic examples, not live user videos.

![Vids Studio monitor](../assets/monitor/monitor-desktop-ru.png)
