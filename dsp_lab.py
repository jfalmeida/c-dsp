#!/usr/bin/env python3
"""Bancada de testes para a app web do miniDSP C-DSP 8x12 DL. So precisa do Python 3.8 ou mais recente.

  python3 dsp_lab.py              DSP falso. O plugin oficial e a nossa app ligam-se os dois a ele.
  python3 dsp_lab.py real         DSP verdadeiro por USB, so leitura: as escritas da nossa app sao travadas.
  python3 dsp_lab.py real --write DSP verdadeiro, com escrita. Amplificadores desligados na primeira vez.
  python3 dsp_lab.py --reset      DSP falso como vem de fabrica. Sem isto, lembra-se da ultima vez.
  python3 dsp_lab.py compare      Compara o que o plugin e a app enviaram na ultima sessao.
  python3 dsp_lab.py dump         DSP verdadeiro, so leitura: copia para dump/ o que ele guarda na flash (programa do DSP incluido).

A app abre em http://localhost:8080. Ctrl+C para sair. As tramas ficam em logs/.
"""
import argparse, asyncio, base64, glob, hashlib, json, math, os, random, re, socket, struct, subprocess, sys, time, webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(HERE, "logs")
LEARNED = os.path.join(HERE, "learned.json")
STATE = os.path.join(HERE, "fake_state.json")
HELPER = "Contents/Resources/add/MiniDSP.app/Contents/MacOS/MiniDsp"
PORT = 5333


# ---------- Protocol ----------
def seal(b):
    """Adds the checksum to a frame that starts with its own length."""
    return bytes(b) + bytes([sum(b) & 255])


def split_frames(buf):
    """Frames from a TCP chunk: [len][cmd][data][sum]. Zeros between frames are padding. Returns (frames, bad, rest)."""
    out, bad, i = [], b"", 0
    while i < len(buf):
        n = buf[i]
        if n == 0:
            i += 1
        elif i + n + 1 > len(buf):
            return out, bad, buf[i:]
        elif n >= 2 and sum(buf[i:i + n]) & 255 == buf[i + n]:
            out.append(bytes(buf[i:i + n + 1]))
            i += n + 1
        else:
            bad += buf[i:i + 1]
            i += 1
    return out, bad, b""


def split_replies(buf):
    """Replies have no checksum over TCP. 00, 01 and FF are single bytes; the rest start with their length."""
    out, i = [], 0
    while i < len(buf):
        n = 1 if buf[i] in (0, 1, 255) else buf[i]
        if i + n > len(buf):
            return out, buf[i:]
        out.append(bytes(buf[i:i + n]))
        i += n
    return out, b""


