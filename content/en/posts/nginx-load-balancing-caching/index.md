---
title: "Nginx Load Balancing, Caching and Hardening Guide"
description: "Nginx as reverse proxy and load balancer: micro-caching, rate limiting, HTTP/2 and HTTP/3, security headers and JSON logs. A practical guide for nginx 1.30."
date: 2025-07-20T11:45:00+03:00
lastmod: 2026-12-30T05:45:00+03:00
slug: "nginx-load-balancing-caching"
postType: guide
tags: ["devops", "linux", "performance", "security", "web"]
categories: ["DevOps"]
coverAlt: "Diagram of nginx distributing client requests across several backend servers"
draft: false
---

nginx as a reverse proxy does three jobs at once: it load-balances traffic across your backends, micro-caches expensive responses, and hardens what reaches the app. `apt install nginx` and defaults carry a small site fine. Under load, one slow endpoint drags every worker, security headers vanish inside locations, and the login form has no rate limit. Below is the config used in front of these Python services, tested on 2026-12-30 with nginx 1.30.9 (current stable); the outputs come from that run. If you live in containers and want dynamic routing, my [Traefik v3 post](/en/posts/traefik-v3-reverse-proxy-ssl/) covers that side; I pick nginx for static files, fine-grained caching and routing rules.

## Layout and server blocks

A request lands on a `listen` port; `server_name` picks the `server` block. With the distro package the main file is `/etc/nginx/nginx.conf`, and site files usually live in `/etc/nginx/conf.d/`. `nginx -T` dumps the running config with every include, which is the fastest way to see which block handled a request. The lab has two blocks in the same file: plain HTTP on 18080 and TLS on 18443, both for `app.example.com`.

![Two browsers reach the same nginx with different Host headers; nginx picks the server block by server_name and serves a.example.com or b.example.com](img/server-blocks-layout.webp "server_name decides which block handles a request")

After every change, test first and then reload:

```bash
sudo nginx -t && sudo systemctl reload nginx
```

`reload` starts new workers without dropping open connections. A broken config on `reload` leaves the old one running; on `restart` it leaves you with no nginx at all. Make `nginx -t` a habit.

## Workers

nginx is event-driven and does not spawn a thread per connection. A few worker processes each handle thousands of connections.

```nginx {title="/etc/nginx/nginx.conf"}
worker_processes auto;
worker_rlimit_nofile 65535;

events {
    worker_connections 8192;
}
```

`worker_processes auto` starts one worker per CPU core. `worker_connections` is the concurrent connection limit per worker. As a reverse proxy, every client connection opens a second one to the backend, so real capacity is roughly half that. `worker_rlimit_nofile` raises the file descriptor limit for workers; set it too low and you get "too many open files" under load. Linux picks epoll automatically, so `use epoll;` is unnecessary.

## Static files

Serving a React or Vue `dist` folder, images and CSS through a Python process wastes CPU. nginx does it in the kernel with `sendfile`.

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

Files under `/assets/` have a content hash in their names (`main.3f9a1c.js`), so browsers can keep them for a year; a changed file gets a new name. `index.html` is not cached and always points at the latest hashed files. `try_files` makes single-page routes like `/profile` fall back to `index.html` instead of returning 404.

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

On the FastAPI/uvicorn side, run uvicorn with `--proxy-headers --forwarded-allow-ips` so it trusts those headers; otherwise the app thinks every request comes from nginx. The echo backend prints what it receives, through the proxy:

```text
b1 n=2 host=127.0.0.1 xri=127.0.0.1 xff=127.0.0.1 xfp=http conn=-
```

A WebSocket route also needs `Upgrade` and `Connection`:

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

`proxy_read_timeout` defaults to 60 seconds, after which an idle WebSocket is closed. Raise it unless the app sends pings.

