---
name: google-vids
description: "Create, edit and review videos in Google Vids: direction, scenes, references, speech, sound and export. Use for docs.google.com/videos or an explicit Vids task, not other editors. Создавать, монтировать и проверять ролики именно в Google Vids."
---

# Google Vids — Codex

Use the user's language. For Russian, read [Русский workflow](references/workflow.md)
and [управление Vids](references/operate-vids.md); for English or another language,
read [English workflow](references/en/workflow.md) and
[operating Vids](references/en/operate-vids.md), responding in the requested language.
Read only the topic references needed for this task. Both language editions share
the same creative and evidence requirements.

- This client uses MCP `google-vids`. Discover the current `vids_*` tools and use
  their actual schemas. A tool name alone does not prove a live connection.
- Before editor actions, check diagnostics/status and acquire this task's control.
  Work in the attached tab through Vids MCP, without system input, clipboard,
  another browser driver or another task's token. Continue independent preparation
  if unavailable; do not silently switch services or install tools.
- For a user-enrolled Studio document, use `vids_studio_open`. Use
  `vids_studio_create` for a requested new episode. Retain one request UUID
  for all retries. Claim the exact ready session with `vids_studio_claim` and
  your own binding credentials. Manual attachments still use their popup code.
  Release control after operations settle so another Studio chat can continue.
  Read [parallel sessions](references/en/parallel-sessions.md) /
  [параллельные сессии](references/parallel-sessions.md) for binding recovery,
  capacity receipts and the shared monitor. Never choose the first/free tab.
- Use an available authorized image-generation tool for raster assets. Give an
  independent reviewer the necessary raw material without the author's desired
  verdict, and no tab-control capability. Establish actual audio/motion perception
  before claiming those checks.
- Resolve scripts/references from this skill directory. Shared helpers operate on
  local material and do not install runtimes or models. Keep project history and
  capabilities in the authorized workspace, out of reusable skill files.
- Montage, layer rendering, website capture, subtitle and frame-cut QA helpers are
  shared with Claude: [English tools](references/en/client-tools.md) /
  [инструменты](references/client-tools.md). The optional montage CLI uses this
  profile's MCP with this task's explicit assignment; it grants no extra authority.

По-русски: этот профиль — `google-vids`; общий workflow выбирает справку по режиссуре,
генерации, речи и QA. Управление — только своим токеном через Vids MCP в фоне.
Исходники двух языков поддерживаются в canonical `google-vids` и материализуются
для клиентских профилей одной версией; наличие справки не доказывает доступность
функции в текущем аккаунте.
