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

`apt install nginx` kurup varsayılan ayarlarla bırakmak düşük trafikte sorunsuz çalışır. Trafik artınca ya da bir backend yavaşlayınca varsayılanlar darboğaza dönüşür: tek yavaş endpoint tüm worker'ları süründürür, güvenlik header'ları location içinde sessizce kaybolur, login formunu da sınırına çeken olmaz. Aşağıda Python servislerimin önünde çalıştırdığım config duruyor. Her örneği 2026-12-30'da nginx 1.30.9 (güncel stable) üzerinde tekrar çalıştırdım, gerçek çıktıları yapıştırdım. Konteyner ağırlıklı bir kurulumda dinamik yönlendirme istiyorsanız [Traefik v3 yazıma](/posts/traefik-reverse-proxy-ssl-yonetimi/) bakın; ben statik dosya, ince ayarlı cache ve karmaşık yönlendirme kuralı gereken yerlerde nginx'i seçiyorum.

## Tek nginx, çok site

İstek bir `listen` portuna düşer; `server` bloğunu `server_name` seçer. `nginx -T` çalışan config'i düz metin döker; hangi bloğun neden sorumlu olduğunu çıkarmanın en hızlı yolu budur. Laboratuvarımda aynı dosyada iki blok var: 18080'de düz HTTP, 18443'te TLS; ikisi de `app.example.com` için.

![İki tarayıcı aynı nginx'e farklı Host header'larıyla ulaşıyor; nginx server_name'e göre server bloğunu seçiyor](img/server-blocks-layout.webp "Bloğu hangi server_name belirliyor")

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

Echo backend'i proxy üzerinden ne alıyorsa yazıyor:

```text
b1 n=2 host=127.0.0.1 xri=127.0.0.1 xff=127.0.0.1 xfp=http conn=-
```

Backend bağlantısını reuse etmek eskiden `keepalive 32;` artı `proxy_http_version 1.1;` artı `proxy_set_header Connection "";` isterdi. 1.29.7'den beri (stable'a 1.30.0 ile geldi) [changelog](https://nginx.org/en/CHANGES) üçünü de varsayılan yaptı: upstream keepalive açık, `proxy_http_version` 1.1, `Connection` header'ı gönderilmiyor. Eski sürümlerde o satırlar hâlâ şart.

## Ölü backend'de ayakta kalan yük dengeleme

```nginx
upstream app_backend {
    least_conn;
    server 127.0.0.1:18001 max_fails=3 fail_timeout=30s;
    server 127.0.0.1:18002 max_fails=3 fail_timeout=30s;
    server 127.0.0.1:18003 backup;
}
```

`least_conn` her isteği en az aktif bağlantı taşıyan sunucuya gönderir; istekler farklı hızlarda bittiğinde bu fark eder. Birinci backend'i öldürdüm ve proxy'yi dövdüm: altı isteğin altısı da kalan sunucuya gitti, sıfır hata; `max_fails` öleni ikinci istekten önce işaretledi. İki ana sunucu da düşerken `backup` sunucusu devraldı. Hata günlüğü olanı açık yazıyor:

```text
2026/12/30 05:30:57 [error] 1467893#1467893: *131 connect() failed
(111: Connection refused) while connecting to upstream
2026/12/30 05:30:57 [warn] 1467893#1467893: *131 upstream server
temporarily disabled while connecting to upstream
```

## Mikro önbellekleme, gerçek sayılarla

Saniyede bir uyuyan bir news endpoint'i mükemmel bir cache hedefidir: içerik herkes için aynı, bayatlığı zar zor fark edilir.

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
    add_header X-Cache-Status $upstream_cache_status always;
}
```

Aynı anahtarla iki istek:

```text
MISS: 0.935980s X-Cache-Status: MISS
HIT:  0.000476s X-Cache-Status: HIT
```

İki bin kat daha hızlı, ve backend iki kez değil bir kez uyudu. Cache anahtarı varsayılan olarak istek metodunu ve tam URI'yi içerir; sorgu string'i farklıysa ayrı anahtardır. `proxy_cache_valid` süresi dolunca `proxy_cache_use_stale` eski kopyayı servis eder (`X-Cache-Status: STALE`), o sırada tek istek arka planda tazeler (`UPDATING`).

`proxy_cache_lock` hücum korumasıdır. Süresi dolmuş anahtara kilit açıkken 10 paralel istek yolladım: backend'e 2 istek ulaştı (bir tazeleme, bir yoklama). Kilit kapalı aynı hücum: 12. 100 ms'lik backend'de görünmez; 1 saniyelik backend'de sabah 3'te yük 1 ile yük 10 arasındaki farktır.

## Login formunu rate limit'e almak

```nginx
limit_req_zone $binary_remote_addr zone=login:10m rate=5r/s;
limit_req_status 429;

