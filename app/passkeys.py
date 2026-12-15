"""Passkeys (WebAuthn Level 2) für die Anmeldung an díktyo – ohne Zusatzbibliothek: kleiner CBOR-Leser, COSE-Schlüssel
(ES256, RS256, EdDSA/Ed25519) mit `cryptography`.

Ablauf
- Anlegen (angemeldet, Passwort bestätigt): Optionen mit Zufalls-Challenge -> navigator.credentials.create() ->
  register(): Client-Daten (Typ, Challenge, Origin), authenticatorData (RP-ID-Hash, Flags UP/AT), Credential-ID und
  öffentlicher Schlüssel; Attestierung wird nicht ausgewertet („none“ – für ein Heimnetz-Werkzeug genügt das).
- Anmelden: Optionen ohne Benutzer (auffindbare Passkeys) -> navigator.credentials.get() -> login(): Passkey per
  Credential-ID, Signatur über authenticatorData ‖ SHA-256(clientDataJSON), Flags UP und UV (Gerät hat Fingerabdruck,
  Gesicht oder PIN geprüft – daher ersetzt der Passkey Passwort und zweiten Faktor), Zähler gegen Klone.
- RP-ID ist der Hostname der Seite (Origin-Header). Browser erlauben Passkeys nur über HTTPS mit Namen oder auf localhost.
Challenges liegen in der Datenbank (5 Minuten, einmal verwendbar), damit Web-App und Neustarts egal sind.
"""
import base64
import hashlib
import json
import secrets
import struct
import time
from urllib.parse import urlsplit

CHALLENGE_SECONDS = 300
ALGS = [-7, -8, -257]  # ES256, EdDSA, RS256


class PasskeyError(Exception):
    pass