def load_factory():
    """Addresses, names and values from a plugin .xml."""
    names, words, filt, path = {}, {}, {}, os.path.join(HERE, "factory.xml")
    if not os.path.exists(path):
        return names, words, filt
    text = open(path, encoding="utf-8", errors="replace").read()
    for kind, name, addr, body in re.findall(r'<(item|filter) name="(\w+)" addr="(\d+)">(.*?)</\1>', text, re.S):
        a, hx = int(addr), re.search(r"<hex>([^<]*)", body)
        for k, h in enumerate(x for x in (hx.group(1) if hx else "").split(",") if x.strip()):
            words[a + k] = struct.pack("<I", int(h, 16))
            if kind == "filter" and k == 0:
                filt[a] = [len([x for x in hx.group(1).split(",") if x.strip()]) // 5, "<bypass>1" in body]
            if kind == "item":
                names[a] = name
            elif k % 5 == 0:
                names[a + k] = name + (" biquad %d" % (k // 5 + 1) if name.startswith("BPF") else "")
    return names, words, filt


NAMES, FACTORY, FILTERS = load_factory()
NWORDS = 1976
HEAD1 = bytes.fromhex("048707130f0000")  # the 7 bytes the plugin puts in front of the values
REGS = {0xFFA1: "DSP version", 0xFFA3: "DSP load check", 0xFFC8: "timestamps", 0xFFD8: "preset", 0xFFD9: "source", 0xFFA9: "source", 0xFFDA: "volume and mute",
        0xFFDB: "mute", 0xFFE0: "Dirac", 0xFFE5: "channel mode", 0xFFE7: "sub channels and knob", 0xFFE9: "sub level", 0xFFFE: "board id",
        0xFFFC: "board id", 0xFF80: "power timing", 0xFF86: "power off delay"}


HOW = {0x20: "  [so a tocar, sem gravar]", 0x40: "  [gravar]"}


def describe(f):
    """One readable line for a frame."""
    c, a = f[1], (f[2] << 8 | f[3]) if len(f) > 4 else 0
    p = (f[3] << 8 | f[4]) if len(f) > 5 else 0
    nm = lambda x: NAMES.get(x, "?")
    if c == 0x13 and f[0] >= 9:
        r = []
        for k in range((f[0] - 5) // 4):
            w = f[5 + 4 * k:9 + 4 * k]
            i, fl = struct.unpack("<i", w)[0], struct.unpack("<f", w)[0]
            r.append("%s = %s" % (nm(p + k), i if abs(i) < 100000 else round(fl, 4)))
        return "write %d %s%s" % (p, ", ".join(r), HOW.get(f[2] & 0x60, ""))
    if c == 0x30 and f[0] >= 27:
        return "filter %d %s = %s%s" % (p, nm(p), " ".join("%.5g" % x for x in struct.unpack("<5f", f[7:27])), HOW.get(f[2] & 0x60, ""))
    if c == 0x19:
        return "bypass %d %s %s" % (p, nm(p), "off (bypassed)" if f[2] & 128 else "on")
    if c == 0x05:
        return "read %04X x%d %s" % (a, f[4], REGS.get(a, ""))
    if c == 0x04:
        return "store %04X %s %s" % (a, f[4:-1].hex(), REGS.get(a, ""))
    if c == 0x14:
        return "meters %d x%d" % (a, f[4])
    if c == 0x42:
        return "volume %.1f dB" % (-f[2] / 2) + (", sub %.1f dB" % (12 - f[3] / 2) if f[0] > 3 else "")
    if c == 0x08:
        return "read preset, section %d%s, %d bytes" % (f[2] & 127, " (go on)" if f[2] & 128 else "", f[3])
    if c == 0x12:
        return "synchronize, block of %d bytes" % (f[0] - 2)
    if c == 0x06:
        return "synchronize, bypassed filters"
    if c == 0x07:
        return "synchronize, end of part %d" % f[2]
    one = {0x17: "mute %d", 0x34: "source %d", 0x3F: "Dirac raw %d", 0x31: "hardware id", 0x35: "learn remote %d", 0x37: "remote buttons"}.get(c)
    if one:
        return one % f[2] if "%" in one else one
    if c == 0x25:
        return "preset %d%s" % (f[2] + 1, ", with reset" if f[3] else "")
    if c == 0xA1:
        return "Dirac gain and delay"
    return "command %02X" % c


def unpack_bulk(fs):
    """Synchronize Config of the plugin: 12 = header, then all 1976 words of the preset in order; 06 = bypassed filters, 3 bytes each."""
    data = b"".join(f[2:f[0]] for f in fs if f[1] == 0x12 and not (f[0] == 9 and f is fs[0]))
    words = {i // 4: data[i:i + 4] for i in range(0, len(data) - 3, 4)}
    lst = b"".join(f[3:f[0]] for f in fs if f[1] == 0x06 and f[2] == 0x82)
    return words, lst


READS = (0x05, 0x14, 0x31, 0x37, 0x08, 0x3D, 0x40, 0xA1, 0x46)


def is_write(f):
    return f[1] not in READS


# ---------- Fake DSP ----------
class Fake:
    title = "DSP falso"

    def __init__(self):
        self.mem = bytearray(65536)
        self.big = {}
        self.sets = [dict(FACTORY) for _ in range(4)]
        self.byp = [{a: v[1] for a, v in FILTERS.items()} for _ in range(4)]
        self.rsec, self.rpos, self.no08 = -1, 0, False
        self.ram = {}  # working memory: what plays. Gone on a preset change or a restart, when the flash is loaded again
        self.bulk = []
        m = self.mem
        m[0xFFA1] = 98
        m[0xFFDA] = 48
        m[0xFFE9] = 24
        m[0xFFE7:0xFFE9] = b"\x00\x03"
        m[0xFF80:0xFF8C] = bytes([30, 0, 0, 0, 0, 0, 30, 0, 0, 0, 0, 0])
        m[0xFFFE:0x10000] = b"\x00\x2A"
        try:
            self.learned = json.load(open(LEARNED))
        except (OSError, ValueError):
            self.learned = {}

        try:
            d = json.load(open(STATE))
            m[:] = bytes.fromhex(d["mem"])
            self.sets = [{int(k): bytes.fromhex(v) for k, v in x.items()} for x in d["sets"]]
            for b, x in zip(self.byp, d.get("byp", [])):
                b.update({int(k): bool(v) for k, v in x.items()})
        except (OSError, ValueError, KeyError):
            pass

    def save(self):
        with open(STATE, "w") as f:
            json.dump({"mem": self.mem.hex(), "sets": [{k: v.hex() for k, v in x.items()} for x in self.sets], "byp": self.byp}, f)

    async def start(self, hub):
        pass

    def section(self, n):
        """What the DSP keeps in flash for the preset in use. 1: header and the values by address. 2: one entry per filter, bit 7 = bypassed."""
        slot = self.mem[0xFFD8] & 3
        if n == 1:
            return HEAD1 + b"".join(self.sets[slot].get(a, b"\0\0\0\0") for a in range(NWORDS))
        if n == 2:
            body = b"".join(bytes([FILTERS.get(a, [1])[0] | (128 if v else 0), a >> 8, a & 255]) for a, v in sorted(self.byp[slot].items()))
            return bytes([5]) + (len(body) + 3).to_bytes(2, "big") + body
        return b""

    def word(self, a):
        return self.ram.get(a) or self.sets[self.mem[0xFFD8] & 3].get(a, b"\0\0\0\0")

    def put(self, flag, a, v):
        """Bit 40 of the first address byte: flash only. Bit 20: working memory only. Read in the firmware, not yet seen on a real DSP."""
        if not flag & 0x40:
            self.ram[a] = v
        if not flag & 0x20:
            self.sets[self.mem[0xFFD8] & 3][a] = v


    def meter(self, a):
        s, vol = self.word, -self.mem[0xFFDA] / 2
        beat = 6 * abs(math.sin(time.time() * 3.4)) ** 6 - 6 + random.uniform(-2, 0)
        if 700 <= a < 712:
            b = 712 + 104 * (a - 700)
            if self.mem[0xFFDB] or struct.unpack("<i", s(b))[0] != 2:
                return -120.0
            return -14 + vol + struct.unpack("<f", s(b + 2))[0] + beat
        if 680 <= a < 684 or 1960 <= a < 1976:
            return -14 + beat
        if 680 <= a < 700:
            return -120.0
        return struct.unpack("<f", s(a))[0]

    async def request(self, f):
        c, m = f[1], self.mem
        a = f[2] << 8 | f[3] if len(f) > 4 else 0
        p = f[3] << 8 | f[4] if len(f) > 5 else 0
        if c == 0x05:
            n = min(f[4], 60)
            return bytes([4 + n, 5, f[2], f[3]]) + bytes(m[(a + k) & 65535] for k in range(n))
        if c == 0x04:
            for k, v in enumerate(f[4:f[0]]):
                m[(a + k) & 65535] = v
        elif c == 0x13:
            for k in range((f[0] - 5) // 4):
                self.put(f[2], p + k, f[5 + 4 * k:9 + 4 * k])
        elif c == 0x30 and f[0] >= 27:
            for k in range(5):
                self.put(f[2], p + k, f[7 + 4 * k:11 + 4 * k])
        elif c == 0x19:
            self.byp[m[0xFFD8] & 3][p] = bool(f[2] & 128)
        elif c == 0x14:
            n = min(f[4], 15)
            return bytes([4 + 4 * n, 0x14, f[2], f[3]]) + struct.pack("<%df" % n, *[self.meter(a + k) for k in range(n)])
        elif c == 0x42:
            m[0xFFDA] = f[2]
            if f[0] > 3:
                m[0xFFE9] = f[3]
        elif c == 0x17:
            m[0xFFDB] = f[2]
        elif c == 0x34:
            m[0xFFD9] = m[0xFFA9] = f[2]
        elif c == 0x3F:
            m[0xFFE0] = f[2]
        elif c in (0x12, 0x06):
            self.bulk.append(f)
        elif c == 0x07:
            # 07 01 ends the values, 07 02 the bypassed filters. To the last one the DSP says 02 02; the plugin then reads FFA3,
            # stores the timestamp and switches preset with reset (25 pp 01), which answers 02 AB and closes its window.
            if f[2] == 2:
                words, lst = unpack_bulk(self.bulk)
                self.sets[m[0xFFD8] & 3].update(words)
                self.ram = {}
                for k in range(0, len(lst) - 2, 3):
                    self.byp[m[0xFFD8] & 3][lst[k + 1] << 8 | lst[k + 2]] = lst[k] > 127
                self.bulk = []
                return b"\x02\x02"
        elif c == 0x08:  # read back a section of the preset: 08 [section, +80 to go on] [how many bytes]
            sec, n = f[2] & 127, min(f[3], 59)
            if not f[2] & 128 or sec != self.rsec:
                self.rsec, self.rpos = sec, 0
            data = b"" if self.no08 else self.section(sec)
            at = (0x4E200 + 0x4000 * (m[0xFFD8] & 3) + 0x2000 * (sec - 1) + self.rpos) if data else 0
            out = data[self.rpos:self.rpos + n].ljust(n, b"\xff")
            self.rpos += n
            return bytes([n + 5, 8, at >> 16 & 255, at >> 8 & 255, at & 255]) + out
        elif c == 0x03:  # restart the DSP
            self.ram = {}
            return b"\x02\xaa"
        elif c == 0x25:
            self.bulk = []
            self.ram = {}
            m[0xFFD8] = f[2] & 3
            if f[3]:
                return b"\x02\xab"
        elif c == 0x31:
            return bytes([5, 0x31, 2, 11, 11])
        elif c == 0xA1:
            return bytes([36, 0xA1, 0, 255]) + b"".join(struct.pack(">hH", -128 * k, 24 * k) for k in range(8))
        elif c == 0x37:
            return bytes([14, 0x37]) + bytes(12)
        elif c == 0x3C:
            for k, v in enumerate(f[5:f[0]]):
                self.big[(f[2] << 16 | f[3] << 8 | f[4]) + k] = v
        elif c == 0x3D:
            b, n = f[2] << 16 | f[3] << 8 | f[4], min(f[5], 58)
            return bytes([5 + n, 0x3D, f[2], f[3], f[4]]) + bytes(self.big.get(b + k, 0) for k in range(n))
        elif c in READS:
            r = self.learned.get(f.hex())
            if not r and c == 0x40:  # estado da licenca: no C-DSP o bass management vem incluido. So no DSP falso
                r = "044000b1"
            return bytes.fromhex(r) if r else None
        return b"\x01"


# ---------- Real DSP, through the USB helper of the official plugin ----------
class Real:
    title = "DSP verdadeiro por USB"

    def __init__(self, path):
        self.path, self.fut, self.cmd, self.proc = path, None, 0, None
        self.lock = asyncio.Lock()
        self.learned = {}

    async def start(self, hub):
        self.hub = hub
        path = self.path or next(iter(glob.glob("/Applications/C-DSP-8x12-DL.app/" + HELPER) + glob.glob("/Applications/*/C-DSP-8x12-DL.app/" + HELPER)
                                      + glob.glob(os.path.expanduser("~/Applications/C-DSP-8x12-DL.app/") + HELPER)), None)
        if path:
            self.proc = subprocess.Popen([path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(os.environ, TERM="xterm"))
        elif not self.path:
            sys.exit("Nao encontrei o plugin C-DSP-8x12-DL em Aplicacoes. Indica o auxiliar com --helper CAMINHO.")
        print("A espera do DSP. Liga-o por USB e fecha o plugin oficial, se estiver aberto.")
        for _ in range(60):
            try:
                self.r, self.w = await asyncio.open_connection("127.0.0.1", PORT)
                break
            except OSError:
                await asyncio.sleep(1)
        else:
            self.stop()
            sys.exit("O auxiliar nao encontrou o DSP em 60 segundos. Ve o cabo USB e a alimentacao do DSP.")
        asyncio.ensure_future(self.read())

    def stop(self):
        if self.proc:
            self.proc.terminate()

    async def read(self):
        rest = b""
        while True:
            d = await self.r.read(4096)
            if not d:
                print("\nA ligacao ao DSP fechou. Volta a correr o script.")
                self.stop()
                os._exit(1)
            reps, rest = split_replies(rest + d)
            for x in reps:
                if self.fut and not self.fut.done() and (self.cmd not in READS or (len(x) > 1 and x[1] == self.cmd) or x == b"\xff"):
                    self.fut.set_result(x)
                else:
                    self.hub.unsolicited(x)

    async def request(self, f):
        async with self.lock:
            self.fut, self.cmd = asyncio.get_running_loop().create_future(), f[1]
            self.w.write(f)
            try:
                x = await asyncio.wait_for(self.fut, 0.5)
            except asyncio.TimeoutError:
                return None
            if f[1] in READS and f[1] != 0x14 and self.learned.get(f.hex()) != x.hex():
                self.learned[f.hex()] = x.hex()
                try:
                    old = json.load(open(LEARNED))
                except (OSError, ValueError):
                    old = {}
                old.update(self.learned)
                json.dump(old, open(LEARNED, "w"), indent=1)
            return x


# ---------- Hub: the plugin over TCP, the app over WebSocket ----------
class Hub:
    def __init__(self, dsp, write, cap):
        self.dsp, self.write, self.cap, self.clients, self.apps, self.echo, self.notes = dsp, write, cap, set(), set(), True, {}
        os.makedirs(LOGS, exist_ok=True)
        self.path = os.path.join(LOGS, time.strftime("%Y-%m-%d_%H%M%S.jsonl"))
        self.log = open(self.path, "w")
        self.quiet = 0

    def note(self, who, f, rep, extra=""):
        self.log.write(json.dumps({"t": round(time.time(), 3), "who": who, "tx": f.hex() if f else "", "rx": rep.hex() if rep is not None else None, "note": extra}) + "\n")
        self.log.flush()
        if f and f[1] == 0x14 or f and f[1] == 0x08 and f[2] & 128 or f and f[1] == 0x05 and f[2:4] == b"\xff\xd8" and who == "app" or f and f[1] == 5 and f[2:4] == b"\xff\xda" and self.quiet:
            return
        self.quiet = bool(f and f[1] == 5 and f[2:4] == b"\xff\xda")
        r = "sem resposta" if rep is None else rep.hex() if len(rep) < 14 else rep[:13].hex() + "..."
        print("%-7s %-62s %s%s" % (who, describe(f)[:62] if f else "", "-> " + r, "  " + extra if extra else ""))

    def unsolicited(self, x):
        self.note("dsp", None, x, "sem pedido")
        for send in list(self.clients):
            send(x)

    async def handle(self, who, f, send):
        extra = ""
        if who == "app" and isinstance(self.dsp, Real) and is_write(f):
            if not self.write:
                self.note(who, f, None, "TRAVADO: so leitura, corre com --write")
                return send(b"\x01")
            if f[1] == 0x42 and f[2] < -2 * self.cap:
                g = bytearray(f[:-1])
                g[2] = int(-2 * self.cap)
                f, extra = seal(g), "volume limitado a %g dB" % self.cap
        rep = await self.dsp.request(f)
        if rep is None:
            extra = (extra + " NAO CONHECO ESTA RESPOSTA").strip() if isinstance(self.dsp, Fake) else extra
        self.note(who, f, rep, extra)
        if rep is not None:
            send(rep)
        # Every other open page gets a copy of what was written, marked with FE in front, so it can follow without reading the preset again
        if self.echo and is_write(f):
            for other in list(self.apps):
                if other is not send:
                    other(b"\xfe" + f)

    async def plugin(self, r, w):
        print("plugin  ligou-se")
        send = lambda x: None if w.is_closing() else w.write(x)
        self.clients.add(send)
        rest = b""
        try:
            while True:
                d = await r.read(4096)
                if not d:
                    break
                fs, bad, rest = split_frames(rest + d)
                if bad:
                    self.note("plugin", None, bad, "bytes que nao percebi")
                for f in fs:
                    await self.handle("plugin", f, send)
        except ConnectionError:
            pass
        self.clients.discard(send)
        w.close()
        print("plugin  desligou-se")

    async def web(self, r, w):
        try:
            head = (await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 10)).decode("latin1")
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
            return w.close()
        path = head.split(" ")[1]
        h = {k.strip().lower(): v.strip() for k, _, v in (x.partition(":") for x in head.split("\r\n")[1:])}
        if path == "/ws" and "sec-websocket-key" in h:
            if h.get("origin", "").split("//")[-1] != h.get("host"):
                w.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                return w.close()
            key = base64.b64encode(hashlib.sha1((h["sec-websocket-key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
            w.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n" % key).encode())
            return await self.socket(r, w)
        page = os.environ.get("DSP_LAB_PAGE") or os.path.join(HERE, "index.html")  # the tests serve tests/test.html
        body, st = (open(page, "rb").read(), "200 OK") if path.split("?")[0] == "/" and os.path.exists(page) else (b"Nada aqui.", "404 Not Found")
        w.write(("HTTP/1.1 %s\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: %d\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n" % (st, len(body))).encode() + body)
        try:
            await w.drain()
        except ConnectionError:
            pass
        w.close()

    async def socket(self, r, w):
        print("app     ligou-se")

        def raw(op, x):
            if not w.is_closing():
                w.write(bytes([128 | op]) + (bytes([len(x)]) if len(x) < 126 else bytes([126]) + struct.pack(">H", len(x))) + x)
        send = lambda x: raw(2, x)
        self.clients.add(send)
        self.apps.add(send)
        for d in self.notes.values():  # what the pages told each other and is not in the DSP, such as who is on solo
            send(d)
        try:
            while True:
                a, b = await r.readexactly(2)
                n = b & 127
                if n == 126:
                    n = struct.unpack(">H", await r.readexactly(2))[0]
                if n == 127 or n > 60000 or not b & 128:
                    break
                k = await r.readexactly(4)
                d = bytes(x ^ k[i % 4] for i, x in enumerate(await r.readexactly(n)))
                op = a & 15
                if op == 8:
                    break
                if op == 9:
                    raw(10, d)
                if op == 2 and d[:1] == b"\xfd":  # a note from one page to the others: keep the last of each kind and pass it on, never to the DSP
                    try:
                        self.notes[str(json.loads(d[1:].decode())["k"])[:20]] = d
                    except (ValueError, KeyError, TypeError):
                        continue
                    for other in list(self.apps):  # the sender too: every page then sees the notes in the same order and ends up the same
                        other(d)
                    continue
                if op == 2:
                    fs, bad, rest = split_frames(d)
                    if bad or rest:
                        self.note("app", None, bad + rest, "TRAMA INVALIDA")
                    for f in fs:
                        await self.handle("app", f, send)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        self.clients.discard(send)
        self.apps.discard(send)
        w.close()
        print("app     desligou-se")


# ---------- Compare what the plugin and the app sent ----------
def compare(path):
    path = path or (sorted(glob.glob(os.path.join(LOGS, "*.jsonl"))) or [None])[-1]
    if not path:
        return print("Ainda nao ha sessoes em logs/.")
    W, O, bulk = {"plugin": {}, "app": {}}, {"plugin": {}, "app": {}}, []
    for line in open(path):
        e = json.loads(line)
        if e["who"] not in W or not e["tx"]:
            continue
        f, w, o = bytes.fromhex(e["tx"]), W[e["who"]], O[e["who"]]
        p = f[3] << 8 | f[4] if len(f) > 5 else 0
        if f[1] == 0x13:
            w.update({p + k: f[5 + 4 * k:9 + 4 * k] for k in range((f[0] - 5) // 4)})
        elif f[1] == 0x30 and f[0] >= 27:
            w.update({p + k: f[7 + 4 * k:11 + 4 * k] for k in range(5)})
        elif f[1] in (0x12, 0x06):
            bulk.append(f)
        elif f[1] == 0x07:
            if f[2] == 2:
                w.update(unpack_bulk(bulk)[0])
                bulk = []
        elif is_write(f):
            o[(f[1], p if f[1] == 0x19 else f[2] << 8 | f[3] if f[1] in (4, 0x3C) else 0)] = f
    P, A = W["plugin"], W["app"]
    both = sorted(set(P) & set(A))
    fl = lambda b: struct.unpack("<f", b)[0]
    same = [a for a in both if P[a] == A[a]]
    near = [a for a in both if P[a] != A[a] and max(P[a][3], A[a][3]) > 0 and abs(fl(P[a]) - fl(A[a])) <= 2e-6 * max(1, abs(fl(P[a])))]
    bad = [a for a in both if P[a] != A[a] and a not in near]
    print("Sessao %s\nValores enviados: plugin %d, app %d, em comum %d." % (os.path.basename(path), len(P), len(A), len(both)))
    if not both:
        return print("Falta um dos dois: envia tudo na app (Send and go live) e faz Synchronize Config no plugin, na mesma sessao.")
    print("Iguais byte a byte: %d. Iguais com arredondamento: %d. Diferentes: %d." % (len(same), len(near), len(bad)))
    def val(b):
        i = struct.unpack("<i", b)[0]
        return str(i) if abs(i) < 1000000 else "%.6g" % fl(b)
    def name(a):
        k = max((x for x in NAMES if x <= a), default=0)
        return NAMES.get(k, "?") + (" [%d]" % (a - k) if a != k else "")
    for a in bad[:200]:
        print("  %4d %-34s plugin %-12s app %s" % (a, name(a), val(P[a]), val(A[a])))
    for a in sorted(set(A) - set(P))[:20]:
        print("  %4d %-34s so a app" % (a, name(a)))
    for k in sorted(set(O["plugin"]) & set(O["app"])):
        if O["plugin"][k] != O["app"][k]:
            print("  plugin %s | app %s" % (describe(O["plugin"][k]), describe(O["app"][k])))


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


async def dump(o):
    """Copies what the DSP keeps in its flash to dump/: read only, cmd 05 and 08."""
    class Quiet:
        def unsolicited(self, x):
            pass
    dsp = Real(o.helper)
    await dsp.start(Quiet())

    async def ask(f):
        async with dsp.lock:
            dsp.fut, dsp.cmd = asyncio.get_running_loop().create_future(), f[1]
            dsp.w.write(seal(f))
            try:
                return await asyncio.wait_for(dsp.fut, 2)
            except asyncio.TimeoutError:
                return None
    try:
        n = await ask([5, 5, 0xFF, 0xA3, 1])
        t = await ask([5, 5, 0xFF, 0xA4, 30])
        p = await ask([5, 5, 0xFF, 0xD8, 1])
        if not n or not t or len(n) < 5 or len(t) < 34:
            sys.exit("O DSP nao respondeu a leitura da tabela de seccoes (FFA3, FFA4): %s %s" % (n and n.hex(), t and t.hex()))
        count, sizes = n[4], [t[4 + 2 * i] | t[5 + 2 * i] << 8 for i in range(15)]
        print("Preset ativo: %s. Seccoes: %d. Tamanhos (x256 bytes): %s" % (p[4] + 1 if p and len(p) > 4 else "?", count, sizes[:count + 1]))
        os.makedirs(os.path.join(HERE, "dump"), exist_ok=True)
        json.dump({"ffa3": n.hex(), "ffa4": t.hex(), "ffd8": p and p.hex()}, open(os.path.join(HERE, "dump", "table.json"), "w"))
        for sec in range(min(count + 1, 15)):
            want, out, first, addr = sizes[sec] * 256 or 16384, b"", True, None  # no size in the table: take 16 KB to look at
            while len(out) < want:
                k = min(59, want - len(out))
                x = await ask([4, 8, sec | (0 if first else 0x80), k])
                if not x or len(x) < 5 + k or x[1] != 8:
                    print("  seccao %d: parou aos %d bytes (resposta %s)" % (sec, len(out), x and x[:8].hex()))
                    break
                if first:
                    addr = x[2] << 16 | x[3] << 8 | x[4]
                out, first = out + x[5:5 + k], False
                if len(out) % 5900 < 59:
                    print("\r  seccao %d: %d de %d bytes" % (sec, len(out), want), end="", flush=True)
            fn = os.path.join(HERE, "dump", "section_%d.bin" % sec)
            open(fn, "wb").write(out)
            print("\r  seccao %d: %d bytes, endereco na flash %s -> %s" % (sec, len(out), "%06X" % addr if addr is not None else "?", fn))
        print("Feito. Nada foi escrito no DSP.")
    finally:
        dsp.stop()


async def main(o):
    real = o.mode == "real"
    if o.reset and os.path.exists(STATE):
        os.remove(STATE)
    dsp = Real(o.helper) if real else Fake()
    dsp.no08 = o.no08
    hub = Hub(dsp, o.write, o.cap)
    hub.echo = not o.no_echo
    try:
        web = await asyncio.start_server(hub.web, "0.0.0.0" if o.lan else "127.0.0.1", o.port)
    except OSError:
        sys.exit("A porta %d ja esta em uso. Experimenta --port 8081." % o.port)
    await dsp.start(hub)
    ip, tcp = lan_ip(), None
    host = (ip if real else "127.0.0.1")
    if host:
        try:
            tcp = await asyncio.start_server(hub.plugin, host, o.tcp)
        except OSError:
            if not real:
                sys.exit("A porta 5333 ja esta em uso. Fecha o plugin oficial, espera 5 segundos e volta a correr.")
    url = "http://localhost:%d" % o.port
    print("\n%s\n  App:     %s" % (dsp.title + (", com escrita" if real and o.write else ", so leitura para a app" if real else ""), url)
          + ("\n  No telemovel ou no carro: http://%s:%d" % (ip, o.port) if o.lan and ip else "\n  No telemovel ou no carro: so com --lan (agora so este Mac abre a app)" if not o.lan else "\n  Sem rede: liga o Mac ao Wi-Fi ou ao hotspot"))
    print("  Plugin:  " + ("escreve %s no campo IP e liga" % ip if real and tcp else "carrega em Connect, sem mexer no campo IP" if tcp else "indisponivel, o Mac nao esta em nenhuma rede"))
    print("  Registo: %s\n" % hub.path)
    if not o.no_browser:
        webbrowser.open(url)
    try:
        await asyncio.Event().wait()
    finally:
        web.close()
        if real:
            dsp.stop()
        else:
            dsp.save()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", nargs="?", default="fake", choices=["fake", "real", "compare", "dump"])
    ap.add_argument("session", nargs="?", help="compare: ficheiro de logs/ a usar")
    ap.add_argument("--write", action="store_true", help="real: deixa a app escrever no DSP")
    ap.add_argument("--cap", type=float, default=-10, help="real: volume maximo que a app pode pedir, em dB")
    ap.add_argument("--lan", action="store_true", help="deixa abrir a app noutros aparelhos da mesma rede")
    ap.add_argument("--reset", action="store_true", help="fake: volta ao estado de fabrica")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--helper", help="real: caminho do auxiliar MiniDsp")
    ap.add_argument("--tcp", type=int, default=PORT, help=argparse.SUPPRESS)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--no08", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--no-echo", action="store_true", help=argparse.SUPPRESS)
    o = ap.parse_args()
    if o.mode == "compare":
        compare(o.session)
    elif o.mode == "dump":
        try:
            asyncio.run(dump(o))
        except KeyboardInterrupt:
            print("\nFechado.")
    else:
        try:
            asyncio.run(main(o))
        except KeyboardInterrupt:
            print("\nFechado.")
