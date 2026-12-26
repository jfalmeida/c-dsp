#!/usr/bin/env python3
"""The other end of usbnet with no DSP: the simulated one of dsp_lab.py. It shows that reports go through whole. It does not answer what identifies
or activates a real unit (command 40 and command 02), so Dirac Live is not expected to accept it."""
import asyncio, os, socket, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")]
import dsp_lab


def report(f):
    """64-byte report -> frame, or None if the checksum is wrong"""
    n = f[0]
    return bytes(f[:n + 1]) if 1 < n < 64 and sum(f[:n]) & 255 == f[n] else None


def main(port=5334):
    dsp_lab.STATE = os.devnull
    d = dsp_lab.Fake()
    d.attached = True
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", port))
    s.listen(1)
    print("fakehost: waiting on 127.0.0.1:%d" % port, flush=True)
    while True:
        c, _ = s.accept()
        c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        try:
            with c, c.makefile("rb") as r:  # both, or the client is left hanging
                if r.readline(20) != b"CDSP-USB 1\n":
                    continue
                c.sendall(b"OK\n")
                print("fakehost: in use", flush=True)
                while len(x := r.read(64)) == 64:
                    f = report(x)
                    if f is None:
                        print("fakehost: a report that makes no sense, starts with", x[:4].hex(), flush=True)
                        continue
                    a = None if f[1] in (0x40, 0x02) else asyncio.run(d.request(f))
                    print("fakehost: command %02X, %s" % (f[1], "no answer" if a is None else "%d bytes back" % len(a)), flush=True)
                    if a:
                        c.sendall(a.ljust(64, b"\0"))
        except OSError:
            pass
        print("fakehost: free", flush=True)


if __name__ == "__main__":
    main()
