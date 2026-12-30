---
title: "How fcode's 1.27 ms Start and 4.1 MiB Memory Were Measured"
description: "The 1.27 ms warm start and 4.1 MiB peak RSS on fcode's benchmark page come from a v1.0.6 CI run. Here is the method, how to repeat it and what the numbers omit."
date: 2026-12-30T01:00:00+03:00
slug: "fcode-benchmark"
postType: guide
tags: ["rust", "performance", "testing", "ci-cd", "open-source"]
categories: ["Open Source"]
coverAlt: "A dark chart comparing fcode's startup time and memory with larger opencode bars from the same CI run"
draft: false
---

The 1.27 ms warm start and 4.1 MiB peak RSS on fcode's benchmark page come from a v1.0.6 CI run, and the page says no v1.0.10 run is recorded yet. One GitHub-hosted Ubuntu runner produced them in the same job as the other CLI tools. You can repeat the run with `bash scripts/bench-compare.sh`; the numbers cover `--version` startup and memory, not model runs.

Checked on 2026-12-30 against [the published benchmark page](https://ftooling.dev/fcode/benchmarks), this post walks through the method, the exact figures and the limits the page lists. The raw samples live in `benchmarks/results.json` in the repository.

## What the benchmark page measures

Every number on the page comes from one CI job on GitHub-hosted runners, using a release build of the repository. Each tool ran in the same ephemeral job on the same OS and filesystem, inside an isolated temporary `HOME` or `USERPROFILE`. No developer workstation was involved.

The recorded run is from 2026-12-23T17:46:35Z on Ubuntu and 17:54:00Z on Windows, at commit `e1b15f2`. The Ubuntu runner was `ubuntu-latest` on Linux x86_64 with rustc 1.100.1 and hyperfine 2.0.0. The Windows runner was `windows-latest` on Windows x64 with rustc 1.100.1 and .NET `Stopwatch`.

![Two bar charts from the same CI run: fcode 1.27 ms warm --version and 4.1 MiB peak RSS, opencode 105.09 ms and 89.1 MiB](img/benchmark-bars.svg "fcode and opencode in the same v1.0.6 CI job; lower is better.")

Warm startup uses three warmups and ten runs on Ubuntu; cold startup uses five runs with no warmup. On Windows, startup uses .NET `Stopwatch`. The main figures are 1.27 ms for fcode's warm Ubuntu `--version`, 30.92 ms on Windows, and 4.1 MiB peak RSS on Ubuntu. Cold Ubuntu `--version` is 1.33 ms, and the installed Ubuntu binary is 26.6 MB.

## How to repeat the same run

The page lists the commands that produced the files. On Ubuntu, run the comparison script from the repository root:

```bash
bash scripts/bench-compare.sh
```

On Windows, the PowerShell script writes its own results file:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/bench-compare-windows.ps1 `
  -BinDir target\release -OutPath benchmarks\results-windows.json
```

The page writes raw evidence to `benchmarks/results.json` and `benchmarks/harness-bench-v1.0.6.json`. Missing tools are marked `N/A (not installed)` or `N/A (install failed)` in the JSON and tables. They are never guessed. Keep the same OS and filesystem for both tools when you compare them.

## The rival figure comes from the same job

The startup table also lists other CLI tools measured in that CI job. On Ubuntu, opencode reports 105.09 ms warm `--version` and 89.1 MiB peak RSS, against fcode's 1.27 ms and 4.1 MiB. Those numbers come from the [same published table](https://ftooling.dev/fcode/benchmarks) and [CI run 51396888809](https://github.com/ftooling/fcode/actions/runs/51396888809), not from a separate test.

The Windows column is separate. There, fcode's warm `--version` is 30.92 ms and opencode's is 174.26 ms. The page also shows binary and package sizes, cold startup rows and a feature table. The table is a comparison of surfaces, not a latency test for every feature.

## What the numbers do not say

First, the vintage is v1.0.6. The docs header shows v1.0.10, but the benchmark page says no benchmark run has been recorded on v1.0.10 yet. No number on the page is projected.

Second, `peak_rss_bytes` is the peak RSS of the CLI `--version` process, not a daemon idle-RSS claim. On Windows, npm shims resolve to the real runtime entry point, and thin launcher stubs are sampled across their child process tree. The daemon metrics are separate: 15.1 MiB idle and 16.1 MiB with ten sessions on Ubuntu.

Third, these are single-process CLI measurements. The page says they are not a claim that every feature has the same latency. Micro-benchmarks measure only named code paths and exclude model inference latency.

Finally, the runners are shared, burstable cloud VMs. Absolute numbers move with runner generation; the paired same-runner comparison is the claim. The page also has internal metrics such as 46,269 hash edits per second on Ubuntu, but those are not startup numbers.

## Where to read the rest

The full environment table, cold startup rows, binary and package sizes, and the feature comparison are on [the fcode benchmarks page](https://ftooling.dev/fcode/benchmarks). For the measurement setup in a broader CI context, see [my GitHub Actions self-hosted runner guide](/en/posts/github-actions-self-hosted-runner/). For how to profile a slow program beyond startup, see [Python performance profiling](/en/posts/python-performance-profiling-optimization/).
