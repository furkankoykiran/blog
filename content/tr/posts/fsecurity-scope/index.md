---
title: "fsecurity Scope Guard: Listendekinin Dışına Çıkmaz"
description: "fsecurity, scope.toml dosyası dışındaki hiçbir adresi taramaz. Kendi test sayfanız için küçük bir kapsam dosyası, engellenenler ve aracın yapmayacakları."
date: 2026-12-30T08:26:42+03:00
slug: "fsecurity-scope-guard"
postType: project
repo: "ftooling/fsecurity"
tags: ["open-source", "security", "rust", "tooling"]
categories: ["Açık Kaynak"]
coverAlt: "Ağ isteği açılmadan önce katı izin ya da ret kontrolünden geçen fsecurity kapsam dosyası"
draft: false
---

fsecurity, kapsam dosyanda yazmayan hiçbir adresi test etmez. Kontrol olağan Rust kodudur; model ne kadar ikna edici cevap verirse versin bu kontrolü aşamaz. fsecurity, [fcode](https://github.com/ftooling/fcode) için kapsam sınırlı bir güvenlik denetimi paketidir ve [Scope Guard](https://github.com/ftooling/fsecurity/blob/main/docs/SCOPE_GUARD.md) herhangi bir soket açılmadan önce çalışır.

Bu rehber v0.1.0 Linux önizlemesini kullanır ve 2026-12-30'da `127.0.0.1` üzerindeki küçük bir sayfayla denendi. Yazıda `scope.toml` dosyasını, geçen ve reddedilen kontrolleri ve aracın neleri yapmayacağını bulacaksın. Yalnızca sahibi olduğun ya da yazılı izin aldığın sistemleri test et.

## Her hedefin kararını kapsam dosyası verir

Bir kodlama ajanından güvenlik açığı aramasını istersen bir bağlantıyı izleyebilir ya da yakındaki bir portu deneyebilir. İzinsiz bir sistemi test etmek başına gerçek iş açabilir. fsecurity bunun yerine `scope.toml` dosyasından başlar: alan adları, CIDR blokları, URL önekleri, metotlar ve yollar için katı bir izin listesi. Dosyanın dışındaki istek, soket açılmadan önce tipli bir hatayla reddedilir. Bilinmeyen anahtarlar, eksik hedefler, yinelenen adlar, hatalı CIDR değerleri, joker hataları ve bir alan adı ya da CIDR ile kapsanmayan URL önekleri dosya yüklenirken reddedilir. Sıfırdan yazmak istemezsen `fsecurity scope init --path scope.toml --mode active --loopback` komutu örnek hedefli bir başlangıç dosyası üretir; yer tutucu hedefi kendi sayfanla değiştir.

## Kendi test sayfan için küçük bir kapsam dosyası

Aşağıdaki dosya `127.0.0.1:8080` üzerinden sunulan bir sayfaya uyar. Bir deneme klasörü aç, içine `index.html` koy ve sayfayı `python3 -m http.server 8080 --bind 127.0.0.1` ile başlat. Bu dosyayı `scope.toml` olarak kaydet, sonra adı, portu ve yolları kendi sayfana göre değiştir.

```toml
schema_version = 1
engagement = "my-local-test"
mode = "active"
allow_loopback = true
allow_deep = false
allow_external_tools = false
max_rps = 2.0
timeout_ms = 5000
max_body_bytes = 1048576
max_requests = 20
methods = ["GET", "HEAD"]

[deny]
domains = ["*.internal"]
paths = ["/logout"]
methods = ["DELETE"]

[[targets]]
name = "local-test"
domains = ["127.0.0.1"]
cidrs = ["127.0.0.1/32"]
url_prefixes = ["http://127.0.0.1:8080/"]
methods = ["GET", "HEAD"]
excluded_paths = ["/admin/shutdown"]
```

Loopback hedefi için `allow_loopback = true` ve `cidrs = ["127.0.0.1/32"]` ikisi birlikte gerekir. `allow_deep` ve `allow_external_tools` kapalı kalır. `[deny]` listesi izin kurallarından önce kontrol edilir; `excluded_paths` belirli yol öneklerini kapatır.

## Denemeden önce kararı kontrol et

`scope check` hiçbir HTTP soketi açmaz, yani dosyayı düzenlerken güvenle çalıştırmak mümkün. Sabit bir IP için DNS sorgusu gerekmez; alan adları adreslerini sınıflandırmak için bir kez çözülür. Test sayfasında izinli URL geçti:

```console
$ fsecurity scope check --scope scope.toml http://127.0.0.1:8080/ --probe active
ALLOW GET http://127.0.0.1:8080/ -> target `local-test` pinned [127.0.0.1:8080] (rps 2)
$ fsecurity scope check --scope scope.toml http://127.0.0.1:8081/ --probe active
DENY [prefix_not_allowed] URL `http://127.0.0.1:8081/` is outside the allowlisted URL prefixes
$ fsecurity scope check --scope scope.toml http://127.0.0.1:8080/admin/shutdown --probe active
DENY [path_excluded] path `/admin/shutdown` is excluded from scope
```

Yerel sayfada `fsecurity probe http://127.0.0.1:8080/ --scope scope.toml --ledger ledger.sqlite --active` komutu SQLite kaydına beş bulgu yazdı; bunların arasında eksik güvenlik başlıkları vardı. Aynı kayıt `report --format md`, `sarif` ve `h1` komutlarına girdi olur.

![Dört adım: scope.toml yaz, URL'yi kontrol et, eşleşen hedefe izin ver, dosya dışını ve metadata adresini reddet](img/scope-decision-flow.webp "Kapsam dosyası herhangi bir soket açılmadan önce kontrol edilir")

## Bazı adresler dosyada yazsa bile engellenir

fsecurity yönlendirmeleri izlemez ve proxy kullanmaz. DNS sonucu istekten önce sabitlenir; böylece DNS rebinding hilesi bağlantıyı başka yere çeviremez. `169.254.169.254` gibi metadata uç noktaları her zaman engellenir, link-local adresler de her zaman reddedilir. Loopback ve özel ağ aralıkları hem açık bir bayrak hem de adresi kapsayan bir CIDR ister. `mode = "passive"` etkin probları durdurur, `allow_deep = false` derin kontrolleri kapatır. `nmap` ya da `ffuf` gibi dış araçlar `allow_external_tools = true` olana kadar kapalı kalır. Yollarda da aynı kural işler: ham ve en fazla dört kez yüzde kodlaması çözülmüş haller kontrol edilir; nokta parçaları, ters bölü, NUL baytı, çift eğik çizgi ya da kodlanmış eğik çizgi `path_traversal` ile reddedilir. Her HTTP isteği ve ölçülebilir dış araç çağrısı `max_requests` bütçesinden düşer.

Raporu da otomatik göndermez. Raporlar Markdown, SARIF 2.1.0 ya da insan incelemesi için HackerOne tarzı taslaklardır. Statik bulgular inceleme adayıdır; kanıt sayılmaz.

## Eklenti fcode içinde aynı korumayı kullanır

Aynı kurallar fsecurity bir fcode eklenti paketi olarak çalışırken de geçerlidir. `/sec-audit` varsayılan moddur, plan modunda çalışır ve salt okunur beyaz kutu denetimi yapar. `/hack` ve `/bounty` ask modunda başlar; fcode bir işlemden önce onay ister. Dört panel kapsam durumunu, bulguları, saldırı yüzeyini ve rapor işlemlerini gösterir; paneller yalnızca tanımlı komutlardan düz JSON alır. MCP sunucusu on tipli araç sunar ve şema kilidi kaydığında başlamayı reddeder. Paket erken aşamada: v0.1.0 Linux x86_64 önizlemesidir, diğer platformlarda kaynaktan derlenir.

## Kendi sayfanda dene

Deneme klasöründe küçük bir sayfa yap, tam kaynağı için bir kapsam dosyası yaz ve `probe` komutundan önce `scope check` çalıştır. Kontrol hayır diyorsa dosyayı düzelt ya da hedefe dokunma. Denetlenen klasör temiz kalsın diye kayıt dosyasını sayfa klasörünün dışında tut. Hazır olduğunda paketlerin nasıl yüklendiğini görmek için [eklentiler rehberine](https://ftooling.dev/fcode/extensions) bak; fsecurity'yi [API hız sınırlama rehberiyle](/posts/python-hiz-sinirla-api-throttling/) ve [açık kaynaktaki güvenlik düzeltmeleri](/posts/security-api-fixes/) yazımla karşılaştır. Kod ve dokümanlar [ftooling/fsecurity](https://github.com/ftooling/fsecurity) deposunda.
