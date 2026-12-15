"""Kleiner WebSocket-Client (RFC 6455) nur mit der Standardbibliothek – für kurze Anfrage/Antwort-Sitzungen
(z. B. den Matter-Server). Text-Nachrichten, Fragmentierung, Ping/Pong, ws:// und wss://."""
import base64
import json
import os
import socket
import ssl
import struct
from urllib.parse import urlsplit


class WSError(Exception):
    pass


class WebSocket:
    def __init__(self, url, timeout=10, verify=True):
        u = urlsplit(url)
        if u.scheme not in ("ws", "wss"):
            raise WSError("Adresse muss mit ws:// oder wss:// beginnen")
        port = u.port or (443 if u.scheme == "wss" else 80)
        try:
            s = socket.create_connection((u.hostname, port), timeout=timeout)
        except OSError as ex:
            raise WSError(f"Keine Verbindung zu {u.hostname}:{port} ({ex.strerror or ex})")
        if u.scheme == "wss":
            ctx = ssl.create_default_context()
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2  # TLS 1.0/1.1 sind unsicher
            if not verify:
                ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
            s = ctx.wrap_socket(s, server_hostname=u.hostname)
        self.s, self.buf = s, b""
        key = base64.b64encode(os.urandom(16)).decode()
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        host = u.hostname if not u.port else f"{u.hostname}:{u.port}"
        self.s.sendall((f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        head = self._until(b"\r\n\r\n")
        status = head.split(b"\r\n", 1)[0].decode("latin-1")
        if " 101 " not in status + " ":
            self.close()
            raise WSError(f"Kein WebSocket unter {url} ({status.strip() or 'keine Antwort'})")

    def _read(self, n):
        while len(self.buf) < n:
            try:
                chunk = self.s.recv(65536)
            except socket.timeout:
                raise WSError("Zeitüberschreitung beim Lesen")
            if not chunk:
                raise WSError("Verbindung geschlossen")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _until(self, mark):
        while mark not in self.buf:
            chunk = self.s.recv(65536)
            if not chunk:
                raise WSError("Verbindung geschlossen")
            self.buf += chunk
            if len(self.buf) > 65536:
                raise WSError("Ungültige Antwort")
        i = self.buf.index(mark) + len(mark)
        out, self.buf = self.buf[:i], self.buf[i:]
        return out

    def _frame(self, op, data):
        hdr = bytes([0x80 | op])
        n = len(data)
        if n < 126:
            hdr += bytes([0x80 | n])
        elif n < 65536:
            hdr += bytes([0x80 | 126]) + struct.pack("!H", n)
        else:
            hdr += bytes([0x80 | 127]) + struct.pack("!Q", n)
        mask = os.urandom(4)
        self.s.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def send(self, obj):
        self._frame(0x1, json.dumps(obj).encode())

    def recv(self, limit=64 * 1024 * 1024):
        """Nächste vollständige Text-/Binärnachricht (Ping wird beantwortet). -> str"""
        parts, total = [], 0
        while True:
            b0, b1 = self._read(2)
            op, n = b0 & 0x0F, b1 & 0x7F
            if n == 126:
                n = struct.unpack("!H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack("!Q", self._read(8))[0]
            mask = self._read(4) if b1 & 0x80 else None
            total += n
            if total > limit:
                raise WSError("Nachricht zu groß")
            data = self._read(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if op == 0x8:
                raise WSError("Verbindung vom Server geschlossen")
            if op == 0x9:
                self._frame(0xA, data)
                continue
            if op == 0xA:
                continue
            parts.append(data)
            if b0 & 0x80:
                return b"".join(parts).decode("utf-8", "replace")

    def recv_json(self):
        return json.loads(self.recv())

    def close(self):
        try:
            self._frame(0x8, b"")
        except OSError:
            pass
        try:
            self.s.close()
        except OSError:
            pass
