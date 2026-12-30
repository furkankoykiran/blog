---
title: "Nginx Load Balancing, Caching and Security for Python Apps"
description: "nginx 1.30 as reverse proxy and load balancer: micro-caching with measured hits, rate limiting, the add_header trap, TLS and JSON logs."
date: 2025-07-20T11:45:00+03:00
lastmod: 2026-12-30T05:45:00+03:00
slug: "nginx-load-balancing-caching"
postType: guide
tags: ["devops", "linux", "performance", "security", "web"]
categories: ["DevOps"]
coverAlt: "Diagram of nginx distributing client requests across several backend servers"
draft: false
---

`apt install nginx` and defaults carry a small site fine. Traffic grows, a backend slows down, and the defaults become the bottleneck: one slow endpoint drags every worker, security headers vanish inside locations, and nobody rate-limits the login form. Below is the config I run in front of my Python services. I re-ran every example on 2026-12-30 on nginx 1.30.9 (current stable) and pasted the real output. If you live in containers and want dynamic routing, my [Traefik v3 post](/en/posts/traefik-v3-reverse-proxy-ssl/) covers that side; I pick nginx for static files, fine-grained caching and routing rules.

## One nginx, many sites

A request lands on a `listen` port; `server_name` picks the `server` block. My lab has two blocks in the same file: plain HTTP on 18080, TLS on 18443, both for `app.example.com`.

![Two browsers reach the same nginx with different Host headers; nginx picks the server block by server_name and serves a.example.com or b.example.com](img/server-blocks-layout.webp "server_name decides which block handles a request")

## The proxy block that tells the truth

Without these headers your app logs the proxy's IP and generates `http://` URLs behind TLS:

```nginx
location / {
    proxy_pass http://app_backend;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

The echo backend prints what it receives, through the proxy:

```text
b1 n=2 host=127.0.0.1 xri=127.0.0.1 xff=127.0.0.1 xfp=http conn=-
```

Backend connection reuse used to need `keepalive 32;` plus `proxy_http_version 1.1;` plus `proxy_set_header Connection "";`. Since 1.29.7, in stable since 1.30.0, [the changelog](https://nginx.org/en/CHANGES) makes all three defaults: upstream keepalive is on, `proxy_http_version` is 1.1, the `Connection` header is gone. On older nginx you still need the lines.

## Load balancing that survives a dead backend

```nginx
upstream app_backend {
    least_conn;
    server 127.0.0.1:18001 max_fails=3 fail_timeout=30s;
    server 127.0.0.1:18002 max_fails=3 fail_timeout=30s;
    server 127.0.0.1:18003 backup;
}
```

`least_conn` sends each request to the server with the fewest active connections, which matters when requests finish at different speeds. I killed the first backend and hammered the proxy: six for six requests went to the survivor, zero errors; `max_fails` marked the dead one before the second request. With both primaries down, the `backup` server took over. The error log says it plainly:

```text
2026/12/30 05:30:57 [error] 1467893#1467893: *131 connect() failed
(111: Connection refused) while connecting to upstream
2026/12/30 05:30:57 [warn] 1467893#1467893: *131 upstream server
temporarily disabled while connecting to upstream
```

## Micro-caching, with real numbers

A news endpoint that sleeps a second per call is a perfect cache target: content identical for everyone, tolerably stale.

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

Two requests, same key:

```text
MISS: 0.935980s X-Cache-Status: MISS
HIT:  0.000476s X-Cache-Status: HIT
```

Two thousand times faster, and the backend slept once instead of twice. After `proxy_cache_valid` expires, `proxy_cache_use_stale` serves the old copy (`X-Cache-Status: STALE`) while one request refreshes it in the background (`UPDATING`).

`proxy_cache_lock` is the stampede guard. I fired 10 parallel requests at an expired key with the lock on: 2 reached the backend (one refresh, one probe). Same burst with the lock off: 12. On a 100 ms backend that is invisible; on a 1 s one it is the difference between load 1 and load 10 at 3 a.m.

## Rate limiting the login form

```nginx
limit_req_zone $binary_remote_addr zone=login:10m rate=5r/s;
limit_req_status 429;

