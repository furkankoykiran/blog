---
title: "fcode'un 1,27 ms Açılışı ve 4,1 MiB Belleği Nasıl Ölçüldü?"
description: "fcode benchmark sayfasındaki 1,27 ms sıcak açılış ve 4,1 MiB tepe RSS bir v1.0.6 CI koşusundan geliyor. Yöntem, tekrar komutları ve rakamların söylemedikleri."
date: 2026-12-30T01:00:00+03:00
slug: "fcode-benchmark-nasil-olculdu"
postType: guide
tags: ["rust", "performance", "testing", "ci-cd", "open-source"]
categories: ["Açık Kaynak"]
coverAlt: "Aynı CI koşusunda fcode'un açılış süresini ve belleğini daha uzun opencode çubuklarıyla karşılaştıran koyu renkli grafik"
draft: false
---

fcode'un benchmark sayfasındaki 1,27 ms sıcak açılış ve 4,1 MiB tepe RSS değeri bir v1.0.6 CI koşusundan geliyor; sayfa henüz v1.0.10 için koşu kaydedilmediğini söylüyor. Bu rakamları diğer CLI araçlarıyla aynı işte çalışan GitHub üzerinde barındırılan bir Ubuntu runner üretti. Ölçümü `bash scripts/bench-compare.sh` ile tekrarla; rakamlar model çalıştırmayı değil, `--version` açılışını ve belleği kapsıyor.

2026-12-30 tarihinde [yayımdaki benchmark sayfasına](https://ftooling.dev/fcode/benchmarks) bakarak hazırlanan bu yazı yöntemi, tam sayıları ve sayfanın listelediği sınırları anlatıyor. Ham örnekler depodaki `benchmarks/results.json` dosyasında duruyor.

## Benchmark sayfası neyi ölçüyor?

Sayfadaki her sayı, deponun release derlemesiyle GitHub üzerinde barındırılan runner'larda tek bir CI işinde ölçülmüş. Her araç aynı geçici işte, aynı işletim sisteminde ve dosya sisteminde, izole bir geçici `HOME` ya da `USERPROFILE` klasörünün içinde çalıştırılmış. Geliştirici bilgisayarı işin içinde yok.

Kaydedilen koşu 2026-12-23T17:46:35Z'de Ubuntu'da, 17:54:00Z'de Windows'ta `e1b15f2` commit'iyle alınmış. Ubuntu tarafı Linux x86_64 üzerinde `ubuntu-latest`, rustc 1.100.1 ve hyperfine 2.0.0 kullanmış. Windows tarafı Windows x64 üzerinde `windows-latest`, rustc 1.100.1 ve .NET `Stopwatch` kullanmış.

![Aynı CI koşusundan iki çubuk grafik: fcode 1,27 ms sıcak --version ve 4,1 MiB tepe RSS, opencode 105,09 ms ve 89,1 MiB](img/benchmark-bars.svg "Aynı v1.0.6 CI işinde fcode ve opencode; düşük olan daha iyi.")

Sıcak açılış Ubuntu'da üç ısınma ve on koşu kullanıyor; soğuk açılış ısınma olmadan beş koşu. Windows'ta açılış .NET `Stopwatch` ile ölçülmüş. Ana rakamlar şöyle: fcode'un Ubuntu'daki sıcak `--version` süresi 1,27 ms, Windows'ta 30,92 ms, Ubuntu tepe RSS değeri 4,1 MiB. Soğuk Ubuntu `--version` süresi 1,33 ms, kurulu Ubuntu binary boyutu 26,6 MB.

## Aynı ölçümü tekrar etmek

Sayfa bu dosyaları üreten komutları listeliyor. Ubuntu'da depo kökünde karşılaştırma betiğini çalıştır:

```bash
bash scripts/bench-compare.sh
```

Windows'ta PowerShell betiği kendi sonuç dosyasını yazar:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/bench-compare-windows.ps1 `
  -BinDir target\release -OutPath benchmarks\results-windows.json
```

Sayfa ham kanıtı `benchmarks/results.json` ve `benchmarks/harness-bench-v1.0.6.json` dosyalarına yazıyor. Eksik araçlar JSON'da ve tablolarda `N/A (not installed)` ya da `N/A (install failed)` olarak işaretleniyor. Hiçbir zaman tahmin edilmiyor. İki aracı karşılaştırırken aynı işletim sistemini ve dosya sistemini kullan.

## Rakip rakam aynı işten geliyor

Açılış tablosu o CI işinde ölçülen diğer CLI araçlarını da listeliyor. Ubuntu'da opencode 105,09 ms sıcak `--version` ve 89,1 MiB tepe RSS bildiriyor; fcode ise 1,27 ms ve 4,1 MiB. Bu sayılar ayrı bir testten değil, [aynı yayımdaki tablodan](https://ftooling.dev/fcode/benchmarks) ve [51396888809 numaralı CI koşusundan](https://github.com/ftooling/fcode/actions/runs/51396888809) geliyor.

Windows sütunu ayrı. Orada fcode'un sıcak `--version` süresi 30,92 ms, opencode'unki 174,26 ms. Sayfa ayrıca binary ve paket boyutlarını, soğuk açılış satırlarını ve bir özellik tablosunu gösteriyor. Bu tablo yüzeyleri karşılaştırıyor, her özelliğin gecikmesini ölçmüyor.

## Bu rakamlar neyi söylemiyor?

Birincisi, ölçümün sürümü v1.0.6. Doküman başlığı v1.0.10 gösteriyor, ama benchmark sayfası v1.0.10 üzerinde henüz koşu kaydedilmediğini yazıyor. Sayfadaki hiçbir sayı tahmin değil.

İkincisi, `peak_rss_bytes` CLI `--version` sürecinin tepe RSS değeri, daemon'un boşta bellek ölçüsü değil. Windows'ta npm shim'ları gerçek runtime giriş noktasına çözülüyor ve ince başlatıcı kabukları alt süreç ağacıyla birlikte örnekleniyor. Daemon ölçüleri ayrı: Ubuntu'da boşta 15,1 MiB, on oturumla 16,1 MiB.

Üçüncüsü, bunlar tek süreçli CLI ölçümleri. Sayfa bunların her özelliğin aynı gecikmede çalıştığı iddiası olmadığını söylüyor. Mikro benchmark'lar yalnızca adı geçen kod yollarını ölçüyor ve model çıkarım süresini dışarıda bırakıyor.

Son olarak runner'lar paylaşılan, anlık yükselen bulut sanal makineleri. Mutlak sayılar runner nesliyle değişebilir; iddia aynı runner'daki eşleştirilmiş karşılaştırma. Sayfada Ubuntu'da saniyede 46.269 hash düzenlemesi gibi iç ölçüler de var, ama bunlar açılış sayısı değil.

## Geri kalanına nereden bakılır?

Tam ortam tablosu, soğuk açılış satırları, binary ve paket boyutları ve özellik karşılaştırması [fcode benchmark sayfasında](https://ftooling.dev/fcode/benchmarks). Ölçüm düzeninin daha geniş CI bağlamı için [GitHub Actions self-hosted runner rehberime](/posts/github-actions-self-hosted-runner-tr/) bak. Açılışın ötesinde yavaş bir programı profillemek için [Python performans profilleme yazısına](/posts/python-performans-profiling-optimizasyon/) göz at.
