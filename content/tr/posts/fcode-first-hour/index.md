---
title: "fcode'u İlk Saatte Kur, Çalıştır ve Geri Al"
description: "fcode'u resmi betikle kur, bir model bağla, tek bir görev çalıştır ve /undo ile düzenlemeyi terminalden geri al. v1.1.0 komutlarıyla ilk saat adımları."
date: 2026-12-30T08:26:44+03:00
slug: "fcode-ilk-saat"
postType: guide
tags: ["open-source", "ai-agents", "tooling", "linux"]
categories: ["Açık Kaynak"]
coverAlt: "fcode için ilk saat adımları: kurulum betiği, doctor kontrolü, model bağlama, küçük görev ve geri alma"
draft: false
---

fcode'u tek satırla kur, bir model bağla ve küçük bir görev ver. Sonra `/undo` yaz. Yazdığı dosya kaybolsun. İlk saat için bu kadar yeter.

fcode yerel bir Rust kodlama aracıdır. Oturumu ve ajan döngüsünü tek bir daemon yönetir. Terminal, masaüstü uygulaması ve editör bağlantıları bu daemon'a bağlanır. Bu yazı fcode v1.1.0 içindir. Komutları CLI yardımına ve [başlangıç rehberine](https://ftooling.dev/fcode/getting-started) göre yazdım.

## Resmi betikle kur

Linux ve macOS için tek satır:

```bash
curl -fsSL https://raw.githubusercontent.com/ftooling/fcode/main/scripts/install.sh | bash
```

Windows PowerShell için:

```powershell
irm https://raw.githubusercontent.com/ftooling/fcode/main/scripts/install.ps1 | iex
```

Betik indirilen dosyaları `SHA256SUMS.txt` ile doğrular. Sonra `fcode`, `fcode-daemon`, `fcode-tui` ve `fcode-mcp` programlarını kurar. `fcode --version` yazınca sürümü görürsün.

Başka yollar da var. npm, Homebrew ve Scoop da seçenek. Tek sefer denemek için `npx @ftooling/fcode` yeter. Kaynaktan derlersen Rust 1.90+ gerekir.

## Kurulumu kontrol et

Önce şu komutu çalıştır:

```bash
fcode doctor
```

`doctor` veri klasörünü, daemon'u ve kimlik bilgilerini kontrol eder. Yan programlar eksikse söyler ama çalışmayı durdurmaz. Her şey yolundaysa `doctor: OK` satırını görürsün. `doctor` bir sorun bulursa mesajın hangi satırı gösterdiğine bak. Düzeltip komutu yeniden çalıştır.

Daemon `http://127.0.0.1:8899` adresinde dinler. Linux'ta veri klasörü `~/.local/share/fcode`, ayarlar `~/.config/fcode` altındadır. Veri klasöründe oturum kaydı, `mcp.json` ve `daemon.log` durur.

v1.1.0'da tüm arayüzler aynı klasörleri kullanır. Ayrı bir deneme alanı istersen `FCODE_DATA_DIR` ve `FCODE_CONFIG_DIR` ayarla.

## Bir model bağla

fcode rota seçimini kullanıcıya bırakır. Önce yerel bir sunucu var mı bak:

```bash
fcode providers local
```

Bu komut `ollama`, `lmstudio`, `llamacpp` ve `vllm` sunucularını yerel adreste arar. Sonra katalogdan bir sağlayıcı seç:

```bash
fcode providers search ollama
fcode providers connect ollama
fcode models
```

Yerleşik katalogda 330 sağlayıcı var. `providers connect` anahtar isterse sorar. Yerel sunucu için anahtar gerekmez. `fcode models` çıktısında hazır rota `●` ile görünür. TUI içinde aynı işi `/connect` yapar.

