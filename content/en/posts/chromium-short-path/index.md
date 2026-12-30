---
title: "A Short Path Can Wipe Your Chrome Cookies"
description: "Starting Chrome through Windows' 8.3 short path can wipe your cookies. Check your shortcuts for PROGRA~1, see why it happens and follow the open issue."
date: 2026-12-30T01:20:00+03:00
slug: "chromium-short-path"
postType: contribution
tags: ["security", "web", "tooling", "testing"]
categories: ["Open Source"]
coverAlt: "A diagram of Chrome losing 20 of 20 cookies through the short path and keeping all 20 through the long path"
draft: false
---

Starting Chrome once through its Windows 8.3 short path can wipe your cookies and reset extensions. Check your own shortcuts first: right-click a shortcut, open Properties and read the Target field. If it says `PROGRA~1`, replace the short path with the long one.

Look for `PROGRA~1` in scripts, scheduled tasks and tool settings that start the browser too. An 8.3 short path is Windows' old way of keeping folder names short. `C:\Program Files\Google\Chrome\Application\chrome.exe` becomes `C:\PROGRA~1\Google\Chrome\APPLIC~1\chrome.exe`. Both point to the same file, yet Chrome cannot tell.

## Why the short path deletes cookies

Chrome stores protected cookies with App-Bound Encryption, which ties the cookie key to the browser's path. A Windows service hands out the key and checks the caller path against the saved path. The saved path holds the long path. A process started through the short path reports the short path. The service compares the two strings byte by byte and finds no match.

The service refuses the key for an unknown path. That is not an exposure bug: without the key, cookie contents do not leak. But Chrome ignores why the key is missing. When one cookie fails to decrypt, it drops every cookie for that site. Extensions and other protected settings reset too because their signatures cannot be read.

In the reproduction the profile had 20 test cookies. After one short path start, 0 of 20 remained and extensions were reset. With the long path in that middle step, all 20 cookies stayed.

![A short path start leaves 0 of 20 cookies while the long path keeps 20 of 20](img/short-path-cookies.svg "The short path wipes cookies; the long path keeps them.")

## Which browsers are affected?

[Chromium issue 601282989](https://issues.chromium.org/issues/601282989) reports Chrome 159.0.8154.59 stable, installed for all users on Windows Server 2025. Brave 1.101.68 on Windows 11 loses data the same way. Edge 159.0.4402.55 cannot read cookies during the short path start either, but it keeps them; the next normal start still finds 20 of 20.

As of 2026-12-30 the issue is open with no status update. The report also links a Brave report for the same behavior. Related Chromium reports include 394919677, 587042712 and 575543754.

## How to repeat the test

Use a throwaway machine because the test destroys the default profile. App-Bound Encryption also has to be on for that profile, and it is off on other profiles. The `repro.py` script in the [chromium-short-path-data-loss](https://github.com/furkankoykiran/chromium-short-path-data-loss) repository says the same.

If you want a ready setup, the repository's GitHub Actions workflow runs four browser starts for each browser case on a clean Windows Server 2025 machine. After you fork the repository it takes about six minutes. The runs stay in the repository's GitHub Actions page.

Read the original report in [Chromium issue 601282989](https://issues.chromium.org/issues/601282989) and the reproduction details in [chromium-short-path-data-loss](https://github.com/furkankoykiran/chromium-short-path-data-loss). For more Windows path handling, read [file dialog context menus](/en/posts/windows-file-dialogs-context-menu/); for another security writeup, see [security and API fixes](/en/posts/security-and-api-fixes/). I publish Rust agent tooling notes at [ftooling.dev](https://ftooling.dev/).

## Where the code breaks

In 159.0.8154.59, `ValidatePath` in `chrome/elevation_service/caller_validation.cc` compares the saved path with the result of `QueryFullProcessImageNameW` byte by byte. A process started through the short path returns the short path, so the check returns `kValidationDidNotPass`. `app_bound_encryption_provider_win.cc` maps that to `kTemporarilyUnavailable`. Then `sqlite_persistent_cookie_store.cc` ignores the reason and drops every cookie in the eTLD group, which covers all cookies for one site.

The issue suggests two fixes: call `GetLongPathNameW` on both paths before comparing, and stop deleting cookies or resetting tracked preferences while the key is temporarily unavailable. The repository says the second change also helps when the key is briefly missing on another start.
