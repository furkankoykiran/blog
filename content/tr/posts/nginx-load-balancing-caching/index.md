---
title: "Nginx Yük Dengeleme, Önbellekleme ve Güvenlik Ayarları"
description: "Nginx ile reverse proxy, yük dengeleme, mikro önbellekleme, rate limiting, HTTP/2-HTTP/3, güvenlik header'ları ve JSON loglar: nginx 1.30 için pratik rehber."
date: 2025-07-20T11:45:00+03:00
lastmod: 2026-12-30T05:45:00+03:00
slug: "nginx-yuk-dengeleme-onbellekleme"
postType: guide
tags: ["devops", "linux", "performance", "security", "web"]
categories: ["DevOps"]
aliases: ["/posts/nginx-web-server-konfigurasyonu/"]
coverAlt: "Nginx'in istemci isteklerini birden fazla backend sunucusuna dağıttığı yük dengeleme şeması"
draft: false
---

nginx'i reverse proxy olarak kullanınca üç işi birlikte çözersiniz: gelen trafiği backend'lere dağıtmak, pahalı yanıtları kısa süreliğine cache'lemek ve uygulamaya ulaşan istekleri sıkılaştırmak. Düşük trafikte `apt install nginx` ile gelen varsayılanlar bir küçük siteye yeter. Yük artınca ya da bir backend yavaşlayınca aynı varsayılanlar darboğaza dönüşür: tek yavaş endpoint bütün worker'ları meşgul eder, güvenlik header'ları location içinde kaybolur, login formunda rate limit olmaz. Aşağıda Python servislerimin önünde kullandığım config var; 2026-12-30'da nginx 1.30.9 (güncel stable) ile denendi ve çıktılar da o çalıştırmadan. Konteyner ağırlıklı bir kurulumda dinamik yönlendirme istiyorsanız [Traefik v3 yazıma](/posts/traefik-reverse-proxy-ssl-yonetimi/) bakın; ben statik dosya, ince ayarlı cache ve karmaşık yönlendirme kuralı gereken yerlerde nginx'i seçiyorum.

## Dosya yapısı ve server blokları

İstek bir `listen` portuna düşer; `server` bloğunu `server_name` seçer. Paketle gelen nginx'te ana dosya `/etc/nginx/nginx.conf`, site dosyaları genelde `/etc/nginx/conf.d/` altında olur. `nginx -T` bütün include'larla birlikte çalışan config'i döker; isteğin hangi bloğa gittiğini bulmanın en hızlı yolu budur. Laboratuvarımda aynı dosyada iki blok var: 18080'de düz HTTP, 18443'te TLS; ikisi de `app.example.com` için.

![İki tarayıcı aynı nginx'e farklı Host header'larıyla ulaşıyor; nginx server_name'e göre server bloğunu seçiyor](img/server-blocks-layout.webp "Bloğu hangi server_name belirliyor")

Her değişiklikten sonra önce test, sonra reload:

```bash
sudo nginx -t && sudo systemctl reload nginx
```

`reload` açık bağlantıları koparmadan yeni worker'ları başlatır. Bozuk config ile reload nginx'i eski config'le ayakta tutar; `restart` ise nginx'i tamamen kapatır. `nginx -t` alışkanlık olmalı.

## Worker ayarları

nginx event tabanlı çalışır, her bağlantıya ayrı thread açmaz. Az sayıda worker süreci binlerce bağlantıyı taşır.

```nginx {title="/etc/nginx/nginx.conf"}
worker_processes auto;
worker_rlimit_nofile 65535;

events {
    worker_connections 8192;
}
```

`worker_processes auto` CPU çekirdeği başına bir worker açar. `worker_connections` worker başına eşzamanlı bağlantı sınırıdır. Reverse proxy'de her istemci bağlantısı backend'e ikinci bir bağlantı açtığı için gerçek kapasite bunun kabaca yarısıdır. `worker_rlimit_nofile` worker'ların dosya tanımlayıcı sınırını yükseltir; düşük kalırsa yük altında "too many open files" görürsünüz. Linux en verimli event modelini (epoll) zaten kendisi seçer, `use epoll;` yazmaya gerek yok.

## Statik dosyalar

React veya Vue derlemesinin `dist` klasörünü, resimleri ve CSS'i Python sürecinden sunmak CPU israfıdır. nginx bunu `sendfile` ile kernel seviyesinde yapar.

```nginx
server {
    listen 80;
    server_name app.example.com;
    root /var/www/app/dist;
    sendfile on;

    location /assets/ {
        expires 1y;
        add_header Cache-Control "public, immutable";
    }

    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

`/assets/` altındaki dosyaların adında içerik hash'i olduğu için (`main.3f9a1c.js`) tarayıcı bunları bir yıl saklayabilir; dosya değişince adı da değişir. `index.html` cache'lenmez, her zaman en yeni hash'li dosyaları gösterir. `try_files` sayesinde `/profil` gibi SPA rotaları 404 yerine `index.html`'e düşer.

## Gerçeği söyleyen proxy bloğu

Bu header'lar olmadan uygulamanız loglara proxy'nin IP'sini yazar ve TLS arkasında `http://` linki üretir:

```nginx
location / {
    proxy_pass http://app_backend;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

FastAPI/uvicorn tarafında uvicorn'u `--proxy-headers --forwarded-allow-ips` ile çalıştırın ki bu header'lara güvensin; yoksa uygulama her isteği nginx'ten geliyor sanır. Echo backend'i proxy üzerinden ne alıyorsa yazıyor:

```text
b1 n=2 host=127.0.0.1 xri=127.0.0.1 xff=127.0.0.1 xfp=http conn=-
```

WebSocket kullanan bir yol için `Upgrade` ve `Connection` header'ları da gerekir:

```nginx
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}

