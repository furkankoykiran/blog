---
title: "Chrome'u Kısa Yolla Açmak Çerezleri Siliyor"
description: "Chrome'u Windows'un 8.3 kısa yoluyla bir kez açmak çerezleri silebilir. Kısayollarında PROGRA~1 ara, neden olduğunu öğren ve açık Chromium kaydına bak."
date: 2026-12-30T01:20:00+03:00
slug: "chromium-kisa-yol-cerezler"
postType: contribution
tags: ["security", "web", "tooling", "testing"]
categories: ["Açık Kaynak"]
coverAlt: "Kısa yolla başlatılan Chrome'da 20 çerezden 0'ı kalıyor; uzun yolda 20'si de duruyor"
draft: false
---

Chrome'u Windows'un 8.3 kısa yoluyla bir kez açmak çerezlerini silebilir ve eklentilerini sıfırlayabilir. Önce kendi kısayollarına bak: Windows'ta kısayola sağ tıkla, Özellikler penceresinde Hedef alanını oku. Orada `PROGRA~1` görüyorsan yolu uzun haliyle değiştir. Başlat menüsü ve görev çubuğu kısayollarına da bak; Hedef alanındaki tırnak işaretlerini koru.

Aynı şeyi tarayıcıyı başlatan betiklerde, zamanlanmış görevlerde ve araç ayarlarında da ara. 8.3 kısa yolu, Windows'un uzun klasör adlarını kısaltmak için kullandığı eski bir yöntem. Kısa yollar boşluk içermediği için eski betiklerde ve araç ayarlarında hâlâ görülür. `C:\Program Files\Google\Chrome\Application\chrome.exe` yolu kısa yazımda `C:\PROGRA~1\Google\Chrome\APPLIC~1\chrome.exe` oluyor. İki yol da aynı dosyayı gösteriyor, yine de Chrome bunu ayırt edemiyor. Kısayolları ve betikleri tam uzun yolda tut, Chrome'u normal yoldan aç ve `~1` kısa yolunu gerçek profilde hiç deneme.

## Kısa yol neden çerezleri siliyor?

Chrome korumalı çerezleri App-Bound Encryption ile saklıyor. Bu şifreleme, çerez anahtarını tarayıcının yoluna bağlıyor; Windows servisi anahtarı verirken çağıran programın yoluna bakıyor. Kayıtlı yol uzun yolu gösteriyor. Kısa yolla açılan süreç ise kısa yolu bildiriyor. Servis iki metni bayt bayt karşılaştırıyor ve eşleşmeyi bulamıyor.

Servis bilinmeyen yol için anahtarı reddediyor. Bu bir güvenlik açığı değil; anahtar verilmediği için çerez içeriği de dışarı çıkmıyor. Ama Chrome anahtarın neden gelmediğine bakmıyor. Tek bir çerezi açamayınca o sitedeki bütün çerezleri siliyor. Eklentiler ve diğer korumalı ayarlar da imzalarını okuyamadığı için sıfırlanıyor.

Denemede 20 test çerezi vardı. Arada bir kez kısa yolla başlatılan profilde 20 çerezden 0'ı kaldı ve eklentiler sıfırlandı. Aynı adım uzun yolla yapıldığında 20 çerezden 20'si de duruyordu.

![Kısa yolla başlatılan Chrome'da 20 çerezden 0'ı kalıyor; uzun yolda 20'si de duruyor](img/short-path-cerezler.svg "Kısa yol çerezleri siliyor, uzun yol koruyor.")

## Hangi tarayıcılar etkileniyor?

[Chromium kaydı 601282989](https://issues.chromium.org/issues/601282989) bu davranışı anlatıyor. Kayıtta Chrome 159.0.8154.59 stable, Windows Server 2025'te bütün kullanıcılar için kurulu olarak geçiyor. Windows 11'de Brave 1.101.68 de veriyi aynı şekilde kaybediyor. Edge 159.0.4402.55 kısa yolla açılınca çerezleri okuyamıyor, ama saklıyor; sonraki normal açılışta 20 çerez de yerinde oluyor. Yani Edge'de veri kaybı olmuyor.

2026-12-30 itibarıyla Chromium kaydı açık ve durum güncellemesi yok. Kayıt, aynı davranış için bir Brave raporuna da bağlantı veriyor. İlgili Chromium kayıtları arasında 394919677, 587042712 ve 575543754 var.

## Kendin nasıl denersin?

Deneme varsayılan profili sildiği için tek kullanımlık bir makinede yapılmalı. Bir de betiği çalıştırmak için App-Bound Encryption'ın varsayılan profilde açık olması gerekiyor; diğer profillerde bu koruma kapalı. [Tekrar deposundaki](https://github.com/furkankoykiran/chromium-short-path-data-loss) `repro.py` betiği de bunu söylüyor.

Hazır bir yol istersen depodaki GitHub Actions iş akışı temiz bir Windows Server 2025 makinesinde her tarayıcı durumu için dört açılış yapıyor. Depoyu fork'ladıktan sonra yaklaşık altı dakikada bitiyor. Çalışma kayıtları deponun GitHub Actions sayfasında duruyor.

Ayrıntılar [Chromium kaydı 601282989](https://issues.chromium.org/issues/601282989) sayfasında ve [chromium-short-path-data-loss](https://github.com/furkankoykiran/chromium-short-path-data-loss) deposunda. Windows yol işlemleri için [dosya diyaloğu sağ tık menüsü](/posts/windows-dosya-diyaloglarinda-sag-tik-menusu/) yazısına, güvenlik tarafı için [güvenlik ve API düzeltmeleri](/posts/security-api-fixes/) yazısına bak. Rust ajan araçları notlarını [ftooling.dev](https://ftooling.dev/) üzerinde yayınlıyorum.

## Kodda asıl sebep ne?

Chrome 159.0.8154.59'da `chrome/elevation_service/caller_validation.cc` içindeki `ValidatePath`, kayıtlı yolu `QueryFullProcessImageNameW` sonucuyla bayt bayt karşılaştırıyor. Kısa yolla açılan süreç kısa yolu döndürünce kontrol `kValidationDidNotPass` oluyor. `app_bound_encryption_provider_win.cc` bunu `kTemporarilyUnavailable` olarak eşliyor. `sqlite_persistent_cookie_store.cc` ise nedeni yok sayıp eTLD grubundaki bütün çerezleri düşürüyor. eTLD grubu, bir sitenin bütün çerezlerini kapsıyor.

Kayıttaki öneri iki parçalı: karşılaştırmadan önce iki yolda da `GetLongPathNameW` çağırmak ve anahtar geçici olarak yokken çerezleri silmemek ya da izlenen tercihleri sıfırlamamak. Depo, ikinci değişikliğin anahtarın başka bir açılışta kısa süreliğine eksik olduğu durumlara da yardım ettiğini söylüyor.
