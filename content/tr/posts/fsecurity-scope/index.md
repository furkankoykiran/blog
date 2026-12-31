---
title: "fsecurity: Listende Olmayan Adrese Hiç Gitmez"
description: "fsecurity, scope.toml dosyanın dışındaki adrese bağlanmaz. Kendi test sayfan için küçük bir kapsam dosyası ve deneme adımları."
date: 2026-12-30T08:26:42+03:00
slug: "fsecurity-scope-guard"
postType: project
repo: "ftooling/fsecurity"
tags: ["open-source", "security", "rust", "tooling"]
categories: ["Açık Kaynak"]
coverAlt: "Ağ isteği açılmadan önce katı izin ya da ret kontrolünden geçen fsecurity kapsam dosyası"
draft: false
---

Bir yapay zekâdan "sitemi güvenlik için test et" diye istersen, yanlış siteye de gidebilir. fsecurity buna izin vermez: izin listende olmayan adrese hiç bağlanmaz.

fsecurity, [fcode](https://github.com/ftooling/fcode) için kapsamı belli bir güvenlik denetimi paketidir. [Scope Guard](https://github.com/ftooling/fsecurity/blob/main/docs/SCOPE_GUARD.md) kontrolü, ağ bağlantısı açılmadan önce çalışır. Bu kontrol normal Rust kodudur. Model ne kadar ikna edici konuşursa konuşsun, bu kapıyı aşamaz.

Bu rehber v0.1.0 Linux önizlemesini anlatır. 2026-12-30'da `127.0.0.1` üzerindeki küçük bir sayfayla denedim. Buradaki komutlar o denemeden gelir. Yalnızca sahibi olduğun ya da yazılı izin aldığın sistemleri test et.

## Kararı scope.toml verir

Bir kodlama ajanı güvenlik açığı ararken bir bağlantıyı izleyebilir. Yakındaki bir portu da deneyebilir. İzinsiz bir sistemi test etmek başına gerçek iş açabilir.

fsecurity işe `scope.toml` dosyasıyla başlar. Bu dosya izin verdiğin adresleri ve yolları tek tek sayar. Dışarıda kalan istek, bağlantı açılmadan hata döner. Yanlış yazılmış bir anahtar ya da eksik hedef, dosya yüklenirken reddedilir.

Hazır bir başlangıç istersen şu komutu çalıştır:

```bash
fsecurity scope init --path scope.toml --mode active --loopback
```

Komut örnek bir dosya yazar. Yer tutucu hedefi kendi sayfanla değiştir.

## Kendi sayfan için on satırlık dosya

Aşağıdaki örnek `127.0.0.1:8080` üzerindeki bir sayfaya uyar. Deneme klasörüne bir `index.html` koy. Sayfayı şu komutla aç:

```bash
python3 -m http.server 8080 --bind 127.0.0.1
```

Dosyayı `scope.toml` olarak kaydet. Sonra adı, portu ve yolları kendi sayfana göre değiştir.

```toml
schema_version = 1
engagement = "my-local-test"
mode = "active"
allow_loopback = true
max_rps = 2.0
methods = ["GET", "HEAD"]

[[targets]]
name = "local-test"
domains = ["127.0.0.1"]
cidrs = ["127.0.0.1/32"]
url_prefixes = ["http://127.0.0.1:8080/"]
excluded_paths = ["/admin/shutdown"]
```

`mode = "active"` aktif denemeleri açar. Sadece izlemek istersen `passive` yaz.

Yerel adres için `allow_loopback` ve `cidrs` ikisi birden gerekir. Tek başına bayrak yetmez. `methods` satırı yalnızca `GET` ve `HEAD` isteklerine izin verir. `excluded_paths` ise dokunulmayacak yolu kapatır.

Bir `[deny]` bölümü de ekle. İzin kurallarından önce okunur. Örneğin `paths = ["/logout"]` o yolu kapatır.

## Önce kontrol et, sonra dene

`scope check` hiçbir ağ bağlantısı açmaz. Dosyayı düzenlerken güvenle çalıştırmak mümkün. Sabit IP için DNS bile sormaz.

Alan adı yazarsan bir kez çözülür ve isteğe sabitlenir. Böylece bağlantı başka adrese kaymaz.

```console
$ fsecurity scope check --scope scope.toml http://127.0.0.1:8080/ --probe active
ALLOW GET http://127.0.0.1:8080/ -> target `local-test` pinned [127.0.0.1:8080] (rps 2)
$ fsecurity scope check --scope scope.toml http://127.0.0.1:8081/ --probe active
DENY [prefix_not_allowed] URL `http://127.0.0.1:8081/` is outside the allowlisted URL prefixes
$ fsecurity scope check --scope scope.toml http://127.0.0.1:8080/admin/shutdown --probe active
DENY [path_excluded] path `/admin/shutdown` is excluded from scope
```

İlk satır hedefi ve sabitlenen adresi gösterir. Ayrıca saniyedeki istek sınırını yazar. Son iki satır farklı kapılarda durur. Biri başka port, öteki hariç tutulan yol.

Gerçek denemeyi şu komutla çalıştırdım:

```bash
fsecurity probe http://127.0.0.1:8080/ --scope scope.toml --ledger ledger.sqlite --active
```

SQLite kaydına beş bulgu yazdı. Eksik güvenlik başlıkları da bunların arasındaydı. Aynı kayıt `report --format md`, `sarif` ve `h1` komutlarına girer.

![Dört adım: scope.toml yaz, URL'yi kontrol et, eşleşen hedefe izin ver, dosya dışını reddet](img/scope-decision-flow.webp "Kapsam dosyası herhangi bir bağlantı açılmadan önce kontrol edilir")

## Dosyada yazsa bile kapalı kalan adresler

fsecurity yönlendirme takip etmez. Vekil sunucu da kullanmaz. DNS sonucu istekten önce sabitlenir. Böylece bağlantı başka bir adrese kaydırılamaz.

`169.254.169.254` gibi bulut içi adresler her zaman engellenir. Yerel ağ aralıkları hem bayrak hem de kapsayan bir CIDR ister. `[deny]` listesi izin kurallarından önce okunur. Her istek `max_requests` bütçesinden düşer.

Araç raporu kendiliğinden göndermez. Raporlar Markdown, SARIF ya da insan incelemesi için taslaktır. Statik bulgular adaydır, kanıt değildir.

## fcode içinde aynı kural

Aynı kurallar fsecurity bir fcode eklentisi olarak çalışırken de geçerlidir. `/sec-audit` varsayılan moddur ve salt okunur denetim yapar. `/hack` ve `/bounty` işlemden önce onay ister.

Dört panel kapsam durumunu, bulguları, saldırı yüzeyini ve rapor işlemlerini gösterir. Paneller yalnızca tanımlı komutlardan düz JSON alır. MCP sunucusu on tipli araç sunar. Şeması uyuşmazsa başlamaz. Paket henüz erken: v0.1.0 Linux x86_64 önizlemesi. Diğer sistemlerde kaynaktan derlenir.

## Kendi sayfanda dene

Deneme klasöründe küçük bir sayfa yap. Sadece o adrese izin veren bir kapsam dosyası yaz. `probe` öncesinde `scope check` çalıştır.

Kontrol hayır derse dosyayı düzelt ya da o hedefe dokunma.

Kayıt dosyasını sayfa klasörünün dışında tut. Böylece denediğin klasör temiz kalır ve raporu sonra bu kayıttan üretirsin. İstersen her deneme için yeni bir kayıt dosyası adı kullan.

Eklentiler için [fcode eklentiler rehberine](https://ftooling.dev/fcode/extensions) bak. Benzer savunma örnekleri için [API hız sınırlama](/posts/python-hiz-sinirla-api-throttling/) yazısına bak. [Açık kaynak güvenlik düzeltmeleri](/posts/security-api-fixes/) yazımda da başka örnekler var. Kod ve belgeler [ftooling/fsecurity](https://github.com/ftooling/fsecurity) deposunda.
