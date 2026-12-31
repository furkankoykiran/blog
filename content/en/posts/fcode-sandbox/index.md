---
title: "What If Your Coding Agent Picks the Wrong Command?"
description: "A coding agent can run commands on your computer. Here is how fcode keeps you safe even then, what the sandbox cannot do, and one thing to try."
date: 2026-12-30T01:10:00+03:00
slug: "fcode-sandbox"
postType: guide
tags: ["security", "rust", "tooling", "open-source", "devops"]
categories: ["Open Source"]
coverAlt: "A diagram of an agent request passing an allowlist and entering the sandbox on each operating system"
draft: false
---

A coding agent can run commands on your computer. What if it picks the wrong one? In fcode the agent does not make that call. [Your operating system draws the lines](https://ftooling.dev/fcode/security). I build fcode. Here is where one command stops.

## First a name list, then a sandbox

A sandbox is a playpen: the program can only touch places you allowed. fcode checks the command name against a short allowlist. Nothing the agent asks for goes straight to your shell.

The list holds `cargo`, `git`, `gh` and other build tools you know. It also holds `ls`, `cat`, `grep`, `rg`, `wc` and `diff`. You cannot give a full path, or point at a file inside your workspace.

Interpreters like `bash`, `sh` and `python` start out banned, and so do `curl` and `wget`. Opening the list wider is your call: add names in `FCODE_SHELL_ALLOWLIST`, separated by commas.

A destructive pattern stops the command. The child process gets a clean environment and 180 seconds. When time runs out, the process ends.

Every job goes to the journal first, so what was asked stays visible. In `ask` mode the engine asks before running; you can allow once, allow for the session, or deny. A denial means the command never starts.

File tools get a path check too. Paths outside the workspace, broken symlinks and links pointing outside are rejected. Writing happens only after approval.

## The command enters the operating system's sandbox

A command that passes the list goes to a helper. The helper puts it in a sandbox before it starts. Your permission alone is not enough anymore; the operating system holds its own limits.

On Linux, Landlock steps in: Linux's own sandbox rule. Writes go only to the workspace and read-only system roots.

On macOS, Seatbelt steps in: Apple's older sandbox rule. Writes go to the workspace, `.fcode-tmp` and device files. SSH and cloud keys cannot be read. With `allow_network` off, network access closes too.

On Windows, AppContainer steps in: the tight box Windows puts an app in. Write access goes to the workspace and its scoped temp folder. You can switch on the `internetClient` capability if you need it.

If the sandbox cannot be set up or the helper is missing, fcode runs nothing. The command exits with code 126.

![A requested command passes the allowlist and helper; inside the sandbox it runs, without one it stops at 126](img/sandbox-gates.svg "The allowlist, helper and the sandbox on each operating system; setup failure stops at 126.")

AppContainer can still reach its own profile and some shared places. So the write boundary is the workspace and scoped temp folder. Tests check that ordinary user temp folders get denied.

## What if a job is interrupted?

Sometimes a command is cut after it started. Then nothing promises a rollback. The job closes as `indeterminate`, and the journal records the outcome as unknown. The same job never runs again.

A file write may already be finished. The journal records the unknown result so you can check yourself.

`FCODE_DENY_SHELL` is strict too. Running commands stays off unless you write `0`, `false`, `no`, `off` or `allow`. An unclear value is rejected.

## What a sandbox cannot do

A sandbox limits reach, it does not review code. Allowed `cargo`, `pnpm` and `git` commands can run the project's build scripts. Treat a foreign repository as untrusted input.

For hostile code use a virtual machine, or a container. Never try it with your everyday account.

The model list and plugin capabilities are checked separately too. A denied item stops the job. Nothing falls back to a weaker path. These limits live in the v1.0.10 code.

## One thing you can try

Look at your allowlist first. Which build tool do you really use? Take out the ones you never touch.

Then open a foreign repository on a throwaway machine. Watch where its commands can write to see the boundary.

Details are on [the fcode security page](https://ftooling.dev/fcode/security). The long contract is `docs/SECURITY_MODEL.md`.

For extra isolation, read [Dockerizing a Python app](/en/posts/docker-python-app-containerization/). The security side continues in [security and API fixes](/en/posts/security-and-api-fixes/).