server {
    # ...
    location /ws/ {
        proxy_pass http://app_backend;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_read_timeout 1h;
    }
}
```

`proxy_read_timeout` varsayılanı 60 saniyedir; bu süre içinde mesaj gelmezse boştaki WebSocket kapanır. Uygulama ping göndermiyorsa değeri yükseltin.

Backend bağlantılarını yeniden kullanmak (keepalive) her istek için yeni TCP bağlantısı açma maliyetini kaldırır. Eskiden bunun için upstream'de `keepalive 32;`, location'da `proxy_http_version 1.1;` ve `proxy_set_header Connection "";` gerekiyordu. nginx 1.29.7'den beri (stable'a 1.30.0 ile geldi) [changelog](https://nginx.org/en/CHANGES) bu üçünü de varsayılan yaptı: upstream keepalive açık, `proxy_http_version` 1.1, `Connection` header'ı gönderilmiyor. 1.30'da satırları silebilirsiniz; eski sürümlerde hâlâ gerekli.

## Ölü backend'de ayakta kalan yük dengeleme

```nginx
upstream app_backend {
    least_conn;
    server 127.0.0.1:18001 max_fails=1 fail_timeout=30s;
    server 127.0.0.1:18002 max_fails=1 fail_timeout=30s;
    server 127.0.0.1:18003 backup;
}
```

Varsayılan round robin. `least_conn` isteği en az aktif bağlantısı olan sunucuya gönderir; istek süreleri çok değişkense bu fark eder. `ip_hash` bir istemci IP'sini hep aynı sunucuya sabitler ama bütün kullanıcılar tek kurumsal NAT arkasındaysa yükü bir sunucuya yığar; oturumları Redis gibi paylaşılan bir yerde tutmak daha iyi bir çözümdür. `hash $request_uri consistent` aynı URL'yi aynı sunucuya gönderir, backend'lerin kendi cache'i varsa işe yarar.

`max_fails=1 fail_timeout=30s` pasif sağlık kontrolüdür: 30 saniye içinde bir bağlantı hatası alan sunucu 30 saniye boyunca devre dışı kalır. Açık kaynak nginx'te aktif sağlık kontrolü yoktur, o NGINX Plus özelliği. `backup` sunucusu yalnızca diğerlerinin hepsi düşünce trafik alır.

Testte ilk backend kapatılıp proxy'ye altı istek gönderildi: altısı da kalan sunucuya gitti, hata çıkmadı. `max_fails=1` ölen sunucuyu ilk başarısız bağlantıdan hemen sonra devre dışı bıraktı. İki ana sunucu da kapanınca `backup` devraldı. Hata log'u bunu açıkça yazıyor:

```text
2026/12/30 05:30:57 [error] 1467893#1467893: *131 connect() failed
(111: Connection refused) while connecting to upstream
2026/12/30 05:30:57 [warn] 1467893#1467893: *131 upstream server
temporarily disabled while connecting to upstream
```

## Mikro önbellekleme, gerçek sayılarla

Her istekte aynı sorguyu çalıştıran bir news endpoint'i için bir saniyelik eski veri sorun değilse, yanıtı nginx'te bir saniye tutmak backend yükünü ciddi azaltır. Buna mikro önbellekleme denir.

```nginx
proxy_cache_path /var/cache/nginx/api levels=1:2 keys_zone=api_cache:10m
                 max_size=1g inactive=10m use_temp_path=off;

