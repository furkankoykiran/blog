---
title: "Why IExplorerCommand Menus Miss Windows File Dialogs"
description: "Modern IExplorerCommand menus show up in Explorer but not in browser file dialogs. I trace the classic IContextMenu path through PowerToys New+ and its code."
date: 2026-12-13T22:14:46+03:00
slug: "windows-file-dialogs-context-menu"
postType: guide
tags: ["open-source", "tooling", "web", "performance"]
categories: ["Open Source"]
coverAlt: "A cover comparing the classic IContextMenu and modern IExplorerCommand paths in Windows file dialogs"
draft: false
---

This post started with something I noticed while opening Chrome's file upload dialog on Windows 11: the PowerToys New+ menu appears in Explorer, but not when I right-click the empty area of the same dialog. The cause is not a New+ setting. Windows has two separate context menu models. I'll walk through the difference between modern `IExplorerCommand` and classic `IContextMenu`, what PowerToys registers on Windows 11, and why a "paste clipboard image as a file" command needs the classic handler. The sources are the PowerToys code, open issues, and Microsoft's shell documentation.

## There are two menu models

Windows 11's modern context menu works when a packaged app registers an `IExplorerCommand` implementation through the `windows.fileExplorerContextMenus` extension. Microsoft's documentation is explicit: "File Explorer activates the COM class when it builds the context menu." File Explorer builds the menu.

The classic path goes through `IContextMenu` and `IShellExtInit`. A handler registered under `HKCU\Software\Classes\Directory\background\ShellEx\ContextMenuHandlers\<name>` can load in Explorer's "Show more options" menu and in the classic menu of file dialogs. Microsoft's common item dialog documentation lists `IFileDialogCustomize` and `IFileDialogEvents` as the dialog's extension surface; there is no `windows.fileExplorerContextMenus` extension point there.

The modern registration looks like this:

```xml
<desktop5:ItemType Type="Directory\Background">
  <desktop5:Verb Id="PasteImageAsFile" Clsid="..." />
</desktop5:ItemType>
```

That is correct for Explorer's new menu. It is not enough for the file picker.

## What New+ registers on Windows 11

New+ declares its modern package registration in `NewShellExtensionContextMenu/AppxManifest.xml:36-44`: `windows.fileExplorerContextMenus` with `Directory` and `Directory\Background`. The classic handler is not registered on Windows 11 because of `powertoys_module.cpp:29`; the condition is `enabled && !IsWin11OrGreater()`. Even if the classic Windows 10 handler ran, `shell_context_menu_win10.cpp:34-36` returns `E_FAIL` when it detects Windows 11.

The result is an open issue: [#48125](https://github.com/microsoft/PowerToys/issues/48125), "New+ Not Visible in File Picker Explorer Window Context menu". The user reports that the New+ menu does not appear in the file picker. That is not a theme or a settings bug. On Windows 11, New+ registers only the modern menu.

## Why the file dialog is different

The classic handler's `IShellExtInit::Initialize` method has a `pidlFolder` parameter. Microsoft's documentation says that for folder background menus it "specifies the folder for which the shortcut menu is being requested." A classic `Directory\Background` handler can take the folder directly.

PowerToys uses that path in other modules. [#41351](https://github.com/microsoft/PowerToys/pull/41351) restored the classic menu registrations on Windows 11 so "Show more options" and surfaces that use the classic menu keep working. The maintainer comment under [#22880](https://github.com/microsoft/PowerToys/issues/22880) also says the classic `IContextMenu` handler should show in common file dialogs.

> [!NOTE]
> I have not tested a classic `Directory\Background` handler inside a file picker on this exact build. The evidence is the PowerToys classic-handler registrations and the maintainer note. To check on your machine, open Notepad's `Ctrl+O` dialog, right-click the empty area, and see whether a classic handler appears.

## Pasting a clipboard image as a file

PowerToys already has an open request for this: [#46805](https://github.com/microsoft/PowerToys/issues/46805), "context menu folder insert a file from the clipboard selected as an image". The issue carries `Product-New+` and `Area-Context Menu` labels, so maintainers may be thinking about it under New+.

The classic handler is the right starting point. In `Initialize`, take the folder from `pidlFolder`, encode the clipboard bitmap as PNG with WIC, and write it into that folder. Then refresh the menu and select the new file. If you also want it in the modern menu, register the same command as an `IExplorerCommand`; PowerRename and FileLocksmith use both paths.

The core of `Initialize` is small:

```cpp
HRESULT Initialize(PCIDLIST_ABSOLUTE pidlFolder, IDataObject* data, HKEY) {
    if (!pidlFolder)
        return E_INVALIDARG;

    // For a Directory\Background menu, pidlFolder is the target folder.
    // Resolve it and write the clipboard image there.
    return S_OK;
}
```

Two details matter. First, it is tempting to check the clipboard in `GetState` and return `ECS_HIDDEN` when there is no image. `IsClipboardFormatAvailable` is a fast User32 query and Microsoft documents it for enabling or disabling Paste menu items, but a menu item that appears and disappears is a poor experience. New+ comments out even `IShellItemArray::GetCount` in its own `GetState` "for performance reasons". I would keep the item `ECS_ENABLED` and show an error from `Invoke` when the clipboard has no image.

Second, virtual folders such as Quick Access, This PC and Libraries have no filesystem path. `SHGetPathFromIDList` returns empty there. The command should tell the user that the location is not a filesystem folder instead of failing silently.

## What you can try today

Turn on New+ in PowerToys settings and check the context menu in Explorer. Then open Notepad, press `Ctrl+O`, right-click the empty area, and see whether a classic handler appears. If it does, the file picker is loading the classic path. If New+ is missing, that is the expected result of a modern-only registration.

The classic registration path is:

```text
HKCU\Software\Classes\Directory\background\ShellEx\ContextMenuHandlers\<name>
```

The key alone does nothing; it needs an `IContextMenu` implementation and the right CLSID behind it.

## What this means

Windows 11 has two menus: Explorer's modern menu and the classic `IContextMenu` path. A modern `IExplorerCommand` registration works in Explorer and does not show in the file picker. If you need a command in the file picker, register the classic handler. If you need both surfaces, register both.

For PowerToys, the next step is a short spec for [#46805](https://github.com/microsoft/PowerToys/issues/46805) built around the classic handler, plus a `Directory\Background` check on a clean Windows 11 VM. Doing that check before writing code saves a repeat of "why doesn't the modern command work?"

Related: [my MCP open-source contributions](/en/posts/mcp-ai-open-source-contributions/) and [my github-mcp-server pull request](/en/posts/github-mcp-server-contribution/).

Sources:

- [Common Item Dialog](https://learn.microsoft.com/en-us/windows/win32/shell/common-file-dialog)
- [IExplorerCommand::GetState](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-iexplorercommand-getstate)
- [IShellExtInit::Initialize](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ishellextinit-initialize)
- [PowerToys #48125](https://github.com/microsoft/PowerToys/issues/48125)
- [PowerToys #46805](https://github.com/microsoft/PowerToys/issues/46805)
- [PowerToys #41351](https://github.com/microsoft/PowerToys/pull/41351)
