---
title: "Kubernetes ile Container Orkestrasyonu: Üretim Rehberi"
description: "Kubernetes'te üretime çıkmadan önce bilmeniz gerekenler: kaynak limitleri ve QoS, probe'lar, CrashLoopBackOff, Gateway API, Secret'lar, HPA ve güvenlik."
date: 2025-07-08T15:20:00+03:00
lastmod: 2026-12-31T15:30:00+03:00
slug: "kubernetes-container-orkestrasyon"
postType: guide
tags: ["kubernetes", "docker", "devops", "security"]
categories: ["DevOps"]
coverAlt: "Kubernetes cluster'ında node'lara dağılmış pod'ları ve önlerindeki Gateway'i gösteren şema"
draft: false
---

Kubernetes belirsizliği cezalandırır. Yerelde sorunsuz çalışan imaj cluster'da crash-loop'a girer, bir pod komşlarını aç bırakır, yanlış bir `kubectl` komutu API'nizi düşürür. Doğru yapılması gerekenler kısa bir liste: kaynaklarını ve probe'larını yazan bir Deployment, güvendiğiniz rollout ve rollback, çalışan bir ölçekleme ve bir pod ele geçirildiğinde yalıtım. Bu yazıdaki her komutu 2026-12-31'de yeni bir cluster'da tekrar çalıştırdım: kind 0.33.0, `kindest/node:v1.37.0`, kubectl v1.37.0, metrics-server v0.9.2. İmaj, [Docker Python rehberimdeki](/posts/docker-ile-python-uygulamasi-containerization/) FastAPI uygulaması; aynı multi-stage Dockerfile.

## Önce: Kubernetes'e ihtiyacınız var mı?

"Docker Compose ile ne bozulur?" sorusunun cevabı "hiçbir şey" ise hiçbir şey bozulmaz: Compose ile devam edin ya da servislerinizin önüne [nginx yazımdaki](/posts/nginx-yuk-dengeleme-onbellekleme/) gibi tek bir nginx koyun. Kubernetes kendini onarma, rolling deploy, otomatik ölçekleme ve makineler arası planlama için alınır. Bunların her biri gerçek özellik; bedelini karmaşıklık olarak ödersiniz.

## Cluster

Geliştirmeyi kind ile yapıyorum: container olarak gerçek Kubernetes node'ları.

```text
$ kind create cluster --name lab
$ kubectl get nodes
NAME                STATUS   ROLES           AGE     VERSION
lab-control-plane   Ready    control-plane   2m53s   v1.37.0
```

## Dağıtmaya hazır Deployment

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

Her satır yerini hak ediyor. Secret `secretKeyRef` ile geliyor, imaja asla gömülmüyor. `readOnlyRootFilesystem: true` saldırganı bozar; uygulamanın geçici dosyaları için tek gereken `/tmp` mount'u.

## runAsNonRoot ve isimli kullanıcı tuzağı

Bu manifest ilk denemede patladı. Pod'lar `CreateContainerConfigError` durumunda bekliyordu:

```text
Error: container has runAsNonRoot and image has non-numeric user (app),
cannot verify user is non-root
```

`runAsNonRoot: true`, kubelet'i container kullanıcısının root olmadığına *kanıtlamaya* zorlar. Sayısal UID'yi kontrol edebilir; `USER app` için `/etc/passwd` okuması gerekir, bu da yetmez. İki çözüm: Dockerfile'da `USER 10001` (ben bunu yaptım) ya da manifest'te `runAsUser: 10001`. Düzeltmeden sonra:

```text
whoami=app uid=10001
pid1: /app/.venv/bin/python /app/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

PID 1 bizzat uvicorn; arada kabuk yok, yani `kubectl delete pod`'un SIGTERM'i uygulamaya ulaşıyor. `terminationGracePeriodSeconds: 45` bu yüzden gerçek bir zarif kapanış satın alıyor; detay [zarif kapanış yazımda](/posts/zarif-kapanis-sinyal-isleme/).

Kubernetes Dockerfile'daki `HEALTHCHECK`'i de yok sayar; burada üç probe tanımlarsınız: **startup** yavaş açılışı diğer ikisinden korur, **readiness** servis veremeyen pod'u Service endpoint'lerinden çıkarır, **liveness** kilitlenen süreci yeniden başlatır. Liveness dış hiçbir şeye bağımlı olmamalı; yoksa tek yavaş veritabanı tüm pod'ları aynı anda restart eder.

## QoS: rakamlarınızın aldığı şey

Yukarıdaki pod şunu aldı:

```text
$ kubectl get pods -l app=api -o jsonpath='{.items[0].status.qosClass}'
Burstable
```

Üç sınıf, node baskısı altında tahliye sırasını belirler. `Guaranteed` (CPU ve bellekte requests = limits) en son düşürülür; `BestEffort` (hiç rakam yok) en önce düşürülür; gerisi `Burstable`. Bu manifest ikisinde `requests` ve bellek `limit` içeriyor; OOM durumunda node'a zarar gelmeden bu container ölür. CPU'ya limit koymamak bilinçli: CPU sıkıştırılabilir, bellek değil.

## CrashLoopBackOff dört komutta

Açılışta exception fırlatan bir container deploy ettim:

```text
$ kubectl get pods -l app=broken
broken-56dbf75b76-2q8ld   0/1   Error   2 (31s ago)   42s
```

Çalışma sıram: taze crash için `kubectl logs deploy/broken`, ölü örnek için `kubectl logs <pod> --previous`, exit kodu için `kubectl describe pod <pod>`:

```text
  File "<string>", line 1, in <module>
    raise RuntimeError('missing config')
