---
title: "fcode'u İlk Saatte Kurup İlk Görevi Geri Almak"
description: "fcode'u resmi tek satır betikle kur, bir model sağlayıcısı bağla, küçük bir görev ver ve düzenlemeyi /undo ile terminalden geri al."
date: 2026-12-30T08:26:44+03:00
slug: "fcode-ilk-saat"
postType: guide
tags: ["open-source", "ai-agents", "tooling", "linux"]
categories: ["Açık Kaynak"]
coverAlt: "fcode için ilk saat adımları: kurulum betiği, doctor kontrolü, model bağlama, küçük görev ve geri alma"
draft: false
---

fcode'u tek bir kabuk satırıyla kur, bir model bağla ve ona küçük bir görev ver. Sonra `/undo` yaz ve yazdığı dosya kaybolsun. İlk saat için hepsi bu.

fcode yerel bir Rust kodlama ajanıdır: oturum kaydını ve ajan döngüsünü tek bir daemon yönetir; terminal, masaüstü uygulaması ve editör entegrasyonları bu daemon'a bağlanır. Bu anlatı 2026-12-30'da Linux'ta fcode 1.0.10 ile bir deneme klasöründe ve yerel bir OpenAI uyumlu sahte sunucuyla denendi. Resmi kurulum betiği, `fcode doctor`, sağlayıcı bağlama, `fcode run`, `fcode attach` ve `/undo` burada çalıştı. Kendi denemende sahte sunucu yerine gerçek sağlayıcını kullan.

## Resmi betikle kur

Linux ve macOS için fcode deposundaki betiği kullan:

```bash
curl -fsSL https://raw.githubusercontent.com/ftooling/fcode/main/scripts/install.sh | bash
```

Windows PowerShell öteki tek satırı alır:

```powershell
irm https://raw.githubusercontent.com/ftooling/fcode/main/scripts/install.ps1 | iex
```

Paket yöneticileri de var: npm, Homebrew, Windows'ta Scoop ve kurmadan denemek için `npx @ftooling/fcode`. Sürüm dosyası `fcode`, `fcode-daemon`, `fcode-mcp` ve `fcode-tui` ikililerini ve doğrulama için `SHA256SUMS.txt` dosyasını taşır. Deneme kurulumu `fcode 1.0.10 (commit a0f4aed)` yazdı. Gereksinimleri, kaynaktan derlerken istenen Rust 1.90+ dahil, [başlangıç rehberi](https://ftooling.dev/fcode/getting-started) listeler.

## Bağlanmadan önce kurulumu kontrol et

Önce `fcode doctor` çalıştır. Veri klasörünü, daemon'u, kimlik bilgilerini ve yan ikilileri kontrol eder; eksik yan ikililer raporlanır ama çalışmayı durdurmaz. `doctor: OK` satırı yalnızca veri klasörü yazılabilir, daemon cevap verir ve en az bir kimlik bilgisi varsa çıkar. Daemon `http://127.0.0.1:8899` adresini dinler. Veri klasöründe `fcode.sqlite3`, zamanlamalar, `mcp.json` ve `daemon.log` durur; `providers.toml` gibi ayarlar `~/.config/fcode` altında yaşar. Linux'ta varsayılanlar `~/.local/share/fcode` ve `~/.config/fcode` olur. İstersen `FCODE_DATA_DIR` ve `FCODE_CONFIG_DIR` ile bu testteki gibi ayrı bir deneme kurulumu aç.

## Tek model bağla

fcode arkandan rota seçmez. Önce yerel bir sunucunun cevap verip vermediğine bak:

```bash
fcode providers local
```

Sonra 330 sağlayıcılık yerleşik katalogda ara ve birini bağla:

```bash
fcode providers search ollama
fcode providers connect ollama
fcode models
```

Deneme makinesinde `127.0.0.1:11434` adresinde yerel bir OpenAI uyumlu sahte sunucu cevap veriyordu; `providers local` onu `ollama` olarak buldu, `providers connect ollama` bir `test passed` satırı yazdı ve `fcode models` rotayı hazır işaretledi. TUI'da `/connect` aynı kataloğu açar. Bulut sağlayıcıları `--key` ya da `OPENAI_API_KEY` gibi bir ortam değişkeniyle anahtar alır; yerel sunucu için anahtar gerekmez. Anahtarlar 600 izinli `~/.config/fcode/secrets.env` dosyasında tutulabilir; sağlayıcı kaydı `~/.config/fcode/providers.toml` dosyasına gider. Hazır olmak bir kimlik bilgisinin varlığı demektir, canlı isteğin başarıldığı değil; bir deneme istemi gönder.

## Tek küçük görev ver

Boş bir deneme klasörü aç ve tek dosya iste. Açık çalışma modu, ajanın onay istemeden dosya düzenlemesine izin verir; atılacak bir klasör için uygundur:

```bash
mkdir -p ~/fcode-first-task
cd ~/fcode-first-task
fcode run --runtime-mode auto-accept-edits "Please write a short note to NOTES.md."
```

Denemede daemon `write_file` aracını çağırdı ve çalışma alanında `NOTES.md` belirdi. `fcode run` bir oturum açtı, tek istem gönderdi ve son gerekçeyi ve token kullanımını yazdırdı. Başsız çalışmanın varsayılan modu zaten `auto-accept-edits`; bayrak seçimi görünür yapar. Diğer modlar arasında kabuk işleri için `auto` ve `full-access` var; `approval-required` ise etkileşimli onay yüzeyi istediği için `fcode run` tarafından reddedilir. Tek net dosya bırakan en küçük görevle başla.

## Düzenlemeyi geri al

Geri alma TUI'nin eğik çizgi komutudur; az önce çalıştırdığın oturuma bağlan:

```bash
fcode sessions
fcode attach <SESSION_ID>
```

Oturumun içinde `/undo` yaz ve Enter tuşuna bas. En yeni kontrol noktalı düzenlemeyi geri yükler; denemede `NOTES.md` kayboldu. Masaüstü uygulamasında aynı `/undo` komutu giriş alanında ve düzenlemeleri incelemek için bir fark görünümü var. Kontrol noktaları veri klasöründe oturum, tur ve araç çağrısı başına saklanır. Değişikliği geri almadan önce görmek istersen TUI'da `/diff` satır içi fark incelemesini açar. Görev yalnızca dosya okuduysa geri yüklenecek bir düzenleme kontrol noktası yoktur.

## Sırada ne var

Artık temel döngü var: kur, kontrol et, bağlan, tek görev çalıştır, geri al. Önemli bir klasörde çalışmadan önce bir git dalı ya da deneme klasörü kullan. Sonra yalnızca ihtiyaç duyduğun eklentileri ekle. [Eklentiler rehberi](https://ftooling.dev/fcode/extensions) MCP sunucularını, skill dosyalarını ve sabitlenmiş eklentileri anlatır; [sağlayıcılar sayfası](https://ftooling.dev/fcode/providers) tel protokollerini ve özel rotaları kapsar. Sıradaki adım Linux koşucu kurmak olursa [kendi barındırdığın runner rehberi](/posts/github-actions-self-hosted-runner-tr/) terminal akışına uyar; [CLI-Anything katkım](/posts/cli-anything-browser-automation-katkim/) bir ajanın içinde MCP arka ucunun nasıl çalıştığını gösterir.

![Beş adım: kabuk betiğiyle kur, fcode doctor çalıştır, model bağla, tek küçük görev çalıştır ve düzenlemeyi geri al](img/first-hour-steps.webp "İlk saat kurulum, kontrol, bağlantı, tek görev ve geri almadan oluşur")
