---
title: "fcode Eklenti Paketleri Nasıl Çalışır ve Neden Kapalı Başlar"
description: "fcode dikey paketi nasıl yapılır: manifest alanları, modlar, paneller ve MCP köprüleri; örnek olarak fsecurity, fmath ve freverse."
date: 2026-12-30T08:26:43+03:00
slug: "fcode-eklenti-paketleri"
postType: guide
tags: ["open-source", "tooling", "rust", "ai-agents"]
categories: ["Açık Kaynak"]
coverAlt: "fcode içinde kapalıdan etkin hale geçip eğik çizgi modlarını ve panelleri açan eklenti manifesti"
draft: false
---

Bir fcode eklentisi tek bir `fcode-plugin.toml` manifesti içeren klasördür. Dikey paket, fcode çekirdeğini değiştirmeden alana özel modlar, bildirimsel paneller ve bir MCP köprüsü ekler. Kurulduktan sonra `fcode plugins enable <name>` komutunu çalıştırana kadar kapalı kalır.

Bu rehber resmi şablonu, manifestin önemli parçalarını, üç referans paketi ve etkinleştirme adımını anlatır. 2026-12-30'da okunan fcode v1.0.10 genel dokümanlarına ve bir deneme klasöründe küçük bir kullanıcı eklentisinin etkinleştirilene kadar kapalı kaldığı testine dayanır.

## vertical-template ile başla

Şablon boş klasör yerine çalışan bir Rust çalışma alanı verir. Hidrasyon betiğini slug, oyuncul bir kelime işareti ve vurgu rengiyle çalıştır:

```bash
python3 scripts/init-vertical.py \
  --slug acme \
  --playful 'f*ckacme' \
  --accent '#84CC16' \
  --display-name acme \
  --tagline 'Acme vertical pack for fcode'
```

Betik ağacı kopyalar, `vertical-core` ve `vertical-mcp` adlarını ve `vertical_*` tanımlayıcılarını değiştirir, `plugin/fcode-plugin.toml` dosyasını yeniden yazar, okunaklı vurgu renklerini türetir ve kendini siler. Geriye çekirdek crate, SHA-256 şema kilidi olan bir rmcp stdio MCP sunucusu, beş panel yükü, dokümanlar, CI ve hijyen betikleri kalır. Şablonun iki MCP aracı `panel_snapshot` ve `vertical_info` olur.

## fcode-plugin.toml içinde ne var

Manifest küçük ama ana makine onu sıkı kontrol eder. Üst seviye anahtarlar eklentinin adını, sürümünü, açıklamasını ve yeteneklerini verir. Her yetenek sabit listeden gelir: `process`, `files`, `network`, `tools.register`, `commands.register`, `middleware.tool`, `ui.settings`, `ui.panels`, `vertical.mode`, `automation.trigger` ve `mcp.bridge`. Her özellik kendi kapısını ister. `[vertical]` tablosu `ui.panels`, `[[modes]]` `vertical.mode`, MCP kaynaklı paneller `mcp.bridge`, `source_command` kullanan panel `process` ister. Doğrulamadan geçmeyen manifest yol ve nedeniyle raporlanır; sessizce atlanmaz.

## Modlar, paneller ve araçlar

`[vertical]` kimliği, görünen adı, isteğe bağlı oyuncul adı ve sloganı, `#RRGGBB` vurgu renklerini, varsayılan modu ve isteğe bağlı sistem istemi dosyasını taşır. `[[modes]]` `/sec-audit` gibi eğik çizgi komutlarını; `ask`, `plan`, `auto-edit` ya da `swarm-auto` izin profiliyle ve bir istem parçasıyla ekler. Bir modun istediği her yetenek üst seviye listede de bulunmalıdır. `[[ui_panels]]` dört yuvada salt okunur paneller tanımlar: `sidebar`, `inspector`, `topbar_badge` ve `workbench_tab`. Türler `status_ledger`, `key_value`, `table`, `log_stream` ve `action_bar` olur. Normal panel verisini tanımlı bir komuttan ya da sıfır argümanlı bir MCP aracından alır; `action_bar` bunun yerine düğmeler tanımlayabilir. Ana makine değerleri kaçırır, eklenti HTML, CSS ya da JavaScript çalıştırmaz. Yük `schema_version = 1` olan ve en fazla 256 KiB tutan JSON'dur.

## Üç referans paket

