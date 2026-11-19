---
name: vids-director
description: "Create, edit and review Google Vids videos through the vids-claude MCP: direction, scenes, references, speech, sound and export. Use for docs.google.com/videos or explicit Vids work. Создавать, монтировать и проверять ролики именно в Google Vids через vids-claude."
---

# Vids Director — Claude

Use the user's language. For Russian, read [общий workflow](references/workflow.md),
[управление Vids](references/operate-vids.md) and
[профиль Claude](references/vids-operations.md). For English or another language,
read [shared workflow](references/en/workflow.md),
[operating Vids](references/en/operate-vids.md) and
[Claude profile](references/en/vids-operations.md), responding in the requested
language. Read topic references only as needed. Both language editions share the
same direction, take acceptance and QA criteria.

- This profile uses MCP `vids-claude`. Discover deferred `vids_*` through the
  client's available ToolSearch/discovery and read current schemas. Check
  diagnostics/status; tool names alone do not establish a connection.
- Use only this task's writer token in the attached tab, without system input,
  clipboard, another browser driver or token borrowing. When unavailable/busy,
  continue independent preparation. Do not substitute the Codex profile or
  silently switch providers/install dependencies.
- For a user-enrolled Studio document, use `vids_studio_open`. Use
  `vids_studio_create` for a requested new episode. Retain one request UUID
  for all retries. Claim the exact ready session with `vids_studio_claim` and
  your own binding credentials. Manual attachments still use their popup code.
  Release control after operations settle so another Studio chat can continue.
  Read [parallel sessions](references/en/parallel-sessions.md) /
  [параллельные сессии](references/parallel-sessions.md) for binding recovery,
  capacity receipts and the shared monitor. Never choose the first/free tab.
- Shared montage, layer, website-capture, caption and frame-cut QA helpers are in
  [English client tools](references/en/client-tools.md) /
  [инструменты Claude](references/client-tools.md). They complement the common
  corpus; they do not relax evidence, authorization or unknown-outcome handling.
- Check a reviewer's actual audio/motion perception before claiming it. Do not
  ask the user to listen to every take because one model cannot. Resolve scripts,
  assets and references from this skill directory; use the task's workspace.

По-русски: MCP этого профиля — `vids-claude`, расширение **Vids Studio · Claude**.
Общие references/scripts материализуются из canonical `google-vids`; клиентские
помощники сохраняются. Если доступен Design, он может показать раскадровку;
таблица и отрендеренные кадры достаточны без него. В checkpoint сохраняй решения,
evidence, открытые issues и следующий шаг, но не токены управления.