location /api/news {
    proxy_pass http://app_backend;
    proxy_cache api_cache;
    proxy_cache_valid 200 1s;
    proxy_cache_lock on;
    proxy_cache_use_stale error timeout updating http_500 http_502 http_503 http_504;
    proxy_cache_background_update on;
    proxy_cache_bypass $http_authorization $cookie_session;
    proxy_no_cache $http_authorization $cookie_session;
    add_header X-Cache-Status $upstream_cache_status always;
}
```

`proxy_cache_lock` hücum korumasıdır: kapalıysa kaydın süresi dolduğu anda gelen her istek backend'e gider. `proxy_cache_use_stale` backend hata verince ya da timeout'a düşünce son iyi yanıtı döner; `updating` ile bir istek `proxy_cache_background_update` üzerinden arka planda tazelerken eski kopya servis edilmeye devam eder. Varsayılan cache anahtarı `$scheme$proxy_host$request_uri`; yani query string farklıysa ayrı kayıt oluşur. nginx varsayılan olarak yalnızca GET ve HEAD cache'ler; `proxy_cache_bypass` ve `proxy_no_cache` oturum çerezli ya da `Authorization` taşıyan istekleri cache dışında tutar.

Aynı anahtarla iki istek:

```text
MISS: 0.935980s X-Cache-Status: MISS
HIT:  0.000476s X-Cache-Status: HIT
```

Backend iki kez değil bir kez uyudu. `proxy_cache_valid` süresi dolunca `proxy_cache_use_stale` eski kopyayı servis eder (`X-Cache-Status: STALE`), o sırada tek istek arka planda tazeler (`UPDATING`). Testte süresi dolmuş anahtara kilit açıkken 10 paralel istek gönderildi: backend'e 2 istek ulaştı (bir tazeleme, bir yoklama). Kilit kapalıyken aynı hücum backend'e 12 istek götürdü. 100 ms'lik backend'de bu fark görünmez; 1 saniyelik backend'de sabaha karşı yük 1 ile yük 10 arasındaki farktır.

## Login formunu rate limit'e almak

```nginx
limit_req_zone $binary_remote_addr zone=login:10m rate=5r/s;
limit_req_status 429;

location /auth/login {
    limit_req zone=login burst=10 nodelay;
    proxy_pass http://app_backend;
}
```

Tek başına `rate=5r/s` seri istekleri 200 ms'lik aralıklara böler, meşru form çift tıklamalarını bozar; `burst=10 nodelay` ilk 11 isteği beklemeden geçirir, sonrasını kırpar; `limit_req_status 429` istemcilerin anladığı kodu döner. `$binary_remote_addr` IPv4 için 4, IPv6 için 16 bayt tutar; 10 MB'lık zone on binlerce adres saklar. Laboratuvar endpoint'ine 20'lik seri istek:

```text
burst of 20 at /auth/login -> passed:13 blocked429:7
```

13'ü geçti: 10'luk burst artı döngü süresince dolan kota. Zone `binary_remote_addr` başına çalışır; tek NAT kutusu sınırı tek başına aşamaz. Başka bir proxy arkasındaysanız zone'u gerçek istemci IP'siyle kurun ve `real_ip` modülüne proxy aralığını güvendirin (`set_real_ip_from` ve Cloudflare için `real_ip_header CF-Connecting-IP;`).

## Sitenizi güvensizleştiren add_header tuzağı

```nginx
server_tokens off;

