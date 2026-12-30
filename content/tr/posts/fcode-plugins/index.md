---
title: "fcode'a Yeni Yetenek Eklemek: Bir Klasör, Bir Dosya"
description: "fcode eklentisi bir klasör ve fcode-plugin.toml dosyasıdır. v1.1.0'dan beri kurulu eklentiler enable komutuna kadar kapalı kalır."
date: 2026-12-30T08:26:43+03:00
slug: "fcode-eklenti-paketleri"
postType: guide
tags: ["open-source", "tooling", "rust", "ai-agents"]
categories: ["Açık Kaynak"]
coverAlt: "fcode içinde kapalıdan etkin hale geçip eğik çizgi modlarını ve panelleri açan eklenti manifesti"
draft: false
---

fcode'a yeni bir yetenek eklemek için kodunu değiştirmen gerekmez. Bir klasör ve bir dosya yeter.

O dosyanın adı `fcode-plugin.toml`. İçinde ad, izinler, modlar ve paneller yazılır. fcode çekirdeğini değiştirmeden yeni komutlar ve paneller eklenir. Buna dikey paket denir.

Bu anlatım fcode v1.1.0 içindir. Komutları ve çıktıları CLI kodunda ve resmi dokümanlarda kontrol ettim.

## Bir klasörle başla

Yeni bir klasör aç ve içine `fcode-plugin.toml` koy. Hazır başlangıç için [vertical-template](https://github.com/ftooling/vertical-template) deposu iş görür. İçindeki `init-vertical.py` betiği adları ve renkleri otomatik değiştirir.

Şablon çalışan bir Rust alanı ve örnek paneller verir. Şema kilidi olan bir MCP sunucusu da gelir. İlk iki aracı `panel_snapshot` ve `vertical_info` olur.

## Manifestte ne yazılır

Ana makine dosyayı yüklemeden önce sıkı kontrol eder. Üst satırlarda ad, sürüm, açıklama ve izin listesi durur. İzinler sabit bir listeden gelir. `process`, `files`, `network`, `ui.panels`, `vertical.mode` ve `mcp.bridge` bunlardan birkaçıdır.

Her özellik kendi iznini ister. Panel eklemek `ui.panels`, yeni mod eklemek `vertical.mode` ister. Eksik izinli bir dosya sessizce atlanmaz. Yolu ve nedeniyle birlikte raporlanır. Dosya 256 KiB sınırını aşamaz. Ad yalnızca küçük harf, rakam, tire ve alt çizgi kullanır. Yüklemeden bakmak için `fcode plugins inspect <id>` komutunu dene. İzinleri ve modları tek ekranda gösterir.

`[[modes]]` bölümü `/sec-audit` gibi komutlar ekler. Her modun `ask`, `plan`, `auto-edit` ya da `swarm-auto` izin profili olur. `[vertical]` bölümü kimliği, vurgu rengini ve varsayılan modu taşır.

## Paneller veri gösterir, kod çalıştırmaz

`[[ui_panels]]` bölümü dört yuvadan birine panel koyar. Bunlar `sidebar`, `inspector`, `topbar_badge` ve `workbench_tab`. Türler `status_ledger`, `key_value`, `table`, `log_stream` ve `action_bar` olur. Panel verisi tanımlı bir komuttan ya da argümansız bir MCP aracından gelir.

Veri `schema_version = 1` olan JSON'dur ve en fazla 256 KiB tutar. Ana makine değerleri kaçırır. Eklentinin HTML, CSS ya da JavaScript çalıştırmasına izin vermez. Yani panel sadece gösterir.

## Üç hazır paket

[fsecurity](https://github.com/ftooling/fsecurity) ağ denetimlerini kapsam dosyasıyla sınırlar. `/sec-audit` varsayılan moddur, `/hack` ve `/bounty` onay ister. Dört paneli kapsam durumunu, bulguları, yüzeyi ve raporları gösterir.

[fmath](https://github.com/ftooling/fmath) kesin aritmetik ve Lean 4 kanıtları için `/math` ve `/prove` ekler. On bir kilitli MCP aracı sunar. [freverse](https://github.com/ftooling/freverse) dosya analizi için `/reverse` ve `/decompile` ekler. İncelediği dosyayı hiç çalıştırmaz. Sonuç yine panelde görünür.

## v1.1.0'dan beri kapalı başlar

Kurulu bir eklentiyi çalıştırmak için açıkça izin vermelisin. v1.1.0'dan beri kullanıcı eklentisi `fcode plugins enable <id>` komutuna kadar kapalı kalır. `fcode plugins list` çıktısı `off` der ve bu komutu gösterir.

```console
$ fcode plugins list
demo  user  off  0.1.0  A tiny demo plugin
off  a user plugin listed as off never runs until `fcode plugins enable <name>`
$ fcode plugins enable demo
enabled demo
```

Açık/kapalı durumu `~/.config/fcode/plugins-enabled.json` dosyasında tutulur. Kapatmak için `fcode plugins disable <id>` komutu var. Sonra `plugins list` yine `off` gösterir. Çalışma alanındaki eklentiler farklıdır. `<workspace>/.fcode/plugins/` altındaki klasör listelenir ama henüz başlatılmaz. Onu etkinleştirmeye çalışırsan fcode nedenini söyler ve durum yazmaz.

Uzaktan kurulum için HTTPS Git adresi ve tam 40 karakterlik commit özeti gerekir. Kurulumdan sonra çalışan daemon'u yeniden başlat ki yeni paketi görsün.

## Paketi oturumda aç

Kurmak ve etkinleştirmek yalnızca keşif adımlarıdır. TUI'da `fcode attach <SESSION_ID>` ile oturuma bağlan. Sonra `/vertical <id>` ya da modun komutunu yaz. Masaüstünde aynı komutu giriş alanına girersin.

Etkinleştirme, doğrulanmış istem parçasını ekler. Modun izin profilini uygular ve tanımlı MCP köprülerini bağlar. Oturumun kendi modu üst sınır olarak kalır. HTTP API üzerinden `POST /api/v1/sessions/{id}/vertical` ile de açılır.

## Kurmadan önce sınırları bil

MCP köprüleri daemon kullanıcısının dosya izinleriyle çalışır. Ortam temizleme ve çalışma klasörü ayarı dosya erişimini kısıtlamaz. Yalnızca incelediğin ve güvendiğin commit'lerden paket kur.

Yeni paket, girdi oturum çalışma alanının dışına çıkarsa kapalı kalmalı. Panel yüklerini sözleşme içinde tutmalı ve arka uç programlarını `PATH` üstüne koymalı. Başlangıç için [fcode eklentiler rehberi](https://ftooling.dev/fcode/extensions) iyi bir yer. [Beş dakikalık paket rehberi](https://github.com/ftooling/fcode/blob/main/docs/VERTICAL_PACK_QUICKSTART.md) de adımları gösterir. MCP tarafını merak edersen [CLI-Anything katkım](/posts/cli-anything-browser-automation-katkim/) yazısına bak. Başka bir köprü örneği için [MCP açık kaynak katkılarım](/posts/mcp-ai-contributions/) yazısını oku.

![Beş adım: manifest klasörü kapalı keşfedilir, etkinleştirilir, oturumda açılır ve sınırlı JSON panellerini doldurur](img/plugin-lifecycle.webp "Paket ancak etkinleştirildikten sonra oturum panellerini doldurur")
