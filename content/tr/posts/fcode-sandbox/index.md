---
title: "Yanlış Komut Çalışsa Bile Bilgisayarın Güvende Kalır mı?"
description: "Kodlama ajanı yanlış komut çalıştırsa bile bilgisayarın nasıl güvende kalıyor? İşletim sisteminin koyduğu sınırlar ve senin deneyebileceğin küçük bir şey."
date: 2026-12-30T01:10:00+03:00
slug: "fcode-sandbox-guvenlik"
postType: guide
tags: ["security", "rust", "tooling", "open-source", "devops"]
categories: ["Açık Kaynak"]
coverAlt: "Ajan isteğinin izin listesinden geçip her işletim sistemindeki kum havuzuna girdiğini gösteren şema"
draft: false
---

Bir kodlama ajanı senin bilgisayarında komut çalıştırabilir. Yanlış komutu seçerse ne olur? fcode'da cevabı ajanın kendisi vermez. [Sınırları senin yerine işletim sistemin çeker](https://ftooling.dev/fcode/security). Ben fcode'u geliştiriyorum. Gel şimdi bir komutun nerede durduğuna birlikte bakalım.

## Önce isim listesi, sonra kum havuzu

Kum havuzu (sandbox), programın yalnızca izin verdiğin yere dokunabildiği bir alandır. fcode önce komutun adını kısa bir izin listesiyle karşılaştırır. Ajanın istediği her şey doğrudan komut satırına gitmez.

Listede `cargo`, `git`, `gh` gibi bildiğin araçlar var. `ls`, `cat`, `grep`, `rg`, `wc` ve `diff` de listede. Tam yolu yazamazsın. Çalışma alanının içindeki bir dosyayı da gösteremezsin.

`bash`, `sh` ve `python` gibi yorumlayıcılar baştan yasak. `curl` ve `wget` de öyle; ağdan dosya indiremezsin. Listeyi açmak istersen bunu sen yaparsın: `FCODE_SHELL_ALLOWLIST` içine virgülle ayırarak ad eklersin.

Yıkıcı bir komut kalıbı görürse fcode reddeder. Komutun çalıştığı sürece temiz bir ortam verir. Her komutun 180 saniyesi var. Süre dolunca süreç kapanır, arkada beklemez.

Her iş önce günlüğe (journal) yazılır. Böylece ne istendiği sonradan da görünür. Durum `ask` ise motor çalıştırmadan önce sana sorar. Tek seferlik, oturumluk ya da ret diyebilirsin. Ret dersen komut hiç başlamaz.

Dosyalarda da yol kontrolü var. Yol çalışma alanının dışına çıkarsa kapı kapanır. Bozuk bir sembolik bağlantı ya da dışarıyı gösteren bir bağlantı da reddedilir. Yazma ancak onaydan sonra olur.

## Komut, işletim sisteminin kum havuzuna girer

İzin listesini geçen komut bir yardımcıya gider. Yardımcı, programı daha başlamadan kum havuzuna sokar. Senin iznin tek başına yetmez. İşletim sistemi de sınırları ayrıca tutar.

Linux'ta Landlock devreye girer: Linux'un kendi kum havuzu kuralı. Yazma yalnızca çalışma alanına ve salt okunur sistem köklerine olur. Sistem klasörlerinin içine yazılamaz.

macOS'ta Seatbelt devreye girer: Apple'ın eski kum havuzu kuralı. Yazma çalışma alanında, `.fcode-tmp` klasöründe ve aygıt dosyalarında olur. SSH ve bulut anahtarları okunamaz. `allow_network` kapalıysa ağ da kapanır.

Windows'ta AppContainer devreye girer: Windows'un uygulamayı koyduğu dar kum havuzu. Yazma izni çalışma alanına ve ayrılmış geçici klasöre gider. İstersen `internetClient` yeteneğini açarsın.

Kum havuzu kurulamazsa fcode komutu yine de çalıştırmaz. Yardımcı eksikse sonuç aynıdır. Komut 126 koduyla çıkar. Korumasız çalıştırma asla olmaz.

![İstenen komut izin listesinden ve yardımcıdan geçiyor; kum havuzu kurulursa içeride, kurulamazsa 126 ile duruyor](img/sandbox-gates.svg "İzin listesi, yardımcı ve üç işletim sisteminin kum havuzu; kurulamazsa 126 ile durur.")

Windows'ta bir ayrıntı kalıyor. AppContainer kendi profiline ve bazı ortak konumlara yine de erişebilir. Bu yüzden yazma sınırı çalışma alanı ve ayrılmış geçici klasör olarak kalır. Testler, sıradan kullanıcının geçici klasörlerine yazmanın reddedildiğini gösteriyor.

## İş yarıda kalırsa ne olur?

Bazen komut başladıktan sonra kesilir. O zaman geri alma sözü verilmez. İş `indeterminate` olarak kapanır; yani sonucun bilinmediği yazılır. Aynı iş bir daha çalıştırılmaz.

Dosyaya yazma çoktan bitmiş olabilir. Günlük bunu saklamaz, sonucu bilinmiyor diye yazar. Böylece gidip kendin kontrol edebilirsin.

`FCODE_DENY_SHELL` ayarı da sıkı durur. `0`, `false`, `no`, `off` ya da `allow` yazmadığın sürece komut çalıştırmak kapalıdır. Anlaşılmayan bir değer kabul edilmez.

## Kum havuzu neyi çözmez?

Kum havuzu erişimi sınırlar, kodu incelemez. İzinli `cargo`, `pnpm` ve `git` komutları projenin kendi derleme betiklerini çalıştırabilir. Bu yüzden yabancı bir depoyu güvenilmeyen girdi gibi gör.

Düşmanca kod için sanal makine kullan. Ya da kodu bir kapsayıcının içinde çalıştır. Günlük hesabınla deneme.

Model listesi ve eklenti yetenekleri ayrıca kontrol edilir. Bir şey reddedilirse iş orada durur. Daha zayıf bir yola düşülmez. Bu sınırlar v1.0.10 kodunda zaten var.

## Sen neyi deneyebilirsin?

Önce kendi izin listene bak. Gerçekten hangi derleme aracını kullanıyorsun? Hiç dokunmadıklarını listeden çıkar.

Sonra yabancı bir depoyu tek seferlik bir makinede aç. Komutun nereye yazabildiğini gözünle gör. Sınırın nerede olduğunu o zaman anlarsın.

Bütün ayrıntılar [fcode güvenlik sayfasında](https://ftooling.dev/fcode/security) duruyor. Uzun sözleşme depodaki `docs/SECURITY_MODEL.md` dosyasında.

Ek yalıtım için [Python uygulamasını Docker ile paketleme](/posts/docker-ile-python-uygulamasi-containerization/) yazısına bak. Güvenlik tarafını merak edersen [güvenlik ve API düzeltmeleri](/posts/security-api-fixes/) yazısını da oku.
