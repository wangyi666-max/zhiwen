"""Local mock OIDC IdP for SSO integration tests and E2E verification.

Not for production use. Supports discovery, JWKS, Authorization Code + PKCE,
token exchange, signed RS256 ID Token and userinfo.
"""
from __future__ import annotations

import argparse
import base64
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


class MockOIDCServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 0, *, role: str = "province", tenant: str = "default", email: str = "sso.user@example.com", name: str = "SSO 用户", client_id: str = "zhiwen-web", client_secret: str = "zhiwen-secret"):
        self.host = host
        self.port = port
        self.role = role
        self.tenant = tenant
        self.email = email
        self.name = name
        self.client_id = client_id
        self.client_secret = client_secret
        self.private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.public_key = self.private_key.public_key()
        self.codes: dict[str, dict] = {}
        self.tokens: dict[str, dict] = {}
        self.server = None
        self.thread = None

    @property
    def issuer(self) -> str:
        return f"http://{self.host}:{self.port}"

    def _jwks(self) -> dict:
        jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.public_key))
        jwk.update({"kid": "mock-oidc-key", "use": "sig", "alg": "RS256"})
        return {"keys": [jwk]}

    def _claims(self, nonce: str = "") -> dict:
        now = int(time.time())
        claims = {
            "iss": self.issuer, "sub": "mock-user-001", "aud": self.client_id,
            "iat": now, "exp": now + 3600, "email": self.email, "name": self.name,
            "preferred_username": self.email.split("@")[0], "role_id": self.role, "tenant_id": self.tenant,
        }
        if nonce:
            claims["nonce"] = nonce
        return claims

    def start(self) -> "MockOIDCServer":
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def _json(self, payload, status=200):
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                parsed = urlparse(self.path)
                if parsed.path == "/.well-known/openid-configuration":
                    self._json({
                        "issuer": outer.issuer,
                        "authorization_endpoint": f"{outer.issuer}/authorize",
                        "token_endpoint": f"{outer.issuer}/token",
                        "jwks_uri": f"{outer.issuer}/jwks",
                        "userinfo_endpoint": f"{outer.issuer}/userinfo",
                        "response_types_supported": ["code"],
                        "subject_types_supported": ["public"],
                        "id_token_signing_alg_values_supported": ["RS256"],
                        "code_challenge_methods_supported": ["S256"],
                    })
                    return
                if parsed.path == "/jwks":
                    self._json(outer._jwks())
                    return
                if parsed.path == "/authorize":
                    q = parse_qs(parsed.query)
                    redirect_uri = (q.get("redirect_uri") or [""])[0]
                    state = (q.get("state") or [""])[0]
                    nonce = (q.get("nonce") or [""])[0]
                    challenge = (q.get("code_challenge") or [""])[0]
                    code = secrets.token_urlsafe(16)
                    outer.codes[code] = {"nonce": nonce, "challenge": challenge, "redirect_uri": redirect_uri, "client_id": (q.get("client_id") or [""])[0]}
                    location = f"{redirect_uri}?{urlencode({'code': code, 'state': state})}"
                    self.send_response(302)
                    self.send_header("Location", location)
                    self.end_headers()
                    return
                if parsed.path == "/userinfo":
                    auth = self.headers.get("Authorization", "")
                    token = auth.split(" ", 1)[1] if auth.lower().startswith("bearer ") else ""
                    claims = outer.tokens.get(token)
                    if not claims:
                        self._json({"error": "invalid_token"}, 401)
                        return
                    self._json(claims)
                    return
                if parsed.path == "/health":
                    self._json({"status": "ok", "issuer": outer.issuer})
                    return
                self._json({"error": "not_found"}, 404)

            def do_POST(self):
                parsed = urlparse(self.path)
                if parsed.path != "/token":
                    self._json({"error": "not_found"}, 404)
                    return
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length).decode("utf-8")
                form = {k: v[0] for k, v in parse_qs(raw).items()}
                if form.get("grant_type") != "authorization_code":
                    self._json({"error": "unsupported_grant_type"}, 400)
                    return
                if form.get("client_id") != outer.client_id or form.get("client_secret") != outer.client_secret:
                    self._json({"error": "invalid_client"}, 401)
                    return
                code_data = outer.codes.pop(form.get("code", ""), None)
                if not code_data:
                    self._json({"error": "invalid_grant"}, 400)
                    return
                verifier = form.get("code_verifier", "")
                if code_data.get("challenge"):
                    import hashlib
                    expected = _b64u(hashlib.sha256(verifier.encode("ascii")).digest())
                    if expected != code_data["challenge"]:
                        self._json({"error": "invalid_grant", "error_description": "PKCE verification failed"}, 400)
                        return
                claims = outer._claims(code_data.get("nonce", ""))
                id_token = jwt.encode(claims, outer.private_key, algorithm="RS256", headers={"kid": "mock-oidc-key"})
                access = secrets.token_urlsafe(24)
                outer.tokens[access] = claims
                self._json({"access_token": access, "token_type": "Bearer", "expires_in": 3600, "id_token": id_token, "scope": "openid profile email"})

        self.server = ThreadingHTTPServer((self.host, self.port), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--role", default="province")
    parser.add_argument("--tenant", default="default")
    parser.add_argument("--email", default="sso.user@example.com")
    parser.add_argument("--name", default="SSO 用户")
    parser.add_argument("--client-id", default="zhiwen-web")
    parser.add_argument("--client-secret", default="zhiwen-secret")
    args = parser.parse_args()
    srv = MockOIDCServer(args.host, args.port, role=args.role, tenant=args.tenant, email=args.email, name=args.name, client_id=args.client_id, client_secret=args.client_secret).start()
    print(f"PORT={srv.port}", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        srv.stop()


if __name__ == "__main__":
    main()
