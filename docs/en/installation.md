# Installation and updates

[English](installation.md) · [Русский](../ru/installation.md) · [Home](../../README.md)

Use a separate permanent installation directory for each client. The repository is the common source; profile builds add the right extension identity, MCP name and skill entry point. A build never activates Chrome or edits client configuration.

## Requirements

| Dependency | Requirement |
| --- | --- |
| OS | Linux, macOS or native Windows; [platform instructions](platforms.md) |
| Node.js | 22.13.0+ for built-in `node:sqlite`; Node 24 is the primary recorded test runtime |
| Python | 3.11+ |
| Bun | Install dependencies from `bun.lock` with `--frozen-lockfile` |
| Browser | Google Chrome 118+; Chrome 148 was used for recorded browser tests |
| Client | Codex or Claude Code; Claude Desktop configuration is not installed by this script |
| Google account | Access to Google Vids; AI feature availability depends on the account |
| Media tools | FFmpeg and ffprobe for export jobs and media inspection |

The declared minimum Node/Chrome versions are not a claim that every combination has been tested. The connector needs no model API key, Google OAuth client, cookie export or public service. Your AI client and Google Vids retain their own sign-in and service requirements.

For **Windows**, use the [PowerShell installation](platforms.md#windows--powershell), including the Windows-only Python dependency. Shell examples below target Linux/macOS; use the selected Windows Python executable for the same scripts.

## Build from source

```sh
git clone https://github.com/Shugar86/vids-studio.git
cd vids-studio
```

Preview and build Codex:

```sh
python3 scripts/build_profiles.py --profile codex --target ../vids-studio-codex
python3 scripts/build_profiles.py --profile codex --target ../vids-studio-codex --write
```

Preview and build Claude Code from the same source:

```sh
python3 scripts/build_profiles.py --profile claude --target ../vids-studio-claude
python3 scripts/build_profiles.py --profile claude --target ../vids-studio-claude --write
```

Targets may be new directories. An existing target must be a matching Vids Studio profile. The builder stops on another profile, a different extension key, symlinks in managed paths or a concurrent file change. It does not delete unrelated target files. Do not point it at an unrelated directory.

Run the following inside **each profile you will use**; choose its profile name:

```sh
bun install --frozen-lockfile
python3 scripts/setup.py --profile codex
python3 scripts/setup.py --profile codex --install
```

For the Claude directory, replace `codex` with `claude`. Setup selects `node` from PATH; use `--node /absolute/path/to/node` to pin a different executable. The first invocation prints a plan. The second validates all destinations, registers the host, adds the client entry and installs the skill (a managed copy on Windows, a symlink on Linux/macOS). It does not start a model, browser or tab.

## Install from a release archive

If profile archives are available on the [Releases page](https://github.com/Shugar86/vids-studio/releases), choose `vids-studio-<version>-codex.zip` or `vids-studio-<version>-claude.zip`. Verify it against the accompanying `SHA256SUMS`, then extract into a permanent directory. Dependencies are intentionally excluded: run `bun install --frozen-lockfile`, then the dry-run and install commands above inside the extracted profile.

A `source` archive is for development and materializing profiles; it is not a substitute for selecting the correct client. A checksum detects a changed download, but is not a separate cryptographic author signature.

## Load and connect the extension

1. In the Chrome profile you use for Vids, open `chrome://extensions` and enable **Developer mode**.
2. Choose **Load unpacked** and select the installation's `extension` directory.
3. Open the intended `https://docs.google.com/videos/d/...` document.
4. Open **Vids Studio** for Codex or **Vids Studio · Claude** for Claude Code, then use its connect button.
5. Refresh that client's MCP connection or start a new client session that reads the updated configuration.
6. Ask for `vids_diagnostics` and `vids_status`. Confirm matching MCP/host/extension build metadata, `compatibility.ready: true`, `attached: true`, and the right document.

Chrome's `debugger` permission is broad. The implementation restricts itself to the explicitly attached Vids document and revalidates it before input. Read the [permission and data model](architecture.md) before using it with sensitive content. Do not open DevTools on the controlled tab: Chrome can detach the extension's debugger.

## What setup changes

| Profile | Client configuration | Skill link | Native host name |
| --- | --- | --- | --- |
| Codex | `$CODEX_HOME/config.toml` or `~/.codex/config.toml` | `skills/google-vids` within the Codex directory | `com.vids_studio.bridge` |
| Claude Code | `~/.claude.json` | `~/.claude/skills/vids-director` | `com.vids_studio.claude_bridge` |

Native host manifests use the [platform-specific Chrome location](platforms.md). Windows also registers the manifest in HKCU; macOS uses an explicit Python launcher. For explicit nondefault locations, use `--codex-dir`, `--claude-dir`, `--claude-config` or `--chrome-dir`; `--chrome-dir` is the Chrome user-data root containing `NativeMessagingHosts`, not a `Default` tab-profile directory.

Setup preserves unrelated settings and refuses conflicting registrations. It does not silently move an existing installation. Keep the installation path stable. If you are migrating a previously registered path, inspect and reconcile those registrations deliberately before installing the new location.

## Update both profiles

**Upgrading from 0.4.0, including a ZIP installation**

1. Finish exports and other active work. Ask each owning chat to release control (`vids_release_control`). To hand a manually paired document to a different task or Studio, also release its assignment (`vids_release_binding`) in the original chat. To continue the same task, keep its private binding credentials and use `vids_resume_binding` with the new pairing code after a confirmed disconnect.
2. Back up the installation privately. Keep its exact path, including any old version in the directory name. Preserve `.runtime` and any Windows `.venv`. Setup refuses a second registration at a different path.
3. Verify and extract `vids-studio-0.5.0-source.zip` from [the release](https://github.com/Shugar86/vids-studio/releases/tag/v0.5.0) into a separate directory, or use a clean checkout of the tag. From that source, run only the lines for your installed profiles. Replace each example target with the actual installation path. On Windows use `py -3` in place of `python3` for the build.

```sh
python3 scripts/build_profiles.py --profile codex --target ../vids-studio-codex --write
python3 scripts/build_profiles.py --profile claude --target ../vids-studio-claude --write
python3 scripts/build_profiles.py --profile codex --target ../vids-studio-codex --check
python3 scripts/build_profiles.py --profile claude --target ../vids-studio-claude --check
```

Inside each target, run `bun install --frozen-lockfile`. Preview `scripts/setup.py --profile codex` or `scripts/setup.py --profile claude` with the same Python, Node and configuration paths as before. Apply the reviewed plan with `--install`. On Windows use `.\.venv\Scripts\python.exe` for setup to refresh the managed skill copy. See [platform instructions](platforms.md). A nonzero `--check` result means you should resolve the reported differences before activation.

**Activate the files:** click **↻ on each extension's card** in `chrome://extensions`, reconnect its intended Vids tab, and refresh the corresponding MCP client. The page-wide **Update** button is not the reload control for an unpacked extension. Disconnect/reconnect alone does not reload changed extension files. A host or MCP process can also keep old code loaded.

Run `vids_diagnostics` and `vids_status` again. Verify version 0.5.0, matching build IDs, `compatibility.ready: true` and the intended document. Use fresh session, control and snapshot values. Both clients must use the same release. Studio stays optional. [Enable it separately](parallel.md#studio-mode).

## Roll back local configuration

When setup changes files, it prints `rollbackRecord`. The private record in `.runtime/install-backups/` contains exact previous configuration bytes and can include private values. Do not publish it.

```sh
python3 scripts/setup.py --rollback /absolute/path/to/rollback-record.json
python3 scripts/setup.py --rollback /absolute/path/to/rollback-record.json --install
```

The first command previews; the second restores managed file bytes and the skill installation. Linux/macOS restore recorded modes and symlinks. Windows restores the managed skill copy and HKCU registration, with private current-user ACLs rather than arbitrary previous ACLs. Rollback refuses to overwrite subsequent user edits. It does not revert source code or activate an older runtime. For an exact code rollback, restore the backed-up installation at its original path and repeat the reload and reconnect steps. Rebuilding an older release can leave newer files behind.
