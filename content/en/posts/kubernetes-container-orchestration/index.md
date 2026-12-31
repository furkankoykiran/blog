---
title: "Kubernetes Container Orchestration: A Production Guide"
description: "A Python service on Kubernetes without surprises: QoS, three probes, CrashLoopBackOff debugging, HPA numbers, PDBs and NetworkPolicy. Re-run on v1.37."
date: 2025-07-08T15:20:00+03:00
lastmod: 2026-12-31T15:30:00+03:00
slug: "kubernetes-container-orchestration"
postType: guide
tags: ["kubernetes", "docker", "devops", "security"]
categories: ["DevOps"]
coverAlt: "Diagram of a Kubernetes cluster managing containerized application deployment"
draft: false
---

Kubernetes punishes vagueness. An image that runs fine locally crash-loops on a cluster, a pod starves its neighbors, and a `kubectl delete node` takes down your API. The things you must get right are a short list: a Deployment that states resources and probes, rollout and rollback you trust, scaling that works, and isolation when one pod is compromised. I re-ran every command in this post on 2026-12-31 on a fresh cluster: kind 0.33.0, `kindest/node:v1.37.0`, kubectl v1.37.0, metrics-server v0.9.2. The image is the FastAPI app from my [Docker Python guide](/en/posts/docker-python-app-containerization/), same multi-stage Dockerfile.

## First: do you need Kubernetes?

If the answer to "what breaks with Docker Compose?" is "nothing", nothing breaks: run Compose, or one nginx in front of your services as in my [nginx post](/en/posts/nginx-load-balancing-caching/). You adopt Kubernetes for self-healing, rolling deploys, autoscaling and scheduling across machines. Each of those is a real feature you will pay for in complexity.

## The cluster

I develop against kind: real Kubernetes nodes as containers.

```text
$ kind create cluster --name lab
$ kubectl get nodes
NAME                STATUS   ROLES           AGE     VERSION
lab-control-plane   Ready    control-plane   2m53s   v1.37.0
```

## The Deployment I would ship

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: api
spec:
  replicas: 2
  selector:
    matchLabels:
      app: api
  template:
    metadata:
      labels:
        app: api
    spec:
      terminationGracePeriodSeconds: 45
      securityContext:
        runAsNonRoot: true
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: api
          image: demo:k8s
          ports:
            - name: http
              containerPort: 8000
          env:
            - name: CONFIG_TOKEN
              valueFrom:
                secretKeyRef:
                  name: api-token
                  key: token
          resources:
            requests: {cpu: 250m, memory: 256Mi}
            limits: {memory: 256Mi}
          startupProbe:
            httpGet: {path: /health, port: http}
            periodSeconds: 2
            failureThreshold: 30
          readinessProbe:
            httpGet: {path: /ready, port: http}
            periodSeconds: 5
          livenessProbe:
            httpGet: {path: /health, port: http}
            periodSeconds: 10
            failureThreshold: 3
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
          volumeMounts:
            - name: tmp
              mountPath: /tmp
      volumes:
        - name: tmp
          emptyDir: {}
```

Every line earns its place. Secrets arrive via `secretKeyRef`, never baked into the image. `readOnlyRootFilesystem: true` breaks attackers and only requires a `/tmp` mount for the app's temp files.

## runAsNonRoot and the named-user trap

That manifest failed at first try. The pods sat in `CreateContainerConfigError`:

```text
Error: container has runAsNonRoot and image has non-numeric user (app),
cannot verify user is non-root
```

`runAsNonRoot: true` forces kubelet to *prove* the container user is not root. A numeric UID it can check; `USER app` it cannot without reading `/etc/passwd`. Two fixes: `USER 10001` in the Dockerfile (what I did), or `runAsUser: 10001` in the manifest. After the fix:

```text
whoami=app uid=10001
pid1: /app/.venv/bin/python /app/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

PID 1 is uvicorn itself, no shell in between, so SIGTERM from `kubectl delete pod` reaches the app. That is why `terminationGracePeriodSeconds: 45` actually buys a graceful shutdown, covered in my [graceful shutdown post](/en/posts/graceful-shutdown-signal-handling/).

Kubernetes also ignores Dockerfile `HEALTHCHECK`. Here you declare three probes instead: **startup** shields slow boots from the other two, **readiness** pulls the pod from Service endpoints while it cannot serve, **liveness** restarts wedged processes. Liveness must never depend on anything external, or one slow database restarts every pod at once.

## QoS: what your numbers buy

The pod above got:

```text
$ kubectl get pods -l app=api -o jsonpath='{.items[0].status.qosClass}'
Burstable
```

Three classes decide eviction order under node pressure. `Guaranteed` (requests equal limits on CPU and memory) is dropped last; `BestEffort` (no numbers at all) is dropped first; everything else is `Burstable`. My manifest sets `requests` for both and a memory `limit`, so an OOM kills this container before it hurts the node. Leaving CPU without a limit is deliberate: CPU is compressible, memory is not.

