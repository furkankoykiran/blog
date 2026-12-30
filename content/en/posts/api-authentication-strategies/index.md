---
title: "API Authentication Strategies: JWT, OAuth 2.1, Passkeys"
description: "API authentication strategies by caller: storing API keys safely, JWT pitfalls, OAuth 2.1 with PKCE, passkeys, mTLS between services, and FastAPI dependencies."
date: 2025-06-18T10:00:00+03:00
lastmod: 2026-12-30T06:33:00+03:00
slug: "api-authentication-strategies"
postType: guide
tags: ["api", "security", "python", "fastapi"]
categories: ["Backend"]
coverAlt: "Users, apps and services reaching an API through different authentication methods"
draft: false
---

Choose API authentication by who is calling. Use server-side sessions and passkeys for your own web app, OAuth 2.1 with PKCE for mobile and third-party apps, hashed API keys for scripts, and mTLS or client credentials between your services. The table below is the short version. Tested locally on 2026-12-30 with Python 3.12.3, PyJWT 2.15.1, FastAPI 0.170.4, webauthn 3.1.0 and OpenSSL 3.0.13. The API key, JWT, FastAPI, certificate and passkey-option checks below come from that run.

## Match the method to the caller

| Caller | What I use |
|---|---|
| Your own web app in a browser | Server-side session in an `HttpOnly` cookie; passkeys at login |
| Mobile app or SPA with an external identity provider | OAuth 2.1 Authorization Code with PKCE, plus OIDC |
| Third-party app acting for a user | OAuth 2.1 with scopes |
| Developer script calling the API | API key |
| Your own services calling each other | OAuth client credentials or mTLS |

Authentication asks "who is this?" Authorization asks "may this record be touched?" A user can be authenticated and still read someone else's data if you forget the second check.

## API keys: hash them and show them once

