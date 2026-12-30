---
title: "Your First fcode Hour, From Install to Undo"
description: "Install fcode with the official script, connect one model, run a small task and undo the edit with /undo. Updated for v1.1.0 commands and output."
date: 2026-12-30T08:26:44+03:00
slug: "fcode-first-hour"
postType: guide
tags: ["open-source", "ai-agents", "tooling", "linux"]
categories: ["Open Source"]
coverAlt: "Five first-hour steps for fcode: install script, doctor check, model connect, one small task and undo"
draft: false
---

Install fcode with one line, connect one model and give it a small task. Then type `/undo`. The file it wrote disappears. That is the whole first hour.

fcode is a local Rust coding-agent harness. One daemon owns the session journal and the agent loop. The terminal, the desktop app and editor integrations connect to that daemon. This guide is for fcode v1.1.0. I checked the commands against the CLI help and the [getting started guide](https://ftooling.dev/fcode/getting-started).

## Install with the official script

On Linux and macOS, run one line:

```bash
curl -fsSL https://raw.githubusercontent.com/ftooling/fcode/main/scripts/install.sh | bash
```

On Windows, open PowerShell and run:

```powershell
irm https://raw.githubusercontent.com/ftooling/fcode/main/scripts/install.ps1 | iex
```

The script checks the download with `SHA256SUMS.txt`. Then it installs `fcode`, `fcode-daemon`, `fcode-tui` and `fcode-mcp`. Type `fcode --version` to see the version.

You can also use npm, Homebrew or Scoop. For a single try, `npx @ftooling/fcode` is enough. Building from source needs Rust 1.90+.

## Check the install

Run this first:

```bash
fcode doctor
```

`doctor` checks the data folder, the daemon and your credentials. Missing helper programs are reported, but they do not stop the check. When all is well you see `doctor: OK`.

The daemon listens on `http://127.0.0.1:8899`. On Linux, data lives in `~/.local/share/fcode` and config in `~/.config/fcode`. The data folder holds the session journal, `mcp.json` and `daemon.log`.

In v1.1.0 every surface uses the same two folders. For a separate scratch setup, set `FCODE_DATA_DIR` and `FCODE_CONFIG_DIR`.

## Connect one model

fcode leaves route choice to you. First see if a local server answers:

```bash
fcode providers local
```

This looks for `ollama`, `lmstudio`, `llamacpp` and `vllm` on loopback. Then pick a provider from the catalog:

```bash
fcode providers search ollama
fcode providers connect ollama
fcode models
```

The catalog holds 330 providers. `providers connect` asks for a key when needed. A local server needs none. In `fcode models`, a ready route has a `●` mark. In the TUI, `/connect` opens the same catalog.

Keys can live in `~/.config/fcode/secrets.env`. Provider records go to `~/.config/fcode/providers.toml`. For a cloud provider, use `--key` or a variable such as `OPENAI_API_KEY`.

A route name looks like `provider/model`. You can pin one with `--model <ROUTE>` or `FCODE_MODEL` instead of taking the first ready route. Ready only means a credential exists, so send one test prompt.

## Give it one small task

Open an empty scratch folder and ask for one file:

```bash
mkdir -p ~/fcode-first-task
cd ~/fcode-first-task
fcode run --runtime-mode auto-accept-edits "Write a short note to NOTES.md."
```

`fcode run` opens a session, sends one prompt and prints the result. It also prints the final reasoning and token usage. Use `--cwd <PATH>` to work in another folder.

The default mode is already `auto-accept-edits`. The flag makes that choice visible. `auto` and `full-access` also allow shell work. `approval-required` needs an interactive prompt and fails under `fcode run`. Start with a task that leaves one clear file. A long first task is harder to check.

## Undo the edit

`/undo` is a TUI command, so attach to the session you just ran:

```bash
fcode sessions
fcode attach <SESSION_ID>
```

Inside the session, type `/undo` and press Enter. It restores the newest edit checkpoint. The file from your task disappears.

Checkpoints are stored per session, turn and tool call. To see the change first, type `/diff`. The desktop app has the same `/undo` command and a diff view. Undo covers checkpointed edits only. It does not clean up side effects left by shell commands, so test in a scratch folder.

## What comes next

The loop is complete: install, check, connect, run one task, undo it. One session is enough for the first hour. Then explore the slash commands and panels.

Use a git branch or an empty folder before you try a real project. Since v1.1.0, an installed user plugin stays off until `fcode plugins enable <id>`. The [extensions guide](https://ftooling.dev/fcode/extensions) covers MCP servers and packs. The [providers page](https://ftooling.dev/fcode/providers) covers routes and wire protocols.

For a Linux runner, see my [self-hosted runner guide](/en/posts/github-actions-self-hosted-runner/). For MCP inside an agent, see my [MCP contributions](/en/posts/mcp-ai-open-source-contributions/).

![Five steps: install with the shell script, run fcode doctor, connect a model, run one small task and undo the edit](img/first-hour-steps.webp "The first hour is install, check, connect, one task and undo")
