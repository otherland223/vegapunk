"""Inside the trial sandbox: forward 127.0.0.1:<port> to the proxy socket, then run claude.

Usage: python3 -I /opt/factory/launch.py <port> -- <claude argv...>
The sandbox has only loopback. This forwarder is the one way out, to the host proxy's Unix socket.
stdin, stdout and stderr go to claude unchanged. The exit code is claude's.
"""
import socket
import subprocess
import sys
import threading

SOCK = "/run/factory/proxy.sock"


def pipe(src, dst):
    try:
        while True:
            d = src.recv(65536)
            if not d:
                break
            dst.sendall(d)
    except OSError:
        pass
    finally:
        try:
            dst.shutdown(socket.SHUT_WR)
        except OSError:
            pass


def conn(c):
    u = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        u.connect(SOCK)
    except OSError:
        c.close()
        return
    a = threading.Thread(target=pipe, args=(c, u), daemon=True)
    b = threading.Thread(target=pipe, args=(u, c), daemon=True)
    a.start(); b.start(); a.join(); b.join()
    c.close(); u.close()


def serve(lsock):
    while True:
        c, _ = lsock.accept()
        threading.Thread(target=conn, args=(c,), daemon=True).start()


def main():
    port = int(sys.argv[1])
    argv = sys.argv[sys.argv.index("--") + 1:]
    lsock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    lsock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    lsock.bind(("127.0.0.1", port))
    lsock.listen(64)
    threading.Thread(target=serve, args=(lsock,), daemon=True).start()
    sys.exit(subprocess.run(argv).returncode)


if __name__ == "__main__":
    main()
