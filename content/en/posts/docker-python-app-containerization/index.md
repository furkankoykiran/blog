---
title: "Dockerizing a Python App with uv and Multi-Stage Builds"
description: "How I dockerize Python apps: a multi-stage Dockerfile with uv, a non-root user, a healthcheck without curl, Docker Compose for local dev and SHA image tags."
date: 2024-10-14T09:30:00+03:00
lastmod: 2026-12-30T05:40:00+03:00
slug: "docker-python-app-containerization"
postType: guide
tags: ["docker", "python", "devops", "ci-cd"]
categories: ["DevOps"]
coverAlt: "Diagram of a Docker image for a Python app split into builder and runtime stages"
draft: false
---

A production Dockerfile for a Python app has four jobs: install from a committed lockfile, keep build tools out of the final image, run the app as a non-root user, and shut down cleanly on SIGTERM. This is the layout I use for my FastAPI services and bots, tested on 2026-12-30. Versions: Docker 29.10.2 with Compose v5.8.1, uv 0.14.0, `python:3.14-slim` (Python 3.14.11), FastAPI 0.170.4, uvicorn 0.58.0. The built image weighs 206 MB.

## Commit the lockfile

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

`uv lock` resolves everything once. The image installs from `uv.lock`, so your laptop and the container run the same versions. The test lockfile pinned `fastapi==0.170.4` and `uvicorn==0.58.0`. The app only needs a health endpoint:

```python {title="app/main.py"}
from fastapi import FastAPI

app = FastAPI()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
```

## .dockerignore decides what the build sees

The build context is everything `docker build` sends to BuildKit. Without a `.dockerignore` that excludes `.git` and your local `.venv`, the build context also picks up `.env`, which is the worst leak of all. With `COPY . .`, those files end up inside the image.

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

The local `.venv` holds packages built for your OS and is useless in a Linux image. The test folder contained a real `.env` with a database password. After the build, `docker exec api sh -c "ls /app"` printed one line: `app`. Nothing leaked.

## Use slim, not full or Alpine

`docker image inspect -f "{{.RepoTags}} {{.Size}}"` on the same machine:

```text
[python:3.14-slim]  179535095
[python:3.14]      1620159359
[demo:1a2b3c4]      205769579
```

The full `python:3.14` image ships compilers and headers: 1.6 GB. `python:3.14-slim` is the same Debian base without most of it: 180 MB. Alpine is smaller still but uses musl instead of glibc. Many PyPI packages have no musl wheel, and without a wheel uv compiles from source, slowly, with a compiler in your image. I start from `slim`.

## The multi-stage Dockerfile

The builder stage runs uv and keeps its cache and tools. The runtime stage receives only the virtual environment and the code.

![The builder stage runs uv sync into /app/.venv and keeps uv, its cache and compilers; the runtime stage takes only .venv and app/](img/docker-stages.webp "Only the virtual environment and the app code reach the final image")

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