RuntimeError: missing config

Last State:  Terminated
  Reason:    Error
  Exit Code: 1
```

Benim makinemde `--previous` ara sıra `unable to retrieve container logs` ile reddetti; 10 saniyede bir restart eden pod'da containerd GC yarışı. Asla şaşmayan yedek yol node'un kendisi: `/var/log/pods/<namespace>_<pod>_<uid>/<container>/` tüm log dosyalarını tutar. Sadece cluster içinde patlayan container genelde config kaçırır: Secret adı, env değişkeni, ConfigMap anahtarı.

## Rollout, doğrula, geri al

`APP_VERSION` yükselttim ve Service'in yeni build ile cevapladığını izledim. Cluster *içinden*, Service DNS'i üzerinden yoklama:

```text
$ kubectl set env deploy/api APP_VERSION=v2
$ kubectl run probe ... -- python -c "print(urllib.request.urlopen('http://api/health').read().decode())"
via-svc: {"status":"ok","version":"v2"}
$ kubectl rollout undo deploy/api
after-undo: {"status":"ok","version":"v1"}
```

`rollout status`, readiness'ten geçen pod'lara trafik kaymasını bekler; yani `set env` + `rollout status` tüm deploy adımıdır, `rollout undo` bir revizyon geri yürür (izini `kubectl rollout history deploy/api` gösterir). Hata ayıklama için `kubectl port-forward svc/api 8080:80` harikadır; ta ki bir rollout pod'u yenileyene kadar: port-forward pod örneğine çivilidir ve onunla birlikte ölür.

## Ölçekleme rakam ister

HPA, CPU kullanımını metrics-server'dan okur; önce onu kurun (kind'in kendi imzalı kubelet sertifikaları için `--kubelet-insecure-tls` şart). `requests: cpu 100m` ile bir busy-loop container'ı:

```text
$ kubectl top pods -l app=hog
hog-7c7576f949-cfrt6   769m   0Mi
hog-7c7576f949-jkr75   758m   1Mi
hog-7c7576f949-zqc4g   936m   0Mi

$ kubectl get hpa hog
NAME   REFERENCE        TARGETS         MINPODS   MAXPODS   REPLICAS
hog    Deployment/hog   cpu: 959%/50%   1         3         3
```

Tek pod request'inin ~1000%'indeydi, HPA onu maks. 3'e çıkardı. Kullanım *requests'e göre* ölçülür: request'i yanlış koyarsanız otomatik ölçekleme kurgu olur. Diğer yarı PodDisruptionBudget: api deploy'unda `minAvailable: 1`, `ALLOWED DISRUPTIONS 1` bıraktı; node drain en sağlıklı pod'u asla alamaz.

## Erişim: Ingress'i bırakın, Gateway API'yi öğrenin

Ingress on yıl ingress-nginx controller'ı demekti. Kubernetes projesi [ingress-nginx'i emekli etti](https://kubernetes.io/blog/2025-11-11/ingress-nginx-retirement/); depo arşivlendi, GitHub hâlâ o yüzden o sarı bandı gösteriyor:

![GitHub'da kubernetes/ingress-nginx deposunun sarı arşiv bandıyla salt okunur işaretlenmiş hâli](img/ingress-nginx-archived.webp "ingress-nginx deposu arşivlendi. Kaynak: GitHub, kubernetes/ingress-nginx")

Artık güvenlik yaması yok. Yeni cluster'larda Envoy Gateway, Cilium, Istio, NGINX Gateway Fabric ve Traefik'in uyguladığı Gateway API'yi kullanıyorum: `Gateway` dinleyiciyi, `HTTPRoute` yol kurallarını üstlenir:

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

## Bir pod ele geçirildiğinde yalıtım

NetworkPolicy, ele geçirilmiş bir pod ile veritabanınız arasındaki tek şeydir; kind'in kendi kindnet'i bunu uygular. Api pod'larına varsayılan-kapat, sonra yalnız etiketli istemcilere izin:

```text
DENY-TEST: blocked -> URLError
ALLOW-TEST: {"status":"ok","version":"v1"}
```

Aynı client pod'u, tek bir `allow-client` policy sonrası. RBAC API'ye kimin dokunabileceğine karar verir; NetworkPolicy pod'ların birbirine ne söyleyebileceğine karar verir. İkisi de lazım.

## Üretime çıkmadan önce

- Sayısal `USER`, `runAsNonRoot: true`, düşürülmüş yetenekler, salt okunur rootfs.
- `requests` ve bellek `limit`'leri set edilmiş, tahliye sırası bilinmeli.
- Üç probe bağlı; liveness dış servislerden bağımsız.
- Rollback provası yapılmış; `rollout history` temiz.
- İlk HPA'dan önce metrics-server kurulu; her çoğaltılmış iş yükünde PDB.
- Varsayılan-kapat NetworkPolicy, gömülmemiş mount'lanmış Secret'lar.

[Docker](/posts/docker-ile-python-uygulamasi-containerization/) imajı ilk adım; onu CI'dan cluster'a taşımak [GitHub Actions CI/CD yazımın](/posts/github-actions-cicd-pipeline/) konusu.