Treat an API key like a password: generate it from a strong random source, show it once, and store only a hash. A recognizable prefix lets secret scanners such as [GitHub secret scanning](https://docs.github.com/en/code-security/secret-scanning/introduction/about-secret-scanning) catch a leaked key.

```python
import hashlib
import secrets

PREFIX = "fk_live_"


def new_api_key() -> tuple[str, str]:
    key = PREFIX + secrets.token_urlsafe(32)
    return key, hash_api_key(key)  # key to the user, hash to the database


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


key, stored = new_api_key()
print(key.startswith(PREFIX), len(key), len(stored), hash_api_key(key) == stored)
```

The local run printed:

```text
True 51 64 True
```

Argon2 suits short, guessable passwords. A random 256-bit key cannot be brute-forced; a slow hash only adds milliseconds per request. SHA-256 is fast and indexable. For another layer, HMAC the key with a server-side secret. Add scopes, expiry dates and a rotation UI.

## JWTs: pin the algorithm and required claims

Most JWT failures come from loose validation: accepting `alg: none`, allowing HS256 and RS256 with one key, skipping `aud` and `iss`, or issuing day-long tokens. Pin `algorithms=["RS256"]`, require `exp`, `iat`, `sub`, `aud` and `iss`, and keep access tokens short.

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

In the test, `ISSUER` and `JWKS_URL` pointed at a temporary localhost JWKS server; a valid token printed:

```text
jwt ok: user-1 https://api.example.com products:read
```

A token with the wrong audience raised `InvalidAudienceError`; an HS256 token signed with a secret was rejected with `PyJWKClientError`. Keep tokens out of `localStorage`; an `HttpOnly` cookie session is usually safer and simpler for your own web app. Use the [PyJWT docs](https://pyjwt.readthedocs.io/) and [FastAPI JWT tutorial](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/); [RFC 8725](https://www.rfc-editor.org/rfc/rfc8725) lists best practices.

## Sessions or tokens?

| | Server-side session (Redis) | Short-lived JWT + refresh token |
|---|---|---|
| Revocation | Instant, delete the record | Access token valid until expiry; refresh token revocable |
| Per request | One Redis read | Signature check only |
| Best fit | Your own web app | Multiple services, mobile, external identity provider |

"JWTs can't be revoked" is too blunt. Keep access tokens short and store refresh tokens server-side, and "log out everywhere" means deleting the refresh tokens. The worst case is a stolen access token working for a few more minutes. If that is unacceptable, use a session.

## OAuth 2.1 and OpenID Connect: use the standard flow

OAuth handles authorization; OpenID Connect adds identity. OAuth 2.1 requires PKCE for every Authorization Code client, removes the implicit flow and password grant, matches redirect URIs exactly, and rotates refresh tokens for public clients. Read the [OAuth 2.1 draft](https://datatracker.ietf.org/doc/draft-ietf-oauth-v2-1/) and [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700) first.

A server-side session in Redis revokes instantly: delete the record. A short-lived JWT with server-side refresh tokens works across services; a stolen access token lives for minutes. [DPoP (RFC 9449)](https://www.rfc-editor.org/rfc/rfc9449) or [mTLS-bound tokens (RFC 8705)](https://www.rfc-editor.org/rfc/rfc8705) bind a token to a key. Use Keycloak, Ory Hydra or a managed provider instead of writing an authorization server.

## Passkeys: store only the public key

A passkey uses WebAuthn: the private key stays on the device, signatures are bound to the domain, and the server stores only a public key and sign count. That blocks password leaks, credential stuffing and many phishing pages.

![Passkey registration in four steps: challenge, navigator.credentials.create(), server checks, then only credential_id and public key are stored](img/passkey-flow.webp "The server keeps the public key; the private key never leaves the device")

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

Registration options generated locally with `webauthn` 3.1.0 printed:

```text
passkey options: example.com 86 64
```

The challenge was 64 bytes, encoded as an 86-character string. Verification needs a real browser authenticator; follow the [py_webauthn examples](https://github.com/duo-labs/py_webauthn) and [WebAuthn specification](https://www.w3.org/TR/webauthn-3/). Plan recovery, like a second passkey or email fallback, before passkeys become the only login method.

## Service to service: mTLS certificates

With mTLS both sides present and verify certificates. Prefer a reverse proxy or service mesh (Istio, Linkerd) that issues and rotates certificates. When you create certificates by hand, include a `subjectAltName` and the right extended key usage:

```bash
# Internal CA
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
  -keyout ca.key -out ca.crt -days 365 -subj "/CN=internal-ca"

# Server certificate
openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
  -keyout server.key -out server.csr -subj "/CN=api.internal"
printf "subjectAltName=DNS:api.internal\nextendedKeyUsage=serverAuth\n" > server.ext
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -out server.crt -days 90 -extfile server.ext

# Client certificate
openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
  -keyout client.key -out client.csr -subj "/CN=billing-service"
printf "extendedKeyUsage=clientAuth\n" > client.ext
openssl x509 -req -in client.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -out client.crt -days 90 -extfile client.ext
```

OpenSSL 3.0.13 verified both certificates and printed:

```text
server.crt: OK
client.crt: OK
DNS:api.internal
TLS Web Server Authentication
TLS Web Client Authentication
```

In nginx, set `ssl_client_certificate` to the CA, `ssl_verify_client on`, and pass `$ssl_client_s_dn` to the app; see the [nginx SSL module docs](https://nginx.org/en/docs/http/ngx_http_ssl_module.html#ssl_verify_client). A client without a valid certificate is rejected during the TLS handshake.

## FastAPI: check auth in dependencies

Raising `HTTPException` in `@app.middleware("http")` returns 500, not 401, because FastAPI's exception handlers skip middleware. In the test:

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

Dependencies show the permission check in the endpoint signature: missing or invalid tokens get 401, and a valid token without the scope gets 403.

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

FastAPI's test client returned:

```text
no token: 401
bad token: 401
wrong scope: 403
ok token: 204
```

Plain `def` dependencies let FastAPI run the blocking `PyJWKClient` fetch (sync HTTP plus cache) in its thread pool, so the event loop stays free. Log who changed which resource as structured JSON outside the app server.

## What I pick for a new API

For a new project I use sessions and passkeys in the web UI, scoped API keys for external developers, and mTLS or client credentials between services. Put the limiter from [API rate limiting in Python](/en/posts/python-rate-limiting-api-throttling/) on the login endpoint, and read [Redis session management](/en/posts/redis-caching-session-management/) for storing sessions. Official references: [RFC 8725](https://www.rfc-editor.org/rfc/rfc8725), [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700), [OAuth 2.1 draft](https://datatracker.ietf.org/doc/draft-ietf-oauth-v2-1/) and [passkeys.dev](https://passkeys.dev/).
