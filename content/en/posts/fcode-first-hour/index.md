---
title: "Your First fcode Hour, From Install to Undo"
description: "Install fcode with the official one-line script, connect one model provider, give it a small task and undo the edit with /undo in the terminal."
date: 2026-12-30T08:26:44+03:00
slug: "fcode-first-hour"
postType: guide
tags: ["open-source", "ai-agents", "tooling", "linux"]
categories: ["Open Source"]
coverAlt: "Five first-hour steps for fcode: install script, doctor check, model connect, one small task and undo"
draft: false
---

Install fcode with one shell line, connect one model and give it a small task. Then type `/undo` and the file it wrote is gone. That is the whole first hour.

fcode is a native Rust coding-agent harness: one daemon owns the session journal and agent loop, and the terminal, desktop app and editor integrations are clients. This walkthrough was tested on 2026-12-30 with fcode 1.0.10 on Linux in a scratch folder, using a local OpenAI-compatible mock server. The install script, `fcode doctor`, provider connection, `fcode run`, `fcode attach` and `/undo` all ran there. Use your real provider in place of the mock.

## Install with the official script

Linux and macOS use the script from the fcode repository:

```bash
curl -fsSL https://raw.githubusercontent.com/ftooling/fcode/main/scripts/install.sh | bash
```

Windows PowerShell takes the other one-liner:

```powershell
irm https://raw.githubusercontent.com/ftooling/fcode/main/scripts/install.ps1 | iex
```

Package managers also work: npm, Homebrew, Scoop on Windows, or `npx @ftooling/fcode` for a test run. The release carries `fcode`, `fcode-daemon`, `fcode-mcp` and `fcode-tui`, plus `SHA256SUMS.txt` for verification. The test install reported `fcode 1.0.10 (commit a0f4aed)`. The [getting started guide](https://ftooling.dev/fcode/getting-started) lists the requirements, including Rust 1.90+ only when you build from source.

## Check the install before you connect

Run `fcode doctor` first. It checks the data folder, daemon, credentials and sibling binaries; missing sibling binaries are reported but do not fail the run. It prints `doctor: OK` only when the data folder is writable, the daemon answers and at least one credential exists. The daemon listens on `http://127.0.0.1:8899`. The data folder holds `fcode.sqlite3`, schedules, `mcp.json` and `daemon.log`; configuration such as `providers.toml` lives in `~/.config/fcode`. On Linux the defaults are `~/.local/share/fcode` and `~/.config/fcode`. `FCODE_DATA_DIR` and `FCODE_CONFIG_DIR` override them if you want a scratch setup like the one used for this test.

## Connect one model

fcode never picks a route behind your back. First see whether a local server is already answering:

```bash
fcode providers local
```

Then search the built-in catalog of 330 providers and connect one:

```bash
fcode providers search ollama
fcode providers connect ollama
fcode models
```

On the test machine a local OpenAI-compatible mock answered on `127.0.0.1:11434`; `providers local` detected it as `ollama`, `providers connect ollama` printed a `test passed` line, and `fcode models` marked the route ready. In the TUI, `/connect` opens the same catalog. Cloud providers take a key with `--key` or an environment variable such as `OPENAI_API_KEY`; for a local server no key is needed. Keys can live in `~/.config/fcode/secrets.env` with mode 600, and the provider record goes to `~/.config/fcode/providers.toml`. Readiness means a credential is present, not that a live request succeeded, so send one test prompt.

## Give it one small task

Open an empty scratch folder and ask for one file. The explicit runtime mode lets the agent edit files without an approval prompt, which suits a throwaway folder:

```bash
mkdir -p ~/fcode-first-task
cd ~/fcode-first-task
fcode run --runtime-mode auto-accept-edits "Please write a short note to NOTES.md."
```

In the test, the daemon called its `write_file` tool and `NOTES.md` appeared in the workspace. `fcode run` created a session, sent one prompt and printed the final reasoning and token usage. The default headless runtime mode is already `auto-accept-edits`; the flag makes the choice visible. Other modes include `auto` and `full-access` for shell work, and `approval-required` is rejected by `fcode run` because it needs an interactive approval surface. Start with the smallest task that leaves one clear file.

## Undo the edit

Undo is a TUI slash command, so attach to the session you just ran:

```bash
fcode sessions
fcode attach <SESSION_ID>
```

Inside the session, type `/undo` and press Enter. It restores the newest checkpointed edit; in the test `NOTES.md` disappeared. The Desktop app has the same `/undo` command in its composer and a diff view for reviewing edits. Checkpoints are stored under the data folder per session, turn and tool call. `/diff` toggles inline diff review in the TUI if you want to see the change before undoing it. If the task only read files, there is no edit checkpoint to restore.

## What to read next

You now have the base loop: install, check, connect, run one task, undo it. Use a git branch or a scratch folder for anything you care about, then add only the extensions you need. The [extensions guide](https://ftooling.dev/fcode/extensions) explains MCP servers, skills and pinned plugins, and the [providers page](https://ftooling.dev/fcode/providers) covers wire dialects and custom routes. If your next step is a Linux runner, my [self-hosted runner guide](/en/posts/github-actions-self-hosted-runner/) pairs well with the terminal workflow, and [my CLI-Anything contribution](/en/posts/cli-anything-browser-automation-contribution/) shows how an MCP backend works inside an agent.

![Five steps: install with the shell script, run fcode doctor, connect a model, run one small task and undo the edit](img/first-hour-steps.webp "The first hour is install, check, connect, one task and undo")
