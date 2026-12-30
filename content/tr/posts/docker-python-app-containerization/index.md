---
title: "Docker ile Python Uygulaması: uv ve Multi-Stage Build"
description: "Üretime hazır Python Dockerfile'ı: uv kilit dosyasından kurar, uygulama root olmadan çalışır, CMD exec formunda, yığını Compose ayağa kaldırır. Sayılar ölçüldü."
date: 2024-10-14T09:30:00+03:00
lastmod: 2026-12-30T05:40:00+03:00
slug: "docker-ile-python-uygulamasi-containerization"
postType: guide
tags: ["docker", "python", "devops", "ci-cd"]
categories: ["DevOps"]
coverAlt: "Python uygulamasının builder ve runtime aşamalarına ayrılmış Docker imajı şeması"
draft: false
---

Üretime giden bir Python Dockerfile'ının dört işi var: kurulumu commit'lenmiş bir kilit dosyasından yapmak, derleme araçlarını son imajın dışında tutmak, uygulamayı root olmayan kullanıcıyla çalıştırmak ve SIGTERM'e temiz kapanarak cevap vermek. Kendi FastAPI servislerimde ve botlarımda bu düzeni kullanıyorum. Buradaki her komutu 2026-12-30'da tekrar çalıştırdım, gerçek çıktıları yapıştırdım. Sürümler: Docker 29.10.2, Compose v5.8.1, uv 0.14.0, `python:3.14-slim` (Python 3.14.11), FastAPI 0.170.4, uvicorn 0.58.0. Kurduğum imaj 206 MB.

## Kilit dosyasını repoya koy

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

`uv lock` her şeyi bir kez çözer. İmaj `uv.lock` dosyasından kurulum yaptığı için sizin makinenizde de konteyner de birebir aynı sürümler çalışır; kilit dosyam `fastapi==0.170.4` ve `uvicorn==0.58.0` dedi. Uygulamaya bu yazı için sadece bir health endpoint'i gerekiyor:

```python {title="app/main.py"}
from fastapi import FastAPI

app = FastAPI()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
```

## Build neyi görüyorsa `.dockerignore` onu belirler

Build context, `docker build`'ün BuildKit'e gönderdiği her şeydir. `.dockerignore` yoksa `.git` klasörü, yereldeki `.venv` ve en kötüsü `.env` de gider. `COPY . .` kullanan bir Dockerfile'da bunlar imajın içine girer.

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

Yereldeki `.venv` sizin işletim sisteminize göre derlenmiş paketler içerir; Linux imajında işe yaramaz. Context klasörümde gerçekten içinde veritabanı şifresi olan bir `.env` duruyordu. Build'den sonra `docker exec api sh -c "ls /app"` tek satır yazdırdı: `app`. Hiçbir şey sızmadı.

## full değil slim, Alpine da değil

Aynı makinede `docker image inspect -f "{{.RepoTags}} {{.Size}}"` çıktısı:

```text
[python:3.14-slim]  179535095
[python:3.14]      1620159359
[demo:1a2b3c4]      205769579
```

Tam `python:3.14` imajı derleyici ve başlık dosyalarıyla geliyor, 1.6 GB. `python:3.14-slim` aynı Debian tabanını kullanıyor ama o yükün çoğu yok: 180 MB. Alpine daha da küçük ama musl kullanıyor, glibc değil. PyPI'daki birçok paketin musl wheel'i yok; wheel olmayınca uv kaynaktan derliyor, yavaş yavaş, imajın içine bir derleyici kurarak. Ben `slim` ile başlıyorum.

## uv ile multi-stage Dockerfile

Builder aşaması uv'yi çalıştırır, önbelleğini ve araçlarını kendinde tutar. Runtime aşaması yalnızca sanal ortamı ve kodu alır.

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