Backend connection reuse used to need `keepalive 32;` plus `proxy_http_version 1.1;` plus `proxy_set_header Connection "";`. Since 1.29.7, in stable since 1.30.0, [the changelog](https://nginx.org/en/CHANGES) makes all three defaults: upstream keepalive is on, `proxy_http_version` is 1.1, and the `Connection` header is gone. On older nginx you still need the lines.

## Load balancing that survives a dead backend

```nginx
upstream app_backend {
    least_conn;
    server 127.0.0.1:18001 max_fails=1 fail_timeout=30s;
    server 127.0.0.1:18002 max_fails=1 fail_timeout=30s;
    server 127.0.0.1:18003 backup;
}
```

The default is round robin. `least_conn` sends each request to the server with the fewest active connections, which matters when request times vary a lot. `ip_hash` pins a client IP to one server, but collapses behind one corporate NAT; shared Redis sessions are the better fix. `hash $request_uri consistent` pins each URL to one server and helps when backends keep their own caches.

`max_fails=1 fail_timeout=30s` is passive health checking: after one failed connect within 30 seconds, the server is out for 30 seconds. Open-source nginx has no active probes; those are an NGINX Plus feature. A `backup` server only gets traffic when all the others are down.

In the test, stopping the first backend and hammering the proxy sent six of six requests to the survivor with zero errors; `max_fails=1` disabled the dead one right after the first failed connect. With both primaries down, the `backup` server took over. The error log says it plainly:

```text
2026/12/30 05:30:57 [error] 1467893#1467893: *131 connect() failed
(111: Connection refused) while connecting to upstream
2026/12/30 05:30:57 [warn] 1467893#1467893: *131 upstream server
temporarily disabled while connecting to upstream
```

## Micro-caching, with real numbers

A news endpoint that sleeps a second per call is a perfect cache target: content identical for everyone, and one second of staleness is acceptable.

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

`proxy_cache_lock` is the stampede guard: without it, every request that arrives when the entry expires goes to the backend. `proxy_cache_use_stale` serves the last good response on backend errors or timeouts, and `updating` serves it while one request refreshes in the background via `proxy_cache_background_update`. The default key is `$scheme$proxy_host$request_uri`, so query strings create separate entries. nginx caches only GET and HEAD by default, and `proxy_cache_bypass` / `proxy_no_cache` keep authenticated requests out of the cache.

Two requests, same key:

```text
MISS: 0.935980s X-Cache-Status: MISS
HIT:  0.000476s X-Cache-Status: HIT
```

The backend slept once instead of twice. After `proxy_cache_valid` expires, `proxy_cache_use_stale` serves the old copy (`X-Cache-Status: STALE`) while one request refreshes it in the background (`UPDATING`). In the test, 10 parallel requests hit an expired key with the lock on: 2 reached the backend (one refresh, one probe). With the lock off, the same burst reached the backend 12 times. On a 100 ms backend that is invisible; on a 1 s one it is the difference between load 1 and load 10 at 3 a.m.

## Rate limiting the login form

```nginx
limit_req_zone $binary_remote_addr zone=login:10m rate=5r/s;
limit_req_status 429;

location /auth/login {
    limit_req zone=login burst=10 nodelay;
    proxy_pass http://app_backend;
}
```

`rate=5r/s` alone chops bursts into 200 ms gaps, which breaks legitimate form double-clicks; `burst=10 nodelay` lets 11 through instantly, then trims, and `limit_req_status 429` answers with the code clients understand. `$binary_remote_addr` stores 4 bytes for IPv4 and 16 for IPv6, so a 10 MB zone holds tens of thousands of addresses. A burst of 20 rapid requests to the lab endpoint:

```text
burst of 20 at /auth/login -> passed:13 blocked429:7
```

Thirteen passed: the burst of 10 plus the refill during the loop. The zone is per `binary_remote_addr`, so one NAT box cannot out-spam the limit. Behind another proxy, key the zone on the real client IP from `X-Forwarded-For`, with `real_ip` trusting the proxy's range (`set_real_ip_from` and `real_ip_header CF-Connecting-IP;` for Cloudflare).

## The add_header trap that unsecures your site

```nginx
server_tokens off;

add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
add_header X-Content-Type-Options "nosniff" always;
add_header X-Frame-Options "SAMEORIGIN" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;
add_header Content-Security-Policy "default-src 'self'" always;
```

`add_header` at `server` level applies to a location only while that location declares no `add_header` of its own. The caching location added `X-Cache-Status` and quietly lost the inherited security headers:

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

`Server: nginx` without the version comes from `server_tokens off;`. Without `always`, headers are not added to 4xx and 5xx responses. Skip the old `X-XSS-Protection "1; mode=block"` line: modern browsers removed the filter, and it could cause security problems in older ones. Think twice before HSTS `preload`; once a domain is in browser preload lists, any subdomain without HTTPS is unusable for months. Which headers to actually set, and what each one does, is in [MDN's HTTP security headers guide](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Security_headers).

## TLS, HTTP/2 and HTTP/3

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

The old `listen 443 ssl http2;` form was deprecated in nginx 1.25.1 in favor of a separate `http2 on;`. HTTP/3 needs a `quic` listener and `http3 on;`, and `Alt-Svc` tells browsers it is available; open UDP 443 in the firewall too. `reuseport` can appear on only one `listen` line per address and port. `curl` against the lab's TLS listener negotiated `HTTP/2` over TLS 1.3 with a single connection. The same binary is built with `--with-http_v3_module`, but HTTP/3 was not verified end to end here because the `curl` on the test machine has no `--http3`; treat QUIC as a follow-up, not a claim.

If the certificate is from Let's Encrypt, skip OCSP stapling config: [Let's Encrypt removed OCSP support](https://letsencrypt.org/2024-12-05/ending-ocsp/) in December 2024 and its certificates carry no OCSP address anymore; watch expiry dates from outside instead.

## Compression

```nginx
gzip on;
gzip_comp_level 5;
gzip_min_length 1024;
gzip_types text/css application/javascript application/json image/svg+xml text/plain;
```

`text/html` is always compressed, so it does not go in the list. Level 5 is a good balance; level 9 burns much more CPU for little extra. Brotli compresses better but is not in nginx core: you need the third-party `ngx_brotli` module, built yourself or from your distro's package. For static assets, generate `.gz` files at build time and serve them with `gzip_static on;`.

## Timeouts and body size

```nginx
client_max_body_size 10m;
client_body_timeout 15s;
client_header_timeout 15s;
keepalive_timeout 30s;
send_timeout 15s;
```

`client_max_body_size` defaults to 1 MB, so this is where "413 Request Entity Too Large" gets fixed for uploads. Short `client_*_timeout` values reduce the impact of Slowloris-style attacks, which open connections and trickle data to tie up workers. Do not shrink `large_client_header_buffers`: the `2 1k` some guides suggest rejects legitimate requests with long cookies or JWTs and returns "400 Request Header Too Large". The default `4 8k` is right for most apps.

## JSON logs your aggregator can read

```nginx
log_format json_combined escape=json
  '{"time":"$time_iso8601","remote_addr":"$remote_addr",'
  '"method":"$request_method","uri":"$request_uri","status":$status,'
  '"bytes":$body_bytes_sent,"request_time":$request_time,'
  '"upstream_time":"$upstream_response_time",'
  '"cache":"$upstream_cache_status","user_agent":"$http_user_agent"}';
access_log /var/log/nginx/access.json json_combined;
```

The line produced by the cache request in the test:

```json
{"time":"2026-12-30T05:31:04+03:00","remote_addr":"127.0.0.1","method":"GET","uri":"/api/news?k=log1","status":200,"bytes":56,"request_time":1.002,"upstream_time":"1.001","cache":"MISS","user_agent":"curl/8.5.0"}
```

`$request_time` is the total time in nginx; `$upstream_response_time` is the backend's share. A big gap points at the network or a slow client, a small one at the backend. Quote `$upstream_response_time` because it is `-` for cache hits and holds comma-separated values when more than one backend was tried. The `cache` field lets you count from the log which requests actually went to the backend. Plain `tail -f access.json` plus `jq` covers most debugging.

## Common errors

- 502 Bad Gateway: nginx could not connect to the backend. Is it running, on the port you think? With a Unix socket, can the nginx user access the socket file?
- 504 Gateway Timeout: the connection worked, but no response arrived within `proxy_read_timeout`. Raising it helps, but the real problem is usually a slow query.
- 413 Request Entity Too Large: `client_max_body_size` is too small.
- A change seems to have no effect: `nginx -T` dumps the running config with all includes and shows which `server` block the request actually lands in.

## Checklist

- Is every reload preceded by `nginx -t`?
- Are worker and file descriptor limits raised?
- Are static files served by nginx with long-lived caching?
- Do `X-Forwarded-*` headers reach the backend, and does the app trust them?
- Is `proxy_cache_lock` on, with authenticated requests kept out of the cache?
- Do login-style endpoints have `limit_req`, and is the real client IP recovered behind a proxy?
- Are you using `http2 on;` and current TLS protocols?
- Are security headers surviving in nested blocks (`add_header_inherit merge`)?
- Are logs in JSON with `request_time`?

## What to watch

nginx gives you the numbers; you still have to look. I put [Uptime Kuma](/en/posts/uptime-kuma-service-monitoring/) in front of these endpoints for alerting, cache the expensive app-level queries in [Redis](/en/posts/redis-caching-session-management/) so nginx misses stay cheap, and once a third machine appears, the scheduling conversation moves to my [Kubernetes post](/en/posts/kubernetes-container-orchestration/). Defaults and the version each directive arrived in are in the [nginx documentation](https://nginx.org/en/docs/).
