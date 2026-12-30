---
title: "How fcode's 1.27 ms Start and 4.1 MiB Memory Were Measured"
description: "The 1.27 ms start and 4.1 MiB peak memory come from one GitHub Actions job. See how to repeat it and what these numbers do not prove."
date: 2026-12-30T01:00:00+03:00
slug: "fcode-benchmark"
postType: guide
tags: ["rust", "performance", "testing", "ci-cd", "open-source"]
categories: ["Open Source"]
coverAlt: "A dark chart comparing fcode's startup time and memory with larger opencode bars from the same CI run"
draft: false
---

fcode starts in 1.27 milliseconds. [One blink](https://en.wikipedia.org/wiki/Blinking) takes about a hundred times longer, so your eye never catches that start. Startup and memory were recorded in one GitHub Actions job, and I develop fcode.

## How were these two numbers taken?

CI is the automation that builds and tests your code on a fresh machine after every change. Nothing a previous run left behind reaches these numbers. Both were recorded on the same throwaway machine.

The `HOME` folder is where programs keep their settings and their cache. Since the measurement moves it to a temporary folder, every tool starts with default settings.

The tools ran in turn. Nothing a previous command left behind could change the result.

A developer machine never joins these runs. Every number comes from a machine built from scratch.

In the [same table](https://ftooling.dev/fcode/benchmarks) opencode takes 105.09 ms and fcode takes 1.27 ms. The two sit side by side in [that job's record](https://github.com/ftooling/fcode/actions/runs/51396888809).

The 4.1 MiB figure is the most memory the process held while it ran. That is RSS: the high mark the operating system sees for that process.

![One CI job comparing fcode at 1.27 ms and 4.1 MiB against opencode at 105.09 ms and 89.1 MiB](img/benchmark-bars.svg "fcode and opencode in the same v1.0.6 CI job; lower is better.")

`--version` shows the version number and stops. It opens no project, reads no file and calls no model, so the measurement stays small and repeatable.

## Warm start and cold start: what is the difference?

Warm startup runs the command a few times first and only then takes the timing. The first run fills the file cache, so the second one is faster.

Cold startup skips that warm-up, so the program is measured as if it had never been opened before. fcode reports both.

The two values land very close to each other in this measurement. The file cache does not slow the start down.

For someone opening a program for the first time, the cold start is the realistic one. After the second start the difference disappears. Day to day, the start time stays the same.

[How many times it ran and how the timing was taken](https://ftooling.dev/fcode/benchmarks) are right there. The cold start has its own row, and the two stay close.

## Can you get the same result?

One line produces the file. Run it from the repository root:

```bash
bash scripts/bench-compare.sh
```

It takes a few minutes and writes the raw samples into `benchmarks/results.json`. If a tool is missing, that row stays `N/A` and no number is guessed.

The file keeps the time of every single run, so you can work out the median yourself. Running the measurement a second time will not change the first result.

On Windows the counterpart is `scripts/bench-compare-windows.ps1`, which writes its own results file. Both tools must run on the same operating system or the comparison breaks.

Your own machine will print a different number. What matters is keeping the method the same and knowing your own figure will differ. A different figure is expected, not a mistake.

What gets measured is the `--version` start and its memory. Model runs sit outside this measurement.

## Where do these numbers stop?

These numbers were taken on v1.0.6, and v1.0.10 has no recorded run yet. None of them is an estimate, all of them come from that job.

Each figure comes from a single process started at a command line. They say nothing about the speed of individual features, and model thinking time is not counted.

The runners are shared cloud machines, so absolute figures change when one is replaced. Compare the two values on one row instead.

A single column on its own misleads. The comparison that counts happens on one machine, in one job.

Everything outside startup has its own row. The background helper process, called a daemon, has its own measurement too. It is not part of the start time.

The same numbers may not come back on another day. One run is not proof of general performance.

## What should I read next?

[My GitHub Actions self-hosted runner guide](/en/posts/github-actions-self-hosted-runner/) goes into the CI arrangement behind this measurement. [My Python performance profiling post](/en/posts/python-performance-profiling-optimization/) takes on a program that stays slow after it starts.