Üç üretim paketi aynı sözleşmeyi kullanır. [fsecurity](https://github.com/ftooling/fsecurity) ağ kontrollerini kapsam dosyasıyla korur; `/sec-audit` varsayılan plan modudur, `/hack` ve `/bounty` ask modunda başlar. Dört paneli kapsam durumunu, bulguları, saldırı yüzeyini ve rapor işlemlerini kapsar. [fmath](https://github.com/ftooling/fmath) kesin aritmetik ve Lean 4 kanıt kontrolleri için `/math` ve `/prove` ekler; kanıt durumu, hedefler, iddialar ve QED işlemleri için dört paneli vardır. 11 kilitli MCP aracı sunar. [freverse](https://github.com/ftooling/freverse) statik ELF, PE ve Mach-O analizi için `/reverse` ve `/decompile` ekler. Dört paneli ikili durumunu, bölüm entropisini, bulguları ve işlemleri gösterir. 10 MCP aracı vardır ve incelediği dosyayı hiç çalıştırmaz.

## Eklentiler etkinleştirilene kadar kapalıdır

Bir klasörü `~/.config/fcode/plugins/<name>/` altına koymak onu yalnızca keşfedilir hale getirir. Etkinleştirilmemiş kullanıcı eklentisi `off` diye listelenir ve hiç çalışmaz. Açıkça etkinleştir:

```bash
fcode plugins list
fcode plugins enable <name>
```

Küçük bir kullanıcı eklentisiyle deneme klasöründeki test aynı akışı gösterdi: `list` çıktısı `off` dedi, `enable demo` komutu `enabled demo` yazdı ve `~/.config/fcode/plugins-enabled.json` dosyasına `{"enabled": ["demo"]}` kaydı düştü. Çalışma alanı eklentileri farklıdır. `<workspace>/.fcode/plugins/` altındaki klasör listelenir ama henüz başlatılmaz; `enable` bu nedenle onu reddeder. Uzaktan kurulum HTTPS Git URL'si ve tam 40 karakterlik commit SHA'sı ister. Kurulumdan sonra çalışan daemon'u yeniden başlat ki yeni paketi görsün.

## Paketi oturumda etkinleştirme

Kurulum ve enable yalnızca keşif adımlarıdır. TUI'da `fcode attach <SESSION_ID>` ile oturuma bağlan ve `/vertical <id>` ya da modun eğik çizgi komutunu çalıştır. Masaüstü uygulamasında aynı komutu giriş alanına yaz; denetçi panelleri gösterir. HTTP API'si `POST /api/v1/sessions/{id}/vertical` yolunu JSON gövdesiyle kullanır. Etkinleştirme doğrulanmış istem parçasını ekler, modun izin profilini uygular ve tanımlı MCP köprülerini bağlar. Oturumun kendi çalışma modu üst izin sınırı olarak kalır.

## Kurmadan önce sınırları bil

Dikey etkinleştirme, stdio MCP köprülerini daemon kullanıcısının dosya sistemi izinleriyle başlatır. Temizlenen ortam, oturum çalışma alanının çalışma klasörü olması ve süreç grubu temizliği dosya erişimini kısıtlamaz. Yalnızca güvendiğin, incelenmiş commit'lerden gelen köprüleri kur ve etkinleştir. Aynı özen `fcode plugins install` için de geçerli: komut hareketli bir dal değil HTTPS Git URL'si ve tam commit SHA'sı ister.

## Yeni paketi kapalı tarafta tut

Yeni bir paket, girdi oturum çalışma alanının dışına çıktığında kapalı kalmalı; panel yüklerini sözleşme içinde tutmalı ve arka uç ikililerini `PATH` üzerine koymalıdır. [fcode eklentiler rehberi](https://ftooling.dev/fcode/extensions), [beş dakikalık paket rehberi](https://github.com/ftooling/fcode/blob/main/docs/VERTICAL_PACK_QUICKSTART.md) ve [vertical-template](https://github.com/ftooling/vertical-template) ile başla. Önce MCP sunucusu yazacaksan [CLI-Anything](/posts/cli-anything-browser-automation-katkim/) ve [MCP açık kaynak katkılarım](/posts/mcp-ai-contributions/) yazılarım köprünün diğer tarafını gösterir.

![Beş adım: manifest klasörü kapalı keşfedilir, etkinleştirilir, oturumda açılır ve sınırlı JSON panellerini doldurur](img/plugin-lifecycle.webp "Paket ancak etkinleştirildikten sonra oturum panellerini doldurur")