Anahtarlar `~/.config/fcode/secrets.env` dosyasında tutulabilir. Sağlayıcı kaydı `~/.config/fcode/providers.toml` dosyasına yazılır. Bulut için `--key` ya da `OPENAI_API_KEY` gibi bir değişken kullan. Anahtarı komut geçmişinde bırakmamak için değişken daha rahat olur.

Rota adı `sağlayıcı/model` biçimindedir. `--model <ROTA>` ya da `FCODE_MODEL` ile tek rotayı sabitle. Hazır ilk rotayı almak zorunda değilsin.

Hazır görünmek yalnızca bir kimlik bilgisinin var olduğunu gösterir. Bu yüzden bir deneme isteği gönder.

## Küçük bir görev ver

Boş bir klasör aç. Sonra tek bir dosya iste:

```bash
mkdir -p ~/fcode-first-task
cd ~/fcode-first-task
fcode run --runtime-mode auto-accept-edits "NOTES.md dosyasına kısa bir not yaz."
```

`fcode run` bir oturum açar, isteği gönderir ve sonucu yazar. Sonunda gerekçeyi ve token kullanımını da gösterir. Başka bir klasörde çalıştırmak için `--cwd <PATH>` bayrağını kullan. Varsayılan mod zaten `auto-accept-edits`. Bayrak seçimi görünür yapar.

`fcode run` bitince `NOTES.md` dosyasına bak. `cat NOTES.md` yazınca yazılan notu görürsün. Dosya oluşmadıysa komutu doğru klasörde çalıştırdığından emin ol. Hata olursa `fcode run` bunu çıktıda yazar.

Başka modlar da var. `auto` ve `full-access` kabuk işlerine izin verir. `approval-required` etkileşimli onay ister ve `fcode run` ile çalışmaz. İlk görev tek dosya bıraksın. Sonucu o zaman hemen görürsün. Uzun bir ilk görev sonucu görmeyi zorlaştırır.

## Düzenlemeyi geri al

`/undo` bir TUI komutudur. Az önceki oturuma bağlan:

```bash
fcode sessions
fcode attach <SESSION_ID>
```

Oturum açılınca `/undo` yaz ve Enter'a bas. En son düzenleme kontrol noktası geri yüklenir. Denemede oluşturulan dosya kaybolur.

Geri alma yalnızca kontrol noktalı düzenlemeleri kapsar. Kabuk komutlarının dışarıda bıraktığı izleri silmez. Bu yüzden ilk denemeyi boş bir klasörde yap.

Kontrol noktaları oturum, tur ve araç çağrısı başına saklanır. Değişikliği önce görmek istersen `/diff` yaz. Masaüstü uygulamasında aynı `/undo` komutu ve bir fark görünümü var. Görev sadece dosya okuduysa geri alınacak düzenleme olmaz.

## Sonraki adım

Artık döngü tamam: kur, kontrol et, bağla, çalıştır, geri al. İlk saatte tek bir oturum yeter. Sonra `/` ile başlayan komutlara ve panellere bak. Gerçek bir projede denemeden önce bir git dalı aç. Ya da boş bir deneme klasörü kullan.

Sonra ihtiyacın olan eklentileri ekle. v1.1.0'dan beri kurulu kullanıcı eklentisi `fcode plugins enable <id>` komutuna kadar kapalı kalır. [Eklentiler rehberi](https://ftooling.dev/fcode/extensions) MCP sunucularını ve paketleri anlatır. Ajan içindeki MCP bağlantısını görmek için [MCP katkılarım](/posts/mcp-ai-contributions/) yazısına bak. [Sağlayıcılar sayfası](https://ftooling.dev/fcode/providers) rota ayrıntılarını verir.

Kendi çalıştırıcını Linux'ta kuracaksan [runner yazım](/posts/github-actions-self-hosted-runner-tr/) iyi bir eşlikçi olur.

![Beş adım: kur, doctor çalıştır, model bağla, tek görev çalıştır, düzenlemeyi geri al](img/first-hour-steps.webp "İlk saat: kurulum, kontrol, bağlantı, görev ve geri alma")
