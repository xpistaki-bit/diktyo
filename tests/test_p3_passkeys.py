"""Passkeys (WebAuthn): nachgebildeter Authenticator mit echten Schlüsseln (ES256, Ed25519) – Anlegen nur mit Passwort,
Anmelden ohne Passwort und ohne zweiten Faktor, Prüfungen: Origin/RP-ID, Challenge einmalig, Signatur, UV-Flag,
Zähler (geklonter Schlüssel), Löschen; CBOR-Leser."""
import base64
import hashlib
import json
import os
import struct

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from fastapi.testclient import TestClient

from app import main, passkeys, users
from app.db import db

H = {"X-Requested-With": "diktyo"}


@pytest.fixture(autouse=True)
def _no_rate_limit():
    from app import auth
    auth._attempts.clear()  # die Anmeldegrenze je Adresse gilt für die ganze Testreihe
    yield
ORIGIN = "https://diktyo.example.test"
HO = dict(H, Origin=ORIGIN)


def b64u(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def cbor(v):
    def head(major, n):
        if n < 24:
            return bytes([major << 5 | n])
        for info, size in ((24, 1), (25, 2), (26, 4), (27, 8)):
            if n < 1 << (8 * size):
                return bytes([major << 5 | info]) + n.to_bytes(size, "big")
    if v is None:
        return b"\xf6"
    if isinstance(v, bool):
        return bytes([0xF5 if v else 0xF4])
    if isinstance(v, int):
        return head(0, v) if v >= 0 else head(1, -1 - v)
    if isinstance(v, bytes):
        return head(2, len(v)) + v
    if isinstance(v, str):
        b = v.encode()
        return head(3, len(b)) + b
    if isinstance(v, list):
        return head(4, len(v)) + b"".join(cbor(x) for x in v)
    if isinstance(v, dict):
        return head(5, len(v)) + b"".join(cbor(k) + cbor(x) for k, x in v.items())
    raise TypeError(v)


class Authenticator:
    def __init__(self, kind="es256", rp_id="diktyo.example.test"):
        self.kind, self.rp_id, self.count = kind, rp_id, 0
        self.key = ec.generate_private_key(ec.SECP256R1()) if kind == "es256" else ed25519.Ed25519PrivateKey.generate()
        self.cred_id = os.urandom(20)
        self.handle = None

    def cose(self):
        if self.kind == "es256":
            n = self.key.public_key().public_numbers()
            return cbor({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})
        raw = self.key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        return cbor({1: 1, 3: -8, -1: 6, -2: raw})

    def auth_data(self, flags, attested=False):
        self.count += 1
        ad = hashlib.sha256(self.rp_id.encode()).digest() + bytes([flags]) + struct.pack(">I", self.count)
        if attested:
            ad += b"\x00" * 16 + struct.pack(">H", len(self.cred_id)) + self.cred_id + self.cose()
        return ad

    def create(self, opts, origin=ORIGIN, flags=0x45):
        pk = opts["publicKey"]
        self.handle = pk["user"]["id"]
        cd = json.dumps({"type": "webauthn.create", "challenge": pk["challenge"], "origin": origin}).encode()
        att = cbor({"fmt": "none", "attStmt": {}, "authData": self.auth_data(flags, attested=True)})
        return {"id": b64u(self.cred_id), "rawId": b64u(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64u(cd), "attestationObject": b64u(att), "transports": ["internal"]}}

    def get(self, opts, origin=ORIGIN, flags=0x05, challenge=None):
        cd = json.dumps({"type": "webauthn.get", "challenge": challenge or opts["publicKey"]["challenge"], "origin": origin}).encode()
        ad = self.auth_data(flags)
        msg = ad + hashlib.sha256(cd).digest()
        sig = self.key.sign(msg, ec.ECDSA(hashes.SHA256())) if self.kind == "es256" else self.key.sign(msg)
        return {"id": b64u(self.cred_id), "rawId": b64u(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64u(cd), "authenticatorData": b64u(ad), "signature": b64u(sig), "userHandle": self.handle}}


def account(email):
    with db() as c:
        if not users.by_email(c, email):
            users.create(c, email, "passwort123", is_admin=False)
    cl = TestClient(main.app)
    assert cl.post("/api/auth/login", json={"email": email, "password": "passwort123"}, headers=H).status_code == 200
    return cl


def register(cl, auth, name="Laptop"):
    assert cl.post("/api/auth/passkeys/options", json={"password": "falsch"}, headers=HO).status_code == 400
    opts = cl.post("/api/auth/passkeys/options", json={"password": "passwort123"}, headers=HO).json()
    assert opts["publicKey"]["rp"]["id"] == "diktyo.example.test" and opts["publicKey"]["authenticatorSelection"]["userVerification"] == "required"
    r = cl.post("/api/auth/passkeys", json={"ticket": opts["ticket"], "credential": auth.create(opts), "name": name}, headers=HO)
    assert r.status_code == 200, r.text
    return r.json()


def login(auth, origin=ORIGIN, **kw):
    cl = TestClient(main.app)
    opts = cl.post("/api/auth/passkey/options", headers=dict(H, Origin=origin)).json()
    r = cl.post("/api/auth/passkey/login", json={"ticket": opts["ticket"], "credential": auth.get(opts, origin=origin, **kw)}, headers=dict(H, Origin=origin))
    return cl, r


@pytest.mark.parametrize("kind", ["es256", "ed25519"])
def test_passkey_register_and_login(kind):
    from app import auth as auth_mod
    email = f"pk-{kind}@x.de"
    cl = account(email)
    a = Authenticator(kind)
    out = register(cl, a)
    assert out["passkeys"][0]["name"] == "Laptop" and out["passkeys"][0]["transports"] == ["internal"]
    # derselbe Passkey nicht zweimal
    opts = cl.post("/api/auth/passkeys/options", json={"password": "passwort123"}, headers=HO).json()
    assert opts["publicKey"]["excludeCredentials"][0]["id"] == b64u(a.cred_id)
    assert cl.post("/api/auth/passkeys", json={"ticket": opts["ticket"], "credential": a.create(opts)}, headers=HO).status_code == 400
    # Anmeldung ohne Passwort, Sitzung gilt
    auth_mod._attempts.clear()
    s, r = login(a)
    assert r.status_code == 200, r.text
    assert r.json()["user"]["email"] == email and s.get("/api/auth/passkeys").json()["passkeys"][0]["last_used"]
    # andere Adresse (Phishing-Seite) -> abgelehnt
    _, r = login(a, origin="https://diktyo.evil.test")
    assert r.status_code in (400, 401)
    # Gerät hat Fingerabdruck/PIN nicht geprüft (UV fehlt) -> abgelehnt
    _, r = login(a, flags=0x01)
    assert r.status_code == 401 and "Bestätigung" in r.json()["error"]
    # geklonter Schlüssel: Zähler läuft zurück
    a.count = 0
    _, r = login(a)
    assert r.status_code == 401 and "Zähler" in r.json()["error"]


def test_passkey_checks_and_delete():
    from app import auth as auth_mod
    auth_mod._attempts.clear()
    cl = account("pk-checks@x.de")
    a = Authenticator()
    register(cl, a, "Handy")
    # Challenge nur einmal verwendbar
    t = TestClient(main.app)
    opts = t.post("/api/auth/passkey/options", headers=HO).json()
    cred = a.get(opts)
    assert t.post("/api/auth/passkey/login", json={"ticket": opts["ticket"], "credential": cred}, headers=HO).status_code == 200
    assert t.post("/api/auth/passkey/login", json={"ticket": opts["ticket"], "credential": a.get(opts)}, headers=HO).status_code == 401
    # falsche Signatur (fremder Schlüssel mit gleicher Credential-ID)
    b = Authenticator()
    b.cred_id, b.handle, b.count = a.cred_id, a.handle, a.count + 10
    _, r = login(b)
    assert r.status_code == 401 and "Signatur" in r.json()["error"]
    # ohne Origin-Header geht nichts
    assert TestClient(main.app).post("/api/auth/passkey/options", headers=H).status_code == 400
    # unbekannter Passkey
    _, r = login(Authenticator())
    assert r.status_code == 401
    # löschen -> Anmeldung nicht mehr möglich; fremde Passkeys lassen sich nicht löschen
    kid = cl.get("/api/auth/passkeys").json()["passkeys"][0]["id"]
    assert account("pk-other@x.de").delete(f"/api/auth/passkeys/{kid}", headers=H).status_code == 404
    assert cl.delete(f"/api/auth/passkeys/{kid}", headers=H).json()["passkeys"] == []
    auth_mod._attempts.clear()
    _, r = login(a)
    assert r.status_code == 401


def test_cbor_reader():
    v = {1: 2, 3: -7, -1: 1, "t": [True, False, None, "ä", b"\x00\x01"], "n": 70000, "big": 2 ** 40}
    assert passkeys.cbor_decode(cbor(v))[0] == v
    with pytest.raises(passkeys.PasskeyError):
        passkeys.cbor_decode(b"\x5f")  # unbestimmte Länge
    with pytest.raises(passkeys.PasskeyError):
        passkeys.cbor_decode(b"\x59\xff\xff")  # zu kurz