location /auth/login {
    limit_req zone=login burst=10 nodelay;
    proxy_pass http://app_backend;
}
```

`rate=5r/s` alone chops bursts into 200 ms gaps, which breaks legitimate form double-clicks; `burst=10 nodelay` lets 11 through instantly, then trims, and `limit_req_status 429` answers with the code clients understand. A burst of 20 rapid requests to my lab endpoint:

```text
burst of 20 at /auth/login -> passed:13 blocked429:7
```

Thirteen passed: the burst of 10 plus the refill during the loop. The zone is per `binary_remote_addr`, so one NAT box cannot out-spam the limit. Behind another proxy, key the zone on the real client IP from `X-Forwarded-For`, with `real_ip` trusting the proxy's range.

## The add_header trap that unsecures your site

`add_header` at `server` level applies to a location only while that location declares no `add_header` of its own. My caching location added `X-Cache-Status` and quietly lost both security headers:

```text
X-Cache-Status: MISS
```

The fix is `add_header_inherit merge;`, added in nginx 1.29.3, set once at `http` level: child blocks merge instead of replace. After the reload, the same request:

```text
Server: nginx
X-Cache-Status: MISS
X-Frame-Options: SAMEORIGIN
X-Content-Type-Options: nosniff
```

`Server: nginx` without the version comes from `server_tokens off;`. Which headers to actually set, and what each one does, is in [MDN's HTTP security headers guide](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Security_headers).

## TLS and HTTP/2 in six lines

```nginx
server {
    listen 127.0.0.1:18443 ssl;
    http2 on;
    ssl_protocols TLSv1.2 TLSv1.3;
    keepalive_timeout 30s;
    # ssl_certificate ... ssl_certificate_key ... (certbot paths)
}
```

`curl` against the lab server negotiated `HTTP/2` over TLS 1.3 with a single connection. If the certificate is from Let's Encrypt, skip OCSP stapling config: [Let's Encrypt removed OCSP support](https://letsencrypt.org/2024-12-05/ending-ocsp/) in December 2024 and its certificates carry no OCSP address anymore; watch expiry dates from outside instead. The same binary is compiled with `--with-http_v3_module`; I did not verify HTTP/3 end to end here because the `curl` on this machine has no `--http3`, so treat QUIC as a follow-up, not a claim.

## JSON logs your aggregator can read

```nginx
log_format json_combined escape=json
  '{"time":"$time_iso8601","remote_addr":"$remote_addr",'
  '"method":"$request_method","uri":"$request_uri","status":$status,'
  '"request_time":$request_time,"upstream_time":"$upstream_response_time",'
  '"cache":"$upstream_cache_status","user_agent":"$http_user_agent"}';
access_log logs/access.json json_combined;
```

The real lines my cache request produced:

```json
{"time":"2026-12-30T05:31:04+03:00","remote_addr":"127.0.0.1","method":"GET","uri":"/api/news?k=log1","status":200,"bytes":56,"request_time":1.002,"upstream_time":"1.001","cache":"MISS","user_agent":"curl/8.5.0"}
```

`request_time` minus `upstream_time` is nginx's own overhead; that subtraction is how you find out whether slow responses are your app or your proxy. Plain `tail -f access.json` plus `jq` covers most debugging.

## What to watch

nginx gives you the numbers; you still have to look. I put [Uptime Kuma](/en/posts/uptime-kuma-service-monitoring/) in front of these endpoints for alerting, cache the expensive app-level queries in [Redis](/en/posts/redis-caching-session-management/) so nginx misses stay cheap, and once a third machine appears, the scheduling conversation moves to my [Kubernetes post](/en/posts/kubernetes-container-orchestration/).
