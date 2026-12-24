#!/usr/bin/env python3
"""Bancada de testes para a app web do miniDSP C-DSP 8x12 DL. So precisa do Python 3.8 ou mais recente.

  python3 dsp_lab.py              DSP falso. O plugin oficial e a nossa app ligam-se os dois a ele.
  python3 dsp_lab.py real         DSP verdadeiro por USB, so leitura: as escritas da nossa app sao travadas.
  python3 dsp_lab.py real --write DSP verdadeiro, com escrita. Amplificadores desligados na primeira vez.
  python3 dsp_lab.py --reset      DSP falso como vem de fabrica. Sem isto, lembra-se da ultima vez.
  python3 dsp_lab.py compare      Compara o que o plugin e a app enviaram na ultima sessao.

A app abre em http://localhost:8080. Ctrl+C para sair. As tramas ficam em logs/.
"""
import argparse, asyncio, base64, glob, hashlib, json, math, os, random, re, socket, ssl, struct, subprocess, sys, time, unicodedata, urllib.parse, webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(HERE, "logs")
LEARNED = os.path.join(HERE, "learned.json")
STATE = os.path.join(HERE, "fake_state.json")
HELPER = "Contents/Resources/add/MiniDSP.app/Contents/MacOS/MiniDsp"
TUNNEL = os.environ.get("DSP_LAB_TUNNEL") or os.path.join(HERE, "tunnel.json")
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
    if c == 0x39:
        return "Dirac filter of channel %d: where is it" % (f[2] + 1)
    if c == 0x38:
        return "place in the flash of %d" % a
    if c == 0x3D:
        return "read flash %02X%04X x%d" % (f[2], f[3] << 8 | f[4], f[5])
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
    return "command %02X" % c


