---
title: "Why Chrome Deletes Cookies After an 8.3 Short Path Start"
description: "One start through Chrome's Windows 8.3 short path left 0 of 20 cookies and reset extensions. The Chromium issue is open and explains the path check behind it."
date: 2026-12-30T01:20:00+03:00
slug: "chromium-short-path"
postType: contribution
tags: ["security", "web", "tooling", "testing"]
categories: ["Open Source"]
coverAlt: "A diagram of Chrome's short path start losing 20 cookies while the long path keeps all 20"
draft: false
---

Starting Chrome once through its Windows 8.3 short path can delete the browser's cookies and reset extensions. The bug is open in Chromium issue 601282989, and the cause is a byte comparison in App-Bound Encryption. This post explains the public reproduction, the numbers and what to check in shortcuts and scripts. It uses only the public Chromium issue and the public reproduction repository linked from it, both checked on 2026-12-30.

## The three-step reproduction loses everything

The reproduction runs on a throwaway machine because it destroys the default profile. Start Chrome normally, get persistent cookies, install an extension and close Chrome. Then start it once as `C:\PROGRA~1\Google\Chrome\APPLIC~1\chrome.exe` and close it. Start Chrome normally again.

Both paths point to the same file, so nothing should be lost. Instead, 0 of 20 test cookies remain and the extensions are reset. Using the long path in the middle step leaves 20 of 20 cookies.

The issue reports Chrome 159.0.8154.59 stable, installed for all users on Windows Server 2025. Brave 1.101.68 on Windows 11 loses data the same way. Edge 159.0.4402.55 cannot read the cookies during the short path start either, but it keeps them and still has 20 of 20 on the next normal start.

The repository's reproduction workflow runs four browser starts for each browser case on a clean Windows Server 2025 GitHub Actions machine. After forking the repository, the workflow takes about six minutes. That lets you repeat the check without touching a real profile.

![A three-step Chrome reproduction where a short path start leaves 0 of 20 cookies and a long path start keeps 20 of 20](img/short-path-cookies.svg "The short path start loses all 20 test cookies; the long path start keeps all 20.")

## The byte comparison breaks a temporary key lookup

Chrome stores protected cookies with App-Bound Encryption, which binds validation to the browser path. A Windows service hands out the key and compares the caller path with the saved path. In version 159.0.8154.59, `ValidatePath` in `chrome/elevation_service/caller_validation.cc` compares the saved path with `QueryFullProcessImageNameW` as bytes. A process started through the short path returns the short path, so the check returns `kValidationDidNotPass`.

`app_bound_encryption_provider_win.cc` maps that result to `kTemporarilyUnavailable`. Then `net/extras/sqlite/sqlite_persistent_cookie_store.cc` ignores the reason and drops every cookie in the eTLD group when one cookie cannot be decrypted. An eTLD group covers the cookies for one site, so a single failed read affects all of them. The signatures of protected settings cannot be read either, which explains why extensions and other protected settings are reset.

## The issue suggests two fixes

The report points to `GetLongPathNameW` on both paths before the comparison. It also says Chrome should stop deleting cookies or resetting tracked preferences while the encryption key is only temporarily unavailable. A related Chromium issue, 394919677, makes the same point about temporary failures. The repository says the second change also helps when the key is briefly missing on another start.

As of 2026-12-30, the issue is open with no status update. Related reports include Chromium issues 587042712 and 575543754. The issue also links a Brave report for the same behavior. The repository calls this a data loss bug: the service refuses the key for an unknown path, so the bug does not expose cookie contents.

## Check shortcuts and scripts for PROGRA~1

The public reproduction repository has a short checklist for affected machines. Look for `PROGRA~1` in shortcuts, scripts and tool settings that start the browser, then replace the short path with the long path. Short paths are popular in scripts because they contain no spaces.

Its `repro.py` script relies on App-Bound Encryption being active for the default profile; other profiles switch it off. That is why testing destroys the default profile, and why the repository tells readers to use only a throwaway machine. Reproduction logs are in the repository's GitHub Actions runs.

## Where to follow the bug

Read the original report in [Chromium issue 601282989](https://issues.chromium.org/issues/601282989) and the reproduction details in [chromium-short-path-data-loss](https://github.com/furkankoykiran/chromium-short-path-data-loss). For more Windows path handling, see [file dialog context menus](/en/posts/windows-file-dialogs-context-menu/); for another security writeup, see [security and API fixes](/en/posts/security-and-api-fixes/). I also publish Rust agent tooling notes at [ftooling.dev](https://ftooling.dev/).
