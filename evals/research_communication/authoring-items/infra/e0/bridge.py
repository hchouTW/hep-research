"""Inside a sandbox without network: bridge.py SOCKET -- CMD... Listens on a loopback port, passes every connection to
the gate's Unix SOCKET, and runs CMD with the proxy variables set to that port. Standard library only; it is copied
into the run folder and has no other file of this package beside it."""
import os
import socket
import subprocess
import sys
import threading


def copy(a, b):
    try:
        while True:
            data = a.recv(65536)
            if not data:
                break
            b.sendall(data)
        b.shutdown(socket.SHUT_WR)
    except OSError:
        for s in (a, b):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def serve(c, path):
    with c, socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as u:
        try:
            u.connect(path)
        except OSError:
            return
        t = threading.Thread(target=copy, args=(c, u), daemon=True)
        t.start()
        copy(u, c)
        t.join()


def main():
    path, cmd = sys.argv[1], sys.argv[3:]
    srv = socket.create_server(("127.0.0.1", 0), backlog=64)

    def accept():
        while True:
            c, _ = srv.accept()
            threading.Thread(target=serve, args=(c, path), daemon=True).start()
    threading.Thread(target=accept, daemon=True).start()
    url = "http://127.0.0.1:%d" % srv.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if k.lower() != "no_proxy"}
    env.update({k: url for k in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy")})
    rc = subprocess.call(cmd, env=env)
    os._exit(rc if rc >= 0 else 128 - rc)


main()
