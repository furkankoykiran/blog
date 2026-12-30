---
title: "What fcode Does with a Dangerous Shell Command"
description: "fcode runs an allowed command inside an OS sandbox: Landlock, Seatbelt or AppContainer. If setup fails it exits 126, and the security page names the limits."
date: 2026-12-30T01:10:00+03:00
slug: "fcode-sandbox"
postType: guide
tags: ["security", "rust", "tooling", "open-source", "devops"]
categories: ["Open Source"]
coverAlt: "A diagram of an agent command passing an allowlist and entering Landlock, Seatbelt or AppContainer sandboxes"
draft: false
---

fcode does not hand a dangerous command straight to your shell. The agent's program must match a short allowlist, and an allowed program still runs inside an operating system sandbox: Landlock on Linux, Seatbelt on macOS and AppContainer on Windows. When the sandbox helper is missing or setup fails, the command exits with code 126 and never runs unprotected.

This walkthrough follows one `run_command` request through the public v1.0.10 security model. It sticks to what [the security page](https://ftooling.dev/fcode/security) says about gates, sandboxes and the limits the same page names.

## A dangerous command is stopped at the gate

Every side effect passes through a daemon-side gate, and the request is journaled before dispatch. The shell gate is narrow:

- The program must be a bare allowlisted name such as `cargo`, `rustc`, `git`, `gh`, `just`, `make`, `pnpm`, `npm`, `ls`, `cat`, `grep`, `rg`, `od`, `wc` or `diff`.
- Absolute paths and workspace binaries are rejected.
- Direct interpreters such as `bash`, `sh`, `cmd`, `powershell`, `python`, `node`, `perl`, `ruby` and `php`, plus `curl` and `wget`, are denied by default.
- `FCODE_SHELL_ALLOWLIST` extends the list explicitly, as comma-separated names.
- Destructive patterns are rejected, the child environment is sanitized, and the command gets a hard 180-second timeout with `kill_on_drop`.

Session permission modes add another check. In `ask` mode the engine journals `ApprovalRequested` and waits for Allow once, Allow session or Deny. Denials stop before dispatch. The page says the permission mode and approval do not replace the sandbox; both still apply.

File tools follow a path policy too. The dispatcher resolves existing paths with `canonicalize`, rejects traversal outside the canonical session workspace, rejects broken symlinks and symlink targets outside the root, and performs writes only after authorization.

## The helper hands the command to the OS

Local shell commands run through the `fcode-daemon sandbox-exec` helper. The helper sets the operating system limits before the program starts:

- Linux: Landlock restricts writes to the workspace and read-only system roots.
- macOS: Seatbelt runs an SBPL profile through `/usr/bin/sandbox-exec`. It denies writes except inside the workspace, `workspace/.fcode-tmp` and the null/terminal devices, denies reads of SSH and cloud credential directories and fcode config stores, and denies networking when `allow_network` is false.
- Windows: a per-workspace AppContainer profile grants write ACLs only for the workspace and scoped temp directory, plus optional `internetClient` capability. It launches with `PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES` and tears down with a kill-on-close Job Object.

![A command passes the shell allowlist and helper, then enters Landlock, Seatbelt or AppContainer; a setup failure exits 126](img/sandbox-gates.svg "The shell gate and the three OS sandboxes; setup failure stops at exit 126.")

On Windows, standard AppContainer access to its own profile storage and locations granting `ALL APPLICATION PACKAGES` remains. The page says the CI escape test checks that ordinary user temp locations outside the granted workspace are denied.

## Failure and cancellation stay visible

Missing helpers or native sandbox setup failures exit 126 without running the command unsandboxed. `FCODE_DENY_SHELL` also fails closed: any value other than `0`, `false`, `no`, `off` or `allow` disables shell.

Cancellation is best-effort once an operation has started. An interrupted claim is closed as `indeterminate` and is never re-executed. A synchronous filesystem mutation may still have completed, and the journal records that the outcome is unknown instead of claiming a rollback.

## The limits the security page names

The page names limits to plan around. Allowlisted build tools such as `cargo`, `pnpm` and `git` can execute project-defined build scripts. Landlock, Seatbelt and AppContainer limit filesystem and network reach, but they do not review code. Treat untrusted repositories as untrusted input and use a VM or container for adversarial code.

On Windows, the AppContainer standard access above remains, so the workspace and scoped temp are the write boundary, not every location the profile can reach. Cancellation can still leave an operation indeterminate, as described above.

The model allowlist and plugin capability sandbox add more gates, and a denied resolution or missing capability stops the operation rather than falling back to a weaker path. The page says these boundaries exist in the code of v1.0.10, not on a roadmap.

## Check the details at the source

The full contract lives in `docs/SECURITY_MODEL.md` in the repository, and the summary is on [the fcode security page](https://ftooling.dev/fcode/security). For related reading, see [security and API fixes](/en/posts/security-and-api-fixes/) and [Dockerizing a Python app](/en/posts/docker-python-app-containerization/) for the extra isolation a container gives you.
