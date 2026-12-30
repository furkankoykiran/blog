---
title: "Docker ile Python Uygulaması: uv ve Multi-Stage Build"
description: "Python uygulamasını Docker'a alma: uv ile multi-stage Dockerfile, root olmayan kullanıcı, curl'süz healthcheck, Docker Compose ve SHA imaj etiketleri."
date: 2024-10-14T09:30:00+03:00
lastmod: 2026-12-30T05:40:00+03:00
slug: "docker-ile-python-uygulamasi-containerization"
postType: guide
tags: ["docker", "python", "devops", "ci-cd"]
categories: ["DevOps"]
coverAlt: "Python uygulamasının builder ve runtime aşamalarına ayrılmış Docker imajı şeması"
draft: false
---

Üretime giden bir Python Dockerfile'ının dört işi var: kurulumu commit'lenmiş kilit dosyasından yapmak, derleme araçlarını son imajın dışında tutmak, uygulamayı root olmayan kullanıcıyla çalıştırmak ve SIGTERM gelince temiz kapanmak. Kendi FastAPI servislerimde ve botlarımda bu düzeni kullanıyorum. Buradaki her şey 2026-12-30'da denendi, çıktılar gerçek çalıştırmadan. Sürümler: Docker 29.10.2, Compose v5.8.1, uv 0.14.0, `python:3.14-slim` (Python 3.14.11), FastAPI 0.170.4, uvicorn 0.58.0. İmaj 206 MB.

## Kilit dosyasını repoya koyun

```text
.
├── app/
│   ├── __init__.py
│   └── main.py
├── pyproject.toml
├── uv.lock
├── .dockerignore
├── Dockerfile
└── compose.yaml
```

```toml {title="pyproject.toml"}
[project]
name = "demo"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["fastapi>=0.170", "uvicorn>=0.58"]
```

`uv lock` her şeyi bir kez çözer. İmaj `uv.lock`'tan kurulum yaptığı için makinede de konteynerde de aynı sürümler çalışır. Test kilit dosyasında `fastapi==0.170.4` ve `uvicorn==0.58.0` vardı. Uygulamaya bu yazı için tek bir health endpoint'i yeter:

```python {title="app/main.py"}
from fastapi import FastAPI

app = FastAPI()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
```

## Build context'i `.dockerignore` belirler

Build context, `docker build`'in BuildKit'e gönderdiği her şey. `.dockerignore` `.git` ve yereldeki `.venv`'i dışarıda bırakmıyorsa `.env` de pakete girer; en kötüsü bu. `COPY . .` kullanan bir Dockerfile'da bu dosyalar imajın içinde kalır.

```text
.git
.venv
__pycache__/
*.pyc
.env
.env.*
.pytest_cache/
.mypy_cache/
Dockerfile
compose.yaml
```

Yereldeki `.venv` işletim sistemine göre derlenmiş paketler içerir, Linux imajında işe yaramaz. Test klasöründe gerçekten veritabanı şifresi olan bir `.env` vardı. Build'den sonra `docker exec api sh -c "ls /app"` tek satır yazdırdı: `app`. Hiçbir şey sızmadı.

## Tam imaj yerine slim, Alpine de değil

Aynı makinede `docker image inspect -f "{{.RepoTags}} {{.Size}}"` çıktısı:

```text
[python:3.14-slim]  179535095
[python:3.14]      1620159359
[demo:1a2b3c4]      205769579
```

Tam `python:3.14` imajı derleyici ve header dosyalarıyla geliyor, 1.6 GB. `python:3.14-slim` aynı Debian tabanını kullanıyor ama bu yükün çoğu yok: 180 MB. Alpine daha da küçük ama musl kullanır, glibc değil. PyPI'daki birçok paketin musl wheel'i yok; wheel olmayınca uv kaynaktan derler, bu da yavaştır ve imaja derleyici eklemek gerekir. Ben `slim` ile başlıyorum.

## uv ile multi-stage Dockerfile

Builder aşaması uv'yi çalıştırır; uv binary'si, cache'i ve derleme araçları burada kalır. Runtime aşaması sadece sanal ortamı ve kodu alır.

