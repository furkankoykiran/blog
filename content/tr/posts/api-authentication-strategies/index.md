---
title: "API Kimlik Doğrulama: JWT, OAuth 2.1 ve Passkey"
description: "Arayan tarafa göre API kimlik doğrulama: API anahtarlarını saklamak, JWT tuzakları, PKCE ile OAuth 2.1, passkey, servisler arası mTLS ve FastAPI bağımlılıkları."
date: 2025-06-18T10:00:00+03:00
lastmod: 2026-12-30T06:33:00+03:00
slug: "api-kimlik-dogrulama-stratejileri"
postType: guide
tags: ["api", "security", "python", "fastapi"]
categories: ["Backend"]
coverAlt: "Kullanıcıların, uygulamaların ve servislerin bir API'ye farklı kimlik doğrulama yöntemleriyle erişmesi"
draft: false
---

API doğrulamasını API'yi kimin çağırdığına göre seç. Kendi web uygulaman için sunucu taraflı oturum ve passkey kullan; mobil ve üçüncü taraf uygulamalar için PKCE'lı OAuth 2.1; script'ler için hash'lenmiş API anahtarı; kendi servislerin arası için mTLS ya da client credentials. Tablo kısa özet. API anahtarı, JWT, FastAPI, sertifika ve passkey seçeneği kontrollerini 2026-12-30'da Python 3.12.3, PyJWT 2.15.1, FastAPI 0.170.4, webauthn 3.1.0 ve OpenSSL 3.0.13 ile yerelde çalıştırdım.

## Yöntemi çağırana göre seç

| Çağıran | Önerim |
|---|---|
| Tarayıcıdaki kendi web uygulaman | `HttpOnly` çerezde sunucu taraflı oturum; girişte passkey |
| Dış kimlik sağlayıcı kullanan mobil uygulama veya SPA | OAuth 2.1 Authorization Code + PKCE, ayrıca OIDC |
| Kullanıcı adına çalışan üçüncü taraf uygulama | Kapsamlı (scope) OAuth 2.1 |
| API'yi çağıran geliştirici script'i | API anahtarı |
| Birbirini çağıran kendi servislerin | OAuth client credentials ya da mTLS |

Kimlik doğrulama "bu kim?" sorusunu, yetkilendirme "bu kayda dokunabilir mi?" sorusunu sorar. Kullanıcı doğru gelse bile ikinci kontrolü atlarsan başkasının verisini okuyabilir.

## API anahtarı: hash'le ve sadece bir kez göster

API anahtarına parola gibi davran: güçlü rastgele kaynaktan üret, kullanıcıya bir kez göster, veritabanında sadece hash'ini sakla. Tanınabilir önek, [GitHub secret scanning](https://docs.github.com/en/code-security/secret-scanning/introduction/about-secret-scanning) gibi araçların sızan anahtarı yakalamasını sağlar.

```python
import hashlib
import secrets

PREFIX = "fk_live_"


def new_api_key() -> tuple[str, str]:
    key = PREFIX + secrets.token_urlsafe(32)
    return key, hash_api_key(key)  # kullanıcıya key, veritabanına hash


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


key, stored = new_api_key()
print(key.startswith(PREFIX), len(key), len(stored), hash_api_key(key) == stored)
```

Çalıştırmam şunu yazdırdı:

```text
True 51 64 True
```

Argon2 kısa ve tahmin edilebilir parolalar içindir. 256 bitlik rastgele anahtar kaba kuvvetle bulunamaz; yavaş hash her isteğe milisaniyeler ekler. SHA-256 hızlıdır ve hash üzerindeki indeksle anahtarı aramak mümkündür. Ek katman istersen anahtarı sunucudaki bir gizliyle HMAC'le. Kapsam, son kullanma tarihi ve kullanıcının anahtarını yenileyip iptal edebileceği bir ekran ekle.

## JWT: algoritmayı ve zorunlu alanları sabitle

JWT hatalarının çoğu gevşek doğrulamadan çıkar: `alg: none` kabul etmek, aynı anahtarla HS256 ve RS256'ya izin vermek, `aud` ile `iss` alanlarını atlamak ya da günlerce geçen token vermek. `algorithms=["RS256"]` değerini sabitle, `exp`, `iat`, `sub`, `aud`, `iss` alanlarını zorunlu kıl ve erişim token'larını kısa tut.