- `COPY --from=ghcr.io/astral-sh/uv:0.14.0` uv binary'sini [resmi distroless imajdan](https://docs.astral.sh/uv/guides/integration/docker/) alır. `latest` yerine sürüm sabitlemek iyi: iki farklı gündeki build aynı uv'yi kullanır.
- `UV_COMPILE_BYTECODE=1` kurulum sırasında `.pyc` üretir; konteyner ilk açılışta bu işi yapmaz.
- Önbellek mount'u ayrı bir dosya sisteminde, uv oradan hardlink kuramaz. `UV_LINK_MODE=copy` [uv Docker rehberinin](https://docs.astral.sh/uv/guides/integration/docker/#caching) önerisi bu; yoksa her build uyarı basar.
- `UV_PYTHON_DOWNLOADS=0` uv'yi imajın kendi Python'unu kullanmaya zorlar. Kopyaladığım `.venv` runtime aşamasında da bu yüzden çalışıyor.
- `--mount=type=bind` satırları `pyproject.toml` ve `uv.lock`'ı bir katmana kopyalamadan yalnızca o komuta gösterir. `--no-install-project` sadece bağımlılıkları kurar; kod zaten `COPY` ile geliyor.

![uv belgelerinin Caching bölümü: RUN --mount=type=cache,target=/root/.cache/uv ile uv sync ve UV_LINK_MODE=copy açıklaması](img/uv-docs-cache-mount.webp "uv Docker rehberindeki önbellek mount'u. Kaynak: Astral, uv belgeleri")

Bir paket kaynaktan derleniyorsa (eski `psycopg` kurulumları gibi) `build-essential`'ı yalnızca builder aşamasına ekle. Artık popüler paketlerin çoğu hazır wheel dağıtıyor; bu adıma nadiren ihtiyaç duyuyorum.

## --locked bayat kilit dosyasını yakalar

`pyproject.toml`'a `httpx` ekledim, `uv lock`'u unuttum, Dockerfile'daki kurulum komutunu çalıştırdım:

```text
error: The lockfile at `uv.lock` needs to be updated, but `--locked` was provided.
  cause: Requirements for `demo==0.1.0` differ; added: httpx>=0.28

hint: To update the lockfile, run `uv lock`.
```

Çıkış kodu 1. Eksik `uv lock` üretimde değil CI'da öğrenilir.

## Bir satır değiştir, saniyeler içinde rebuild et

Docker, girdisi değişmemiş katmanı önbellekten reuse eder. Bağımlılık katmanı yalnızca `uv.lock` ve `pyproject.toml`'a bağlı; `app/main.py`'de tek satır değiştirmek son `COPY` katmanını tazeler. `main.py`'e boş bir satır ekleyip yeniden build ettim:

```text
#10 [builder 4/4] RUN --mount=type=cache ... uv sync --locked ...
#10 CACHED
#13 [builder 2/4] COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /uvx /bin/
#13 CACHED
#15 [runtime 4/5] COPY --from=builder --chown=app:app /app/.venv /app/.venv
#15 CACHED
#16 [runtime 5/5] COPY --chown=app:app app/ ./app/
```

Saf hâldeki gibi `COPY . .` en başta olursa her dosya değişikliği bağımlılık kurulumunu patlatır.

## Root olmayan kullanıcı ve ulaşan sinyaller

Aksini belirtmezseniz konteynerdeki süreç root çalışır. Uygulamanız bir uzaktan kod çalıştırma açığı taşıyorsa saldırgan konteynerin içinde root olur. System kullanıcısı açıp `USER app` yazmak bu risk için en ucuz önlem. Çalışan konteynerde `whoami` çıktısı `app`, `python -V` çıktısı `Python 3.14.11` oldu; `cat /proc/1/cmdline` PID 1'de bizzat uvicorn'u gösterdi.

uvicorn'u PID 1'e koyan şey `CMD`'nin exec formu. Shell formu oraya bir kabuk koyar ve kabuk, `docker stop`'un gönderdiği SIGTERM'i yutabilir. İkisini de ölçtüm:

```text
docker stop api      # exec-form CMD   -> ~2 s'de kapandı, çıkış kodu 0
docker stop apiland  # CMD echo "x" && uvicorn ...  -> 10 s, SIGKILL, çıkış kodu 137
```

