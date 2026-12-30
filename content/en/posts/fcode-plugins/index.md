---
title: "Adding Tools to fcode with One Folder and One File"
description: "An fcode plugin is one folder with fcode-plugin.toml. Since v1.1.0, installed user plugins stay off until you run enable."
date: 2026-12-30T08:26:43+03:00
slug: "fcode-plugins"
postType: guide
tags: ["open-source", "tooling", "rust", "ai-agents"]
categories: ["Open Source"]
coverAlt: "A plugin manifest moving from off to enabled and activating slash modes and panels in fcode"
draft: false
---

You do not need to change fcode's code to add a new skill. A folder and one file are enough.

That file is `fcode-plugin.toml`. It holds the name, permissions, modes and panels. You add commands and panels without touching fcode core. This is a vertical pack.

This guide is for fcode v1.1.0. I checked the commands and outputs against the CLI code and the official docs.

## Start with one folder

Create a folder and put `fcode-plugin.toml` inside it. For a ready start, use [vertical-template](https://github.com/ftooling/vertical-template). Its `init-vertical.py` script rewrites names and colors.

The template gives you a working Rust workspace and sample panels. It also includes an MCP server with a schema lock. The first tools are `panel_snapshot` and `vertical_info`.

## What the manifest says

The host checks the file strictly before loading it. The top lines carry the name, version, description and permission list. Permissions come from a fixed list. `process`, `files`, `network`, `ui.panels`, `vertical.mode` and `mcp.bridge` are a few of them.

Each feature needs its own permission. Adding a panel needs `ui.panels`. Adding a mode needs `vertical.mode`. A broken manifest is not skipped quietly. It is reported with its path and reason. The file is capped at 256 KiB. To check a pack before loading, run `fcode plugins inspect <id>`. It prints the granted permissions and modes.

`[[modes]]` adds commands such as `/sec-audit`. Each mode picks a profile: `ask`, `plan`, `auto-edit` or `swarm-auto`. `[vertical]` carries the id, accent color and default mode.

## Panels show data, not code

The `[[ui_panels]]` section puts a panel in one of four slots. The slots are `sidebar`, `inspector`, `topbar_badge` and `workbench_tab`. Kinds include `status_ledger`, `key_value`, `table`, `log_stream` and `action_bar`. Panel data comes from a declared command or a zero-argument MCP tool.

The data is JSON with `schema_version = 1` and a 256 KiB limit. The host escapes values. It never runs plugin HTML, CSS or JavaScript.

## Three real packs

[fsecurity](https://github.com/ftooling/fsecurity) limits network checks with a scope file. `/sec-audit` is the default mode, and `/hack` and `/bounty` ask for approval. Its four panels show scope status, findings, surface and reports.

[fmath](https://github.com/ftooling/fmath) adds `/math` and `/prove` for exact math and Lean 4 proofs. It ships 11 locked MCP tools. [freverse](https://github.com/ftooling/freverse) adds `/reverse` and `/decompile` for file analysis. It never runs the file it looks at.

## Off until you enable it (since v1.1.0)

An installed plugin does not start by itself. Since v1.1.0, a user plugin stays off until you run `fcode plugins enable <id>`. `fcode plugins list` shows `off` and prints that command.

```console
$ fcode plugins list
demo  user  off  0.1.0  A tiny demo plugin
off  a user plugin listed as off never runs until `fcode plugins enable <name>`
$ fcode plugins enable demo
enabled demo
```

The enabled state lives in `~/.config/fcode/plugins-enabled.json`. Run `fcode plugins disable <id>` to turn it off again. Workspace plugins are different. A folder under `<workspace>/.fcode/plugins/` is listed but not started yet. If you try to enable it, fcode explains why and writes no state.

Remote installs need an HTTPS Git URL and a full 40-character commit SHA. Restart a running daemon after install so it sees the new pack.

## Turn it on in a session

Install and enable are only discovery steps. In the TUI, attach with `fcode attach <SESSION_ID>`. Then run `/vertical <id>` or the mode command. In the desktop app, type the same command in the input box.

Activation adds the checked prompt fragment. It applies the mode's permission profile and attaches the declared MCP bridges. The session's own mode stays as the upper limit.

## Know the boundary before install

MCP bridges run with the daemon user's file permissions. A clean environment and working folder do not block file access. Install only packs from commits you reviewed and trust.

A new pack should fail closed when input leaves the session workspace. Keep panel data inside the contract. Put backend programs on `PATH`. For a start, see the [extensions guide](https://ftooling.dev/fcode/extensions) and the [five-minute pack guide](https://github.com/ftooling/fcode/blob/main/docs/VERTICAL_PACK_QUICKSTART.md). For the MCP side, see my [CLI-Anything note](/en/posts/cli-anything-browser-automation-contribution/) and [MCP contributions](/en/posts/mcp-ai-open-source-contributions/).

![Five steps: a manifest folder is discovered off, enabled, activated in a session, then fills bounded JSON panels](img/plugin-lifecycle.webp "A pack moves to session panels only after enable")