location /auth/login {
    limit_req zone=login burst=10 nodelay;
    proxy_pass http://app_backend;
}
```

Tek başına `rate=5r/s` seri istekleri 200 ms aralıklara doğrar, meşru çift tıklamayı bozar; `burst=10 nodelay` önce 11 isteği anında geçirir, sonra kırpar; `limit_req_status 429` istemcilerin anladığı kodu döner. Lab endpoint'ime 20'lik seri istek:

```text
burst of 20 at /auth/login -> passed:13 blocked429:7
```

13'ü geçti: 10'luk burst artı döngü süresinde dolan kota. Zone `binary_remote_addr` başına; tek NAT kutusu sınırı tek başına aşamaz. Bir proxy arkasında `$remote_addr` proxy'nin IP'sidir; zone'u gerçek istemci IP'siyle kurmak için `set_real_ip_from` ile proxy'nin adres aralığını tanıtıp `real_ip_header` kullanın.

## sitenizi güvensizleştiren add_header tuzağı

`server` seviyesindeki `add_header`, location kendi `add_header`'ını yazmadığı sürece geçerlidir. Cache'li location'ım `X-Cache-Status` ekleyince iki güvenlik header'ını sessizce kaybetti:

```text
X-Cache-Status: MISS
```

Çözüm, 1.29.3'te eklenen `add_header_inherit merge;`; `http` seviyesinde bir kez yazılır, alt bloklar devralılanları ezmez üstüne ekler. Reload sonrası aynı istek:

```text
Server: nginx
X-Cache-Status: MISS
X-Frame-Options: SAMEORIGIN
X-Content-Type-Options: nosniff
```

Sürümsüz `Server: nginx` satırı `server_tokens off;`'tan geliyor. Hangi header'ı neden set edeceğiniz [MDN'in HTTP güvenlik header'ları rehberinde](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Security_headers).

## Altı satırda TLS ve HTTP/2

```nginx
server {
    listen 127.0.0.1:18443 ssl;
    http2 on;
    ssl_protocols TLSv1.2 TLSv1.3;
    keepalive_timeout 30s;
    # ssl_certificate ... ssl_certificate_key ... (certbot yolları)
}
```

`curl`, lab sunucusuyla tek bağlantıda TLS 1.3 üzerinden `HTTP/2` müzakere etti. Aynı binary `--with-http_v3_module` ile derlenmiş; ama bu makinedeki `curl`'de `--http3` olmadığı için HTTP/3'ü uçtan uca doğrulamadım, QUIC'i bir iddia değil sonraki adım olarak okuyun. Sertifikanız Let's Encrypt ise OCSP stapling ayarıyla uğraşmayın: [Let's Encrypt OCSP desteğini Aralık 2024'te kaldırdı](https://letsencrypt.org/2024-12-05/ending-ocsp/), sertifikalarında artık OCSP adresi yok; bitiş tarihini dışarıdan izleyin.

## Ajanızın okuyabildiği JSON loglar

```nginx
log_format json_combined escape=json
  '{"time":"$time_iso8601","remote_addr":"$remote_addr",'
  '"method":"$request_method","uri":"$request_uri","status":$status,'
  '"request_time":$request_time,"upstream_time":"$upstream_response_time",'
  '"cache":"$upstream_cache_status","user_agent":"$http_user_agent"}';
access_log logs/access.json json_combined;
```

Cache isteğimin ürettiği gerçek satır:

```json
{"time":"2026-12-30T05:31:04+03:00","remote_addr":"127.0.0.1","method":"GET","uri":"/api/news?k=log1","status":200,"bytes":56,"request_time":1.002,"upstream_time":"1.001","cache":"MISS","user_agent":"curl/8.5.0"}
```

`request_time` eksi `upstream_time`, nginx'in kendi yüküdür; yavaş yanıtların uygulamanızdan mı proxy'nizden mi geldiğini bu çıkarma söyler. `cache` alanı hangi isteklerin gerçekten backend'e gittiğini logdan saymanızı sağlar. Düz `tail -f access.json` artı `jq` hata ayıklamaların çoğunu karşılar.

## Neyi izlemeli

nginx sayıları verir, bakmak size kalmış. Bu endpoint'lerin önüne uyarı için [Uptime Kuma](/posts/uptime-kuma-servis-izleme/) kuruyorum; pahalı uygulama sorgularını [Redis ile önbellekleme yazımdaki](/posts/redis-onbellekleme-oturum-yonetimi/) gibi uygulama seviyesinde cache'leyince nginx kaçışları ucuz kalıyor; üçüncü makine göründüğünde de planlama konuşması [Kubernetes yazıma](/posts/kubernetes-container-orkestrasyon/) taşınıyor.
