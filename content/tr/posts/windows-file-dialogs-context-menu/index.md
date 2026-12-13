---
title: "Windows Dosya Diyaloglarında Sağ Tık: Modern Menü Neden Yok?"
description: "Windows 11'de modern IExplorerCommand menüleri tarayıcı dosya seçme penceresinde neden görünmüyor? Klasik IContextMenu farkını PowerToys koduyla anlatıyorum."
date: 2026-12-13T22:14:46+03:00
slug: "windows-dosya-diyaloglarinda-sag-tik-menusu"
postType: guide
tags: ["open-source", "tooling", "web", "performance"]
categories: ["Açık Kaynak"]
coverAlt: "Klasik IContextMenu ile modern IExplorerCommand menülerinin Windows dosya seçme penceresindeki farkını gösteren kapak"
draft: false
---

Bu yazı, Windows 11'de Chrome'un dosya yükleme penceresini açtığımda fark ettiğim bir davranışla başladı: PowerToys New+ menüsü Explorer'da görünüyor, ama aynı pencerenin boş alanına sağ tıkladığımda görünmüyor. Sorun New+ ayarında değil; Windows'ta iki ayrı context menu modeli var. Bu yazıda modern `IExplorerCommand` ile klasik `IContextMenu` arasındaki farkı, PowerToys'un Windows 11'de ne kaydettiğini ve "panodaki görseli dosya olarak yapıştır" komutunun neden klasik handler gerektirdiğini anlatıyorum. Dayandığım kaynaklar PowerToys kaynak kodu, açık issue'lar ve Microsoft'un shell dokümanları.

## İki menü modeli var

Windows 11'in modern sağ tık menüsü, paket kimliği olan bir uygulamanın `IExplorerCommand` implementasyonunu `windows.fileExplorerContextMenus` uzantısıyla kaydetmesiyle çalışıyor. Microsoft'un dokümanı oldukça net: "File Explorer activates the COM class when it builds the context menu." Yani menüyü kuran taraf File Explorer.

Klasik yol ise `IContextMenu` ve `IShellExtInit` üzerinden gidiyor. Handler, `HKCU\Software\Classes\Directory\background\ShellEx\ContextMenuHandlers\<ad>` altında kayıtlıysa hem Explorer'ın "Show more options" menüsünde hem de dosya seçme pencerelerinin klasik menüsünde yüklenebiliyor. Microsoft'un common item dialog dokümanı, dialog'un kendi genişletme yüzeyi olarak `IFileDialogCustomize` ve `IFileDialogEvents`'i sayıyor; modern `windows.fileExplorerContextMenus` diye bir uzantı noktası yok.

Modern kayıt manifestte şöyle görünüyor:

```xml
<desktop5:ItemType Type="Directory\Background">
  <desktop5:Verb Id="PasteImageAsFile" Clsid="..." />
</desktop5:ItemType>
```

Bu kayıt Explorer'ın yeni menüsü için doğru. Dosya seçme penceresi için tek başına yeterli değil.

## New+ Windows 11'de ne kaydediyor?

New+ modern paket kaydını `NewShellExtensionContextMenu/AppxManifest.xml:36-44` içinde yapıyor: `windows.fileExplorerContextMenus` altında `Directory` ve `Directory\Background`. Klasik handler ise `powertoys_module.cpp:29` yüzünden Windows 11'de kaydedilmiyor; koşul `enabled && !IsWin11OrGreater()`. Klasik Win10 handler'ı da çalışsa bile `shell_context_menu_win10.cpp:34-36` içinde `is_win11` kontrolüyle `E_FAIL` dönüyor.