![Builder aşaması uv sync ile /app/.venv'i kuruyor, uv ve önbellek orada kalıyor; runtime aşaması yalnızca .venv'i ve app/'i alıyor](img/docker-stages.webp "Son imaja yalnızca sanal ortam ve uygulama kodu giriyor")

```dockerfile {title="Dockerfile"}
# syntax=docker/dockerfile:1

FROM python:3.14-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

WORKDIR /app

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-dev


FROM python:3.14-slim AS runtime

RUN groupadd --system app \
 && useradd --system --gid app --home-dir /app --no-create-home app

WORKDIR /app

COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --chown=app:app app/ ./app/

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- `COPY --from=ghcr.io/astral-sh/uv:0.14.0` uv binary'sini [resmi imajdan](https://docs.astral.sh/uv/guides/integration/docker/) alır. `latest` yerine sürüm sabitlemek iyi: bir hafta arayla iki build aynı uv'yi kullanır.
- `UV_COMPILE_BYTECODE=1` kurulum sırasında `.pyc` üretir, konteyner ilk açılışta bu işi yapmaz.
- Cache mount'u ayrı bir dosya sisteminde olduğu için uv oradan hardlink kuramaz. `UV_LINK_MODE=copy` [uv Docker rehberinin](https://docs.astral.sh/uv/guides/integration/docker/#caching) önerisi; yoksa her build uyarı basar.
- `UV_PYTHON_DOWNLOADS=0` uv'nin kendi Python'unu indirmesini engeller. İki aşama da imajın Python'unu kullanır; kopyalanan `.venv` runtime'da bu yüzden çalışır.
- `--mount=type=bind` satırları `pyproject.toml` ve `uv.lock`'ı katmana kopyalamadan yalnızca o komuta gösterir. `--no-install-project` sadece bağımlılıkları kurar; kod `COPY` ile gelir.

![uv belgelerinin Caching bölümü: RUN --mount=type=cache,target=/root/.cache/uv ile uv sync ve UV_LINK_MODE=copy açıklaması](img/uv-docs-cache-mount.webp "uv Docker rehberindeki önbellek mount'u. Kaynak: Astral, uv belgeleri")

Bir paket kaynaktan derleniyorsa (eski `psycopg` kurulumları gibi) `build-essential` ve eşleşen `-dev` paketlerini yalnızca builder aşamasına ekleyin. Runtime aşamasına sadece paylaşılan kütüphane gerekir, örneğin `libpq5`. Popüler paketlerin çoğu artık wheel dağıtıyor; bu adıma nadiren ihtiyaç duyuyorum.

## --locked bayat kilit dosyasını yakalar

`pyproject.toml`'a `httpx` eklenip `uv lock` çalıştırılmadan Dockerfile'daki kurulum komutu çalıştırıldığında şu hata çıktı:

```text
error: The lockfile at `uv.lock` needs to be updated, but `--locked` was provided.
  cause: Requirements for `demo==0.1.0` differ; added: httpx>=0.28

hint: To update the lockfile, run `uv lock`.
```

Çıkış kodu 1. Unutulan `uv lock` üretimde değil CI'da ortaya çıkar.

## Bir satır değişince sadece son COPY yenilenir

Docker, girdisi değişmemiş katmanı cache'ten kullanır. Bağımlılık katmanı yalnızca `uv.lock` ve `pyproject.toml`'a bağlı; `app/main.py`'de tek satır değişince sadece son `COPY` yeniden çalışır. Testte `main.py`'e boş bir satır eklenip yeniden build edildi:

```text
#10 [builder 4/4] RUN --mount=type=cache ... uv sync --locked ...
#10 CACHED
#13 [builder 2/4] COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /uvx /bin/
#13 CACHED
#15 [runtime 4/5] COPY --from=builder --chown=app:app /app/.venv /app/.venv
#15 CACHED
#16 [runtime 5/5] COPY --chown=app:app app/ ./app/
```

`COPY . .` en başta olursa her dosya değişikliği bağımlılık kurulumunu baştan yapar.

## Root olmayan kullanıcı ve sinyaller

Aksini belirtmedikçe konteynerdeki süreç root çalışır. Uygulamada uzaktan kod çalıştırma açığı çıkarsa saldırgan konteynerin içinde root olur. Sistem kullanıcısı açıp `USER app` yazmak en ucuz önlem. Çalışan konteynerde `whoami` `app` dedi, `python -V` `Python 3.14.11` yazdırdı ve `cat /proc/1/cmdline` PID 1'de uvicorn'u gösterdi.

uvicorn'u PID 1'e koyan şey `CMD`'nin exec formu. Shell formu oraya bir kabuk koyar ve kabuk `docker stop`'tan gelen SIGTERM'i yutabilir. İkisi de ölçüldü:

```text
docker stop api      # exec-form CMD   -> ~2 s'de kapandı, çıkış kodu 0
docker stop apiland  # CMD echo "x" && uvicorn ...  -> 10 s, SIGKILL, çıkış kodu 137
```

Tek komutluk shell formu, kabuk uygulamayı `exec`'lerse kurtarabilir; bu şans kabuk sürümüne bağlı. Bunun yerine `CMD`'yi JSON dizisi olarak yazın. Kubernetes ve systemd tarafını [zarif kapanış yazımda](/posts/zarif-kapanis-sinyal-isleme/) anlattım.

## curl'süz healthcheck

`CMD curl -f http://localhost/health || exit 1` sık görülen bir satır ama slim imajda `curl` yok; kontrol sonsuza kadar başarısız olur ve konteyner `unhealthy` görünür. Python zaten imajda var; `urlopen` 2xx dışı yanıtta ya da bağlantı kurulamayınca hata verir. `docker run`'dan yaklaşık 40 saniye sonra `docker inspect` şunu yazdırdı:

```text
health: healthy checks=2
```

Kubernetes Dockerfile'daki `HEALTHCHECK` talimatını yok sayar. Orada aynı endpoint'i liveness ve readiness probe olarak tanımlarsınız; detaylar [Kubernetes yazımda](/posts/kubernetes-container-orkestrasyon/).

## Compose yığını ayağa kaldırır, bir tuzakla

PostgreSQL'i makineme kurmuyorum; `compose.yaml` çalıştırıyor. Eski dosyalardaki `version: "3.8"` satırı artık gereksiz: Compose v5.8.1 ``the attribute `version` is obsolete, it will be ignored`` uyarısı basıyor.

```yaml {title="compose.yaml"}
services:
  api:
    build: .
    ports:
      - "8000:8000"
    environment:
      DATABASE_URL: postgresql://app:${POSTGRES_PASSWORD}@db:5432/app
    depends_on:
      db:
        condition: service_healthy
    restart: unless-stopped
    stop_grace_period: 30s
    develop:
      watch:
        - action: sync
          path: ./app
          target: /app/app
        - action: rebuild
          path: uv.lock

  db:
    image: postgres:17-alpine
    environment:
      POSTGRES_USER: app
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: app
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U app -d app"]
      interval: 5s
      timeout: 3s
      retries: 10
      start_period: 40s

volumes:
  pgdata:
```

Tuzak `start_period`. Boş volume'da Postgres init scriptlerini geçici bir sunucuda çalıştırır ve `pg_isready -d app` bu aşama boyunca başarısız olur, çünkü `app` veritabanı henüz yoktur. Testte init 80 saniye sürdü, kontrol üst üste 10 kez düştü ve Compose API'yi başlatmadı: `condition "service_healthy" of service "db" not met`. `start_period` içindeki başarısızlıklar `retries` sayacına yazılmaz; sonrasındaki ilk başarılı kontrol konteyneri healthy yapar. Bu satır olmadan ilk `docker compose up` hiç ayağa kalkmadı.

`depends_on` + `condition: service_healthy` işini yaptı: db 02:04:28'de başladı, API bekledi, 02:05:54'te o da başladı. `POSTGRES_PASSWORD` Compose dosyasının yanındaki `.env`'den geliyor; `.dockerignore` o dosyayı imajın dışında tutuyor. `docker compose watch`, `app/` altındaki değişiklikleri çalışan konteynere senkronluyor: `main.py`'e eklenen bir işaret yorumu `docker exec ... grep` ile saniyeler içinde konteynerde göründü. `uv.lock` değişince sync yerine rebuild tetikleniyor.

## CI'da imaja SHA etiketi verin

`latest` "en son push edilen" demek; üretimde neyin çalıştığını ya da neye geri dönüleceğini söylemez. Build'i CI'da yapıp her imajı commit SHA'sıyla etiketliyorum; rollback önceki SHA'yı yeniden deploy etmek olur. `docker/build-push-action` ve BuildKit cache'li tam pipeline [GitHub Actions CI/CD yazımda](/posts/github-actions-cicd-pipeline/).

## Üretime çıkmadan önce kontrol listesi

- `.dockerignore` içinde `.env`, `.git` ve `.venv` var mı?
- Base imaj ve uv sürümü sabitlenmiş mi?
- Uygulama root olmayan kullanıcıyla mı çalışıyor?
- `CMD` exec formunda mı, testlerde `docker stop` çıkış kodu 0 mı?
- Loglar stdout'a mı gidiyor? `PYTHONUNBUFFERED=1` Python'un tampon yapmasını engeller.
- Kritik her Compose servisinde `start_period` var mı?
- Konteynerde bellek ve CPU limitleri var mı? (Compose'da `deploy.resources.limits`, Kubernetes'te `resources.limits`)
- İmajlar SHA ile etiketlenmiş mi?

Referans: uv'nin [Docker entegrasyon rehberi](https://docs.astral.sh/uv/guides/integration/docker/); aynı imajı [Kubernetes üzerinde](/posts/kubernetes-container-orkestrasyon/) çalıştırmak doğal sonraki adım.
