---
title: "How fcode Plugin Packs Work and Stay Off Until Enabled"
description: "How an fcode vertical pack is built: manifest fields, modes, panels and MCP bridges, with fsecurity, fmath and freverse as examples."
date: 2026-12-30T08:26:43+03:00
slug: "fcode-plugins"
postType: guide
tags: ["open-source", "tooling", "rust", "ai-agents"]
categories: ["Open Source"]
coverAlt: "A plugin manifest moving from off to enabled and activating slash modes and panels in fcode"
draft: false
---

An fcode plugin is a folder with one `fcode-plugin.toml` manifest. A vertical pack adds domain modes, declarative panels and an MCP bridge without changing fcode core. After install it stays off until you run `fcode plugins enable <name>`.

This guide walks through the official template, the manifest sections that matter, three reference packs and the activation step. It is based on the public docs for fcode v1.0.10, read on 2026-12-30, and a scratch test where a minimal user plugin stayed off until enabled.

## Start from vertical-template

The template gives you a working Rust workspace instead of an empty folder. Run the hydration script with a slug, a playful wordmark and an accent colour:

```bash
python3 scripts/init-vertical.py \
  --slug acme \
  --playful 'f*ckacme' \
  --accent '#84CC16' \
  --display-name acme \
  --tagline 'Acme vertical pack for fcode'
```

The script copies the tree, renames `vertical-core` and `vertical-mcp` and the `vertical_*` identifiers, rewrites `plugin/fcode-plugin.toml`, derives readable ink colours and removes itself. The result has a core crate, an rmcp stdio MCP server with a SHA-256 schema lock, five panel payloads, docs, CI and hygiene scripts. The template's two MCP tools are `panel_snapshot` and `vertical_info`.

## What goes into fcode-plugin.toml

The manifest is small, but the host checks it strictly. Top-level keys name the plugin, version, description and capabilities. Every capability comes from a fixed list: `process`, `files`, `network`, `tools.register`, `commands.register`, `middleware.tool`, `ui.settings`, `ui.panels`, `vertical.mode`, `automation.trigger` and `mcp.bridge`. Each feature needs its gate. A `[vertical]` table needs `ui.panels`, `[[modes]]` needs `vertical.mode`, MCP-sourced panels need `mcp.bridge`, and a panel with `source_command` needs `process`. A manifest that fails validation is reported with its path and reason; it is never skipped silently.

## Modes, panels and tools

`[vertical]` holds the id, display name, optional playful name and tagline, `#RRGGBB` accent colours, default mode and an optional system prompt file. `[[modes]]` adds slash commands such as `/sec-audit`, with a permission profile of `ask`, `plan`, `auto-edit` or `swarm-auto` and a prompt fragment. Any capability a mode requires must appear in the top-level list. `[[ui_panels]]` defines read-only panels in four slots: `sidebar`, `inspector`, `topbar_badge` and `workbench_tab`. Kinds are `status_ledger`, `key_value`, `table`, `log_stream` and `action_bar`. A regular panel has one source, a declared command or a zero-argument MCP tool; an `action_bar` can declare buttons instead. The host escapes values and never runs plugin HTML, CSS or JavaScript. The payload is JSON with `schema_version = 1` and a 256 KiB cap.

## Three reference packs

Three production packs use the same contract. [fsecurity](https://github.com/ftooling/fsecurity) guards network checks with a scope file; `/sec-audit` is the default plan mode, while `/hack` and `/bounty` start in ask mode. Its four panels cover scope status, findings, attack surface and report actions. [fmath](https://github.com/ftooling/fmath) adds `/math` and `/prove` for exact arithmetic and Lean 4 proof checks, with four panels for proof status, goals, claims and QED actions. It exposes 11 locked MCP tools. [freverse](https://github.com/ftooling/freverse) adds `/reverse` and `/decompile` for static ELF, PE and Mach-O analysis. Its four panels show binary status, section entropy, findings and actions. It has 10 MCP tools and never executes an analyzed file.

## Plugins are off until enabled

Putting a folder under `~/.config/fcode/plugins/<name>/` only discovers it. A user plugin that has not been enabled is listed as `off` and never runs. Enable it explicitly:

```bash
fcode plugins list
fcode plugins enable <name>
```

A scratch test with a tiny user plugin showed the same flow: `list` showed `off`, `enable demo` printed `enabled demo`, and the file `~/.config/fcode/plugins-enabled.json` then held `{"enabled": ["demo"]}`. Workspace plugins are different. A folder under `<workspace>/.fcode/plugins/` is listed but not started yet, and `enable` refuses it with that reason. Remote installs need an HTTPS Git URL and a full 40-character commit SHA. Restart a running daemon after install so it notices the new pack.

## Activating the pack in a session

Install and enable are only discovery steps. In the TUI, attach to a session with `fcode attach <SESSION_ID>` and run `/vertical <id>` or the mode slash command. In the Desktop app, type the same command in the composer; the inspector shows the panels. The HTTP API uses `POST /api/v1/sessions/{id}/vertical` with a JSON body. Activation injects the validated prompt fragment, applies the mode's permission profile and attaches the declared MCP bridges. The session's own runtime mode stays an upper permission ceiling.

## Boundaries before you install

Vertical activation starts stdio MCP bridges with the daemon user's filesystem permissions. A cleared environment, the session workspace as working directory and process-group teardown do not confine file access. Only install and activate bridges from reviewed commits you trust. The same care applies to `fcode plugins install`, which demands an HTTPS Git URL and a full commit SHA rather than a moving branch.

## Keep a new pack fail-closed

A new pack should fail closed when an input points outside the session workspace, keep its panel payloads inside the contract and put backend binaries on `PATH`. Start with the [fcode extensions guide](https://ftooling.dev/fcode/extensions), the [five-minute pack guide](https://github.com/ftooling/fcode/blob/main/docs/VERTICAL_PACK_QUICKSTART.md) and the [vertical-template](https://github.com/ftooling/vertical-template). If you build MCP servers first, my notes on [CLI-Anything](/en/posts/cli-anything-browser-automation-contribution/) and [MCP open-source contributions](/en/posts/mcp-ai-open-source-contributions/) show the other side of the bridge.

![Five steps: a manifest folder is discovered off, enabled, activated in a session, then fills bounded JSON panels](img/plugin-lifecycle.webp "A pack moves from manifest to session panels only after enable")
