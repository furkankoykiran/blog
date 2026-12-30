---
title: "Chrome 8.3 Kısa Yoluyla Açılınca Çerezleri Neden Siliyor?"
description: "Chrome'u Windows 8.3 kısa yoluyla bir kez açmak 20 çerezden 0'ını bırakıp eklentileri sıfırladı. Chromium kaydı açık; nedeni App-Bound Encryption yol kontrolü."
date: 2026-12-30T01:20:00+03:00
slug: "chromium-kisa-yol-cerezler"
postType: contribution
tags: ["security", "web", "tooling", "testing"]
categories: ["Açık Kaynak"]
coverAlt: "Chrome'un kısa yol başlatmasında 20 çerezin kaybolduğunu, uzun yolda 20'sinin kaldığını gösteren şema"
draft: false
---

Chrome'u Windows'un 8.3 kısa yoluyla bir kez başlatmak çerezleri silebilir ve eklentileri sıfırlayabilir. Hata Chromium 601282989 kaydında açık; nedeni App-Bound Encryption içindeki bir bayt karşılaştırması. Bu yazı herkese açık üretim adımlarını, rakamları ve kısayollarda neye bakılacağını anlatıyor. Yalnızca Chromium kaydı ile ona bağlı herkese açık tekrar deposundaki bilgiler kullanılıyor; ikisine de 2026-12-30'da bakıldı.

## Üç adımlık deneme her şeyi kaybettiriyor

Deneme varsayılan profili sildiği için tek kullanımlık bir makinede yapılmalı. Chrome'u normal aç, kalıcı çerezler oluştur, bir eklenti kur ve Chrome'u kapat. Sonra bir kez `C:\PROGRA~1\Google\Chrome\APPLIC~1\chrome.exe` yoluyla açıp kapat. Ardından Chrome'u yeniden normal başlat.

İki yol da aynı dosyayı gösterdiği için hiçbir şeyin kaybolmaması gerekiyor. Ama 20 test çerezinden 0'ı kalıyor ve eklentiler sıfırlanıyor. Orta adımda uzun yol kullanıldığında 20 çerezden 20'si de duruyor.

Kayıtta Chrome 159.0.8154.59 stable sürümü, Windows Server 2025'te tüm kullanıcılar için kurulu olarak geçiyor. Windows 11'de Brave 1.101.68 de veriyi aynı şekilde kaybediyor. Edge 159.0.4402.55 kısa yol başlatmasında çerezleri okuyamıyor, ama onları saklıyor ve sonraki normal başlatmada 20 çerezden 20'si yine yerinde oluyor.

Depodaki tekrar iş akışı, temiz bir Windows Server 2025 GitHub Actions makinesinde her tarayıcı durumu için dört başlatma yapıyor. Depoyu fork'ladıktan sonra iş akışı yaklaşık altı dakika sürüyor. Böylece gerçek bir profili riske atmadan kontrol tekrarlanabiliyor.

![Chrome'da üç adımlı deneme: kısa yol başlatması 20 çerezden 0'ını bırakıyor, uzun yol 20'sini de koruyor](img/short-path-cerezler.svg "Kısa yol başlatması 20 test çerezini de kaybediyor; uzun yol 20'sini de koruyor.")

## Bayt karşılaştırması geçici anahtar aramasını bozuyor

Chrome korumalı çerezleri App-Bound Encryption ile saklıyor; bu şifreleme doğrulamayı tarayıcı yoluna bağlıyor. Bir Windows servisi anahtarı veriyor ve çağıranın yolunu kayıtlı yolla karşılaştırıyor. 159.0.8154.59 sürümünde `chrome/elevation_service/caller_validation.cc` içindeki `ValidatePath`, kayıtlı yolu `QueryFullProcessImageNameW` sonucuyla bayt bayt karşılaştırıyor. Kısa yolla başlayan süreç kısa yolu geri döndürüyor ve kontrol `kValidationDidNotPass` sonucunu veriyor.

`app_bound_encryption_provider_win.cc` bu sonucu `kTemporarilyUnavailable` olarak eşliyor. Sonra `net/extras/sqlite/sqlite_persistent_cookie_store.cc` nedeni yok sayıyor ve bir çerez çözülemediğinde eTLD grubundaki bütün çerezleri siliyor. Bir eTLD grubu tek bir sitenin çerezlerini kapsıyor; tek başarısız okuma hepsini etkiliyor. Korumalı ayarların imzaları da okunamıyor, bu yüzden eklentiler ve diğer korumalı ayarlar sıfırlanıyor.

## Kayıttaki öneri iki katmanı düzeltiyor

Rapor, karşılaştırmadan önce iki yolda da `GetLongPathNameW` çağrılmasını öneriyor. Ayrıca şifreleme anahtarı yalnızca geçici olarak kullanılamıyorken Chrome'un çerezleri silmemesi ve izlenen tercihleri sıfırlamaması gerektiğini söylüyor. İlgili Chromium kaydı 394919677 da geçici hataların veri silmemesi gerektiğini anlatıyor. Depo, ikinci değişikliğin anahtarın başka bir başlatmada kısa süreliğine eksik olduğu durumlara da yardım ettiğini yazıyor.

2026-12-30 itibarıyla kayıt açık ve durum güncellemesi yok. İlgili kayıtlar arasında Chromium 587042712 ve 575543754 var. Kayıt aynı davranış için bir Brave raporuna da bağlantı veriyor. Depo bunu veri kaybı hatası olarak adlandırıyor: servis bilinmeyen yol için anahtarı reddediyor, yani hata çerez içeriğini açığa çıkarmıyor.

## Kısayollarda ve betiklerde PROGRA~1 ara

Herkese açık tekrar deposunda etkilenen makineler için kısa bir liste var. Tarayıcıyı başlatan kısayollarda, betiklerde ve araç ayarlarında `PROGRA~1` geçip geçmediğine bak, sonra kısa yolu uzun yolla değiştir. Kısa yollar boşluk içermediği için betiklerde sık kullanılıyor.

Depodaki `repro.py` betiği App-Bound Encryption'ın varsayılan profilde açık olmasına dayanıyor; diğer profillerde bu koruma kapalı. Bu yüzden deneme varsayılan profili siliyor ve depo yalnızca tek kullanımlık makine kullanılmasını söylüyor. Tekrar kayıtları deponun GitHub Actions çalışmalarında duruyor.

## Hatayı buradan takip et

Özgün rapor [Chromium kaydı 601282989](https://issues.chromium.org/issues/601282989) sayfasında, tekrar ayrıntıları [chromium-short-path-data-loss](https://github.com/furkankoykiran/chromium-short-path-data-loss) deposunda. Windows yol işlemleri için [dosya diyaloğu sağ tık menüsü](/posts/windows-dosya-diyaloglarinda-sag-tik-menusu/) yazısına, başka bir güvenlik yazısı için [güvenlik ve API düzeltmeleri](/posts/security-api-fixes/) sayfasına bak. Rust ajan araçları notlarını da [ftooling.dev](https://ftooling.dev/) üzerinde yayınlıyorum.
