"""Local mock SAML 2.0 IdP for SP integration tests and E2E verification.

Not for production use. Generates a self-signed IdP keypair, signs SAML
Responses with XMLDSig, and serves an auto-submit POST binding form.
"""
from __future__ import annotations

import argparse
import base64
import html
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from lxml import etree
from signxml import XMLSigner, methods


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class MockSAMLIdP:
    def __init__(self, host: str = "127.0.0.1", port: int = 0, *, entity_id: str = "urn:mock-saml-idp", role: str = "province", tenant: str = "default", email: str = "saml.user@example.com", name: str = "SAML 用户"):
        self.host = host
        self.port = port
        self.entity_id = entity_id
        self.role = role
        self.tenant = tenant
        self.email = email
        self.name = name
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Mock SAML IdP")])
        now = datetime.now(timezone.utc)
        self.cert = x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(self.key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=365)).sign(self.key, hashes.SHA256())
        self.cert_pem = self.cert.public_bytes(serialization.Encoding.PEM).decode("ascii")
        self.key_pem = self.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode("ascii")
        self.server = None
        self.thread = None

    @property
    def sso_url(self) -> str:
        return f"http://{self.host}:{self.port}/sso"

    def build_response(self, *, sp_entity_id: str, acs_url: str, role: str | None = None, tenant: str | None = None, email: str | None = None, name: str | None = None, audience: str | None = None, not_before: datetime | None = None, not_after: datetime | None = None, sign_assertion_only: bool = False, tamper: bool = False, status: str = "urn:oasis:names:tc:SAML:2.0:status:Success") -> str:
        now = datetime.now(timezone.utc)
        nb = _iso(not_before or (now - timedelta(minutes=5)))
        na = _iso(not_after or (now + timedelta(minutes=10)))
        role = role or self.role
        tenant = tenant or self.tenant
        email = email or self.email
        name = name or self.name
        audience = audience or sp_entity_id
        resp_id = f"_resp{int(time.time() * 1000)}"
        assert_id = f"_assert{int(time.time() * 1000)}"
        xml = f'''<samlp:Response xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol" xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion" ID="{resp_id}" Version="2.0" IssueInstant="{_iso(now)}" Destination="{html.escape(acs_url)}">
<saml:Issuer>{html.escape(self.entity_id)}</saml:Issuer>
<samlp:Status><samlp:StatusCode Value="{status}"/></samlp:Status>
<saml:Assertion ID="{assert_id}" Version="2.0" IssueInstant="{_iso(now)}">
<saml:Issuer>{html.escape(self.entity_id)}</saml:Issuer>
<saml:Subject><saml:NameID Format="urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress">{html.escape(email)}</saml:NameID></saml:Subject>
<saml:Conditions NotBefore="{nb}" NotOnOrAfter="{na}"><saml:AudienceRestriction><saml:Audience>{html.escape(audience)}</saml:Audience></saml:AudienceRestriction></saml:Conditions>
<saml:AttributeStatement>
<saml:Attribute Name="role_id"><saml:AttributeValue>{html.escape(role)}</saml:AttributeValue></saml:Attribute>
<saml:Attribute Name="tenant_id"><saml:AttributeValue>{html.escape(tenant)}</saml:AttributeValue></saml:Attribute>
<saml:Attribute Name="email"><saml:AttributeValue>{html.escape(email)}</saml:AttributeValue></saml:Attribute>
<saml:Attribute Name="name"><saml:AttributeValue>{html.escape(name)}</saml:AttributeValue></saml:Attribute>
</saml:AttributeStatement>
</saml:Assertion></samlp:Response>'''
        root = etree.fromstring(xml.encode("utf-8"))
        signer = XMLSigner(method=methods.enveloped, signature_algorithm="rsa-sha256", digest_algorithm="sha256", c14n_algorithm="http://www.w3.org/2001/10/xml-exc-c14n#")
        target = root.find(".//{urn:oasis:names:tc:SAML:2.0:assertion}Assertion") if sign_assertion_only else root
        signed = signer.sign(target, key=self.key_pem, cert=self.cert_pem)
        if sign_assertion_only:
            assertion = root.find(".//{urn:oasis:names:tc:SAML:2.0:assertion}Assertion")
            assertion.getparent().replace(assertion, signed)
        else:
            root = signed
        out = etree.tostring(root, xml_declaration=True, encoding="UTF-8").decode("utf-8")
        if tamper:
            out = out.replace(html.escape(email), "tampered@evil.test")
        return base64.b64encode(out.encode("utf-8")).decode("ascii")

    def start(self) -> "MockSAMLIdP":
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def do_GET(self):
                parsed = urlparse(self.path)
                if parsed.path == "/sso":
                    q = parse_qs(parsed.query)
                    relay = (q.get("RelayState") or [""])[0]
                    acs = outer.acs_url or "http://127.0.0.1:8000/api/auth/saml/acs"
                    sp = outer.sp_entity_id or "http://127.0.0.1:8000/api/auth/saml/metadata"
                    saml = outer.build_response(sp_entity_id=sp, acs_url=acs)
                    body = (
                        '<!doctype html><html><body><form id="f" method="post" action="' + html.escape(acs) + '">'
                        '<input type="hidden" name="SAMLResponse" value="' + saml + '">'
                        '<input type="hidden" name="RelayState" value="' + html.escape(relay) + '">'
                        '</form><script>document.getElementById("f").submit()</script></body></html>'
                    )
                    data = body.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                if parsed.path == "/health":
                    data = b'{"status":"ok"}'
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                self.send_response(404)
                self.end_headers()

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
    parser.add_argument("--email", default="saml.user@example.com")
    parser.add_argument("--name", default="SAML 用户")
    parser.add_argument("--sp-entity-id", default="")
    parser.add_argument("--acs-url", default="")
    args = parser.parse_args()
    srv = MockSAMLIdP(args.host, args.port, role=args.role, tenant=args.tenant, email=args.email, name=args.name)
    srv.sp_entity_id = args.sp_entity_id
    srv.acs_url = args.acs_url
    srv.start()
    print(f"PORT={srv.port}", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        srv.stop()


if __name__ == "__main__":
    main()
