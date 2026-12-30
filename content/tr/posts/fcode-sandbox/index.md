---
title: "fcode Tehlikeli Bir Shell Komutunu Nasıl Durduruyor?"
description: "fcode izinli komutu işletim sistemi sandbox'ında çalıştırır: Landlock, Seatbelt veya AppContainer. Kurulum hatasında çıkış 126; sınırlar güvenlik sayfasında."
date: 2026-12-30T01:10:00+03:00
slug: "fcode-sandbox-guvenlik"
postType: guide
tags: ["security", "rust", "tooling", "open-source", "devops"]
categories: ["Açık Kaynak"]
coverAlt: "Ajan komutunun allowlist'ten geçip Landlock, Seatbelt veya AppContainer sandbox'ına girdiğini gösteren şema"
draft: false
---

fcode tehlikeli bir komutu doğrudan shell'e vermez. Ajanın çalıştırmak istediği program kısa bir allowlist'e uymak zorunda; izin verilen program da işletim sistemi sandbox'ının içinde çalışır: Linux'ta Landlock, macOS'ta Seatbelt, Windows'ta AppContainer. Sandbox yardımcısı yoksa veya kurulum başarısız olursa komut 126 koduyla çıkar ve korumasız hiç çalışmaz.

Bu anlatım tek bir `run_command` isteğini herkese açık v1.0.10 güvenlik modelinden geçiriyor. [Güvenlik sayfasının](https://ftooling.dev/fcode/security) kapılar, sandbox'lar ve aynı sayfanın yazdığı sınırlar hakkında söyledikleriyle sınırlı.

## Tehlikeli komut daha başlamadan durur

Her yan etki daemon tarafındaki bir kapıdan geçiyor ve istek dağıtımdan önce journal'a yazılıyor. Shell kapısı dar:

- Program düz bir allowlist adı olmak zorunda: `cargo`, `rustc`, `git`, `gh`, `just`, `make`, `pnpm`, `npm`, `ls`, `cat`, `grep`, `rg`, `od`, `wc`, `diff` gibi.
- Mutlak yollar ve workspace içindeki binary'ler reddediliyor.
- `bash`, `sh`, `cmd`, `powershell`, `python`, `node`, `perl`, `ruby`, `php` gibi doğrudan yorumlayıcılar ve `curl`, `wget` varsayılan olarak yasak.
- `FCODE_SHELL_ALLOWLIST` listeyi açıkça genişletiyor; virgülle ayrılmış adlar alıyor.
- Yıkıcı desenler reddediliyor, alt sürecin ortamı temizleniyor ve komuta `kill_on_drop` ile sert 180 saniye zaman aşımı uygulanıyor.

Oturum izin modları ayrıca kontrol ekliyor. `ask` modunda motor `ApprovalRequested` yazıyor ve Allow once, Allow session ya da Deny kararını bekliyor. Ret kararı dağıtımdan önce durduruyor. Sayfa izin modunun ve onayın sandbox'ın yerine geçmediğini söylüyor; ikisi de uygulanmaya devam ediyor.

Dosya araçları da yol politikasına uyuyor. Dağıtıcı var olan yolları `canonicalize` ile çözüyor, kanonik oturum workspace'i dışına çıkan traversal'ı reddediyor, kırık symlink'leri ve kök dışına giden symlink hedeflerini reddediyor ve yazmayı ancak yetkilendirmeden sonra yapıyor.

## Yardımcı komutu işletim sistemine teslim eder

Yerel shell komutları `fcode-daemon sandbox-exec` yardımcısı üzerinden çalışıyor. Yardımcı, program başlamadan önce işletim sisteminin sınırlarını kuruyor:

- Linux: Landlock yazmayı workspace'e ve salt okunur sistem köklerine sınırlıyor.
- macOS: Seatbelt, `/usr/bin/sandbox-exec` üzerinden bir SBPL profili çalıştırıyor. Workspace, `workspace/.fcode-tmp` ve null/terminal aygıtları dışındaki her yere yazmayı reddediyor; SSH ve bulut kimlik klasörleriyle fcode config depolarının okunmasını engelliyor; `allow_network` false olduğunda ağı kapatıyor.
- Windows: her workspace için bir AppContainer profili, yazma ACL'lerini yalnızca workspace ve kapsamlı geçici klasöre veriyor, isteğe bağlı `internetClient` yeteneğini ekliyor. `PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES` ile başlatıyor ve kapanınca sonlandıran Job Object ile temizliyor.

![Komut shell allowlist'inden ve yardımcıdan geçip Landlock, Seatbelt veya AppContainer'a giriyor; kurulum hatası 126 ile çıkıyor](img/sandbox-gates.svg "Shell kapısı ve üç işletim sistemi sandbox'ı; kurulum hatası 126'da durur.")

Windows'ta AppContainer'ın kendi profil deposuna ve `ALL APPLICATION PACKAGES` izni veren konumlara standart erişimi kalıyor. Sayfa, CI kaçış testinin workspace dışındaki normal kullanıcı geçici klasörlerinin reddedildiğini doğruladığını söylüyor.

## Başarısızlık ve iptal görünür kalır

Eksik yardımcılar veya yerel sandbox kurulum hatası, komutu korumasız çalıştırmadan 126 koduyla çıkıyor. `FCODE_DENY_SHELL` da kapalı tarafa düşüyor: `0`, `false`, `no`, `off` veya `allow` dışındaki her değer shell'i kapatıyor.

İptal, işlem başladıktan sonra elinden gelenin en iyisiyle yapılıyor. Kesilen bir iş `indeterminate` olarak kapatılıyor ve bir daha çalıştırılmıyor. Senkron bir dosya değişikliği yine de tamamlanmış olabilir; journal geri alındığını iddia etmek yerine sonucun bilinmediğini yazıyor.

## Güvenlik sayfasının yazdığı sınırlar

Sayfa plan yaparken hesaba katılacak sınırları açıkça yazıyor. `cargo`, `pnpm`, `git` gibi izinli build araçları projenin kendi build betiklerini çalıştırabiliyor. Landlock, Seatbelt ve AppContainer dosya sistemi ve ağ erişimini sınırlıyor, ama kodu incelemiyor. Güvenilmeyen depolara güvenilmeyen girdi gibi davranmak ve karşıt kod için sanal makine ya da container kullanmak gerekiyor.

Windows'ta yukarıdaki AppContainer standart erişimi kalıyor; yani yazma sınırı workspace ve kapsamlı geçici klasör, profilin ulaşabildiği her konum değil. İptal de yukarıda anlatıldığı gibi bir işlemi belirsiz bırakabiliyor.

Model allowlist'i ve plugin yetenek sandbox'ı başka kapılar ekliyor; reddedilen bir çözüm ya da eksik yetenek, işlemi daha zayıf bir yola düşürmek yerine durduruyor. Sayfa bu sınırların v1.0.10 kodunda var olduğunu, yol haritasında olmadığını söylüyor.

## Ayrıntılar ve ilgili yazılar

Tam sözleşme depodaki `docs/SECURITY_MODEL.md` dosyasında, özeti [fcode güvenlik sayfasında](https://ftooling.dev/fcode/security). İlgili okuma için [güvenlik ve API düzeltmelerine](/posts/security-api-fixes/) ve container'ın verdiği ek yalıtım için [Python uygulamasını Docker ile paketleme yazısına](/posts/docker-ile-python-uygulamasi-containerization/) bak.