- `COPY --from=ghcr.io/astral-sh/uv:0.14.0` takes the binary from the [official distroless image](https://docs.astral.sh/uv/guides/integration/docker/). Pin the version instead of `latest`.
- `UV_COMPILE_BYTECODE=1` writes `.pyc` during install, saving work on first start.
- The cache mount sits on another filesystem, so uv cannot hardlink from it. `UV_LINK_MODE=copy` is what the [uv guide](https://docs.astral.sh/uv/guides/integration/docker/#caching) prescribes.
- `UV_PYTHON_DOWNLOADS=0` keeps uv on the image's own Python; that is why the copied `.venv` works in the runtime stage.
- `--mount=type=bind` shows `pyproject.toml` and `uv.lock` to one command without a layer. `--no-install-project` installs dependencies only; code arrives via `COPY`.

![The Caching section of the uv docs: uv sync under RUN --mount=type=cache,target=/root/.cache/uv, and why UV_LINK_MODE=copy is set](img/uv-docs-cache-mount.webp "The cache mount in the uv Docker guide. Source: Astral, uv documentation")

If a dependency builds from source, add `build-essential` and the matching `-dev` packages to the builder stage only. The runtime stage needs just the shared library, such as `libpq5`. Popular packages ship wheels now, so I rarely need it.

## --locked catches the stale lockfile

After adding `httpx` to `pyproject.toml` without running `uv lock`, the build command from the Dockerfile printed:

```text
error: The lockfile at `uv.lock` needs to be updated, but `--locked` was provided.
  cause: Requirements for `demo==0.1.0` differ; added: httpx>=0.28

hint: To update the lockfile, run `uv lock`.
```

Exit code 1. You learn about the missed `uv lock` in CI, not in production.

## Change one line, rebuild in seconds

Docker reuses a cached layer when its inputs are unchanged. The dependency layer sees only `uv.lock` and `pyproject.toml`, so a one-line change rebuilds just the last `COPY`. In the test, a blank line was appended to `main.py` and the image was rebuilt:

```text
#10 [builder 4/4] RUN --mount=type=cache ... uv sync --locked ...
#10 CACHED
#13 [builder 2/4] COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /uvx /bin/
#13 CACHED
#15 [runtime 4/5] COPY --from=builder --chown=app:app /app/.venv /app/.venv
#15 CACHED
#16 [runtime 5/5] COPY --chown=app:app app/ ./app/
```

Put `COPY . .` at the top and every file change busts the dependency install.

## Non-root, and signals that arrive

Containers run as root unless you say otherwise. If your app gets popped, the attacker is root inside the container. A system user plus `USER app` is the cheapest mitigation. In the running container `whoami` printed `app`, `python -V` printed `Python 3.14.11`, and `/proc/1/cmdline` showed uvicorn as PID 1.

`CMD` in exec form is what puts uvicorn at PID 1. Shell form puts a shell there, and the shell may swallow the SIGTERM from `docker stop`. Both forms were measured:

```text
docker stop api      # exec-form CMD   -> exited in about 2 s, exit code 0
docker stop apiland  # CMD echo "x" && uvicorn ...  -> 10 s, SIGKILL, exit code 137
```

A single-command shell form sometimes gets away because the shell `exec`s the app. That is shell-version luck. Write the array. I cover the Kubernetes and systemd side in my [graceful shutdown post](/en/posts/graceful-shutdown-signal-handling/).

## A healthcheck without curl

`CMD curl -f http://localhost/health || exit 1` fails forever on a slim image: there is no `curl`, so the container just shows `unhealthy`. Python is already there, and `urlopen` raises on non-2xx or a refused connection. Forty seconds after `docker run`, `docker inspect` reported:

```text
health: healthy checks=2
```

Kubernetes ignores `HEALTHCHECK`; there you declare the same endpoint as liveness and readiness probes, covered in the [Kubernetes post](/en/posts/kubernetes-container-orchestration/).

## Compose runs the stack, with one trap

I don't install PostgreSQL on my machine; `compose.yaml` runs it. The `version: "3.8"` line in old files is gone: Compose v5.8.1 prints ``the attribute `version` is obsolete, it will be ignored``.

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

The trap is `start_period`. On a fresh volume Postgres runs its init scripts on a temporary server, and `pg_isready -d app` fails through that whole phase: the `app` database does not exist yet. In the test, init took 80 seconds, the check failed 10 times in a row, and compose refused the API: `condition "service_healthy" of service "db" not met`. Failures inside `start_period` do not count toward `retries`. Without that line, the first `up` never came up.

`depends_on` + `condition: service_healthy` did its job: db at 02:04:28, api waiting, api at 02:05:54. `POSTGRES_PASSWORD` lives in a `.env` beside the Compose file, and `.dockerignore` keeps it out of the image. `docker compose watch` syncs edits under `app/` into the running container: a marker comment added to `main.py` showed up inside seconds later. `uv.lock` changes trigger a rebuild.

## In CI, tag by SHA

`latest` means "whatever was pushed last": it can't tell you what runs in production or what to roll back to. I build in CI and tag every image with the commit SHA; a rollback redeploys the previous SHA. The `docker/build-push-action` workflow is in my [GitHub Actions CI/CD post](/en/posts/github-actions-ci-cd-pipeline/).

## Checklist before production

- Does `.dockerignore` exclude `.env`, `.git` and `.venv`?
- Are the base image and the uv version pinned?
- Does the app run as a non-root user?
- Is `CMD` in exec form, and did `docker stop` exit 0 in your tests?
- Do logs go to stdout? `PYTHONUNBUFFERED=1` stops Python from buffering them.
- Does the database health check have a `start_period`?
- Does the container have memory and CPU limits (`deploy.resources.limits` in Compose, `resources.limits` in Kubernetes)?
- Are images tagged by SHA?

uv's [Docker integration guide](https://docs.astral.sh/uv/guides/integration/docker/) is the reference; [Kubernetes](/en/posts/kubernetes-container-orchestration/) is the natural next step.