add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
add_header X-Content-Type-Options "nosniff" always;
add_header X-Frame-Options "SAMEORIGIN" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;
add_header Content-Security-Policy "default-src 'self'" always;
```

`server` seviyesindeki `add_header`, location kendi `add_header`'ını yazmadığı sürece orada da geçerlidir. Cache'li location'a `X-Cache-Status` eklenince üstten miras alınan güvenlik header'ları sessizce kayboldu:

```text
X-Cache-Status: MISS
```

Çözüm, 1.29.3'te eklenen `add_header_inherit merge;`: `http` seviyesinde bir kez yazılır, alt bloklar devraldıklarını ezmek yerine üstüne ekler. Reload sonrası aynı istek:

```text
Server: nginx
X-Cache-Status: MISS
X-Frame-Options: SAMEORIGIN
X-Content-Type-Options: nosniff
```

Sürümsüz `Server: nginx` satırı `server_tokens off;`'tan geliyor. `always` olmadan header'lar 4xx ve 5xx yanıtlarına eklenmez. Eski rehberlerdeki `X-XSS-Protection "1; mode=block"` satırını eklemeyin: modern tarayıcılar bu filtreyi kaldırdı, eski tarayıcılarda kendi güvenlik sorunlarını çıkarabiliyordu. HSTS'e `preload` eklemeden önce iki kez düşünün; domain tarayıcıların preload listesine girince HTTPS'siz alt alan adları aylarca kullanılamaz. Hangi header'ı neden set edeceğiniz [MDN'in HTTP güvenlik header'ları rehberinde](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Security_headers).

## TLS, HTTP/2 ve HTTP/3

```nginx
server {
    listen 443 ssl;
    listen 443 quic reuseport;
    http2 on;
    http3 on;
    server_name app.example.com;

    ssl_certificate     /etc/letsencrypt/live/app.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/app.example.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;

    add_header Alt-Svc 'h3=":443"; ma=86400' always;
}

server {
    listen 80;
    server_name app.example.com;
    return 301 https://$host$request_uri;
}
```

Eski config'lerde gördüğünüz `listen 443 ssl http2;` biçimi nginx 1.25.1'den beri kullanımdan kalktı; yerine ayrı `http2 on;` satırı geldi. HTTP/3 için `quic` dinleyicisi ve `http3 on;` gerekir; `Alt-Svc` header'ı tarayıcıya HTTP/3'ün hazır olduğunu söyler. Güvenlik duvarında UDP 443'ü de açın. `reuseport` aynı adres ve port için yalnızca bir `listen` satırında yazılabilir. `curl`, laboratuvardaki TLS dinleyicisiyle tek bağlantıda TLS 1.3 üzerinden `HTTP/2`'yi müzakere etti. Aynı nginx binary'si `--with-http_v3_module` ile derlendi; ancak test makinesindeki `curl`'de `--http3` olmadığı için HTTP/3 uçtan uca doğrulanmadı. QUIC tarafını iddia değil, sonraki adım olarak okuyun.

Sertifika Let's Encrypt'ten geliyorsa OCSP stapling ayarlarını atlayın: [Let's Encrypt OCSP desteğini Aralık 2024'te kaldırdı](https://letsencrypt.org/2024-12-05/ending-ocsp/), sertifikalarında artık OCSP adresi yok. Bitiş tarihini dışarıdan izleyin.

## Sıkıştırma

```nginx
gzip on;
gzip_comp_level 5;
gzip_min_length 1024;
gzip_types text/css application/javascript application/json image/svg+xml text/plain;
```

`text/html` her zaman sıkıştırıldığı için listeye yazılmaz. Seviye 5 iyi bir denge; 9 çok az ek kazanç için çok daha fazla CPU harcar. Brotli daha iyi sıkıştırır ama nginx çekirdeğinde yoktur: üçüncü parti `ngx_brotli` modülünü kendiniz derlemeniz ya da dağıtımın paketini kurmanız gerekir. Statik dosyalar için build sırasında `.gz` dosyaları üretip `gzip_static on;` ile sunmak en ucuz yol.

## Zaman aşımları ve gövde boyutu

```nginx
client_max_body_size 10m;
client_body_timeout 15s;
client_header_timeout 15s;
keepalive_timeout 30s;
send_timeout 15s;
```

`client_max_body_size` varsayılanı 1 MB; yüklemelerde "413 Request Entity Too Large" hatasını buradan çözersiniz. Kısa `client_*_timeout` değerleri, bağlantıyı açıp veriyi yavaş yavaş göndererek worker'ları meşgul eden Slowloris tarzı saldırıların etkisini azaltır. `large_client_header_buffers` değerini ise küçültmeyin: bazı rehberlerin önerdiği `2 1k`, uzun cookie veya JWT taşıyan meşru istekleri "400 Request Header Too Large" ile reddeder. Varsayılan `4 8k` çoğu uygulama için doğru.

## Log toplayıcınızın okuyabildiği JSON loglar

```nginx
log_format json_combined escape=json
  '{"time":"$time_iso8601","remote_addr":"$remote_addr",'
  '"method":"$request_method","uri":"$request_uri","status":$status,'
  '"bytes":$body_bytes_sent,"request_time":$request_time,'
  '"upstream_time":"$upstream_response_time",'
  '"cache":"$upstream_cache_status","user_agent":"$http_user_agent"}';