def b64u(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def unb64u(s):
    if not isinstance(s, str):
        raise PasskeyError("Ungültige Antwort des Browsers")
    try:
        return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    except (ValueError, TypeError):
        raise PasskeyError("Ungültige Antwort des Browsers")


# ------------------------------------------------------------------ CBOR (RFC 8949), nur was WebAuthn braucht
def cbor_decode(data, pos=0, depth=0):
    """-> (Wert, nächste Position). Ganzzahlen, Bytes, Text, Arrays, Maps, true/false/null, Gleitkomma."""
    if depth > 16 or pos >= len(data):
        raise PasskeyError("CBOR ungültig")
    ib = data[pos]
    major, info = ib >> 5, ib & 0x1F
    pos += 1
    if info < 24:
        val = info
    elif info in (24, 25, 26, 27):
        n = 1 << (info - 24)
        if pos + n > len(data):
            raise PasskeyError("CBOR ungültig")
        if major == 7 and info in (25, 26, 27):  # Gleitkomma
            fmt = {25: ">e", 26: ">f", 27: ">d"}[info]
            return struct.unpack(fmt, data[pos:pos + n])[0], pos + n
        val = int.from_bytes(data[pos:pos + n], "big")
        pos += n
    else:
        raise PasskeyError("CBOR: unbestimmte Längen werden nicht unterstützt")
    if major == 0:
        return val, pos
    if major == 1:
        return -1 - val, pos
    if major in (2, 3):
        if pos + val > len(data):
            raise PasskeyError("CBOR ungültig")
        raw = data[pos:pos + val]
        return (bytes(raw) if major == 2 else raw.decode("utf-8")), pos + val
    if major == 4:
        out = []
        for _ in range(val):
            v, pos = cbor_decode(data, pos, depth + 1)
            out.append(v)
        return out, pos
    if major == 5:
        out = {}
        for _ in range(val):
            k, pos = cbor_decode(data, pos, depth + 1)
            v, pos = cbor_decode(data, pos, depth + 1)
            out[k] = v
        return out, pos
    if major == 7:
        return {20: False, 21: True, 22: None, 23: None}.get(val), pos
    raise PasskeyError("CBOR ungültig")


# ------------------------------------------------------------------ COSE-Schlüssel
def cose_to_key(cose):
    """COSE_Key (dict) -> (alg, öffentlicher Schlüssel von cryptography)."""
    from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
    kty, alg = cose.get(1), cose.get(3)
    if kty == 2 and alg == -7 and cose.get(-1) == 1:  # EC2, ES256, P-256
        x, y = cose.get(-2), cose.get(-3)
        if not (isinstance(x, bytes) and isinstance(y, bytes) and len(x) == len(y) == 32):
            raise PasskeyError("Schlüssel ungültig")
        return alg, ec.EllipticCurvePublicNumbers(int.from_bytes(x, "big"), int.from_bytes(y, "big"), ec.SECP256R1()).public_key()
    if kty == 1 and alg == -8 and cose.get(-1) == 6:  # OKP, EdDSA, Ed25519
        x = cose.get(-2)
        if not (isinstance(x, bytes) and len(x) == 32):
            raise PasskeyError("Schlüssel ungültig")
        return alg, ed25519.Ed25519PublicKey.from_public_bytes(x)
    if kty == 3 and alg == -257:  # RSA, RS256
        n, e = cose.get(-1), cose.get(-2)
        if not (isinstance(n, bytes) and isinstance(e, bytes)) or len(n) < 256:
            raise PasskeyError("Schlüssel ungültig")
        return alg, rsa.RSAPublicNumbers(int.from_bytes(e, "big"), int.from_bytes(n, "big")).public_key()
    raise PasskeyError("Dieser Passkey-Typ wird nicht unterstützt")


def verify_sig(cose_bytes, sig, data):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, padding
    alg, key = cose_to_key(cbor_decode(cose_bytes)[0])
    try:
        if alg == -7:
            key.verify(sig, data, ec.ECDSA(hashes.SHA256()))
        elif alg == -8:
            key.verify(sig, data)
        else:
            key.verify(sig, data, padding.PKCS1v15(), hashes.SHA256())
    except (InvalidSignature, ValueError):
        raise PasskeyError("Signatur ungültig")


# ------------------------------------------------------------------ authenticatorData
def parse_auth_data(ad):
    if len(ad) < 37:
        raise PasskeyError("authenticatorData zu kurz")
    out = dict(rp_hash=ad[:32], flags=ad[32], count=struct.unpack(">I", ad[33:37])[0], cred_id=None, cose=None)
    if out["flags"] & 0x40:  # AT: Credential-Daten folgen
        if len(ad) < 55:
            raise PasskeyError("authenticatorData zu kurz")
        n = struct.unpack(">H", ad[53:55])[0]
        out["cred_id"] = ad[55:55 + n]
        cose, end = cbor_decode(ad, 55 + n)
        if not isinstance(cose, dict):
            raise PasskeyError("Schlüssel ungültig")
        out["cose"] = ad[55 + n:end]
    return out


def rp_of(origin):
    """Origin-Header der Seite -> (origin, rp_id). Leer, wenn der Browser keinen schickt."""
    if not origin:
        raise PasskeyError("Origin fehlt – Passkeys gehen nur aus dem Browser")
    u = urlsplit(origin)
    if u.scheme not in ("https", "http") or not u.hostname:
        raise PasskeyError("Origin ungültig")
    return f"{u.scheme}://{u.netloc}", u.hostname


def _client_data(raw_b64, typ, challenge, origin):
    raw = unb64u(raw_b64)
    try:
        cd = json.loads(raw)
    except ValueError:
        raise PasskeyError("Ungültige Antwort des Browsers")
    if cd.get("type") != typ:
        raise PasskeyError("Falscher Ablauf")
    if cd.get("challenge") != challenge:
        raise PasskeyError("Anfrage abgelaufen – bitte erneut versuchen")
    if cd.get("origin") != origin:
        raise PasskeyError("Passkey gehört zu einer anderen Adresse")
    return raw


# ------------------------------------------------------------------ Challenges
def new_challenge(c, kind, user_id=None):
    cid, ch = secrets.token_urlsafe(16), b64u(secrets.token_bytes(32))
    c.execute("DELETE FROM webauthn_challenges WHERE expires < ?", (time.time(),))
    c.execute("INSERT INTO webauthn_challenges(id, user_id, kind, challenge, expires) VALUES(?,?,?,?,?)",
              (cid, user_id, kind, ch, time.time() + CHALLENGE_SECONDS))
    return cid, ch


def take_challenge(c, cid, kind, user_id=None):
    r = c.execute("SELECT * FROM webauthn_challenges WHERE id=? AND kind=?", (str(cid or ""), kind)).fetchone()
    if r:
        c.execute("DELETE FROM webauthn_challenges WHERE id=?", (r["id"],))
    if not r or r["expires"] < time.time() or (user_id is not None and r["user_id"] != user_id):
        raise PasskeyError("Anfrage abgelaufen – bitte erneut versuchen")
    return r["challenge"]


def _handle(c, user):
    r = c.execute("SELECT webauthn_handle FROM users WHERE id=?", (user["id"],)).fetchone()
    if r and r["webauthn_handle"]:
        return r["webauthn_handle"]
    h = b64u(secrets.token_bytes(32))
    c.execute("UPDATE users SET webauthn_handle=? WHERE id=?", (h, user["id"]))
    return h


def register_options(c, user, origin):
    _, rp_id = rp_of(origin)
    cid, ch = new_challenge(c, "create", user["id"])
    exclude = [dict(type="public-key", id=r["cred_id"]) for r in c.execute("SELECT cred_id FROM passkeys WHERE user_id=?", (user["id"],))]
    return dict(ticket=cid, publicKey=dict(
        challenge=ch, rp=dict(id=rp_id, name="díktyo"),
        user=dict(id=_handle(c, user), name=user["email"], displayName=user["email"]),
        pubKeyCredParams=[dict(type="public-key", alg=a) for a in ALGS],
        authenticatorSelection=dict(residentKey="required", requireResidentKey=True, userVerification="required"),
        excludeCredentials=exclude, attestation="none", timeout=CHALLENGE_SECONDS * 1000))


def register(c, user, origin, ticket, cred, name=""):
    origin, rp_id = rp_of(origin)
    ch = take_challenge(c, ticket, "create", user["id"])
    resp = (cred or {}).get("response") or {}
    _client_data(resp.get("clientDataJSON"), "webauthn.create", ch, origin)
    att, _ = cbor_decode(unb64u(resp.get("attestationObject")))
    if not isinstance(att, dict) or not isinstance(att.get("authData"), bytes):
        raise PasskeyError("Ungültige Antwort des Browsers")
    ad = parse_auth_data(att["authData"])
    if ad["rp_hash"] != hashlib.sha256(rp_id.encode()).digest():
        raise PasskeyError("Passkey gehört zu einer anderen Adresse")
    if not ad["flags"] & 0x01 or not ad["flags"] & 0x04:
        raise PasskeyError("Das Gerät hat die Bestätigung (Fingerabdruck, Gesicht oder PIN) nicht gemeldet")
    if not ad["cred_id"] or not ad["cose"]:
        raise PasskeyError("Ungültige Antwort des Browsers")
    cose_to_key(cbor_decode(ad["cose"])[0])  # unterstützter Typ?
    cid = b64u(ad["cred_id"])
    if cid != (cred or {}).get("id"):
        raise PasskeyError("Ungültige Antwort des Browsers")
    if c.execute("SELECT 1 FROM passkeys WHERE cred_id=?", (cid,)).fetchone():
        raise PasskeyError("Dieser Passkey ist schon angelegt")
    trans = ",".join(t for t in (resp.get("transports") or []) if isinstance(t, str))[:100]
    from .db import now
    pk = c.execute("INSERT INTO passkeys(user_id, cred_id, public_key, sign_count, name, rp_id, transports, created) VALUES(?,?,?,?,?,?,?,?)",
                   (user["id"], cid, ad["cose"], ad["count"], (name or "Passkey").strip()[:60], rp_id, trans, now())).lastrowid
    return pk


def login_options(c, origin):
    _, rp_id = rp_of(origin)
    cid, ch = new_challenge(c, "get")
    return dict(ticket=cid, publicKey=dict(challenge=ch, rpId=rp_id, userVerification="required", allowCredentials=[],
                                           timeout=CHALLENGE_SECONDS * 1000))


def login(c, origin, ticket, cred):
    """-> Benutzerzeile. Prüft alles; der Zähler wird nur bei Erfolg gespeichert."""
    origin, rp_id = rp_of(origin)
    ch = take_challenge(c, ticket, "get")
    resp = (cred or {}).get("response") or {}
    raw_cd = _client_data(resp.get("clientDataJSON"), "webauthn.get", ch, origin)
    pk = c.execute("SELECT * FROM passkeys WHERE cred_id=?", (str((cred or {}).get("id") or ""),)).fetchone()
    if not pk:
        raise PasskeyError("Dieser Passkey ist in díktyo nicht (mehr) bekannt")
    if pk["rp_id"] != rp_id:
        raise PasskeyError("Passkey gehört zu einer anderen Adresse")
    ad_raw = unb64u(resp.get("authenticatorData"))
    ad = parse_auth_data(ad_raw)
    if ad["rp_hash"] != hashlib.sha256(rp_id.encode()).digest():
        raise PasskeyError("Passkey gehört zu einer anderen Adresse")
    if not ad["flags"] & 0x01 or not ad["flags"] & 0x04:
        raise PasskeyError("Das Gerät hat die Bestätigung (Fingerabdruck, Gesicht oder PIN) nicht gemeldet")
    verify_sig(bytes(pk["public_key"]), unb64u(resp.get("signature")), ad_raw + hashlib.sha256(raw_cd).digest())
    if ad["count"] or pk["sign_count"]:
        if ad["count"] <= pk["sign_count"]:
            raise PasskeyError("Zähler des Passkeys passt nicht – möglicherweise kopiert. Bitte Passkey neu anlegen.")
    uh = resp.get("userHandle")
    u = c.execute("SELECT * FROM users WHERE id=?", (pk["user_id"],)).fetchone()
    if uh and u and u["webauthn_handle"] and uh != u["webauthn_handle"]:
        raise PasskeyError("Passkey passt nicht zum Konto")
    from .db import now
    c.execute("UPDATE passkeys SET sign_count=?, last_used=? WHERE id=?", (ad["count"], now(), pk["id"]))
    return u, pk


def list_for(c, uid):
    return [dict(id=r["id"], name=r["name"], created=r["created"], last_used=r["last_used"], rp_id=r["rp_id"],
                 transports=[t for t in (r["transports"] or "").split(",") if t])
            for r in c.execute("SELECT * FROM passkeys WHERE user_id=? ORDER BY created", (uid,))]
