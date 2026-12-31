---
title: "fsecurity: It Never Visits an Address Outside Your List"
description: "fsecurity refuses to scan any address outside scope.toml. A small scope file for your own test page, what gets blocked, and the limits."
date: 2026-12-30T08:26:42+03:00
slug: "fsecurity-scope"
postType: project
repo: "ftooling/fsecurity"
tags: ["open-source", "security", "rust", "tooling"]
categories: ["Open Source"]
coverAlt: "A fsecurity scope file feeding a strict allow or deny check before any network request"
draft: false
---

If you ask an AI to "test my site for security", it might visit the wrong site. fsecurity does not allow that. It never connects to an address outside your allowlist.

fsecurity is a security audit pack for [fcode](https://github.com/ftooling/fcode) with a clear boundary. Its [Scope Guard](https://github.com/ftooling/fsecurity/blob/main/docs/SCOPE_GUARD.md) runs before any connection opens. The guard is plain Rust code. A clever model reply cannot talk its way past it.

This guide uses the v0.1.0 Linux preview. On 2026-12-30 I tested it against a small page on `127.0.0.1`. Only test systems you own or have written permission to check.

## The scope file makes the call

A coding agent looking for bugs may follow a link. It may also try a nearby port. Testing a system without permission can get you in trouble.

fsecurity starts with `scope.toml`. That file lists the addresses and paths you allow. Anything outside it fails before a connection opens. A bad key or missing target is rejected at load.

If you want a starting point, run this:

```bash
fsecurity scope init --path scope.toml --mode active --loopback
```

It writes a template file with a placeholder target.

## A small file for your own page

The example below allows a page at `127.0.0.1:8080`. Put an `index.html` in a scratch folder. Serve it with this command:

```bash
python3 -m http.server 8080 --bind 127.0.0.1
```

Save the file as `scope.toml`. Then change the name, port and paths for your own page.

```toml
schema_version = 1
engagement = "my-local-test"
mode = "active"
allow_loopback = true
max_rps = 2.0
methods = ["GET", "HEAD"]

[[targets]]
name = "local-test"
domains = ["127.0.0.1"]
cidrs = ["127.0.0.1/32"]
url_prefixes = ["http://127.0.0.1:8080/"]
excluded_paths = ["/admin/shutdown"]
```

`mode = "active"` allows active checks. Use `passive` if you only want observation.

For a local address, you need both `allow_loopback` and a matching `cidrs` entry. The flag alone is not enough. `methods` allows only `GET` and `HEAD`. `excluded_paths` blocks a path you do not want touched.

You can also add a `[deny]` section. It is checked before allow rules. For example, `paths = ["/logout"]` blocks that path.

## Check first, then probe

`scope check` never opens a network connection. You can run it safely while editing the file.

A host name is resolved once and pinned to the request. A literal IP needs no DNS lookup.

```console
$ fsecurity scope check --scope scope.toml http://127.0.0.1:8080/ --probe active
ALLOW GET http://127.0.0.1:8080/ -> target `local-test` pinned [127.0.0.1:8080] (rps 2)
$ fsecurity scope check --scope scope.toml http://127.0.0.1:8081/ --probe active
DENY [prefix_not_allowed] URL `http://127.0.0.1:8081/` is outside the allowlisted URL prefixes
$ fsecurity scope check --scope scope.toml http://127.0.0.1:8080/admin/shutdown --probe active
DENY [path_excluded] path `/admin/shutdown` is excluded from scope
```

The first line shows the target and pinned address. The next two stop at different gates: another port, and an excluded path.

I ran the real probe with this command:

```bash
fsecurity probe http://127.0.0.1:8080/ --scope scope.toml --ledger ledger.sqlite --active
```

It wrote five findings to the SQLite ledger. Missing security headers were among them. The same ledger feeds `report --format md`, `sarif` and `h1`.

![Four steps: write scope.toml, check the URL, allow a matching target, deny anything outside the file](img/scope-decision-flow.webp "The scope file is checked before any connection opens")

## Some addresses stay blocked anyway

fsecurity does not follow redirects or use a proxy. DNS results are pinned before the request. That stops a trick that moves the connection elsewhere.

Cloud metadata addresses such as `169.254.169.254` are always blocked. Local network ranges need both a flag and a matching CIDR. Every request also counts against the `max_requests` budget.

It will not send a report for you. Reports are Markdown, SARIF or drafts for a human to review. A static finding is a candidate, not proof.

## Same rule inside fcode

The same rules apply when fsecurity runs as an fcode plugin pack. `/sec-audit` is the default mode and it only reads. `/hack` and `/bounty` ask for approval before an action.

Four panels show scope status, findings, attack surface and report actions. The panels get plain JSON from declared commands. The MCP server offers ten typed tools and refuses to start if its schema drifts. The pack is early: v0.1.0 is a Linux x86_64 preview. Other platforms build from source.

## Try it on a page you own

Make a small page in a scratch folder. Write a scope file that allows only that address. Run `scope check` before `probe`.

If the check says no, fix the file or leave the target alone. Keep the ledger outside the page folder so the tested folder stays clean.

For plugin setup, see the [fcode extensions guide](https://ftooling.dev/fcode/extensions).
For related defense examples, see [API rate limiting](/en/posts/python-rate-limiting-api-throttling/).
My notes on [security fixes in open source](/en/posts/security-and-api-fixes/) also fit here.
The code and docs are in [ftooling/fsecurity](https://github.com/ftooling/fsecurity).
