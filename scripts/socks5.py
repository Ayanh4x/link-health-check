#!/usr/bin/env python3
"""Minimal no-auth SOCKS5 CONNECT proxy (TCP, IPv4/IPv6/domain)."""
import socket, threading, struct, sys

def pipe(src, dst):
    try:
        while True:
            d = src.recv(65536)
            if not d:
                break
            dst.sendall(d)
    except Exception:
        pass
    try:
        dst.shutdown(socket.SHUT_WR)
    except Exception:
        pass

def recv_exact(c, n):
    b = b''
    while len(b) < n:
        d = c.recv(n - len(b))
        if not d:
            raise ConnectionError('eof')
        b += d
    return b

def handle(c):
    try:
        c.settimeout(30)
        hdr = recv_exact(c, 2)
        if hdr[0] != 5:
            c.close(); return
        recv_exact(c, hdr[1])
        c.sendall(b'\x05\x00')
        req = recv_exact(c, 4)
        if req[1] != 1:
            c.sendall(b'\x05\x07\x00\x01' + b'\x00' * 6); c.close(); return
        atyp = req[3]
        if atyp == 1:
            addr = socket.inet_ntoa(recv_exact(c, 4))
        elif atyp == 3:
            l = recv_exact(c, 1)[0]
            addr = recv_exact(c, l).decode()
        elif atyp == 4:
            addr = socket.inet_ntop(socket.AF_INET6, recv_exact(c, 16))
        else:
            c.sendall(b'\x05\x08\x00\x01' + b'\x00' * 6); c.close(); return
        port = struct.unpack('>H', recv_exact(c, 2))[0]
        try:
            s = socket.create_connection((addr, port), timeout=12)
        except Exception:
            c.sendall(b'\x05\x05\x00\x01' + b'\x00' * 6); c.close(); return
        c.sendall(b'\x05\x00\x00\x01' + b'\x00' * 4 + b'\x00\x00')
        c.settimeout(None); s.settimeout(None)
        t = threading.Thread(target=pipe, args=(s, c), daemon=True)
        t.start()
        pipe(c, s)
        try: s.close()
        except Exception: pass
        c.close()
    except Exception:
        try: c.close()
        except Exception: pass

def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 1080
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(('127.0.0.1', port))
    srv.listen(128)
    print('socks5 listening on 127.0.0.1:%d' % port, flush=True)
    while True:
        c, _ = srv.accept()
        threading.Thread(target=handle, args=(c,), daemon=True).start()

if __name__ == '__main__':
    main()