access_log /var/log/nginx/access.json json_combined;
```

Testte cache isteğinin ürettiği satır:

```json
{"time":"2026-12-30T05:31:04+03:00","remote_addr":"127.0.0.1","method":"GET","uri":"/api/news?k=log1","status":200,"bytes":56,"request_time":1.002,"upstream_time":"1.001","cache":"MISS","user_agent":"curl/8.5.0"}
```

`$request_time` isteğin nginx'te geçirdiği toplam süre, `$upstream_response_time` backend'in cevap süresi. İkisi arasındaki fark büyükse sorun ağda ya da yavaş istemcide, küçükse backend'de. `$upstream_response_time` cache hit'te `-` olur, birden fazla backend denendiğinde virgülle ayrılmış değerler içerir; o yüzden tırnak içinde. `cache` alanı hangi isteklerin gerçekten backend'e gittiğini logdan saymanızı sağlar. Düz `tail -f access.json` ve `jq` çoğu hata ayıklama işini görür.

## Sık görülen hatalar

- 502 Bad Gateway: nginx backend'e bağlanamadı. Backend çalışıyor mu, doğru portta mı? Unix socket kullanıyorsanız nginx kullanıcısının socket dosyasına erişimi var mı?
- 504 Gateway Timeout: bağlantı kuruldu ama `proxy_read_timeout` içinde yanıt gelmedi. Süreyi artırmak işe yarar ama asıl sorun genelde yavaş bir sorgudur.
- 413 Request Entity Too Large: `client_max_body_size` küçük.
- Değişiklik etkisiz görünüyorsa: `nginx -T` bütün include'larla birlikte çalışan config'i döker ve isteğin gerçekte hangi `server` bloğuna düştüğünü gösterir.

## Kontrol listesi

- Her reload'dan önce `nginx -t` çalışıyor mu?
- Worker ve dosya tanımlayıcı sınırları yükseltildi mi?
- Statik dosyalar nginx'ten uzun süreli cache ile mi sunuluyor?
- `X-Forwarded-*` header'ları backend'e gidiyor mu, uygulama bunlara güveniyor mu?
- `proxy_cache_lock` açık mı, kimliği doğrulanmış istekler cache dışında mı?
- Login gibi endpoint'lerde `limit_req` var mı, proxy arkasındaysanız gerçek istemci IP'si alınıyor mu?
- `http2 on;` ve güncel TLS protokolleri kullanılıyor mu?
- Güvenlik header'ları alt bloklarda kaybolmuyor mu (`add_header_inherit merge`)?
- Loglar JSON ve `request_time` içeriyor mu?

## Neyi izlemeli

nginx sayıları verir, gerisi size kalır. Bu endpoint'lerin önüne uyarı için [Uptime Kuma](/posts/uptime-kuma-servis-izleme/) koyuyorum; pahalı uygulama sorgularını [Redis ile önbellekleme yazımdaki](/posts/redis-onbellekleme-oturum-yonetimi/) gibi uygulama seviyesinde cache'leyince nginx kaçışları ucuz kalıyor; üçüncü makine göründüğünde planlama konuşması [Kubernetes yazıma](/posts/kubernetes-container-orkestrasyon/) taşınıyor. Her direktifin varsayılanı ve hangi sürümde geldiği [nginx dokümantasyonunda](https://nginx.org/en/docs/) yazıyor.