Sonuç, açık bir issue olarak duruyor: [#48125](https://github.com/microsoft/PowerToys/issues/48125) "New+ Not Visible in File Picker Explorer Window Context menu". Kullanıcı New+ menüsünün dosya seçme penceresinde görünmediğini söylüyor. Bu bir tema veya ayar hatası değil; New+ Windows 11'de yalnızca modern menüye kayıt yapıyor.

## Dosya seçme penceresi neden farklı?

Klasik handler'ın `IShellExtInit::Initialize` metodunda `pidlFolder` parametresi var. Microsoft'un dokümanı, bunun folder background menüleri için "the folder for which the shortcut menu is being requested" olduğunu söylüyor. Yani klasik `Directory\Background` handler'ı, menüyü açtığın klasörü doğrudan alabiliyor.

PowerToys bu yolu başka modüllerde kullanıyor. [#41351](https://github.com/microsoft/PowerToys/pull/41351) ile Windows 11'de klasik menü kayıtları geri eklendi; amaç "Show more options" ve klasik menüyü kullanan yüzeylerin çalışmaya devam etmesi. [#22880](https://github.com/microsoft/PowerToys/issues/22880) altındaki maintainer yorumu da klasik `IContextMenu` handler'ının common file dialog'larda görünmesi gerektiğini söylüyor.

> [!NOTE]
> Bu yazıda klasik `Directory\Background` handler'ını bir dosya seçme penceresinde bizzat test etmedim. Kanıt, PowerToys'un klasik handler kayıtları ve maintainer notuyla sınırlı. Kendi makinenizde doğrulamak için Notepad'in `Ctrl+O` penceresinde boş alana sağ tık yapıp klasik bir handler'ın görünüp görünmediğine bakabilirsiniz.

## Panodaki görseli dosya olarak yapıştırmak

PowerToys'ta bu fikir zaten açık bir issue: [#46805](https://github.com/microsoft/PowerToys/issues/46805), "context menu folder insert a file from the clipboard selected as an image". Issue `Product-New+` ve `Area-Context Menu` etiketlerine sahip; yani maintainer'lar bunu New+ tarafında düşünmüş olabilir.

Bu iş için klasik handler doğru başlangıç. `Initialize` içinde `pidlFolder`'dan klasör yolunu alıp panodaki bitmap'i WIC ile PNG'ye çevirip hedef klasöre yazabilirsiniz. Sonra klasik menüyü yenileyip yeni dosyayı seçebilirsiniz. Modern menüyü de istiyorsanız aynı komutu `IExplorerCommand` olarak ayrıca kaydedebilirsiniz; PowerRename ve FileLocksmith iki yolu birlikte kullanıyor.

`Initialize` tarafının özü şu:

```cpp
HRESULT Initialize(PCIDLIST_ABSOLUTE pidlFolder, IDataObject* data, HKEY) {
    if (!pidlFolder)
        return E_INVALIDARG;

    // Bir Directory\Background menüsünde pidlFolder hedef klasördür.
    // Buradan yolu alıp panodaki görseli PNG olarak yazabilirsin.
    return S_OK;
}
```

İki ayrıntı var. Birincisi, `GetState` içinde panoyu kontrol edip menü öğesini `ECS_HIDDEN` yapmak cazip görünüyor. `IsClipboardFormatAvailable` hızlı bir User32 sorgusu ve Microsoft bunu menü enable/disable için dokümante ediyor; ama menü öğesinin görünüp kaybolması kötü bir deneyim. New+ kendi `GetState` kodunda `IShellItemArray::GetCount`'u bile "performance reasons" diyerek kapatmış. Ben olsam öğeyi `ECS_ENABLED` bırakır, görüntü yoksa `Invoke` içinde hata gösterirdim.

İkincisi, Quick Access, This PC ve Libraries gibi sanal klasörlerin dosya sistemi yolu yok. `SHGetPathFromIDList` burada boş döner; komut sessizce başarısız olmak yerine kullanıcıya "bu konum dosya sistemi klasörü değil" demeli.

## Bugün ne yapabilirsiniz?

PowerToys New+ ayarını açıp Explorer'da sağ tık menüsünü kontrol edebilirsiniz. Ardından Notepad'i açın, `Ctrl+O` ile dosya seçme penceresini getirin ve boş alana sağ tıklayın. Klasik handler'lardan biri görünüyorsa, dosya seçme penceresinin klasik yolu yüklediğini görmüş olursunuz. New+ görünmüyorsa bu, modern-only kaydın beklenen sonucu.

Kendi handler'ınızı denemek isterseniz klasik kayıt yolu şu:

```text
HKCU\Software\Classes\Directory\background\ShellEx\ContextMenuHandlers\<ad>
```

Bu kayıt tek başına bir şey yapmaz; arkasında `IContextMenu` implementasyonu ve doğru CLSID olmalı.

## Sonuç

Windows 11'de iki menü var: Explorer'ın modern menüsü ve klasik `IContextMenu` yolu. Modern `IExplorerCommand` kaydı Explorer'da çalışır, dosya seçme penceresinde görünmez. Dosya seçme penceresinde bir komut istiyorsan klasik handler'ı kaydetmen gerekir; iki yüzeyde de görünmesini istiyorsan iki kaydı birlikte yapmalısın.

PowerToys tarafında bir sonraki adım, [#46805](https://github.com/microsoft/PowerToys/issues/46805) için klasik handler odaklı bir spec yazmak ve `Directory\Background` davranışını temiz bir Windows 11 VM'inde doğrulamak. Kod tarafında acele etmeden önce bu küçük doğrulamayı yapmak, "modern komut neden çalışmıyor?" sorusunun tekrarına düşmemek için değerli.

İlgili yazılar: [MCP açık kaynak katkılarım](/posts/mcp-ai-contributions/) ve [github-mcp-server katkım](/posts/github-mcp-server-acik-kaynak-katki/).

Kaynaklar:

- [Common Item Dialog](https://learn.microsoft.com/en-us/windows/win32/shell/common-file-dialog)
- [IExplorerCommand::GetState](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-iexplorercommand-getstate)
- [IShellExtInit::Initialize](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ishellextinit-initialize)
- [PowerToys #48125](https://github.com/microsoft/PowerToys/issues/48125)
- [PowerToys #46805](https://github.com/microsoft/PowerToys/issues/46805)
- [PowerToys #41351](https://github.com/microsoft/PowerToys/pull/41351)
