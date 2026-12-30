"""API-only network for held-out sessions (task 2.5, V-15): the sandbox has no network of its own (bwrap
--unshare-net); the one way out is a Unix socket to this gate on the host, which opens CONNECT tunnels to the hosts on
its list and refuses and counts everything else. TLS stays end to end: the gate sees host names only."""
from __future__ import annotations

import os
import selectors
import socket
import threading
from collections import Counter
from pathlib import Path

ALLOWED = ("api.anthropic.com:443",)
SOCK_INSIDE, BRIDGE_INSIDE = "/run/e0/net.sock", "/opt/e0/bridge.py"


def pump(a: socket.socket, b: socket.socket) -> None:
    """Copy both ways until both sides have closed."""
    with selectors.DefaultSelector() as sel:
        sel.register(a, selectors.EVENT_READ, b)
        sel.register(b, selectors.EVENT_READ, a)
        while sel.get_map():
            for key, _ in sel.select():
                try:
                    data = key.fileobj.recv(65536)
                    if data:
                        key.data.sendall(data)
                        continue
                    key.data.shutdown(socket.SHUT_WR)
                except OSError:
                    return
                sel.unregister(key.fileobj)


class Gate:
    def __init__(self, path: Path, allowed=ALLOWED):
        self.path, self.allowed = Path(path), sorted(allowed)
        self.ok, self.denied, self.failed = Counter(), Counter(), Counter()

    def __enter__(self):
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(str(self.path))
        os.chmod(self.path, 0o600)
        self.srv.listen(64)
        threading.Thread(target=self._accept, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.srv.close()
        self.path.unlink(missing_ok=True)

    def _accept(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _serve(self, c: socket.socket) -> None:
        with c:
            try:
                head = b""
                while b"\r\n\r\n" not in head and len(head) < 65536:
                    data = c.recv(4096)
                    if not data:
                        return
                    head += data
                words = head.split(b"\r\n", 1)[0].decode("latin-1").split()
                method, target = (words + ["", ""])[:2]
                if method != "CONNECT":  # plain http: refuse, name the host
                    target = target.split("//", 1)[-1].split("/", 1)[0]
                    target += "" if ":" in target else ":80"
                if method != "CONNECT" or target not in self.allowed:
                    self.denied[target[:200]] += 1
                    c.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                    return
                host, port = target.rsplit(":", 1)
                try:
                    up = socket.create_connection((host, int(port)), 30)
                except OSError:
                    self.failed[target] += 1
                    c.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                    return
                with up:
                    up.settimeout(None)
                    self.ok[target] += 1
                    c.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                    rest = head.split(b"\r\n\r\n", 1)[1]
                    if rest:
                        up.sendall(rest)
                    pump(c, up)
            except OSError:
                pass

    def report(self) -> dict:
        return {"mode": "api-only", "allowed_hosts": self.allowed, "allowed": dict(self.ok), "denied": dict(self.denied),
                "failed": dict(self.failed)}