## CrashLoopBackOff in four commands

I deployed a container that raises at startup:

```text
$ kubectl get pods -l app=broken
broken-56dbf75b76-2q8ld   0/1   Error   2 (31s ago)   42s
```

The order I work in: `kubectl logs deploy/broken` for the fresh crash, `kubectl logs <pod> --previous` for the dead instance, `kubectl describe pod <pod>` for the exit code:

```text
  File "<string>", line 1, in <module>
    raise RuntimeError('missing config')
RuntimeError: missing config

Last State:  Terminated
  Reason:    Error
  Exit Code: 1
```

On my box `--previous` intermittently refused with `unable to retrieve container logs`, a containerd GC race on a pod restarting every 10 seconds. The fallback that never fails is the node itself: `/var/log/pods/<namespace>_<pod>_<uid>/<container>/` holds every log file. A container that only crashes in-cluster usually misses config: the Secret name, the env var, the ConfigMap key.

## Rollout, verify, rollback

I bumped `APP_VERSION` and watched the Service answer with the new build. Probing *inside* the cluster, through the Service DNS:

```text
$ kubectl set env deploy/api APP_VERSION=v2
$ kubectl run probe ... -- python -c "print(urllib.request.urlopen('http://api/health').read().decode())"
via-svc: {"status":"ok","version":"v2"}
$ kubectl rollout undo deploy/api
after-undo: {"status":"ok","version":"v1"}
```

`rollout status` waits for readiness-gated traffic shift, so `set env` then `rollout status` is the whole deploy step, and `rollout undo` walks back one revision (`kubectl rollout history deploy/api` shows the trail). For debugging, `kubectl port-forward svc/api 8080:80` is great until a rollout replaces a pod: port-forward pins to pod instances and dies with them.

## Scaling needs numbers

HPA reads CPU utilization from metrics-server, so install that first (`--kubelet-insecure-tls` is required on kind's self-signed kubelet certs). A busy-loop container with `requests: cpu 100m`:

```text
$ kubectl top pods -l app=hog
hog-7c7576f949-cfrt6   769m   0Mi
hog-7c7576f949-jkr75   758m   1Mi
hog-7c7576f949-zqc4g   936m   0Mi

$ kubectl get hpa hog
NAME   REFERENCE        TARGETS         MINPODS   MAXPODS   REPLICAS
hog    Deployment/hog   cpu: 959%/50%   1         3         3
```

One pod at ~1000% of its request, HPA scaled it to the max of 3. Utilization is measured *against requests*: get the request wrong and autoscaling is fiction. A PodDisruptionBudget is the other half: `minAvailable: 1` for the api deployment left `ALLOWED DISRUPTIONS 1`, so a node drain can never take the last healthy pod.

## Exposure: forget Ingress, learn Gateway API

Ingress meant the ingress-nginx controller for a decade. The Kubernetes project [retired ingress-nginx](https://kubernetes.io/blog/2025-11-11/ingress-nginx-retirement/); the repository is archived, and GitHub still shows the banner:

![The kubernetes/ingress-nginx repository on GitHub with the yellow archive banner, marked read-only and labeled Public archive](img/ingress-nginx-archived.webp "The ingress-nginx repository is archived. Source: GitHub, kubernetes/ingress-nginx")

No more security patches. On new clusters I use the Gateway API, implemented by Envoy Gateway, Cilium, Istio, NGINX Gateway Fabric and Traefik: a `Gateway` owns the listener, an `HTTPRoute` owns the path rules:

```yaml
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: api
spec:
  parentRefs:
    - name: lab-gateway
  rules:
    - matches:
        - path:
            type: PathPrefix
            value: /api
      backendRefs:
        - name: api
          port: 80
```

## Isolation when a pod is popped

NetworkPolicy is the only thing between a breached pod and your database; kind's own kindnet enforces it. Default-deny to the api pods, then allow only labeled clients:

```text
DENY-TEST: blocked -> URLError
ALLOW-TEST: {"status":"ok","version":"v1"}
```

Same client pod, one `allow-client` policy later. RBAC decides who may touch the API; NetworkPolicy decides what pods may talk to each other. You need both.

## Before production

- Numeric `USER`, `runAsNonRoot: true`, dropped capabilities, read-only rootfs.
- `requests` and memory `limits` set, eviction order understood.
- Three probes wired, liveness independent of external services.
- Rollback rehearsed; `rollout history` clean.
- metrics-server installed before the first HPA; PDB on every replicated workload.
- Default-deny NetworkPolicy, Secrets mounted not baked.

The image on [Docker](/en/posts/docker-python-app-containerization/) is step one; getting it through CI to the cluster is my [GitHub Actions CI/CD post](/en/posts/github-actions-ci-cd-pipeline/).