```python
import os
import jwt
from jwt import PyJWKClient

ISSUER = os.environ.get("ISSUER", "https://auth.example.com/")
AUDIENCE = "https://api.example.com"
JWKS_URL = os.environ.get("JWKS_URL", "https://auth.example.com/.well-known/jwks.json")
jwks_client = PyJWKClient(JWKS_URL)


def verify_access_token(token: str) -> dict:
    signing_key = jwks_client.get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        signing_key.key,
        algorithms=["RS256"],
        audience=AUDIENCE,
        issuer=ISSUER,
        options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        leeway=30,
    )
```

Yerel çalıştırmada `ISSUER` ve `JWKS_URL` değerlerini geçici bir localhost JWKS sunucusuna yönlendirdim. Geçerli token şunu yazdırdı:

```text
jwt ok: user-1 https://api.example.com products:read
```

Yanlış `aud` değeri taşıyan token `InvalidAudienceError` fırlattı; bir gizliyle HS256 imzalanmış token `PyJWKClientError` ile reddedildi. Token'ı `localStorage` içinde tutma; kendi web uygulaman için `HttpOnly` çerezde oturum çoğu zaman daha güvenli ve basittir. Kütüphane ayrıntıları için [PyJWT dokümanına](https://pyjwt.readthedocs.io/) ve [FastAPI JWT rehberine](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/), en iyi uygulamalar için [RFC 8725](https://www.rfc-editor.org/rfc/rfc8725) belgesine bak.

## OAuth 2.1 ve oturum: standart akışı kullan

OAuth yetkilendirme, OpenID Connect ise üzerine kimlik ekler. OAuth 2.1 taslağı Authorization Code kullanan her istemci için PKCE ister, implicit akışı ve password grant'i kaldırır, redirect URI'leri tam eşleştirir ve açık istemcilerde refresh token'ları döndürür. Giriş akışı kurmadan önce [OAuth 2.1 taslağına](https://datatracker.ietf.org/doc/draft-ietf-oauth-v2-1/) ve [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700) belgesine bak.

