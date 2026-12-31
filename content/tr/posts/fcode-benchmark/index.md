---
title: "fcode'un 1,27 ms Açılışı ve 4,1 MiB Belleği Nasıl Ölçüldü?"
description: "1,27 ms açılış ve 4,1 MiB tepe bellek bir GitHub Actions işinden geliyor. Ölçümün nasıl tekrarlanacağını ve bu rakamların neleri kanıtlamadığını burada gör."
date: 2026-12-30T01:00:00+03:00
slug: "fcode-benchmark-nasil-olculdu"
postType: guide
tags: ["rust", "performance", "testing", "ci-cd", "open-source"]
categories: ["Açık Kaynak"]
coverAlt: "Aynı CI koşusunda fcode'un açılış süresini ve belleğini daha uzun opencode çubuklarıyla karşılaştıran koyu renkli grafik"
draft: false
---

fcode 1,27 milisaniyede açılıyor. [Bir göz kırpma](https://en.wikipedia.org/wiki/Blinking) bundan yaklaşık yüz kat uzun sürüyor, yani bu açılışı gözün bile fark etmez. Açılış ve bellek tek bir GitHub Actions işinde kayda geçti ve fcode'u ben geliştiriyorum.

## Bu iki sayı nasıl alındı?

CI, kodu her değişiklikte temiz bir makinede derleyip test eden otomatik düzendir. Önceki çalıştırmanın izleri bu sayılara karışmaz. Her ikisi de aynı geçici makinede kayda geçti.

HOME klasörü, programların ayarlarını ve önbelleğini tuttuğu yerdir. Ölçüm onu geçici bir klasöre taşıdığı için her araç sıfır ayarla başlar.

Araçlar sırayla çalıştı. Önceki komutların bıraktığı dosyalar hiçbir sonucu etkilemedi.

Masaüstü bilgisayar hiçbir ölçüme girmiyor. Her sayı sıfırdan kurulan geçici bir makineden geliyor.

[Aynı tabloda](https://ftooling.dev/fcode/benchmarks) opencode 105,09 ms, fcode 1,27 ms. Bu ikisi [o işin kaydında](https://github.com/ftooling/fcode/actions/runs/51396888809) yan yana duruyor; ayrı bir testten gelmiyor.

4,1 MiB ise komut çalışırken tuttuğu en büyük bellektir. Buna RSS denir: işletim sisteminin o süreç için gördüğü zirve değer.

![Aynı CI işinde fcode 1,27 ms açılış ve 4,1 MiB bellek, opencode 105,09 ms ve 89,1 MiB ile karşılaştırılıyor](img/benchmark-bars.svg "Aynı v1.0.6 CI işinde fcode ve opencode; küçük olan daha iyi.")

`--version` komutu sürüm numarasını gösterip çıkar. Proje açmaz, dosya okumaz ve model çağırmaz; bu yüzden ölçüm küçük kalır ve her seferinde aynı yere düşer.

## Sıcak açılış ile soğuk açılış ne fark eder?

Sıcak açılışta komut önce birkaç kez çalıştırılır, sonra süre alınır. İlk çalıştırma dosyaları önbelleğe doldurur; ikincisi bu yüzden daha hızlıdır.

Soğuk açılışta bu hazırlık yoktur; program daha önce hiç açılmamış gibi ölçülür. Fcode iki ölçümü de veriyor.

İki değer bu ölçümde birbirine çok yakın. Yani dosya önbelleği açılışı gözle görülür şekilde yavaşlatmıyor.

İlk kez program açan biri için soğuk açılış daha gerçekçidir. İkinci açılıştan sonra aradaki fark kaybolur. Yani gün içinde tekrar tekrar açtığında açılış süresi değişmez.

Kaç kez çalıştırıldığı ve sürenin nasıl alındığı [ölçümün yanında](https://ftooling.dev/fcode/benchmarks) görünür. Soğuk açılış satırı da aynı tabloda yer alır.

## Sen de aynı sonucu alır mısın?

Sonucu üreten komut tek satır. Depo kökünde çalıştır:

```bash
bash scripts/bench-compare.sh
```

Birkaç dakika sürer ve ham örnekleri `benchmarks/results.json` dosyasına yazar. Eksik bir alet varsa o satır `N/A` kalır, hiçbir sayı tahmin edilmez.

Dosyada her koşunun süresi ayrı ayrı durur; medyanı kendin de hesaplarsın. Ölçümü ikinci kez çalıştırman ilk sonucu değiştirmez.

Windows'ta karşılığı `scripts/bench-compare-windows.ps1` dosyası; sonuçlarını kendi dosyasına yazar. İki aracı kıyaslarken aynı sistemde çalıştırmak şart; aksi hâlde sonuç tutmaz.

Kendi makinende çıkan sayı farklı olur. Önemli olan yöntemin aynı kalması; aynı sayıyı kendi bilgisayarında beklememen. Yani farklılık hata değil, beklenen bir durum.

Ölçülen şey komutun açılışı ve belleği. Model çalıştırmak bu ölçümün dışında kalır.

## Bu ölçüler nereye kadar güvenilir?

Rakamlar v1.0.6 sürümünden; v1.0.10 için henüz bir ölçüm yok. Tablodaki her değer o işin çıktısı; hiçbiri tahmin edilmemiş.

Bu ölçüler tek bir süreçten, komut satırından alınıyor. Özelliklerin aynı hızda olduğunu kanıtlamaz; ayrıca modelin düşünme süresini de saymaz.

Makineler paylaşılan bulut makineleri; makine yenilendiğinde mutlak sayılar değişebilir. Tabloyu bu yüzden aynı satırdaki iki değeri karşılaştırarak okursun.

Tek bir sütuna bakmak yanıltır. Asıl karşılaştırma aynı makinede, aynı işte yapılır.

Açılışın dışında kalan her şey ayrı satırlarda. Arka planda duran yardımcı süreç (daemon) için de ayrı bir ölçüm var; o değer açılış sayısına dahil değil.

Aynı sayılar başka bir günde aynı işte tekrar çıkmayabilir. Tek bir koşuyu genel performans kanıtı saymak da bu yüzden doğru olmaz.

## Bundan sonra ne okuyayım?

CI kurulumunun tüm ayrıntıları [GitHub Actions rehberimde](/posts/github-actions-self-hosted-runner-tr/) duruyor. Yavaş bir programın süresinin nereye gittiğini [Python profillemesi yazımda](/posts/python-performans-profiling-optimizasyon/) adım adım arıyoruz.