def unpack_bulk(fs):
    """Synchronize Config of the plugin: 12 = header, then all 1976 words of the preset in order; 06 = bypassed filters, 3 bytes each."""
    data = b"".join(f[2:f[0]] for f in fs if f[1] == 0x12 and not (f[0] == 9 and f is fs[0]))
    words = {i // 4: data[i:i + 4] for i in range(0, len(data) - 3, 4)}
    lst = b"".join(f[3:f[0]] for f in fs if f[1] == 0x06 and f[2] == 0x82)
    return words, lst


READS = (0x05, 0x14, 0x31, 0x37, 0x08, 0x38, 0x39, 0x3D, 0x40, 0x46)


APP = (0x05, 0x08, 0x14, 0x31, 0x38, 0x39, 0x3D, 0x04, 0x13, 0x17, 0x19, 0x25, 0x30, 0x34, 0x35, 0x3F, 0x42)  # all that the app uses. Nothing else gets to the DSP


def allowed(f):
    """Command 04 writes to any register, so only to the ones the app has: subwoofer channels and knob, power times, preset stamps."""
    a = f[2] << 8 | f[3]
    return f[1] in APP and (f[1] != 4 or a in (0xFFE7, 0xFF80, 0xFF86, 0xFFC8, 0xFFCC, 0xFFD0, 0xFFD4))


def is_write(f):
    return f[1] not in READS


def peak(f, g, q):
    """Peaking filter at 48 kHz: b0 b1 b2 -a1 -a2, the way the DSP keeps it."""
    w, a = 2 * math.pi * f / 48000, 10 ** (g / 40)
    al, c = math.sin(w) / (2 * q), math.cos(w)
    n = 1 + al / a
    return [(1 + al * a) / n, -2 * c / n, (1 - al * a) / n, 2 * c / n, -(1 - al / a) / n]


# ---------- Dirac Live projects: the measurements, which the DSP does not keep ----------
Q = lambda x: x.encode("utf-16-be")


class Projects:
    def __init__(self, folder):
        self.folder = os.path.expanduser(folder or "")

    def files(self):
        """(path, names it goes by, time of the last save), newest first. The autosave is there for the session that was never saved by hand."""
        r = []
        for f in glob.glob(os.path.join(glob.escape(self.folder), "*.liveproject")) + glob.glob(os.path.join(glob.escape(self.folder), "autosave", "*.liveproject")) if self.folder else []:
            try:
                with open(f, "rb") as h:
                    d = h.read(400)
                n = int.from_bytes(d[4:8], "big")
                auto = os.path.basename(os.path.dirname(f)) == "autosave"
                r.append((f, set() if auto else {os.path.splitext(os.path.basename(f))[0].strip().lower(), d[8:8 + n].decode("utf-16-be", "replace").strip().lower() if n < 390 else ""} - {""}, os.path.getmtime(f)))
            except OSError:
                pass
        return sorted(r, key=lambda x: -x[2])

    def match(self, name, when):
        """The project of a session of the DSP: same name, or else saved within half a day of it. when: seconds, 0 if not known."""
        F = self.files()
        near = lambda x: abs(x[2] - when) if when else 0
        same = [x for x in F if name.strip().lower() in x[1]]
        if same:
            return min(same, key=near)
        close = [x for x in F if when and near(x) < 43200]
        return min(close, key=near) if close else None

    @staticmethod
    def cut(path):
        """Only what the app needs of a project of 20 MB: its name, the channels and the measurements."""
        with open(path, "rb") as h:
            d = h.read()
        a, b, c = d.find(Q("C-DSP-8x12-DL"), 400), d.find(Q("measurement::measuredRes_pos")), d.rfind(Q("FilterDesign"))
        return d[:400] + (d[a - 4:min(a + 1000, b - 4 if b > a else len(d))] if a > 0 else b"") + (d[b - 4:c if c > b else len(d)] if b > 0 else b"")

    @staticmethod
    def average(d):
        """Power average of the positions, by channel, at 61 frequencies: [[dB...]...]. For the made-up filter of the fake DSP."""
        S, i, pat = {}, 0, Q("measurement::measuredRes_pos")
        while True:
            i = d.find(pat, i)
            if i < 4:
                break
            e = i + int.from_bytes(d[i - 4:i], "big")
            c, n = int(d[i:e].decode("utf-16-be").rsplit("ch", 1)[1]), int.from_bytes(d[e + 8:e + 12], "big")
            if n > 65536 or e + 16 + 16 * n > len(d) or d[e + 12 + 8 * n:e + 16 + 8 * n] != d[e + 8:e + 12]:
                i = e
                continue
            f, v = struct.unpack(">%dd" % n, d[e + 12:e + 12 + 8 * n]), struct.unpack(">%dd" % n, d[e + 16 + 8 * n:e + 16 + 16 * n])
            acc = S.setdefault(c, [[0.0, 0] for _ in range(61)])
            for x, y in zip(f, v):
                k = round(math.log(x / 20) / math.log(1000) * 60) if x > 15 else -1
                if 0 <= k < 61:
                    acc[k][0] += 10 ** (y / 10)
                    acc[k][1] += 1
            i = e
        return [[10 * math.log10(a / n + 1e-30) if n else -99 for a, n in S[c]] for c in sorted(S)]


def gain_db(q, f):
    """Level of one biquad (b0 b1 b2 -a1 -a2) at f, in dB."""
    z = complex(math.cos(2 * math.pi * f / 48000), -math.sin(2 * math.pi * f / 48000))
    return 20 * math.log10(abs((q[0] + q[1] * z + q[2] * z * z) / (1 - q[3] * z - q[4] * z * z)) + 1e-12)


def flatten(V):
    """Twelve peaking filters that bring a measured curve nearer to a gentle slope, where the speaker plays. A stand-in: this is not how Dirac works."""
    F = [20 * 1000 ** (k / 60) for k in range(61)]
    band = [k for k in range(61) if V[k] > max(V) - 15]
    mid = sorted(V[k] for k in band)[len(band) // 2]
    err, out = {k: V[k] - mid - 2.5 + 5 * k / 60 for k in band}, []
    for _ in range(12):
        k = max(band, key=lambda k: abs(err[k]) if err[k] > 0 else abs(err[k]) * 0.6)
        q = peak(F[k], max(-9, min(4, -err[k])), 3)
        out.append(q)
        for j in band:
            err[j] += gain_db(q, F[j])
    return out


# ---------- Fake DSP ----------
class Fake:
    title = "DSP falso"

    def __init__(self, projects=None):
        self.mem = bytearray(65536)
        self.big = {}
        self.sets = [dict(FACTORY) for _ in range(4)]
        self.byp = [{a: v[1] for a, v in FILTERS.items()} for _ in range(4)]
        self.rsec, self.rpos, self.no08 = -1, 0, False
        self.dcache, self.attached = {}, False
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
        # What Dirac Live leaves in presets 1 and 2, in its two formats. With Dirac Live projects on this computer, preset 1 takes the name of the
        # newest one, so that its measurement shows. The filter is always made up here, and the description says so.
        P = [x for x in projects.files() if x[1]] if projects else []
        self.project = P[0][0] if P else None
        name, when = (os.path.splitext(os.path.basename(P[0][0]))[0], int(P[0][2])) if P else ("Exemplo", 1766577600)
        m[0xF000:0xF400] = bytes(1024)
        for at, x in ((0xF000, b"\x10\x01\0" + name.encode()[:33] + b"\0Filtro inventado pelo DSP falso\0" + when.to_bytes(8, "big")),
                      (0xF100, b"\x01Exemplo 2\0Filtro inventado pelo DSP falso\0" + (1766577600).to_bytes(8, "big"))):
            m[at:at + len(x)] = x

    def dirac(self, slot):
        """Made-up Dirac filters for the presets with a session, as words by address: 833 per channel after the 1976 of the preset.
        The place of the FIR and of the biquads inside the block is invented; command 39 tells it, as in the real one."""
        if not self.mem[0xF000 + 0x100 * slot]:
            return {}
        if slot not in self.dcache:
            w, fl = {}, lambda x: struct.pack("<f", x)
            try:
                A = Projects.average(Projects.cut(self.project)) if self.project and slot == 0 else []
            except (OSError, ValueError, ArithmeticError, IndexError):
                A = []
            for c in range(8):
                b = 1976 + 833 * c
                w.update({b + 3: fl(-c / 2), b + 6: struct.pack("<i", 12 * c)})
                fir = [1.0] + [0.0] * 639
                fir[24] = 0.1 * (slot + 1)
                w.update({b + 193 + k: fl(x) for k, x in enumerate(fir)})
                # a cut of 6 dB and a boost of 3 dB, Q 2, an octave higher for each channel; the other 28 biquads are not in use
                iir = [peak(60 * 2 ** c, -6, 2), peak(180 * 2 ** min(c, 6), 3, 2)]
                if c < len(A):  # one that suits the measurement of the project
                    iir, fir[24] = flatten(A[c]), 0.0
                    w.update({b + 193 + k: fl(x) for k, x in enumerate(fir)})
                iir += [[0.0] * 5] * (30 - len(iir))
                w.update({b + 12 + 5 * i + k: fl(x) for i, q in enumerate(iir) for k, x in enumerate(q)})
            self.dcache[slot] = w
        return self.dcache[slot]

    def flash(self, x):
        """One byte of the flash, for command 3D."""
        slot, off = (x - 0x100000) >> 16, ((x - 0x100000) & 0xFFFF) - 7
        if 0 <= slot < 4 and off >= 0:
            words = self.sets[slot] if off // 4 < NWORDS else self.dirac(slot)
            return words.get(off // 4, b"\0\0\0\0")[off % 4]
        return self.big.get(x, 0)

    def save(self):
        with open(STATE, "w") as f:
            json.dump({"mem": self.mem.hex(), "sets": [{k: v.hex() for k, v in x.items()} for x in self.sets], "byp": self.byp}, f)

    async def open(self, hub):
        self.attached = True

    async def close(self):
        self.attached = False

    def stop(self):
        self.save()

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
        if not self.attached:  # nobody at the other end of the USB cable
            return None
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
        elif c > 0x49:  # firmware 2.11 knows commands 00 to 49 and answers 00 to the rest
            return b"\x00"
        elif c == 0x38:  # address of a value -> place in the flash, for the preset in use
            x = 0x100000 + 0x10000 * (m[0xFFD8] & 3) + 7 + 4 * a
            return bytes([7, 0x38, f[2], f[3], x >> 16 & 255, x >> 8 & 255, x & 255])
        elif c == 0x39:  # Dirac filter of a channel: taps, address of the FIR, biquads, address of the biquads. The first byte says 4, as in the firmware
            b = 1976 + 833 * (f[2] & 7)
            return bytes([4, 0x39]) + struct.pack(">4H", 640, b + 193, 30, b + 12)
        elif c == 0x37:
            return bytes([14, 0x37]) + bytes(12)
        elif c == 0x3C:
            for k, v in enumerate(f[5:f[0]]):
                self.big[(f[2] << 16 | f[3] << 8 | f[4]) + k] = v
        elif c == 0x3D:
            b, n = f[2] << 16 | f[3] << 8 | f[4], min(f[5], 58)
            return bytes([6 + n, 0x3D, f[2], f[3], f[4]]) + bytes(self.flash(b + k) for k in range(n)) + b"\0"  # the firmware counts one byte more than it reads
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

    def find(self):
        path = self.path or next(iter(glob.glob("/Applications/C-DSP-8x12-DL.app/" + HELPER) + glob.glob("/Applications/*/C-DSP-8x12-DL.app/" + HELPER)
                                      + glob.glob(os.path.expanduser("~/Applications/C-DSP-8x12-DL.app/") + HELPER)), None)
        if not path:
            sys.exit("Nao encontrei o plugin C-DSP-8x12-DL em Aplicacoes. Indica o auxiliar com --helper CAMINHO.")
        self.path = path

    async def open(self, hub):
        """Start the helper and wait for it to see the DSP. Gives up after a minute; the next page tries again."""
        self.hub = hub
        print("A ligar ao DSP. Se demorar, ve o cabo USB e a alimentacao, e se o plugin oficial ou o Dirac estao abertos.")
        for _ in range(60):
            if not self.proc or self.proc.poll() is not None:
                self.proc = subprocess.Popen([self.path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(os.environ, TERM="xterm"))
            try:
                self.r, self.w = await asyncio.open_connection("127.0.0.1", PORT)
                break
            except OSError:
                await asyncio.sleep(1)
        else:
            self.stop()
            raise OSError("O auxiliar nao encontrou o DSP em 60 segundos.")
        self.task = asyncio.ensure_future(self.read())

    async def close(self):
        """Let go of the USB: first our side of the TCP link, so that port 5333 is free at once for the next time, then the helper."""
        self.task.cancel()
        self.w.close()
        await asyncio.sleep(0.3)
        self.stop()

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    async def read(self):
        rest = b""
        while True:
            try:
                d = await self.r.read(4096)
            except ConnectionError:
                d = b""
            if not d:
                print("\nA ligacao ao DSP fechou.")
                return self.hub.lost()
            reps, rest = split_replies(rest + d)
            for x in reps:
                if self.fut and not self.fut.done() and (self.cmd not in READS or (len(x) > 1 and x[1] == self.cmd) or x == b"\xff"):
                    self.fut.set_result(x)
                else:
                    self.hub.unsolicited(x)

    async def request(self, f):
        async with self.lock:
            if self.w.is_closing():
                return None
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
        self.is_open, self.gate, self.idle, self.bye, self.socks = False, None, 10, None, set()
        self.coming = 0  # clients waiting for the link to open
        self.projects = Projects(None)
        self.turn = asyncio.Lock()  # one page at a time: a batch is not mixed with the frames of another page
        self.locals, self.tunnel = set(), Tunnel(self)
        os.makedirs(LOGS, exist_ok=True)
        self.path = os.path.join(LOGS, time.strftime("%Y-%m-%d_%H%M%S.jsonl"))
        self.log = open(self.path, "w")
        self.quiet = 0

    # The USB link exists only while someone uses it: the first page (or the plugin) opens it, and it closes a little after the last one leaves.
    # Before closing, what was still to be saved is saved. The firmware of the ESP32 has to do the same.
    async def need(self):
        self.coming += 1
        try:
            self.gate = self.gate or asyncio.Lock()
            async with self.gate:
                if not self.is_open:
                    await self.dsp.open(self)
                    self.is_open = True
                    print("usb     ligado")
        finally:
            self.coming -= 1

    def left(self):
        if not self.clients and self.is_open:
            if self.bye:
                self.bye.cancel()
            self.bye = asyncio.ensure_future(self.let_go())

    async def let_go(self):
        await asyncio.sleep(self.idle)
        self.bye = None  # from here on it goes to the end: a page that arrives now waits, and opens the link again
        async with self.gate:
            if self.clients or self.coming or not self.is_open:
                return
            await self.save_pending()
            self.is_open = False
            await self.dsp.close()
            print("usb     desligado: nenhuma pagina aberta")

    async def save_pending(self):
        """The last page leaves a note with two lists of writes, ready to send. f: changes that play but are not in the flash yet.
        u: what takes out a solo or a "no EQ", so that the car is not left with one speaker playing."""
        d = self.notes.pop("sav", None)
        try:
            v = json.loads(d[1:].decode())["v"] if d else {}
            fu = [[bytes.fromhex(x) for x in v.get(k, [])[:200]] for k in "fu"]
        except (ValueError, TypeError, AttributeError):
            return
        fs, us = ([f for f in fs if len(f) > 5 and f[1] in (0x13, 0x30) and f[2] == flag and split_frames(f)[0] == [f]] for fs, flag in zip(fu, (0xC0, 0xA0)))
        if not fs and not us:
            return
        if isinstance(self.dsp, Real) and not self.write:
            return print("usb     %d alteracoes por gravar, mas so ha leitura" % len(fs))
        now = await self.dsp.request(seal([5, 5, 0xFF, 0xD8, 1]))
        if not now or now[4] != v.get("p"):
            return print("usb     %d alteracoes perdidas: o preset ja era outro" % len(fs))
        for f in us:
            self.note("lab", f, await self.dsp.request(f), "tira o solo ou o sem EQ")
        for f in fs + ([seal([8, 4, 0xFF, 0xC8 + 4 * now[4], *os.urandom(4)])] if fs else []):
            self.note("lab", f, await self.dsp.request(f), "ficou por gravar")
        self.notes.pop("lis", None)

    def ro(self):
        return isinstance(self.dsp, Real) and not self.write

    def lost(self):
        """The DSP went away. Drop the pages: they come back by themselves, and the first one opens the link again."""
        self.is_open = False
        self.dsp.stop()
        for w in list(self.socks):
            w.close()
        self.tunnel.again()

    def note(self, who, f, rep, extra=""):
        self.log.write(json.dumps({"t": round(time.time(), 3), "who": who, "tx": f.hex() if f else "", "rx": rep.hex() if rep is not None else None, "note": extra}) + "\n")
        self.log.flush()
        if f and f[1] == 0x14 or f and f[1] == 0x08 and f[2] & 128 or f and f[1] == 0x05 and f[2:4] == b"\xff\xd8" and who in ("app", "online") or f and f[1] == 5 and f[2:4] == b"\xff\xda" and self.quiet:
            return
        self.quiet = bool(f and f[1] == 5 and f[2:4] == b"\xff\xda")
        r = "sem resposta" if rep is None else rep.hex() if len(rep) < 14 else rep[:13].hex() + "..."
        print("%-7s %-62s %s%s" % (who, describe(f)[:62] if f else "", "-> " + r, "  " + extra if extra else ""))

    def unsolicited(self, x):
        self.note("dsp", None, x, "sem pedido")
        for send in list(self.clients):
            send(x)

    async def one(self, who, f):
        """One frame, with the turn already taken. Returns what the DSP said, and the frame if it was a write that got there."""
        extra = ""
        if who != "plugin":
            if not allowed(f):
                self.note(who, f, None, "TRAVADO: a app nao usa este comando")
                return None, None
            if isinstance(self.dsp, Real) and is_write(f):
                if not self.write:
                    self.note(who, f, None, "TRAVADO: so leitura, corre com --write")
                    return b"\x01", None
                if f[1] == 0x42 and f[2] < -2 * self.cap:
                    g = bytearray(f[:-1])
                    g[2] = int(-2 * self.cap)
                    f, extra = seal(g), "volume limitado a %g dB" % self.cap
        rep = await self.dsp.request(f)
        if rep is None:
            extra = (extra + " NAO CONHECO ESTA RESPOSTA").strip() if isinstance(self.dsp, Fake) else extra
        self.note(who, f, rep, extra)
        return rep, f if is_write(f) else None

    def tell(self, fs, send):
        """Every other open page gets a copy of what was written, marked with FE in front, so it can follow without reading the preset again."""
        if self.echo and fs:
            for other in list(self.apps):
                if other is not send:
                    other(b"\xfe" + b"".join(fs))

    async def handle(self, who, f, send):
        async with self.turn:
            rep, w = await self.one(who, f)
        if rep is not None:
            send(rep)
        self.tell([w] if w else [], send)

    async def batch(self, who, d, send):
        """FC, 2 bytes with a number chosen by the page, frames. Runs them in a row and answers once: FC, the same number, and for each frame
        the size of the reply (0: none) and the reply. Over a slow network this costs one trip instead of one per frame.
        It always answers: if the DSP misses three in a row, the rest is not tried."""
        fs, bad, rest = split_frames(d[3:])
        if bad or rest or len(d) < 3:
            self.note(who, None, bad + rest, "LOTE INVALIDO")
        out, done, miss = d[:3], [], 0
        async with self.turn:
            for f in fs:
                rep, w = (None, None) if miss > 2 else await self.one(who, f)
                miss = miss + 1 if rep is None else 0
                out += bytes([len(rep)]) + rep if rep else b"\0"
                if w:
                    done.append(w)
        send(out)
        for k in range(0, len(done), 40):
            self.tell(done[k:k + 40], send)

    async def message(self, who, d, send):
        """From a page. The first byte says what it is; anything under F0 is the size of a bare frame."""
        c = d[0] if d else 0
        if c == 0xFC:
            await self.batch(who, d, send)
        elif c == 0xFD:  # a note from one page to the others: keep the last of each kind and pass it on, never to the DSP
            try:
                self.notes[str(json.loads(d[1:].decode())["k"])[:20]] = d
            except (ValueError, KeyError, TypeError):
                return
            for other in list(self.apps):  # the sender too: every page then sees the notes in the same order and ends up the same
                other(d)
        elif c == 0xFB and who == "app":  # Setup, Online access. Never from a page that came through the server
            self.tunnel.settings(d[1:], send)
        elif c == 0xFB:  # the numbers of the page that measures the link
            try:
                x = json.loads(d[1:3000].decode())["res"]
            except (ValueError, KeyError, TypeError):
                return
            with open(os.path.join(HERE, "medidas.jsonl"), "a") as f:
                f.write(json.dumps({"quando": time.strftime("%Y-%m-%d %H:%M:%S"), "medidas": x}) + "\n")
            print("online  medidas: " + json.dumps(x)[:300])
        elif c < 0xF0:
            fs, bad, rest = split_frames(d)
            if bad or rest:
                self.note(who, None, bad + rest, "TRAMA INVALIDA")
            for f in fs:
                await self.handle(who, f, send)

    def come(self, send):
        """A page is in: from now on it gets the copies and the notes, starting with the ones kept."""
        self.clients.add(send)
        self.apps.add(send)
        for d in self.notes.values():  # what the pages told each other and is not in the DSP, such as who is on solo
            send(d)

    async def plugin(self, r, w):
        print("plugin  ligou-se")
        try:
            await self.need()
        except OSError as x:
            print("usb     " + str(x))
            return w.close()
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
        self.left()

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
            try:
                await self.need()
            except OSError as x:
                print("usb     " + str(x))
                w.write(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                return w.close()
            key = base64.b64encode(hashlib.sha1((h["sec-websocket-key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
            w.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n" % key).encode())
            return await self.socket(r, w)
        if path.startswith("/dirac?"):  # the measurement of a Dirac session, from the Dirac Live projects on this computer
            q = urllib.parse.parse_qs(path[7:])
            try:
                x = self.projects.match(q.get("n", [""])[0], float(q.get("t", ["0"])[0]) / 1000)
                body = self.projects.cut(x[0]) if x else b""
            except (OSError, ValueError):
                x, body = None, b""
            w.write(("HTTP/1.1 %s\r\nContent-Type: application/octet-stream\r\nContent-Length: %d\r\nX-Saved: %d\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n"
                     % ("200 OK" if x else "404 Not Found", len(body), x[2] * 1000 if x else 0)).encode() + body)
            print("dirac   medicoes: " + (os.path.basename(x[0]) if x else "nenhum projeto para esta sessao"))
            try:
                await w.drain()
            except ConnectionError:
                pass
            return w.close()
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
        self.come(send)
        self.socks.add(w)
        self.locals.add(send)
        seen = [time.time()]

        async def alive():
            """A phone that walks away never says goodbye: ask every 5 seconds, and drop who does not answer for 15."""
            while not w.is_closing():
                await asyncio.sleep(5)
                if time.time() - seen[0] > 15:
                    print("app     deixou de responder")
                    return w.transport.abort()
                raw(9, b"")
        ping = asyncio.ensure_future(alive())
        send(self.tunnel.status())
        try:
            while True:
                a, b = await r.readexactly(2)
                seen[0] = time.time()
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
                if op == 2:
                    await self.message("app", d, send)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        ping.cancel()
        self.clients.discard(send)
        self.apps.discard(send)
        self.socks.discard(w)
        self.locals.discard(send)
        w.close()
        print("app     desligou-se")
        self.left()


# ---------- Online access: pages that come through the server on the internet (server/worker.js) ----------
class Tunnel:
    """Goes out to the server and stays there, so there is no port to open. Binary messages start with 2 bytes, the number of the page.
    What the server is told is a key made from the password, never the password. The ESP32 has to do the same."""

    def __init__(self, hub):
        self.hub, self.on, self.host, self.key, self.next = hub, False, "", None, None  # next: a new key the server does not have yet
        self.state, self.task, self.w, self.pages = "off", None, None, {}
        try:
            d = json.load(open(TUNNEL))
            self.on, self.host, self.key, self.next = bool(d["on"]), str(d["host"]), d.get("key"), d.get("next")
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def save(self):
        with open(os.open(TUNNEL, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump({"on": self.on, "host": self.host, "key": self.key, "next": self.next}, f)

    def status(self, err=None):
        d = {"on": self.on, "host": self.host, "set": bool(self.key or self.next), "st": self.state, "n": len(self.pages), "ro": self.hub.ro()}
        return b"\xfb" + json.dumps(dict(d, err=err) if err else d).encode()

    def tell(self, state=None):
        if state and state != self.state:
            print("online  " + {"off": "desligado", "wait": "a ligar a " + self.host, "on": "ligado a " + self.host, "key": "o servidor nao aceita a password",
                                "many": "demasiadas passwords erradas, volta a tentar dentro de 15 minutos", "none": "o servidor nao responde"}[state])
        self.state = state or self.state
        for send in list(self.hub.locals):
            send(self.status())

    @staticmethod
    def here(host):
        return host.rsplit(":", 1)[0] in ("localhost", "127.0.0.1")

    def settings(self, d, send):
        try:
            v = json.loads(d.decode())
            on, u, pw = bool(v["on"]), str(v.get("url", self.host)).strip(), unicodedata.normalize("NFC", str(v.get("pw", "")).strip())
        except (ValueError, KeyError, TypeError):
            return
        if on:
            host = (urllib.parse.urlsplit(u if "://" in u else "https://" + u).netloc.rsplit("@", 1)[-1]).lower()
            if not re.fullmatch(r"[a-z0-9.-]+\.[a-z0-9-]+(:\d+)?|localhost(:\d+)?", host):
                return send(self.status("url"))
            if pw and len(pw) < 10:
                return send(self.status("short"))
            if not pw and (host != self.host or not (self.key or self.next)):
                return send(self.status("pw"))
            if host != self.host:
                self.host, self.key, self.next = host, None, None  # a key only works with the address it was made for
            if pw:
                k = hashlib.pbkdf2_hmac("sha256", pw.encode(), b"c-dsp " + host.encode(), 50000).hex()
                self.next = k if k != self.key else None
        self.on = on
        self.save()
        self.start()

    def start(self):
        if self.task:
            self.task.cancel()
        self.empty()
        self.task = asyncio.ensure_future(self.run()) if self.on and self.host else None
        self.tell("wait" if self.task else "off")

    async def run(self):
        wait = 1
        while True:
            t = time.time()
            for k in [k for k in (self.key, self.next) if k]:
                try:
                    st = await self.connect(k)
                except (OSError, EOFError, ValueError, asyncio.TimeoutError, asyncio.LimitOverrunError) as x:  # ssl errors are OSError
                    st = "lost" if self.state == "on" else "none"
                    if self.state != "none":
                        print("online  %s %s" % (type(x).__name__, x))
                if st != "key":
                    break
            self.empty()
            wait = 1 if time.time() - t > 30 else min(30, wait * 2)
            self.tell(st if st in ("key", "many", "none") else "wait")
            await asyncio.sleep(60 if st in ("key", "many") else wait)

    async def connect(self, key):
        here, (name, _, port) = self.here(self.host), self.host.partition(":")
        tls = None
        if not here:
            tls = ssl.create_default_context()
            if os.path.exists("/etc/ssl/cert.pem"):  # the Python from python.org comes without certificates on a Mac
                tls.load_verify_locations("/etc/ssl/cert.pem")
        r, w = await asyncio.wait_for(asyncio.open_connection(name, int(port or (80 if here else 443)), ssl=tls), 10)
        ping = None
        try:
            nonce = base64.b64encode(os.urandom(16)).decode()
            w.write(("GET /car HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: %s\r\n"
                     "User-Agent: c-dsp\r\nAuthorization: Bearer %s\r\n\r\n" % (self.host, nonce, key)).encode())
            code = int((await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 10)).split(b" ", 2)[1])
            if code != 101:
                return {403: "key", 429: "many"}.get(code, "none")
            self.w = w
            if key == self.key and self.next:
                self.out(1, json.dumps({"key": self.next}).encode())
            elif key == self.next:
                self.key, self.next = key, None
                self.save()
            self.tell("on")
            seen = [time.time()]

            async def alive():
                while True:
                    self.out(1, b"ping")
                    await asyncio.sleep(8)
                    if time.time() - seen[0] > 20:
                        print("online  o servidor deixou de responder")
                        return w.transport.abort()
            ping = asyncio.ensure_future(alive())
            buf, kind = b"", 0
            while True:
                a, b = await r.readexactly(2)
                n = b & 127
                if n > 125:
                    n = int.from_bytes(await r.readexactly(2 if n == 126 else 8), "big")
                if n > 70000:
                    return "lost"
                d = await r.readexactly(n)
                seen[0], op = time.time(), a & 15
                if op == 8:
                    return "lost"
                if op == 9:
                    self.out(10, d)
                if op > 2:
                    continue
                kind, buf = op or kind, buf + d if not op else d
                if not a & 128:
                    continue
                if kind == 1 and buf != b"pong":
                    self.told(json.loads(buf.decode()))
                elif kind == 2 and len(buf) > 2 and int.from_bytes(buf[:2], "big") in self.pages:
                    self.pages[int.from_bytes(buf[:2], "big")][1].put_nowait(buf[2:])
        finally:
            self.w = None
            if ping:
                ping.cancel()
            w.close()

    def out(self, op, x):
        if self.w and not self.w.is_closing():
            k, n = os.urandom(4), len(x)
            self.w.write(bytes([128 | op]) + (bytes([128 | n]) if n < 126 else bytes([254]) + struct.pack(">H", n)) + k + bytes(c ^ k[i % 4] for i, c in enumerate(x)))

    def told(self, m):
        if m.get("key") == "ok" and self.next:
            self.key, self.next = self.next, None
            self.save()
            print("online  password nova aceite")
        if "pages" in m:
            now = {int(x) for x in m["pages"]}
            for n in set(self.pages) - now:
                self.gone(n)
            for n in now - set(self.pages):
                print("online  pagina %d abriu" % n)
                self.come(n)
            self.tell()

    # Each page has a queue and a task, so that a slow answer to one does not hold the others
    def come(self, n):
        q, send = asyncio.Queue(), lambda x: self.out(2, struct.pack(">H", n) + x)
        self.pages[n] = (asyncio.ensure_future(self.page(q, send)), q, send)

    async def open(self):
        await self.hub.need()
        self.hub.left()  # in case the page went away meanwhile: closes the USB if nobody is there in a while

    async def page(self, q, send):
        while True:
            try:
                await asyncio.shield(self.open())
                break
            except OSError as x:
                print("usb     " + str(x))
                send(b'\xfb{"dsp":false}')
                await asyncio.sleep(5)
        while not q.empty():  # asked before the DSP was there: too old to be of use
            q.get_nowait()
        send(b"\xfb" + json.dumps({"dsp": True, "ro": self.hub.ro()}).encode())
        self.hub.come(send)
        while True:
            await self.hub.message("online", await q.get(), send)

    def gone(self, n):
        t, _, send = self.pages.pop(n)
        t.cancel()
        self.hub.clients.discard(send)
        self.hub.apps.discard(send)
        self.hub.left()

    def empty(self):
        for n in list(self.pages):
            self.gone(n)

    def again(self):
        """The DSP went away: every page waits for it again."""
        for n in list(self.pages):
            t, _, send = self.pages.pop(n)
            t.cancel()
            self.hub.clients.discard(send)
            self.hub.apps.discard(send)
            send(b'\xfb{"dsp":false}')
            self.come(n)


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


async def main(o):
    real = o.mode == "real"
    if o.reset and os.path.exists(STATE):
        os.remove(STATE)
    projects = Projects(o.dirac)
    dsp = Real(o.helper) if real else Fake(projects)
    dsp.no08 = o.no08
    hub = Hub(dsp, o.write, o.cap)
    hub.echo = not o.no_echo
    try:
        web = await asyncio.start_server(hub.web, "0.0.0.0" if o.lan else "127.0.0.1", o.port)
    except OSError:
        sys.exit("A porta %d ja esta em uso. Experimenta --port 8081." % o.port)
    if real:
        dsp.find()
    hub.idle, hub.projects = o.idle, projects
    hub.tunnel.start()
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
    print("  USB:     liga com a primeira pagina e desliga %g s depois da ultima" % o.idle)
    print("  Online:  " + ("https://" + hub.tunnel.host if hub.tunnel.on else "desligado (na app: Setup, Online access)"))
    print("  Registo: %s\n" % hub.path)
    if not o.no_browser:
        webbrowser.open(url)
    try:
        await asyncio.Event().wait()
    finally:
        web.close()
        if hub.tunnel.task:
            hub.tunnel.task.cancel()
        hub.tunnel.empty()
        if hub.is_open:
            await hub.save_pending()
        dsp.stop()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", nargs="?", default="fake", choices=["fake", "real", "compare"])
    ap.add_argument("session", nargs="?", help="compare: ficheiro de logs/ a usar")
    ap.add_argument("--write", action="store_true", help="real: deixa a app escrever no DSP")
    ap.add_argument("--cap", type=float, default=-10, help="real: volume maximo que a app pode pedir, em dB")
    ap.add_argument("--lan", action="store_true", help="deixa abrir a app noutros aparelhos da mesma rede")
    ap.add_argument("--reset", action="store_true", help="fake: volta ao estado de fabrica")
    ap.add_argument("--idle", type=float, default=10, help="segundos sem paginas ate largar o USB")
    ap.add_argument("--dirac", default="~/Dirac/projects", help="pasta dos projetos do Dirac Live, para as medicoes (so leitura)")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--helper", help="real: caminho do auxiliar MiniDsp")
    ap.add_argument("--tcp", type=int, default=PORT, help=argparse.SUPPRESS)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--no08", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--no-echo", action="store_true", help=argparse.SUPPRESS)
    o = ap.parse_args()
    if o.mode == "compare":
        compare(o.session)
    else:
        try:
            asyncio.run(main(o))
        except KeyboardInterrupt:
            print("\nFechado.")
