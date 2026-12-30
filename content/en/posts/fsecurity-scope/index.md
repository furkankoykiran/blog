---
title: "fsecurity Scope Guard: Scan Only What You List"
description: "fsecurity refuses to scan any address outside its scope.toml file. A small scope for your own test page, what gets blocked, and what it will not do."
date: 2026-12-30T08:26:42+03:00
slug: "fsecurity-scope"
postType: project
repo: "ftooling/fsecurity"
tags: ["open-source", "security", "rust", "tooling"]
categories: ["Open Source"]
coverAlt: "A fsecurity scope file feeding a strict allow or deny check before any network request"
draft: false
---

fsecurity refuses to test any address that is missing from your scope file. The guard is ordinary Rust code, so a clever model reply cannot talk its way past it. fsecurity is a scope-bound security audit pack for [fcode](https://github.com/ftooling/fcode), and its [Scope Guard](https://github.com/ftooling/fsecurity/blob/main/docs/SCOPE_GUARD.md) runs before any socket opens.

This guide uses the v0.1.0 Linux preview and was tested on 2026-12-30 against a small page on `127.0.0.1`. It shows the `scope.toml` file, the checks that pass and fail, and what the tool will not do. Only test systems you own or have written permission to check.

## The scope file decides every target

Ask a coding agent to look for security holes, and it may follow a link or try a nearby port. Testing a system without permission can get you into real trouble. fsecurity starts from `scope.toml` instead: a strict allowlist with domains, CIDRs, URL prefixes, methods and paths. A request outside the file fails closed with a typed error before any socket opens. Unknown keys, missing targets, duplicate names, bad CIDRs, wildcard mistakes and URL prefixes not covered by a domain or CIDR are rejected at load time. If you want a starting point, `fsecurity scope init --path scope.toml --mode active --loopback` writes a template with a placeholder target; replace it with your page.

## A small scope file for your own test page

The file below matches a page served from `127.0.0.1:8080`. Create a scratch folder, put an `index.html` inside and serve it with `python3 -m http.server 8080 --bind 127.0.0.1`. Save this as `scope.toml`, then change the name, port and paths for your own page.

```toml
schema_version = 1
engagement = "my-local-test"
mode = "active"
allow_loopback = true
allow_deep = false
allow_external_tools = false
max_rps = 2.0
timeout_ms = 5000
max_body_bytes = 1048576
max_requests = 20
methods = ["GET", "HEAD"]

[deny]
domains = ["*.internal"]
paths = ["/logout"]
methods = ["DELETE"]

[[targets]]
name = "local-test"
domains = ["127.0.0.1"]
cidrs = ["127.0.0.1/32"]
url_prefixes = ["http://127.0.0.1:8080/"]
methods = ["GET", "HEAD"]
excluded_paths = ["/admin/shutdown"]
```

`allow_loopback = true` and `cidrs = ["127.0.0.1/32"]` are both needed for a loopback target. `allow_deep` and `allow_external_tools` stay false. The `[deny]` list is checked before allow rules, and `excluded_paths` blocks specific path prefixes.

## Check the decision before probing

`scope check` never opens an HTTP socket, so it is safe to run while you tune the file. A literal IP needs no DNS lookup; hostnames resolve once to classify their addresses. On the test page the allowed URL passed:

```console
$ fsecurity scope check --scope scope.toml http://127.0.0.1:8080/ --probe active
ALLOW GET http://127.0.0.1:8080/ -> target `local-test` pinned [127.0.0.1:8080] (rps 2)
$ fsecurity scope check --scope scope.toml http://127.0.0.1:8081/ --probe active
DENY [prefix_not_allowed] URL `http://127.0.0.1:8081/` is outside the allowlisted URL prefixes
$ fsecurity scope check --scope scope.toml http://127.0.0.1:8080/admin/shutdown --probe active
DENY [path_excluded] path `/admin/shutdown` is excluded from scope
```

On the local page, `fsecurity probe http://127.0.0.1:8080/ --scope scope.toml --ledger ledger.sqlite --active` wrote five findings to the SQLite ledger, including missing security headers. The same ledger feeds `report --format md`, `sarif` or `h1`.

![Four steps: write scope.toml, check the URL, allow a matching target, deny anything outside the file or at a metadata address](img/scope-decision-flow.webp "The scope file is checked before any socket opens")

## Some addresses are blocked whatever the file says

fsecurity will not follow redirects or use a proxy. DNS results are pinned before the request, so a rebinding trick cannot move the connection. Metadata endpoints such as `169.254.169.254` are always blocked and link-local addresses are always denied. Loopback and private ranges need both an explicit flag and a CIDR containing the address. `mode = "passive"` stops active probes, and `allow_deep = false` stops deep checks. External tools such as `nmap` or `ffuf` stay off until `allow_external_tools = true`. Paths get the same treatment: raw and up to four percent-decoded forms are checked, and dot segments, backslashes, NUL bytes, double slashes or encoded slashes fail with `path_traversal`. Every HTTP request and measurable external-tool call draws from `max_requests`.

It also will not send a report for you. Reports are Markdown, SARIF 2.1.0 or HackerOne-style drafts for human review. Static findings are review candidates, not proof.

## The plugin uses the same guard in fcode

The same rules apply when fsecurity runs as an fcode plugin pack. `/sec-audit` is the default mode in plan mode and does a read-only white-box audit. `/hack` and `/bounty` start in ask mode, so fcode asks before an action. Four panels show scope status, findings, attack surface and report actions, and they only receive plain JSON from declared commands. The MCP server exposes ten typed tools and refuses to start when its schema lock drifts. The pack is early: v0.1.0 is a Linux x86_64 preview, and other platforms build from source.

## Try it on a page you own

Make a tiny page in a scratch folder, write a scope file for its exact origin, and run `scope check` before `probe`. If the check says no, fix the file or leave the target alone. Keep the ledger outside the page folder if you want the audited tree untouched. When you are ready, read the [extensions guide](https://ftooling.dev/fcode/extensions) to see how packs load, and compare fsecurity with the [API rate limiting guide](/en/posts/python-rate-limiting-api-throttling/) and my notes on [security fixes in open source](/en/posts/security-and-api-fixes/). The code and docs are in [ftooling/fsecurity](https://github.com/ftooling/fsecurity).