Kendi web uygulaman için Redis'te sunucu taraflı oturum anında iptal edilir: kaydı sil, kullanıcı çıktı. Kısa ömürlü JWT artı sunucudaki refresh token da servisler arasında çalışır; en kötü durum çalınan erişim token'ının birkaç dakika yaşamasıdır. [DPoP (RFC 9449)](https://www.rfc-editor.org/rfc/rfc9449) ya da [mTLS'e bağlı token (RFC 8705)](https://www.rfc-editor.org/rfc/rfc8705) token'ı bir anahtara bağlar, tek başına çalınsa bile işe yaramaz. Kendi yetkilendirme sunucunu yazma; Keycloak, Ory Hydra ya da yönetilen bir sağlayıcı kullan.

## Passkey: sadece açık anahtarı sakla

Passkey WebAuthn kullanır: özel anahtar cihazdan çıkmaz, imza alan adına bağlıdır ve sunucu yalnızca açık anahtarı ve imza sayacını saklar. Bu, parola sızıntısını, credential stuffing'i ve oltalama sayfalarının çoğunu birden durdurur.

![Dört adımda passkey kaydı: challenge, navigator.credentials.create(), sunucu doğrulaması, ardından yalnızca credential_id ve açık anahtar saklanır](img/passkey-flow.webp "Sunucu açık anahtarı saklar; özel anahtar cihazdan çıkmaz")

```python
from webauthn import generate_registration_options, options_to_json, verify_registration_response
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

RP_ID = "example.com"
ORIGIN = "https://example.com"


def start_registration(user_id: bytes, email: str) -> tuple[str, bytes]:
    options = generate_registration_options(
        rp_id=RP_ID,
        rp_name="Example",
        user_id=user_id,
        user_name=email,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
    )
    return options_to_json(options), options.challenge


def finish_registration(credential_json: str, expected_challenge: bytes):
    verified = verify_registration_response(
        credential=credential_json,
        expected_challenge=expected_challenge,
        expected_rp_id=RP_ID,
        expected_origin=ORIGIN,
    )
    return verified.credential_id, verified.credential_public_key, verified.sign_count
```

Kayıt seçeneklerini `webauthn` 3.1.0 ile yerelde ürettim:

```text
passkey options: example.com 86 64
```

Challenge 64 byte'tı, 86 karakterlik metne kodlandı. Doğrulama adımı için tarayıcıda gerçek bir authenticator gerekir; [py_webauthn örneklerine](https://github.com/duo-labs/py_webauthn) ve [WebAuthn spesifikasyonuna](https://www.w3.org/TR/webauthn-3/) bak. Passkey'i tek giriş yöntemi yapmadan önce ikinci passkey ya da e-posta doğrulamalı yedek gibi bir kurtarma yolu planla.

## Servisler arası: mTLS sertifikaları

mTLS'te iki taraf da sertifika gösterir ve doğrular. Mümkünse bunu reverse proxy'de ya da Istio, Linkerd gibi bir service mesh'te çalıştır; sertifikaları üretip yeniler. Sertifikaları elle üretiyorsan `subjectAltName` ve doğru extended key usage alanlarını ekle:

```bash
# İç CA
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
  -keyout ca.key -out ca.crt -days 365 -subj "/CN=internal-ca"

# Sunucu sertifikası
openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
  -keyout server.key -out server.csr -subj "/CN=api.internal"
printf "subjectAltName=DNS:api.internal\nextendedKeyUsage=serverAuth\n" > server.ext
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -out server.crt -days 90 -extfile server.ext

# İstemci sertifikası
openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
  -keyout client.key -out client.csr -subj "/CN=billing-service"
printf "extendedKeyUsage=clientAuth\n" > client.ext
openssl x509 -req -in client.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -out client.crt -days 90 -extfile client.ext
```

OpenSSL 3.0.13 çalıştırmam iki sertifikayı da doğruladı ve şunu yazdırdı:

```text
server.crt: OK
client.crt: OK
DNS:api.internal
TLS Web Server Authentication
TLS Web Client Authentication
```

nginx tarafında `ssl_client_certificate` alanına CA'yı ver, `ssl_verify_client on` yap ve uygulamaya `$ssl_client_s_dn` aktar; [nginx SSL modülü dokümanına](https://nginx.org/en/docs/http/ngx_http_ssl_module.html#ssl_verify_client) bak. Geçerli sertifikası olmayan istemci TLS el sıkışmasında reddedilir.

## FastAPI: doğrulamayı bağımlılıkta yap

`@app.middleware("http")` içinde `HTTPException` fırlatma: FastAPI'nin hata işleyicileri bunu yakalamaz, istemci 401 yerine 500 alır. Bu deseni yerelde test ettim:

```python
@app.middleware("http")
async def auth_mw(request, call_next):
    if "authorization" not in request.headers:
        raise HTTPException(401, "missing")
    return await call_next(request)
```

```text
middleware missing: 500
```

Bunun yerine bağımlılık kullan. Yetki kontrolü endpoint imzasında görünür, eksik ya da geçersiz token 401 dönerken kapsamı olmayan geçerli token 403 alır.

```python
from typing import Annotated
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

app = FastAPI()
bearer = HTTPBearer(auto_error=False)


def current_claims(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Invalid or missing token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if creds is None:
        raise unauthorized
    try:
        return verify_access_token(creds.credentials)
    except jwt.PyJWTError:
        raise unauthorized


def require_scope(scope: str):
    def checker(claims: Annotated[dict, Depends(current_claims)]) -> dict:
        if scope not in claims.get("scope", "").split():
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient scope")
        return claims

    return checker


@app.delete("/products/{product_id}", status_code=204)
def delete_product(
    product_id: int,
    claims: Annotated[dict, Depends(require_scope("products:write"))],
):
    return None
```

FastAPI test client'ı ile çıktı şöyleydi:

```text
no token: 401
bad token: 401
wrong scope: 403
ok token: 204
```

Bağımlılıkları bilerek düz `def` yazdım. `PyJWKClient` anahtarları senkron HTTP ile çekip önbelleğe alır; FastAPI bunu thread pool'da çalıştırır ve event loop bloklanmaz. Kimin hangi kaynağı değiştirdiğini yapılandırılmış audit log'a yaz ve logu uygulama sunucusunun dışına gönder.

## Yeni bir API için tercihim

Yeni projede web arayüzünde oturum ve passkey, dış geliştiricilerde kapsamlı API anahtarı, servisler arasında mTLS ya da client credentials kullanırım. Giriş endpoint'ine [API hız sınırlama yazısındaki](/posts/python-hiz-sinirla-api-throttling/) limiti koy, oturumları saklamak için [Redis oturum yönetimine](/posts/redis-onbellekleme-oturum-yonetimi/) bak. Resmi kaynaklar: [RFC 8725](https://www.rfc-editor.org/rfc/rfc8725), [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700), [OAuth 2.1 taslağı](https://datatracker.ietf.org/doc/draft-ietf-oauth-v2-1/) ve [passkeys.dev](https://passkeys.dev/).