Tek komutluk shell formu, kabuk uygulamayı `exec`'ederse sıyırebilir; bu kabuğun sürümüne bağlı bir piyango. Buna güvenme, JSON diziyi yaz. Konunun Kubernetes ve systemd tarafını [zarif kapanış yazımda](/posts/zarif-kapanis-sinyal-isleme/) anlattım.

## curl kullanmayan healthcheck

`CMD curl -f http://localhost/health || exit 1` çok görülen satır; slim imajda `curl` olmadığı için sonsuza kadar başarısız olur ve konteyner `unhealthy` görünür. Python imajda zaten var; `urlopen` 2xx dışı yanıtta ya da bağlantı kurulamayınca patlıyor. `docker run`'dan ~40 saniye sonra `docker inspect` şunu yazdı:

```text
health: healthy checks=2
```

Kubernetes Dockerfile'daki `HEALTHCHECK` talimatını yok sayar. Orada aynı endpoint'i liveness ve readiness probe olarak tanımlarsın; detaylar [Kubernetes yazımda](/posts/kubernetes-container-orkestrasyon/).

## Compose yığını ayağa kaldırır, bir tuzakla

PostgreSQL'i makineme kurmuyorum; `compose.yaml` çalıştırıyor. Eski dosyalardaki `version: "3.8"` satırı artık gereksiz: Compose v5.8.1 ``the attribute `version` is obsolete, it will be ignored`` uyarısını basıyor.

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

Tuzak `start_period`; yanarak buldum. Boş volume ile Postgres açılışta init scriptlerini geçici bir sunucuda çalıştırır. `pg_isready -d app` o tüm faz boyunca başarısız olur, çünkü `app` veritabanı henüz yoktur. Benim makinemde init 80 saniye sürdü, kontrol üst üste 10 kez düştü, Compose API'yi başlatmadı: `condition "service_healthy" of service "db" not met`. `start_period` içindeki başarısızlıklar `retries` sayacına işlemez; sonrasındaki ilk başarılı kontrol konteyneri healthy yapar. Bu satır olmadan boş bir repoda ilk `docker compose up` denemem hiç ayağa kalkmadı.

`depends_on` + `condition: service_healthy` işini yaptı: db 02:04:28'de başladı, API bekledi, 02:05:54'te o da başladı. `POSTGRES_PASSWORD` Compose dosyasının yanındaki `.env`'den geliyor; `.dockerignore` o dosyayı imajdan uzak tutuyor. `docker compose watch`, `app/` altındaki değişiklikleri çalışan konteynere senkronluyor: `main.py`'e bir işaret yorumu ekledim, `docker exec ... grep` saniyeler içinde konteynerin içinde buldu. `uv.lock` değişirse sync yerine rebuild tetikleniyor.

## CI'da imaja SHA etiketi ver

`latest` "en son push edilen" demek. Üretimde neyin çalıştığını ya da neye döneceğini söylemez. Build'i CI'da yapıp her imaja commit SHA'sını etiketliyorum; rollback önceki SHA'yı yeniden dağıtmak. `docker/build-push-action` ve BuildKit önbellekli tam pipeline [GitHub Actions CI/CD yazımda](/posts/github-actions-cicd-pipeline/).

## Üretime çıkmadan önce kontrol listesi

- `.dockerignore` içinde `.env`, `.git` ve `.venv` var mı?
- Base imaj ve uv sürümü sabitlenmiş mi?
- Uygulama root olmayan kullanıcıyla mı çalışıyor?
- `CMD` exec formunda mı, testlerinde `docker stop` çıkış kodu 0 mı?
- Loglar stdout'a mı gidiyor? `PYTHONUNBUFFERED=1` Python'un tampon yapmasını engeller.
- Compose'daki her kritik serviste `start_period` var mı?

Referans uv'nin [Docker entegrasyon rehberi](https://docs.astral.sh/uv/guides/integration/docker/); aynı imajı [Kubernetes üzerinde](/posts/kubernetes-container-orkestrasyon/) çalıştırmak doğal sonraki adım.
