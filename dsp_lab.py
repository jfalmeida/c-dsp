#!/usr/bin/env python3
"""Test bench for the miniDSP C-DSP 8x12 DL web app. It only needs Python 3.8 or later.

  python3 dsp_lab.py              Simulated DSP. The official plugin and this app can both connect to it.
  python3 dsp_lab.py real         Real DSP over USB, read only: what the app writes is stopped.
  python3 dsp_lab.py real --write Real DSP, with writing. Amplifiers off the first time.
  python3 dsp_lab.py backup       Real DSP: copies the four presets to backup/. It only reads and changes preset, and ends on the one it found.
  python3 dsp_lab.py --reset      Simulated DSP as it leaves the factory. Without this, it remembers the last time.
  python3 dsp_lab.py compare      Compares what the plugin and the app sent in the last session.

The app opens at http://localhost:8080. Ctrl+C to quit. The frames are kept in logs/.
"""
import argparse, asyncio, base64, glob, hashlib, json, math, os, random, re, signal, socket, ssl, struct, subprocess, sys, time, unicodedata, urllib.parse, webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(HERE, "logs")
LEARNED = os.path.join(HERE, "learned.json")
COPIES = os.path.join(HERE, "copies.json")
STATE = os.path.join(HERE, "fake_state.json")
PAIRS = os.environ.get("DSP_LAB_PAIRS") or os.path.join(HERE, "pairs")  # crosstalk cancelling: the two sets of filters of each preset
HELPER = "Contents/Resources/add/MiniDSP_47/MiniDSP.app/Contents/MacOS/MiniDsp"  # 47 is the USB product of the C-DSP 8x12 DL. The one in add/MiniDSP.app looks for another device
TUNNEL = os.environ.get("DSP_LAB_TUNNEL") or os.path.join(HERE, "tunnel.json")
PORT = 5333
DIRAC = [os.environ["DSP_LAB_DIRAC"]] if os.environ.get("DSP_LAB_DIRAC") else ["/bin/bash", os.path.join(HERE, "dirac", "dirac.sh"), "usb", "open"]  # see "Dirac mode"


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


HOW = {0x20: "  [playing only, not saved]", 0x40: "  [save]"}


def describe(f):
    """One readable line for a frame, also when it is shorter than it should be."""
    try:
        return in_words(f)
    except (IndexError, struct.error):
        return "command %02X, too short" % f[1]


def in_words(f):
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
    if c == 0x45:
        return "end of the test signal"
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

# Last byte of command 25, read in the firmware (0x9D020BC4) and checked on the real DSP. All end in the same function (0x9D01C43C):
#   0  only writes the number of the preset: the DSP goes on playing the old one. Dirac Live sends it for each channel that it stores
#   1  answers at once, and the main loop loads the preset half a second after the last one asked for. It cannot say if that failed
#   2  loads the preset and answers when it is done, after about 2.4 s: 02 AB, or FF if it failed. Dirac Live sends it once, at the end
LOAD = 2
SETTLE = 0.02  # s muted after the last filter: the 640 values of the FIR are 13.3 ms of sound
RING = 0.2  # s muted after the last biquad: what the old ones left is then 56 dB or more below the music [calculated]

SHORT = {0x05: 5, 0x08: 4, 0x14: 5, 0x38: 4, 0x3D: 6, 0x04: 5, 0x13: 9, 0x19: 5, 0x30: 27}  # sizes without which a frame makes no sense


def allowed(f):
    """Command 04 writes to any register, so only to the ones the app has: subwoofer channels and knob, power times, preset stamps."""
    if f[1] not in APP or f[0] < SHORT.get(f[1], 3):
        return False
    return f[1] != 4 or f[0] == {0xFFE7: 6, 0xFF80: 6, 0xFF86: 6, 0xFFC8: 8, 0xFFCC: 8, 0xFFD0: 8, 0xFFD4: 8}.get(f[2] << 8 | f[3])


def harmful(f):
    """11 replaces the program of the DSP and 24 rearranges its flash. Not from anybody, not even the official plugin."""
    return f[1] in (0x11, 0x24)


def saved(f, rep):
    """Did the DSP take this write? 01 is yes. 00 and FF are answers too, but the flash is as it was."""
    return rep == b"\1" if f[1] in (0x13, 0x30, 0x19, 0x04) else bool(rep)


def opens(f):
    """A write that makes an output play. It goes after the ones with its filters, and never when one of those did not get there."""
    a = f[3] << 8 | f[4] if len(f) == 10 and f[1] == 0x13 else 0
    return 712 <= a < 1960 and not (a - 712) % 104 and f[5:9] == b"\2\0\0\0"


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


def parallel(Q):
    """Peaking filters one after the other, as a constant and one biquad each whose outputs are added."""
    P = [complex(q[3] / 2, math.sqrt(-q[4] - q[3] ** 2 / 4)) for q in Q]
    out = []
    for i, p in enumerate(P):
        z, r = 1 / p, 1 / (1 - p.conjugate() / p)
        for j, q in enumerate(Q):
            r *= q[0] + q[1] * z + q[2] * z * z
            if j != i:
                r /= 1 - q[3] * z - q[4] * z * z
        out.append([2 * r.real, -2 * (r * p.conjugate()).real, 0.0, Q[i][3], Q[i][4]])
    return math.prod(q[2] / -q[4] for q in Q), out


def carry_on(one, Q, n=640):
    """The same sound as Dirac keeps it: a FIR with the first n samples of the response, and biquads that carry on from there."""
    fir, out = [one] + [0.0] * (n - 1), []
    for b0, b1, b2, a1, a2 in Q:
        y = []
        for k in range(n + 2):
            y.append((b0 if k == 0 else b1 if k == 1 else b2 if k == 2 else 0.0) + (a1 * y[k - 1] if k else 0.0) + (a2 * y[k - 2] if k > 1 else 0.0))
        fir = [x + v for x, v in zip(fir, y)]
        out.append([y[n], y[n + 1] - a1 * y[n], 0.0, a1, a2])
    return fir, out


def flatten(V):
    """Twelve peaking filters that bring a measured curve nearer to a gentle slope, where the speaker plays. A stand-in: this is not how Dirac works."""
    F = [20 * 1000 ** (k / 60) for k in range(61)]
    band = [k for k in range(61) if V[k] > max(V) - 15]
    mid = sorted(V[k] for k in band)[len(band) // 2]
    err, out, left = {k: V[k] - mid - 2.5 + 5 * k / 60 for k in band}, [], set(band)
    for _ in range(min(12, len(band))):
        k = max(sorted(left), key=lambda k: abs(err[k]) if err[k] > 0 else abs(err[k]) * 0.6)
        left.discard(k)  # each only once: parallel() cannot take two equal ones
        q = peak(F[k], max(-9, min(4, -err[k])), 3)
        out.append(q)
        for j in band:
            err[j] += gain_db(q, F[j])
    return out


# ---------- Fake DSP ----------
class Fake:
    title = "Simulated DSP"
    lag = 0

    def __init__(self, projects=None):
        self.mem = bytearray(65536)
        self.big = {}
        self.sets = [dict(FACTORY) for _ in range(4)]
        self.byp = [{a: v[1] for a, v in FILTERS.items()} for _ in range(4)]
        self.rsec, self.rpos, self.no08 = -1, 0, False
        self.dcache, self.attached = {}, False
        self.play = 0  # the preset that was loaded. Command 25 with 0 at the end does not load, so it can be another than the one in FFD8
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
        name, when = (os.path.splitext(os.path.basename(P[0][0]))[0], int(P[0][2])) if P else ("Example", 1766577600)
        m[0xF000:0xF800] = bytes(2048)
        for at, x in ((0xF000, b"\x10\x01\0" + name.encode()[:33] + b"\0Filter made up by the simulated DSP\0" + when.to_bytes(8, "big")),
                      (0xF200, b"\x01Example 2\0Filter made up by the simulated DSP\0" + (1766577600).to_bytes(8, "big"))):
            m[at:at + len(x)] = x

    def dirac(self, slot):
        """Made-up Dirac filters for the presets with a session, as words by address: 833 per channel after the 1976 of the preset.
        The place of the FIR and of the biquads inside the block is invented; command 39 tells it, as in the real one."""
        if not self.mem[0xF000 + 0x200 * slot]:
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
                # a cut of 6 dB and a boost of 3 dB, Q 2, an octave higher for each channel; the other 28 biquads are not in use
                iir = [peak(60 * 2 ** c, -6, 2), peak(180 * 2 ** min(c, 6), 3, 2)]
                if c < len(A):  # one that suits the measurement of the project
                    iir = flatten(A[c])
                one, iir = parallel(iir)
                fir, iir = carry_on(one, iir)
                fir[24] += 0.0 if c < len(A) else 0.1 * (slot + 1)
                w.update({b + 193 + k: fl(x) for k, x in enumerate(fir)})
                iir += [[0.0] * 5] * (30 - len(iir))
                w.update({b + 12 + 5 * i + k: fl(x) for i, q in enumerate(iir) for k, x in enumerate(q)})
            self.dcache[slot] = w
        return self.dcache[slot]

    def flash(self, x):
        """One byte of the flash, for command 3D."""
        slot, off = (x - 0x100000) >> 16, ((x - 0x100000) & 0xFFFF) - 7
        if 0 <= slot < 4 and off >= 0:
            return (self.sets[slot].get(off // 4) or (self.dirac(slot).get(off // 4) if off // 4 >= NWORDS else None) or b"\0\0\0\0")[off % 4]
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
        return self.ram.get(a) or self.sets[self.play].get(a) or (self.dirac(self.play).get(a) if a >= NWORDS else None) or b"\0\0\0\0"

    def put(self, flag, a, v):
        """Bit 40 of the first address byte: flash only. Bit 20: working memory only. Read in the firmware, not yet seen on a real DSP."""
        if not flag & 0x40:
            self.ram[a] = v
        elif a not in self.ram:  # saved but not played: what plays stays what it was
            self.ram[a] = self.word(a)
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
        if self.lag:
            await asyncio.sleep(self.lag)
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
            m[0xFFE0] = f[2] if f[2] < 2 else 1 - m[0xFFE0]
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
            self.seq = getattr(self, "seq", 0) + 1 & 255  # the real one counts its reports in the 64th byte: with 59 bytes asked, the last one is lost
            return (bytes([n + 5, 8, at >> 16 & 255, at >> 8 & 255, at & 255]) + out)[:63] + (bytes([self.seq]) if n > 58 else b"")
        elif c == 0x03:  # restart the DSP
            self.ram, self.play = {}, m[0xFFD8] & 3
            return b"\x02\xaa"
        elif c == 0x25:
            self.bulk = []
            m[0xFFD8] = f[2] & 3
            if f[3]:
                self.ram, self.play = {}, f[2] & 3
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
            if not r and c == 0x40:  # bass management comes included in the C-DSP. Only in the simulated DSP
                r = "044000b1"
            return bytes.fromhex(r) if r else None
        elif c not in (0x02, 0x04, 0x13, 0x30, 0x19, 0x42, 0x17, 0x34, 0x35, 0x3F):
            return b"\x00"
        return b"\x01"


# ---------- Real DSP ----------
class Real:
    """The DSP on the USB of this Mac, through dirac/usbhost, which passes the 64-byte reports whole. An answer takes about 2 ms."""
    title, port, name = "Real DSP over USB", 5334, "usbhost"

    def __init__(self, path=None):
        self.path, self.fut, self.cmd, self.proc, self.late = path, None, b"", None, False
        self.w = self.task = None
        self.quit = False  # this program is ending: do not go on looking for the DSP
        self.lock = asyncio.Lock()
        self.learned = {}

    def find(self):
        self.path = self.path or os.environ.get("DSP_LAB_USBHOST")
        if self.path:
            return
        c, out = os.path.join(HERE, "dirac", "usbhost.c"), os.path.join(HERE, "dirac", "build", "usbhost")
        if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(c):
            os.makedirs(os.path.dirname(out), exist_ok=True)
            try:
                subprocess.run(["clang", "-O2", c, "-o", out, "-framework", "CoreFoundation", "-framework", "IOKit"], check=True)
            except (OSError, subprocess.CalledProcessError):
                sys.exit("dirac/usbhost.c could not be built. Run: xcode-select --install. Or use --helper, which needs the official plugin and is slower.")
        self.path = out

    async def open(self, hub):
        """Start the program that holds the USB and wait for it to have the DSP. Gives up after a minute; the next page tries again."""
        self.hub, why = hub, ""
        print("Connecting to the DSP. If it takes long, check the USB cable, the power, and whether the official plugin or Dirac is open.")
        end = time.time() + 60
        while time.time() < end and not self.quit:
            self.w = None
            if not self.proc or self.proc.poll() is not None:
                self.proc = subprocess.Popen([self.path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(os.environ, TERM="xterm"),
                                             start_new_session=True)  # Ctrl+C is for us: there may be something to save before it goes
            try:
                self.r, self.w = await asyncio.open_connection("127.0.0.1", self.port)
                x = await asyncio.wait_for(self.greet(), 5)
                if not x:
                    break
                if x != why:
                    print("usb     " + x)
                why = x
            except (OSError, EOFError, asyncio.TimeoutError):
                pass
            if self.w:  # one left open would be served later, and hold the place of the next
                self.w.close()
            await asyncio.sleep(1)
        else:
            self.stop()
            raise OSError("The DSP was not found in 60 seconds. " + why)
        self.late = False
        self.task = asyncio.ensure_future(self.read())

    async def greet(self):
        """Returns why the DSP cannot be used, or nothing."""
        self.w.write(b"CDSP-USB 1\n")
        x = (await self.r.readline()).decode("ascii", "replace").strip()
        return "" if x == "OK" else x[3:] or "No answer from " + self.name + "."

    async def close(self):
        """Let go of the USB: first our side of the TCP link, so that the port is free at once for the next time, then the program."""
        if self.task:
            self.task.cancel()
        if self.w:
            self.w.close()
        await asyncio.sleep(0.3)
        self.stop()

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(2)  # or the next one would connect to it while it goes
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None

    async def take(self):
        """The next answers. A report is always 64 bytes: past the answer there is old data, and the last byte is a counter. 39 says 4 but has 10."""
        x = await self.r.readexactly(64)
        n = 1 if x[0] in (0, 1, 255) else 10 if x[:2] == b"\4\x39" else min(x[0], 64)
        return [x[:n]]

    def put(self, f):
        self.w.write(f.ljust(64, b"\0"))

    async def read(self):
        while True:
            try:
                reps = await self.take()
            except (OSError, EOFError):
                print("\nThe link to the DSP closed.")
                return self.hub.lost()
            for x in reps:
                if self.fut and not self.fut.done() and self.answers(self.cmd, x):
                    self.fut.set_result(x)
                elif not self.late:
                    self.hub.unsolicited(x)

    @staticmethod
    def answers(f, x):
        """Is x the answer to f? The DSP also says things nobody asked (the knob, the remote), and can be late. A read repeats the command and the
        address. A write is answered by 00, 01, FF or 02 and a code."""
        c = f[1]
        if c in READS:
            return x == b"\xff" or len(x) > 1 and x[1] == c and (c not in (0x05, 0x14, 0x38) or x[2:4] == f[2:4]) and (c != 0x3D or x[2:5] == f[2:5])
        return x in (b"\0", b"\1", b"\xff") or len(x) == 2 and x[0] == 2

    async def request(self, f):
        async with self.lock:
            if self.late:  # the last one was not answered in time. A question that only has one answer clears what may still come before it
                if await self.send(seal([5, 5, 0xFF, 0xA1, 1]), 0.5) is None:
                    return None
                self.late = False
            x = await self.send(f, {0x25: 5, 0x3F: 1.5}.get(f[1], 0.5 if f[1] in READS else 1))
            self.late = x is None
            if x is not None and f[1] in READS and f[1] not in (0x08, 0x14, 0x38, 0x39, 0x3D) and self.learned.get(f.hex()) != x.hex():
                self.learned[f.hex()] = x.hex()
                try:
                    old = json.load(open(LEARNED))
                except (OSError, ValueError):
                    old = {}
                old.update(self.learned)
                json.dump(old, open(LEARNED, "w"), indent=1)
            return x

    async def send(self, f, limit):
        if self.w.is_closing() or len(f) > 64:
            return None
        self.fut, self.cmd = asyncio.get_running_loop().create_future(), f
        self.put(f)
        try:
            return await asyncio.wait_for(self.fut, limit)
        except asyncio.TimeoutError:
            return None


class Helped(Real):
    """The same through the helper of the official plugin (--helper), without Apple's compiler. About 28 ms for each answer, and it cuts the one that
    says where the Dirac filters are."""
    title, port, name, rest = "Real DSP over USB, through the helper of the official plugin", PORT, "the helper", b""

    def find(self):
        if self.path != "auto":
            return
        for d in ("/Applications/", "/Applications/*/", os.path.expanduser("~/Applications/")):
            for self.path in glob.glob(d + "C-DSP-8x12-DL.app/" + HELPER):
                return
        sys.exit("The C-DSP-8x12-DL plugin is not in Applications. Give the helper with --helper PATH.")

    async def greet(self):
        self.rest = b""

    async def take(self):
        d = await self.r.read(4096)
        if not d:
            raise EOFError
        reps, self.rest = split_replies(self.rest + d)
        return reps

    def put(self, f):
        self.w.write(f)


def the_dsp(o):
    return Helped(o.helper) if o.helper else Real()


# ---------- Dirac mode ----------
class Dirac:
    """A page asks for it (FB + {"dirac": true}). The bridge saves what is still to be saved, lets go of the DSP and gives it whole to the official
    programs of miniDSP and Dirac, until a page stops it, or Dirac Live is closed. Meanwhile the pages only show. They are told the state in the "dirac"
    of each FB: "start", "on" (the official program has the DSP), "end" (waiting for the last write), "" (not in this mode).
    Here dirac/dirac.sh does it. The ESP32 will open port 5334 on the local network instead, for one computer, with the same states.
    Dirac writes without changing the stamp of a preset, so the copies are thrown away."""
    READS = {0x05, 0x14, 0x26, 0x31, 0x38, 0x3D, 0x40, 0x44, 0x46}
    USB = os.path.join(HERE, "dirac", "build", "usb.log")
    SETTLE = 1.5  # seconds without a write until an export is taken as finished

    def __init__(self, hub):
        self.hub, self.state, self.proc, self.free, self.noise, self.job, self.asked = hub, "", None, asyncio.Event(), False, None, False
        self.free.set()

    def tell(self, state=None):
        if state is not None:
            self.state = state
        for p in list(self.hub.pages):
            p.tell(False)

    def say(self, code, why="", to=None):
        """Something to tell the user: to one page, or to all."""
        x = b"\xfb" + json.dumps({"said": code, "why": why[:200]}).encode()
        for send in [to] if to else [p.send for p in self.hub.pages]:
            send(x)

    def want(self, on, send):
        hub = self.hub
        if on and not self.state:
            if not isinstance(hub.dsp, Real) and not os.environ.get("DSP_LAB_DIRAC"):
                return self.say("fake", to=send)
            if hub.ro():
                return self.say("ro", to=send)
            if hub.clients - {p.send for p in hub.pages}:
                return self.say("plugin", to=send)
            self.state, self.asked = "start", False
            self.job = asyncio.ensure_future(self.run())
        elif not on and self.state in ("start", "on"):
            self.asked = True
            self.tell("end")

    async def run(self):
        hub, code, why = self.hub, "", ""
        try:
            print("dirac   starting")
            t = time.time()
            while any(p.ready and not p.q.empty() for p in hub.pages) and time.time() - t < 3:  # what the pages sent before is done first
                await asyncio.sleep(0.05)
            self.free.clear()
            async with hub.turn:  # the one being done now ends
                pass
            for p in list(hub.pages):
                p.again()
            hub.gate = hub.gate or asyncio.Lock()
            async with hub.gate:
                if hub.is_open:
                    await hub.shut()
            hub.copies = {}
            hub.to_disk()
            code, why = await self.program()
        except Exception as x:
            code, why = "fail", str(x)
            print("dirac   error: %r" % x)
        finally:
            await self.kill()
            self.proc, self.state = None, ""
            self.noise = True
            self.tell()
            self.free.set()
            print("dirac   over" + (": " + (why or code) if code else ""))
            if code:
                self.say(code, why)

    async def program(self):
        """Until the official program ends or somebody stops it. Returns what there is to say about it."""
        if self.asked:
            return "", ""
        self.proc = q = await asyncio.create_subprocess_exec(*DIRAC, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        begun, last = time.time(), []
        self.at = self.wrote_at = 0

        async def read():
            while True:
                x = await q.stdout.readline()
                if not x:
                    return
                x = x.decode("utf-8", "replace").strip()
                if x.startswith("usbnet: connected") and self.state == "start":
                    self.tell("on")
                if x and " INFO " not in x:
                    last[:] = (last + [x])[-3:]
                    print("dirac   " + x[:200])

        reader = asyncio.ensure_future(read())
        try:
            while not reader.done():
                await asyncio.wait([reader], timeout=0.25)
                self.wrote(begun)
                if self.asked and time.time() - self.wrote(begun) > self.SETTLE:
                    return "", ""  # Stop, and nothing is being written
                if self.state == "start" and time.time() - begun > 60:
                    return "fail", "It did not connect to the DSP in a minute."
            if not self.asked and self.state == "start":
                return "fail", last[-1] if last else "The program ended."
            return ("cut", "") if time.time() - self.wrote(begun) < self.SETTLE else ("", "")
        finally:
            reader.cancel()

    def wrote(self, begun):
        """When the official program last wrote something in the DSP. The log has the time, the command and the size of each report. It is read on
        from where it was left: an export is followed by many readings."""
        try:
            with open(self.USB, "rb") as f:
                if os.path.getsize(self.USB) < self.at:
                    self.at = 0  # a new log
                f.seek(self.at)
                x = f.read()
        except OSError:
            return self.wrote_at
        x = x[:x.rfind(b"\n") + 1]
        self.at += len(x)
        for m in re.finditer(r"(?m)^([\d.]+) -> command (\w\w), \d+ bytes$", x.decode("ascii", "replace")):
            if int(m[2], 16) not in self.READS and float(m[1]) > begun:
                self.wrote_at = float(m[1])
        return self.wrote_at

    async def kill(self):
        """The whole group: the script, the official program and what holds the USB."""
        q = self.proc
        if not q:
            return
        for sig, limit in ((signal.SIGTERM, 4), (signal.SIGKILL, 2)):
            try:
                os.killpg(q.pid, sig)
            except (ProcessLookupError, PermissionError):
                pass
            try:
                await asyncio.wait_for(q.wait(), limit)
                break
            except asyncio.TimeoutError:
                pass
        await asyncio.sleep(0.5)
        try:
            os.killpg(q.pid, signal.SIGKILL)  # one that did not listen, after the script went
        except (ProcessLookupError, PermissionError):
            pass
        await asyncio.sleep(0.5)  # the system takes a moment to give the USB back

    async def hush(self):
        """If it was stopped in the middle of a measurement, the DSP may still be playing the test noise. This is what the official program sends to end it."""
        f = seal([3, 0x45, 0x1C])
        for _ in range(3 if self.noise else 0):
            rep = await self.hub.dsp.request(f)
            self.hub.note("bridge", f, rep, "ends the test signal of Dirac")
            if rep:
                self.noise = False
                return


# ---------- A page, on the local network or through the server ----------
class Page:
    """Has a queue and a task, so that a slow answer to one page does not hold the others, and its link can be read meanwhile. It is told when the
    DSP is there (FB + {"dsp": true}) and when it is not. What it asks while it is not is thrown away: nothing is kept to do later."""

    def __init__(self, hub, who, send):
        self.hub, self.who, self.send, self.q, self.ready, self.closed = hub, who, send, asyncio.Queue(), False, False
        hub.pages.add(self)
        self.task = asyncio.ensure_future(self.run())

    def put(self, d):
        if d[:1] == b"\xfb":
            return self.hub.settings(self.who, d, self.send)
        if self.ready or self.q.qsize() < 64:  # with the DSP away nobody takes them from here
            self.q.put_nowait(d)

    def tell(self, there):
        self.send(b"\xfb" + json.dumps({"dsp": there, "ro": self.hub.ro(), "dirac": self.hub.dirac.state}).encode())

    async def open(self):
        await self.hub.dirac.free.wait()
        await self.hub.need()
        self.hub.left()  # in case the page went away meanwhile: closes the USB if nobody is there in a while

    async def run(self):
        hub = self.hub
        if not hub.dirac.free.is_set():
            self.tell(False)
        while True:
            try:
                await asyncio.shield(self.open())
                break
            except OSError as x:
                if hub.dirac.free.is_set():
                    print("usb     " + str(x))
                    self.tell(False)
                    await asyncio.sleep(5)
        hub.clients.add(self.send)
        while not self.q.empty():  # asked before the DSP was there: too old to be of use
            self.q.get_nowait()
        self.tell(True)
        hub.apps.add(self.send)  # from now on it gets the copies and the notes
        await asyncio.shield(hub.flush())
        for d in list(hub.notes.values()):  # what the pages told each other and is not in the DSP, such as who is on solo
            self.send(d)
        if hub.xtc:
            hub.tell_xtc(self.send)
        self.ready = True
        while True:
            d = await self.q.get()
            if d is None:
                return self.end()
            try:
                await asyncio.shield(hub.message(self.who, d, self.send))  # what was started is finished, and told to the others, even if this page goes
            except Exception as x:
                print("%-7s ERROR with %s: %r" % (self.who, d[:20].hex(), x))

    def out(self):
        self.task.cancel()
        self.hub.clients.discard(self.send)
        self.hub.apps.discard(self.send)
        self.hub.shaky.discard(self.send)

    def gone(self):
        """The page closed. The last thing a page does is send its changes to be saved: they are here, waiting their turn, and are done first."""
        self.closed = True
        if self.ready:
            self.q.put_nowait(None)
        else:
            self.end()

    def end(self):
        self.out()
        self.hub.pages.discard(self)
        self.hub.left()

    def again(self):
        """The DSP went away: wait for it."""
        if self.closed:  # nobody is left to wait
            return self.end()
        self.out()
        self.ready = False
        self.tell(False)
        self.task = asyncio.ensure_future(self.run())


# ---------- Crosstalk cancelling: the same as in esp32/main/hub.c, where it is explained ----------
class Pair:
    """The two sets of filters of a preset: without the cancelling and with it. ValueError if they do not make sense."""
    def __init__(self, b):
        self.raw, self.t, self.runs, gates = b, int.from_bytes(b[5:9], "little"), [], False
        self.side, self.cross = tuple(b[1:3]), tuple(b[3:5])
        if not 9 < len(b) <= 20000 or b[0] != 1 or max(b[1:5]) > 7 or len(set(b[1:5])) < 4:
            raise ValueError("not a pair")
        i = 9
        while i < len(b):
            a, n = int.from_bytes(b[i:i + 2], "big"), int.from_bytes(b[i + 2:i + 4], "big")
            off, on = b[i + 4:i + 4 + 4 * n], b[i + 4 + 4 * n:i + 4 + 8 * n]
            if not n or len(on) < 4 * n or gates and a >= NWORDS:
                raise ValueError("cut short, or out of order")
            first = (a - NWORDS) % 833
            if a >= NWORDS and first + n > 683 and (first < 683 or (first - 683) % 5 or n % 5):
                raise ValueError("whole biquads, apart from the rest")
            for j in range(2 * n):
                self.value(a + j % n, (off + on)[4 * j:4 * j + 4])
            gates = gates or a < NWORDS
            self.runs.append((a, off, on))
            i += 4 + 8 * n
        if not gates or self.runs[0][0] < NWORDS:
            raise ValueError("a part is missing")

    def value(self, a, v):
        n, x = int.from_bytes(v, "little"), struct.unpack("<f", v)[0]
        if a < NWORDS:
            kind, d = divmod(a - 16, 72)
            good = 0 <= kind < 3 and d % 8 in self.cross and (n in (1, 2) if kind == 0 else n < 2 if kind == 2 else abs(x) < 100)
        else:
            c, o = divmod(a - NWORDS, 833)
            good = c in self.side and (o in (3, 6) or o > 42) and (n <= 960 if o == 6 else abs(x) < 100)
        if not good:
            raise ValueError("value %d" % a)

    def touches(self, a, n):
        return any(k >= NWORDS or 16 <= k < 232 and (k - 16) % 8 in self.cross for k in range(a, a + n))

    def frames(self, on, flag, gates=False):
        """Closing goes first, opening goes last. The biquads go whole, two in a write: one that is half old and half new for 3 ms can be unstable, and the
        music in it grows a thousand times. And what plays gets zeros in all of them first, which empties them: with what the old ones had inside, the
        new ones can ring louder than the music for half a second (calculated, car-tune experiments/xtc_switch.py). So A0 is for when it is muted."""
        runs = [(a, on and yes or off) for a, off, yes in sorted(self.runs, key=lambda x: (x[0] < NWORDS) == on) if a < NWORDS or not gates]
        for a, v in [(a, bytes(len(v))) for a, v in runs if self.biquads(a)] * (flag == 0xA0) + runs:
            most = 40 if self.biquads(a) else 56
            for j in range(0, len(v), most):
                yield seal([5 + len(v[j:j + most]), 0x13, flag, *(a + j // 4).to_bytes(2, "big"), *v[j:j + most]])

    @staticmethod
    def biquads(a):
        return a >= NWORDS and (a - NWORDS) % 833 >= 683


# ---------- Hub: the plugin over TCP, the app over WebSocket ----------
class Hub:
    def __init__(self, dsp, write, cap):
        self.dsp, self.write, self.cap, self.clients, self.apps, self.echo, self.notes = dsp, write, cap, set(), set(), True, {}
        self.is_open, self.gate, self.idle, self.bye, self.pages = False, None, 10, None, set()
        self.doubt = False
        self.unsaved, self.undo, self.preset = {}, {}, None  # by address: (page, frame). See "What is still to be saved"
        self.copies, self.places, self.fill = {}, {}, None  # see "Copies of the presets"
        self.dirt, self.ondisk, self.loader = set(), None, None
        self.from_disk()
        self.seen = {}
        self.target, self.ramp, self.last = None, None, 0  # volume on its way up, in the units of the DSP: half dB down from the maximum
        self.coming = 0  # clients waiting for the link to open
        self.projects = Projects(None)
        self.turn = asyncio.Lock()  # one page at a time: a batch is not mixed with the frames of another page
        self.locals, self.tunnel, self.dirac = set(), Tunnel(self), Dirac(self)
        self.xtc, self.xtc_at, self.pair, self.closed = None, 0, None, False  # crosstalk cancelling: None (not looked at yet), "", "off" or "on"; when to look; the two sets; closed because Dirac is off
        self.looking, self.rang, self.hush = None, 0, 1 if self.kept("hush", 0) else 0  # hush: muted for a change, by nobody else: when to give the sound back, if it still is
        self.shaky = set()  # pages with a write that did not get there, until they read the preset again: they can make no output play
        os.makedirs(LOGS, exist_ok=True)
        for old in sorted(glob.glob(os.path.join(LOGS, "*.jsonl")))[:-20]:
            os.remove(old)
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
                if not self.dirac.free.is_set():
                    raise OSError("Dirac Live is using the DSP.")
                if not self.is_open:
                    await self.dsp.open(self)
                    self.is_open = True
                    print("usb     on")
                    await self.dirac.hush()
                    await self.true_preset()
                    self.looking = asyncio.ensure_future(self.look())
        finally:
            self.coming -= 1

    async def true_preset(self):
        """Is what plays the preset the DSP says it is on? Another program may have changed only the number. The delays and polarities of the outputs
        tell, because nothing here changes them without a name for it. If it is not, load the preset."""
        try:
            x = await self.dsp.request(seal([5, 5, 0xFF, 0xD8, 1]))
            p, at = x[4] & 3, await self.dsp.request(seal([4, 0x38, 0, 0]))
            at = int.from_bytes(at[4:7], "big")
            for o in range(12):
                a = 712 + 104 * o + 9
                live, kept = await self.dsp.request(seal([5, 0x14, a >> 8, a & 255, 5])), await self.dsp.request(seal([6, 0x3D, *(at + 4 * a).to_bytes(3, "big"), 20]))
                if live[4:8] + live[20:24] != kept[5:9] + kept[21:25]:
                    if self.ro():
                        return print("usb     it is playing another preset than %d. Left as it is: this is read only" % (p + 1))
                    f = seal([4, 0x25, p, LOAD])
                    self.note("lab", f, await self.dsp.request(f), "it was playing another preset than %d" % (p + 1))
                    return
        except (TypeError, IndexError):  # no answer, or not what was expected: nothing to go by
            print("usb     could not check which preset plays")

    def left(self):
        if not self.pages and not self.clients and self.is_open:
            if self.bye:
                self.bye.cancel()
            self.bye = asyncio.ensure_future(self.let_go())

    async def let_go(self):
        await asyncio.sleep(self.idle)
        self.bye = None  # from here on it goes to the end: a page that arrives now waits, and opens the link again
        async with self.gate:
            if self.pages or self.clients or self.coming or not self.is_open:  # pages: also the ones still waiting for the DSP
                return
            await self.shut()
            print("usb     off: no page open")

    async def shut(self):
        """Save, and let go of the USB whatever happens."""
        try:
            async with self.turn:
                await self.save_pending(True)
        except Exception as x:
            print("usb     error while saving: %r" % x)
        self.forget()
        await self.dsp.close()

    def forget(self):
        """The link with the DSP ends. What was only playing may be gone when it is back, a solo too."""
        self.is_open, self.unsaved, self.undo, self.preset, self.target, self.seen, self.doubt = False, {}, {}, None, None, {}, False
        self.places, self.fill = {}, None
        self.notes.pop("lis", None)
        self.again(0)

    # Crosstalk cancelling. See esp32/main/hub.c
    def again(self, wait):
        self.xtc, self.xtc_at, self.closed = None, time.time() + wait, False

    def pair_file(self, k, p):
        return os.path.join(PAIRS, "%s%d" % (k, p))

    def keep(self, k, p, b):
        try:
            if b:
                os.makedirs(PAIRS, exist_ok=True)
                with open(self.pair_file(k, p), "wb") as f:
                    f.write(b)
            elif os.path.exists(self.pair_file(k, p)):
                os.remove(self.pair_file(k, p))
            return True
        except OSError:
            return False

    def kept(self, k, p):
        try:
            with open(self.pair_file(k, p), "rb") as f:
                return f.read()
        except OSError:
            return b""

    def tell_xtc(self, to=None, why=None):
        d = {"p": self.preset}
        if self.xtc:
            d.update(on=self.xtc == "on", t=self.pair.t, d=[*self.pair.side, *self.pair.cross])
        if why:
            d["why"] = why
        for send in [to] if to else list(self.apps):
            send(b"\xfa" + json.dumps(d).encode())

    async def reg(self, a):
        r = await self.dsp.request(seal([5, 5, a >> 8, a & 255, 1]))
        return r[4] if r and len(r) > 4 else None

    def hushed(self, at):
        """Kept too, in case the power goes before the sound is back. Whichever preset is in use then."""
        if bool(at) != bool(self.hush):
            self.keep("hush", 0, b"1" if at else b"")
        self.hush = at

    async def loud(self):
        """The sound back. Until the DSP says yes: nobody else knows why it is muted."""
        self.hushed(0 if await self.sure(seal([3, 0x17, 0])) else time.time() + 1)

    async def still(self):
        """The knob or the remote may have changed the preset."""
        p = await self.reg(0xFFD8)
        return p is not None and p & 3 == self.preset

    async def astray(self, f):
        """The preset changed while the flash was being written, and the last write may have gone to the new one. What plays was loaded before that, so
        it has the values that were there: if only the flash has ours, put those back."""
        q, ask = None, self.dsp.request
        for _ in range(3):
            q = await self.reg(0xFFD8) if q is None else q
        if q is None or q & 3 == self.preset:
            return
        n, v = f[0] - 5, f[5:f[0]]
        for _ in range(10):  # it may still be loading
            at = await ask(seal([4, 0x38, f[3], f[4]]))
            there = at and len(at) > 6 and await ask(seal([6, 0x3D, *at[4:7], n]))
            if there and len(there) >= 5 + n:
                if there[5:5 + n] != v:
                    return  # it did not get there
                if (f[3] << 8 | f[4]) < 88:
                    break  # open or closed: the DSP reads these back as 1, whatever they are (seen on the real one)
                plays = await ask(seal([5, 0x14, f[3], f[4], n // 4]))
                if plays and len(plays) >= 4 + n and plays[4:4 + n] != v:
                    good = await self.reg(0xFFD8) == q and await self.sure(seal([*f[:5], *plays[4:4 + n]]))
                    print("usb     a write of crosstalk cancelling went to preset %d, changed meanwhile: %s" % ((q & 3) + 1, "put back" if good else "not put back"))
                    return
            await asyncio.sleep(0.2)
        print("usb     a write of crosstalk cancelling may be in preset %d, changed meanwhile, at %d" % ((q & 3) + 1, f[3] << 8 | f[4]))

    async def put_set(self, on, flag, gates=False):
        count, sent = 0, None
        for f in self.pair.frames(on, flag, gates):
            self.soil(f)
            for _ in range(3):
                # a write to the flash goes to the preset in use, whichever it is. What plays is only asked about every 12 writes, some 40 ms:
                # nobody turns the knob to another preset and back in less
                if (flag & 0x40 or not count % 12) and not await self.still():
                    if sent:
                        await self.astray(sent)
                    return False
                count, sent = count + 1, f if flag & 0x40 else None
                if saved(f, await self.dsp.request(f)):
                    a = (f[3] << 8 | f[4]) - NWORDS
                    if a >= 0 and a % 833 + (f[0] - 5) // 4 > 683:
                        self.rang = time.time()
                    break
            else:
                self.note("lab", f, None, "crosstalk cancelling: not taken")
                if sent:
                    await self.astray(sent)
                return False
        if sent and not await self.still():
            await self.astray(sent)
            return False
        return True

    async def dirac_is(self, on):
        """With Dirac off its channels let everything through, and the crossed ones would play each side in the speakers of the other. So they close."""
        if self.xtc == "on" and self.closed == on and await self.put_set(on, 0xA0, True):
            self.closed = not on

    async def stamp_of(self, p):
        r = await self.dsp.request(seal([5, 5, 0xFF, 0xC8 + 4 * p, 4]))
        return r[4:8] if r and len(r) >= 8 else None

    async def settle(self, on):
        """What plays has it already: now the flash, the stamp, and the other pages."""
        if not await self.put_set(on, 0x40):
            return False
        done = [f for f in self.pair.frames(on, 0x80, True)] + [seal([8, 4, 0xFF, 0xC8 + 4 * self.preset, *os.urandom(4)])]
        good = await self.sure(done[-1])
        for f in done if good else done[:-1]:
            self.wrote(f)
        self.tell(done if good else done[:-1], None)
        return bool(good)

    async def compare(self):
        """Which set does the flash have? None: no answer."""
        same = ["off", "on"]
        for a, *sets in self.pair.runs:
            r = await self.dsp.request(seal([4, 0x38, a >> 8, a & 255]))
            if not r or len(r) < 7:
                return None
            at = int.from_bytes(r[4:7], "big")
            for j in range(0, len(sets[0]), 56):
                n = len(sets[0][j:j + 56])
                r = await self.dsp.request(seal([6, 0x3D, *(at + j).to_bytes(3, "big"), n]))
                if not r or len(r) < 5 + n:
                    return None
                same = [k for k in same if sets[k == "on"][j:j + n] == r[5:5 + n]]
                if not same:
                    return ""
        return same[-1]

    async def look(self):
        """Runs while the USB is in use, and looks when there is a preset that was not looked at."""
        while self.is_open:
            await asyncio.sleep(0.1)
            if self.hush and time.time() >= self.hush and self.xtc is not None and not self.ro():  # what plays was looked at, and is whole
                async with self.turn:
                    if self.hush and self.xtc is not None and self.is_open:
                        await self.loud()
            if self.xtc is not None or self.preset is None or time.time() < self.xtc_at or not self.apps:
                continue
            async with self.turn:
                if self.xtc is None and self.preset is not None and time.time() >= self.xtc_at and self.is_open:
                    await self.look_now()

    async def look_now(self):
        if not await self.still():
            return self.again(0.5)
        p, self.xtc, self.closed = self.preset, "", False
        try:
            self.pair = Pair(self.kept("x", p))
        except (ValueError, IndexError):
            self.pair = None
            return self.tell_xtc()
        was, y = await self.compare(), self.kept("y", p)
        if was == "" and not await self.still():
            return self.again(0.5)
        if was == "":  # the knob may have gone to another preset and back, and part of it was read there
            was = await self.compare()
        if was is not None and len(y) == 5 and not self.ro():
            stamp = await self.stamp_of(p)
            if not stamp:
                return self.again(1)
            if stamp == y[:4]:  # it was cut half way: all of it again
                m = await self.reg(0xFFDB)
                if m == 0:  # given back after this, by look
                    self.hushed(1)
                    await self.sure(seal([3, 0x17, 1]))
                good = m is not None and await self.put_set(bool(y[4]), 0xA0) and await self.settle(bool(y[4]))
                print("usb     a change of crosstalk cancelling cut half way: " + ("finished" if good else "not finished yet"))
                was = ("on" if y[4] else "off") if good else None
            if was is not None:
                self.keep("y", p, b"")
        if was is None:
            return self.again(5)
        self.xtc = was
        d = await self.reg(0xFFE0)
        if d is not None and not self.ro():
            self.closed = not d  # written anyway: nobody knows how the crossed ones were left
            await self.dirac_is(not d)
        self.tell_xtc()

    async def switch(self, d, send):
        """FA 01 preset on, from a page. Muted while the filters change. What plays changes first and the flash after, with the sound back."""
        async with self.turn:
            on = bool(d[3])
            if d[2] != self.preset or not self.xtc:
                return self.tell_xtc(send, "This preset has no crosstalk cancelling ready.")
            if self.ro():
                return self.tell_xtc(send, "This bench only reads.")
            if on == (self.xtc == "on"):
                return self.tell_xtc(send)
            off, m = await self.reg(0xFFE0), await self.reg(0xFFDB)
            if off:
                return self.tell_xtc(send, "Dirac is off.")
            await self.save_pending(False)
            stamp = await self.stamp_of(self.preset)
            if off is None or m is None or not stamp or not await self.still():
                return self.tell_xtc(send, "The DSP did not answer.")
            self.keep("y", self.preset, bytes([*stamp, on]))
            if not m:
                self.hushed(1)
            good = (m or await self.sure(seal([3, 0x17, 1]))) and await self.put_set(on, 0xA0)
            p = await self.reg(0xFFD8)
            if not good or p is None or p & 3 != self.preset:  # back to what the flash has, of the preset it is on now
                print("usb     crosstalk cancelling did not change: " + ("the preset was changed meanwhile" if good else "the DSP did not take a filter"))
                r = await self.sure(seal([4, 0x25, self.preset if p is None else p & 3, LOAD]))
                if not r or r == b"\xff":
                    return self.again(5)
                self.keep("y", self.preset, b"")
                if not m:
                    await self.loud()
                return self.tell_xtc(None, "The DSP did not take the filters. It plays what it had.")
            await asyncio.sleep(max(SETTLE, self.rang + RING - time.time()))
            if not m:
                await self.loud()
            self.xtc, self.closed = "on" if on else "off", False
            self.tell_xtc()
            if await self.settle(on):
                return self.keep("y", self.preset, b"")
            print("usb     crosstalk cancelling plays, but is not all saved yet")
            self.again(5)

    async def keep_pair(self, d, send):
        """FA 02 preset, and a pair, from a program on the local network. Without the pair: forget it."""
        async with self.turn:
            p, b = d[2], d[3:]
            try:
                good = p < 4 and bool(not b or Pair(b))
            except (ValueError, IndexError):
                good = False
            if good:
                self.keep("y", p, b"")
                good = self.keep("x", p, b)
                if p == self.preset:
                    self.again(0)
        send(b"\xfa" + json.dumps({"kept": good, "p": p}).encode())

    # What is still to be saved. A change plays at once and goes to the flash a few seconds later, and the page that made it may be gone by then.
    # So each page tells (note "sav") which writes would save its changes (f) and which would take out its solo or "no EQ" (u). The bridge keeps
    # them by address and forgets each one as soon as it is not true any more: somebody saved that address, the preset changed (the DSP loads the
    # flash again), or the link to the DSP was lost (it may have lost power). They are written when a page arrives, so that what it reads is
    # what plays, and before the USB is closed.
    def pending(self, v, send):
        for d, k, flag in ((self.unsaved, "f", 0xC0), (self.undo, "u", 0xA0)):
            for a in [a for a, (who, _) in d.items() if who is send]:
                del d[a]
            if v.get("p") != self.preset:
                continue
            for x in v.get(k, [])[:2000]:
                f = bytes.fromhex(x)
                if len(f) > 9 and split_frames(f)[0] == [f] and f[1] in (0x13, 0x30) and f[2] == flag and allowed(f):
                    d[f[3:5]] = (send, f)

    # Copies of the presets. Reading one from the DSP takes 146 questions: under a second, or 4 through the helper. So the bridge keeps what it read,
    # puts in it what is saved after that, and answers the next reading itself. A copy only counts while its stamp is the one in the DSP: whoever else changes a preset
    # (the official plugin) writes a new stamp. What is not understood throws the copies away. The ESP32 can do the same: 8.4 kB per preset.
    # They are kept in copies.json for the next time too, only with the real DSP. A preset leaves the file before anything is saved in it, and comes back
    # with the new stamp: if this program dies half way, the next one reads that preset again.
    def from_disk(self):
        if not isinstance(self.dsp, Real):
            return
        try:
            for p, x in json.load(open(COPIES)).items():
                b = {1: bytearray.fromhex(x["values"]), 2: bytearray.fromhex(x["filters"])}
                if int(p) in range(4) and len(b[1]) == 7 + 4 * 1976 and b[2][0] == 5 and len(b[2]) == (b[2][1] << 8 | b[2][2]) and len(x["stamp"]) == 8:
                    self.copies[int(p)] = {"p": int(p), "stamp": bytes.fromhex(x["stamp"]), "at": {1: int(x["at"][0]), 2: int(x["at"][1])}, "b": b}
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
            self.copies = {}

    def to_disk(self):
        if not isinstance(self.dsp, Real):
            return
        c = {p: x for p, x in self.copies.items() if p not in self.dirt and x["stamp"] not in (bytes(4), b"\xff" * 4)}
        k = sorted((p, x["stamp"]) for p, x in c.items())
        if k == self.ondisk:
            return
        try:
            with open(COPIES + ".new", "w") as o:
                json.dump({p: {"stamp": x["stamp"].hex(), "at": [x["at"][1], x["at"][2]], "values": x["b"][1].hex(), "filters": x["b"][2].hex()} for p, x in c.items()}, o)
            os.replace(COPIES + ".new", COPIES)
            self.ondisk = k
        except OSError as x:
            print("        the copies of the presets could not be kept: %s" % x)

    def soil(self, f):
        """Before a write: the copy in the file will not be true any more."""
        if f[1] in (0x13, 0x30) and not f[2] & 0x20 or f[1] == 0x19:
            self.dirt |= {self.preset} if self.preset is not None else {0, 1, 2, 3}
            self.to_disk()

    async def reading(self, f, page):
        """With the turn taken. The answer to an 08 from the copy, or None if it has to come from the DSP."""
        sec = f[2] & 127
        if sec not in (1, 2):
            return None
        if f[2] == 1:
            self.places.pop(page, None)
            t = time.time()
            while await self.stale(page) and time.time() - t < 3:  # again only if something cut it short: a page gives up on us after 8 s
                # The bridge reads it, once for all the pages. Two pages reading by themselves cut each other for ever: the DSP has only one place.
                # Meanwhile the turn is free, for the volume and the mute
                if not self.loader or self.loader.done():
                    self.loader = asyncio.ensure_future(self.load())
                self.turn.release()
                try:
                    await asyncio.shield(self.loader)
                finally:
                    await self.turn.acquire()
            if page not in self.places:
                await self.stale(page)
        at = self.places.get(page)
        if not at:
            return None
        if not f[2] & 128 or sec != at[1]:
            at[1:] = [sec, 0]
        c, _, pos = at
        d = bytes(c["b"][sec][pos:pos + min(f[3], 58)])
        if not d:
            return None
        at[2] += len(d)
        return bytes([len(d) + 5, 8]) + (c["at"][sec] + pos).to_bytes(3, "big") + d

    async def load(self):
        """Reads the preset in use into its copy. Ends early if anything gets in the way."""
        c = None
        for sec in (1, 2):
            n, need = 0, 7 + 4 * 1976 if sec == 1 else 3
            while n < need:
                async with self.turn:
                    if c is None:
                        w = await self.which()
                        if not w:
                            return
                        c = self.fill = {"p": w[0], "stamp": w[1], "page": self, "at": {}, "b": {1: bytearray(), 2: bytearray()}}
                    if self.fill is not c:
                        return
                    f = seal([4, 8, sec | (128 if n else 0), min(58, need - n) if sec == 1 or n else 58])
                    rep = await self.dsp.request(f)
                    if not n:
                        self.note("bridge", f, rep, "one reading for every page")
                    self.learn(f, rep, self)
                    if self.copies.get(c["p"]) is c and await self.which() != (c["p"], c["stamp"]):  # complete, but the knob changed the preset on the way: half of each
                        del self.copies[c["p"]]
                        self.to_disk()
                        return
                n = len(c["b"][sec])
                if sec == 2 and n > 2:
                    need = min(3000, c["b"][2][1] << 8 | c["b"][2][2])

    async def which(self):
        """The preset in use and its stamp."""
        a, b = [await self.dsp.request(seal([5, 5, 0xFF, x, n])) for x, n in ((0xD8, 1), (0xC8, 16))]
        if a and len(a) > 4 and b and len(b) >= 20:
            return a[4] & 3, b[4 + 4 * (a[4] & 3):8 + 4 * (a[4] & 3)]

    async def stale(self, page):
        """With the turn taken. False if there is a good copy of the preset in use, and then the page starts reading it."""
        w = await self.which()
        c = self.copies.get(w[0]) if w else None
        if not c or c["stamp"] != w[1]:
            if w:
                self.copies.pop(w[0], None)
            return True
        self.places[page] = [c, 1, 0]
        return False

    def learn(self, f, rep, page):
        """An answer of the DSP to an 08: one more piece of the copy being made."""
        c, sec = self.fill, f[2] & 127
        if not c:
            return
        if c["page"] is not page or sec not in (1, 2) or not rep or len(rep) < 6 or len(rep) > 63 or rep[1] != 8:
            self.fill = None
            return
        a, b = int.from_bytes(rep[2:5], "big"), c["b"][sec]
        if not f[2] & 128:
            b.clear()
            c["at"][sec] = a
        if a != c["at"].get(sec, -1) + len(b):
            self.fill = None
            return
        b += rep[5:]
        if sec == 2 and len(b) > 2 and len(b) >= (b[1] << 8 | b[2]):
            if len(c["b"][1]) == 7 + 4 * 1976 and b[0] == 5 and len(b) == (b[1] << 8 | b[2]):
                self.copies[c["p"]] = c
                self.dirt.discard(c["p"])
                self.to_disk()
            self.fill = None

    def follow(self, f):
        """A write got to the DSP: the copy of that preset takes it too, if it goes to the flash."""
        c = f[1]
        if c == 4 and f[2] == 0xFF and 0xC8 <= f[3] <= 0xD7:
            x = self.copies.get((f[3] - 0xC8) // 4)
            if x and f[0] == 8 and f[3] % 4 == 0:
                x["stamp"] = bytes(f[4:8])
                self.dirt.discard((f[3] - 0xC8) // 4)
            elif x:
                self.copies.pop((f[3] - 0xC8) // 4)
        elif c in (0x13, 0x30, 0x19):
            if c != 0x19 and f[2] & 0x20:
                return  # only plays
            self.fill = None
            x, a = self.copies.get(self.preset), f[3] << 8 | f[4]
            if self.preset is None:
                self.copies = {}
            elif x and c == 0x19:
                b = x["b"][2]
                for i in range(3, len(b) - 2, 3):
                    if b[i + 1] << 8 | b[i + 2] == a:
                        b[i] = b[i] & 127 | f[2] & 128
                        return
                del self.copies[self.preset]
            elif x:
                v = f[7:-1] if c == 0x30 else f[5:-1]
                if a >= NWORDS:
                    pass  # a filter of Dirac: not in the copy
                elif a + len(v) // 4 > 1976 or len(v) % 4:
                    del self.copies[self.preset]
                else:
                    x["b"][1][7 + 4 * a:7 + 4 * a + len(v)] = v
        elif c in (0x02, 0x03, 0x06, 0x07, 0x09, 0x12, 0x3F) and not (c == 0x3F and f[0] == 3):
            self.copies, self.fill = {}, None
        elif c == 0x25:
            self.fill = None

    def wrote(self, f):
        """A write got to the DSP."""
        self.follow(f)
        self.to_disk()
        if f[1] in (0x13, 0x30):
            n = (f[0] - 5) // 4 if f[1] == 0x13 else 1
            for k in range(n):
                a = ((f[3] << 8 | f[4]) + k).to_bytes(2, "big")
                if not f[2] & 0x20:
                    self.unsaved.pop(a, None)
                if not f[2] & 0x40 and a in self.undo and self.undo[a][1][5:] == f[5:]:
                    del self.undo[a]
        elif f[1] in (0x25, 0x12, 0x07, 0x03, 0x02):
            self.unsaved, self.undo, self.doubt = {}, {}, False
            self.preset = f[2] & 3 if f[1] == 0x25 else self.preset
            self.again(0)

    async def sure(self, f):
        """One of our own frames, with the turn taken. Tries three times."""
        self.soil(f)
        for _ in range(3):
            rep = await self.dsp.request(f)
            if is_write(f):
                self.note("lab", f, rep, "was left to save")
            if saved(f, rep):
                return rep
        return None

    async def save_pending(self, end):
        """With the turn taken. end: nobody is left, so also take out a solo or a "no EQ", not to leave the car with one speaker playing."""
        fs, us = [f for _, f in self.unsaved.values()], [f for _, f in self.undo.values()] if end else []
        if not fs and not us:
            return
        if self.ro():
            return print("usb     %d changes not saved: this is read only" % len(fs))
        now = await self.sure(seal([5, 5, 0xFF, 0xD8, 1]))
        if not now or len(now) < 5 or now[4] & 3 != self.preset:
            self.unsaved, self.undo = {}, {}
            return print("usb     %d unsaved changes lost: %s" % (len(fs), "the preset is another one now" if now else "the DSP does not answer"))
        done, missed = [], False
        if self.doubt:  # a change without an answer: it may have never got to what plays, so it is not only saved
            fs = [seal([*f[:2], 0x80, *f[3:-1]]) for f in fs]
        self.doubt = False
        # what makes an output play goes last, and only if the rest got there. The same in esp32/main/hub.c
        for f in sorted(us + fs, key=opens) + ([seal([8, 4, 0xFF, 0xC8 + 4 * self.preset, *os.urandom(4)])] if fs else []):
            if missed and opens(f):
                continue
            if not await self.sure(f):
                missed = True
                print("usb     the DSP did not accept %s" % describe(f))
                continue
            self.wrote(f)
            done.append(f)
        for k in range(0, len(done), 40):
            self.tell(done[k:k + 40], None)

    def ro(self):
        return isinstance(self.dsp, Real) and not self.write

    def lost(self):
        """The DSP went away. The pages are told, and wait for it."""
        self.forget()
        self.dsp.stop()
        for p in list(self.pages):
            p.again()

    def note(self, who, f, rep, extra=""):
        poll = f and f[1] == 0x14 or f and f[1] == 5 and f[2] == 0xFF
        if poll and (f[1] == 0x14 or self.seen.get(f) == rep) and rep is not None:
            return  # the pages ask these several times a second: only what changed is worth keeping
        if poll:
            self.seen[f] = rep
        self.log.write(json.dumps({"t": round(time.time(), 3), "who": who, "tx": f.hex() if f else "", "rx": rep.hex() if rep is not None else None, "note": extra}) + "\n")
        self.log.flush()
        if f and f[1] == 0x14 or f and f[1] == 0x08 and f[2] & 128 or f and f[1] == 0x05 and f[2:4] == b"\xff\xd8" and who in ("app", "online") or f and f[1] == 5 and f[2:4] == b"\xff\xda" and self.quiet:
            return
        self.quiet = bool(f and f[1] == 5 and f[2:4] == b"\xff\xda")
        r = "no answer" if rep is None else rep.hex() if len(rep) < 14 else rep[:13].hex() + "..."
        print("%-7s %-62s %s%s" % (who, describe(f)[:62] if f else "", "-> " + r, "  " + extra if extra else ""))

    def unsolicited(self, x):
        self.note("dsp", None, x, "not asked")
        for send in list(self.clients):
            send(x)

    async def one(self, who, f, page=None):
        """One frame, with the turn already taken. Returns what the DSP said, and the frame if it was a write that got there."""
        extra = ""
        if harmful(f):
            self.note(who, f, None, "STOPPED: it could damage the DSP")
            return None, None
        if self.ro() and is_write(f):
            self.note(who, f, None, "STOPPED: read only, run with --write")
            return b"\x01", None
        if who != "plugin":
            if not allowed(f):
                self.note(who, f, None, "STOPPED: the app does not use this command")
                return None, None
            if isinstance(self.dsp, Real) and is_write(f):
                if f[1] == 0x42 and f[2] < self.loudest():
                    f, extra = seal([*f[:2], self.loudest(), *f[3:-1]]), "volume limited to %g dB" % self.limit()
            if f[1] == 0x42 and f[2] == 0xFF and f[0] > 3:  # only the subwoofer: the volume stays what it is now, not what the page thinks it is
                v = await self.volume()
                if v is None:
                    return None, None
                f = seal([*f[:2], v, *f[3:-1]])
            if f[1] == 0x08 and f[2] == 1:  # someone is about to read the preset from the flash: let it hold what plays
                await self.save_pending(False)
        if f[1] == 0x25 and who != "plugin" and f[3] == 0:  # a page from before 29 December 2026: it changed the number and not the sound
            f = seal([4, 0x25, f[2], LOAD])
        if f[1] == 0x25 and (self.unsaved or self.undo):  # the DSP is about to load another preset: save what any page changed in this one
            await self.save_pending(False)
        rep = await self.reading(f, page) if f[1] == 0x08 and who != "plugin" else None
        if rep is not None:
            if f[2] == 1:
                self.shaky.discard(page)
                self.note(who, f, rep, "from the copy kept here")
            return rep, None
        if f[1] == 0x08 and f[2] == 1:
            self.shaky.discard(page)
        if page in self.shaky and opens(f):
            self.note(who, f, None, "STOPPED: a write before it did not get there")
            return None, None
        if who == "plugin" and is_write(f) and f[1] in (0x13, 0x30, 0x19):
            self.copies, self.fill = {}, None
        if f[1] == 0x3F and f[2] > 1 and who != "plugin":  # the other way
            x = await self.reg(0xFFE0)
            if x is None:
                return None, None
            f = seal([3, 0x3F, not x])
        if f[1] == 0x3F and f[2]:
            await self.dirac_is(False)
        if f[1] == 0x17:
            self.hushed(0)  # somebody decided
        self.soil(f)
        rep = await self.dsp.request(f)
        if f[1] == 0x25 and f[3] == LOAD and rep == b"\xff":  # it could not load it. Once more, and if not, nobody knows what plays
            self.note(who, f, rep, "it did not load, trying again")
            rep = await self.dsp.request(f)
            rep = None if rep == b"\xff" else rep
        if f[1] == 0x08:
            self.learn(f, rep, page)
        if rep is None:
            extra = (extra + " UNKNOWN ANSWER").strip() if isinstance(self.dsp, Fake) else (extra + " no answer in time").strip()
        self.note(who, f, rep, extra)
        if f[1] == 5 and f[2:4] == b"\xff\xd8" and rep and len(rep) > 4 and rep[4] & 3 != self.preset:
            if self.preset is not None:  # changed at the knob or the remote: the DSP has loaded the flash of the new one
                self.unsaved, self.undo = {}, {}
            self.preset = rep[4] & 3
            self.again(0)
        if f[1] == 5 and f[2:4] == b"\xff\xe0" and rep and len(rep) > 4 and not self.ro():
            await self.dirac_is(not rep[4])  # the remote can change it too
        if not is_write(f):
            return rep, None
        if rep is None or f[1] in (0x13, 0x30, 0x19, 0x04) and rep != b"\1":  # not known what the flash holds now
            self.copies, self.fill = {}, None
            self.to_disk()
            if who != "plugin" and self.bound(f):
                self.shaky.add(page)
        if rep is None:  # nobody knows if it got there: everyone reads the preset again (07 02 is what ends a synchronize of the plugin)
            self.doubt = True
            return None, seal([3, 7, 2])
        if not saved(f, rep):
            self.doubt = True  # nothing was written, nor plays: what was waiting to be saved goes on waiting
            return rep, None
        self.wrote(f)
        if f[1] == 0x3F and not f[2]:
            await self.dirac_is(True)
        if f[1] == 0x13 and not f[2] & 0x20:  # other filters, or other inputs for the crossed channels: is it still one of the two sets?
            a, n = f[3] << 8 | f[4], (f[0] - 5) // 4
            if a + n > NWORDS or self.xtc and self.pair.touches(a, n):
                self.again(1.5)
        return rep, f

    def tell(self, fs, send):
        """Every other open page gets a copy of what was written, marked with FE in front, so it can follow without reading the preset again."""
        if self.echo and fs:
            for other in list(self.apps):
                if other is not send:
                    other(b"\xfe" + b"".join(fs))

    async def handle(self, who, f, send):
        async with self.turn:
            rep, w = await self.one(who, f, send)
        if rep is not None:
            send(rep)
        self.tell([w] if w else [], send)

    async def batch(self, who, d, send):
        """FC, 2 bytes with a number chosen by the page, the preset its writes are for (FF: any), frames. Runs them in a row and answers once: FC,
        the same number, and for each frame the size of the reply (0: none) and the reply. Over a slow network this costs one trip instead of one
        per frame. If the DSP is on another preset (the knob, the remote), the writes to the preset are not made and the reply is one byte, FE.
        It always answers: if the DSP misses three in a row, the rest is not tried."""
        fs, bad, rest = split_frames(d[4:])
        if bad or rest or len(d) < 4:
            self.note(who, None, bad + rest, "BAD PARCEL")
        out, done, miss, here = d[:3], [], 0, True
        async with self.turn:
            if len(d) > 3 and d[3] < 4 and any(self.bound(f) for f in fs):
                here = await self.on(who, d[3])
            for f in fs:
                if not here and self.bound(f):
                    self.note(who, f, None, "STOPPED: " + ("the DSP does not say which preset it is on" if here is None else "it was for preset %d" % (d[3] + 1)))
                    out += b"\0" if here is None else b"\1\xfe"
                    if here is None:  # as a write with no answer: it is not playing, and a save has to put it there too
                        self.doubt = True
                        self.shaky.add(send)
                    continue
                was = self.preset
                rep, w = (None, None) if miss > 2 else await self.one(who, f, send)
                miss = miss + 1 if rep is None else 0
                out += bytes([len(rep)]) + rep if rep else b"\0"
                if w:
                    done.append(w)
                if d[3] < 4 and f[1] == 8 and f[2] == 1:  # others had their turn while this one waited for the reading
                    here = here and await self.on(who, was)
        send(out)
        for k in range(0, len(done), 40):
            self.tell(done[k:k + 40], send)

    async def on(self, who, p):
        """With the turn taken: is the DSP on preset p? None if it does not answer: nobody knows, and then nothing is written."""
        rep, _ = await self.one(who, seal([5, 5, 0xFF, 0xD8, 1]))
        return self.preset == p if rep and len(rep) > 4 else None

    @staticmethod
    def bound(f):
        """Does this write belong to one preset?"""
        return f[1] in (0x13, 0x30, 0x19) or f[1] == 4 and 0xC8 <= f[3] <= 0xD7

    # Volume: a page says from where to where (F8, from, to). If the volume is not where the page thinks, the knob has moved it meanwhile and the
    # page is told instead (F8, 0, volume). Down goes at once; up goes in steps, here and not in the page, so that a slow or lost link
    # cannot make a jump. Touching the knob on the way stops it.
    async def volume(self):
        v = await self.dsp.request(seal([5, 5, 0xFF, 0xDA, 1]))
        return v[4] if v and len(v) > 4 else None

    def limit(self):
        """The loudest volume let through to the real DSP: the one set in the app (Setup, Limits), which every page shares, or -10 dB while nobody
        said. --cap can only make it lower."""
        try:
            x = json.loads(self.notes["set"][1:].decode())["v"]["cap"]
            x = x if type(x) in (int, float) and -40 <= x <= 0 else -10
        except (KeyError, ValueError, TypeError):
            x = -10
        return x if self.cap is None else min(x, self.cap)

    def loudest(self):
        """The same as the DSP counts it, half dB down from the maximum. A limit between two steps is the lower one."""
        return math.ceil(-2 * self.limit())

    async def set_volume(self, who, d, send):
        a, b = d[1], d[2]
        async with self.turn:
            v = await self.volume()
            t = v if self.target is None else self.target
            if v is None or self.ro() or not min(v, t) - 2 <= a <= max(v, t) + 2:
                return send(bytes([0xF8, 0, 255 if v is None else v]))
            if isinstance(self.dsp, Real):
                b = max(b, self.loudest())
            self.target, self.last = None, v
            if b >= v:
                await self.one(who, seal([3, 0x42, b]))
                self.last = b
            else:
                self.target = b
                if not self.ramp or self.ramp.done():
                    self.ramp = asyncio.ensure_future(self.up())
        send(bytes([0xF8, 1, b]))

    async def up(self):
        while True:
            async with self.turn:
                v = await self.volume() if self.is_open else None
                if self.target is None:
                    return
                if v is None or v != self.last:
                    self.target = None
                    for send in list(self.apps) if v is not None else []:
                        send(bytes([0xF8, 0, v]))
                    return
                # 6 dB below -40 dB, 3 dB below -25 dB, 1.5 dB where it is loud. The same in esp32/main/hub.c and src/link.js
                self.last = max(v - (12 if v > 80 else 6 if v > 50 else 3), self.target)
                await self.one("app", seal([3, 0x42, self.last]))
                if self.last == self.target:
                    self.target = None
                    return
            await asyncio.sleep(0.05)

    def settings(self, who, d, send):
        """FB. Works with the DSP away too."""
        try:
            x = json.loads(d[1:3000].decode()).get("dirac")
        except (ValueError, AttributeError, RecursionError):
            x = None
        if x is not None:  # from any page: the ones on the internet had to know the password
            return self.dirac.want(bool(x), send)
        if who == "app":  # Setup, Online access. Never from a page that came through the server
            return self.tunnel.settings(d[1:], send)
        try:  # the numbers of the page that measures the link
            x = json.loads(d[1:3000].decode())["res"]
        except (ValueError, KeyError, TypeError, RecursionError):
            return
        with open(os.path.join(HERE, "measurements.jsonl"), "a") as f:
            f.write(json.dumps({"when": time.strftime("%Y-%m-%d %H:%M:%S"), "measured": x}) + "\n")
        print("online  measurements: " + json.dumps(x)[:300])

    async def message(self, who, d, send):
        """From a page. The first byte says what it is; anything under F0 is the size of a bare frame."""
        c = d[0] if d else 0
        if c == 0xFC:
            await self.batch(who, d, send)
        elif c == 0xF8 and len(d) == 3:
            await self.set_volume(who, d, send)
        elif c == 0xFA and len(d) > 2:
            if d[1] == 1 and len(d) == 4:
                await self.switch(d, send)
            elif d[1] == 2 and who == "app":
                await self.keep_pair(d, send)
        elif c == 0xFD:  # a note from one page to the others: keep the last of each kind and pass it on, never to the DSP
            try:
                m = json.loads(d[1:].decode())
                k = str(m["k"])[:20]
                if k == "sav":
                    return self.pending(m["v"], send)
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                return
            if k in self.notes or len(self.notes) < 40:
                self.notes[k] = d
            for other in list(self.apps):  # the sender too: every page then sees the notes in the same order and ends up the same
                other(d)
        elif c < 0xF0:
            fs, bad, rest = split_frames(d)
            if bad or rest:
                self.note(who, None, bad + rest, "BAD FRAME")
            for f in fs:
                await self.handle(who, f, send)

    async def flush(self):
        async with self.turn:
            await self.save_pending(False)

    async def plugin(self, r, w):
        print("plugin  connected")
        try:
            await self.need()
        except OSError as x:
            print("usb     " + str(x))
            return w.close()
        send = lambda x: None if w.is_closing() else w.write(x)
        self.clients.add(send)
        rest, first = b"", True
        try:
            while True:
                d = await r.read(4096)
                if not d:
                    break
                if first and d[0] > 64:  # a letter: a web page is trying to get here through the browser. No frame starts like this, it would be too long
                    print("plugin  this is not the plugin: refused")
                    break
                first = False
                fs, bad, rest = split_frames(rest + d)
                if bad:
                    self.note("plugin", None, bad, "bytes not understood")
                for f in fs:
                    await self.handle("plugin", f, send)
        except ConnectionError:
            pass
        finally:  # whatever happened: a client left here would keep the USB
            self.clients.discard(send)
            w.close()
            print("plugin  disconnected")
            self.left()

    async def web(self, r, w):
        try:
            head = (await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 10)).decode("latin1")
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
            return w.close()
        path = (head.split("\r\n")[0].split(" ") + [""])[1]
        h = {k.strip().lower(): v.strip() for k, _, v in (x.partition(":") for x in head.split("\r\n")[1:])}
        if not our_name(h.get("host", "")):
            w.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return w.close()
        if path == "/ws" and "sec-websocket-key" in h:
            if h.get("origin", "").split("//")[-1] != h.get("host"):
                w.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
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
            print("dirac   measurements: " + (os.path.basename(x[0]) if x else "no project for this session"))
            try:
                await w.drain()
            except ConnectionError:
                pass
            return w.close()
        page = os.environ.get("DSP_LAB_PAGE") or os.path.join(HERE, "index.html")  # the tests serve tests/test.html
        body, st = (open(page, "rb").read(), "200 OK") if path.split("?")[0] == "/" and os.path.exists(page) else (b"Nothing here.", "404 Not Found")
        w.write(("HTTP/1.1 %s\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: %d\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n" % (st, len(body))).encode() + body)
        try:
            await w.drain()
        except ConnectionError:
            pass
        w.close()

    async def socket(self, r, w):
        print("app     connected")

        def raw(op, x):
            if not w.is_closing():
                w.write(bytes([128 | op]) + (bytes([len(x)]) if len(x) < 126 else bytes([126]) + struct.pack(">H", len(x))) + x)
        send = lambda x: raw(2, x)
        self.locals.add(send)
        send(self.tunnel.status())
        page, seen = Page(self, "app", send), [time.time()]

        async def alive():
            """A phone that walks away never says goodbye: ask every 5 seconds, and drop who does not answer for 15."""
            while not w.is_closing():
                await asyncio.sleep(5)
                if time.time() - seen[0] > 15:
                    print("app     stopped answering")
                    return w.transport.abort()
                raw(9, b"")
        ping = asyncio.ensure_future(alive())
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
                if op == 2 and d:
                    page.put(d)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            ping.cancel()
            self.locals.discard(send)
            page.gone()
            w.close()
            print("app     disconnected")


# ---------- Online access: pages that come through the server on the internet (server/worker.js) ----------
def our_name(host):
    """A site can give its own name to the address of this computer, and then a browser takes the two for the same. So only what no site can be:
    an address, a name without dots, or one of the local network. The same in esp32/main/net.c"""
    s = host.lower() if host.startswith("[") else host.lower().split(":")[0]
    return s.startswith("[") or not s.strip("0123456789.") or "." not in s or s.endswith((".local", ".lan", ".home", ".home.arpa", ".internal"))


class Tunnel:
    """Goes out to the server and stays there, so there is no port to open. Binary messages start with 2 bytes, the number of the page.
    What the server is told is a key made from the password, never the password. The ESP32 has to do the same."""

    def __init__(self, hub):
        self.hub, self.on, self.host, self.key, self.next = hub, False, "", None, None  # next: a new key the server does not have yet
        self.state, self.task, self.w, self.pages, self.polite = "off", None, None, {}, False
        self.old = None  # the address and key used until now, while moving to another address of the same server
        try:
            d = json.load(open(TUNNEL))
            self.on, self.host, self.key, self.next = bool(d["on"]), str(d["host"]), d.get("key"), d.get("next")
            self.old = d.get("old")
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def save(self):
        with open(os.open(TUNNEL, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump({"on": self.on, "host": self.host, "key": self.key, "next": self.next, "old": self.old}, f)

    def status(self, err=None):
        d = {"on": self.on, "host": self.host, "set": bool(self.key or self.next), "st": self.state, "n": len(self.pages)}
        return b"\xfb" + json.dumps(dict(d, err=err) if err else d).encode()

    def tell(self, state=None):
        if state and state != self.state:
            print("online  " + {"off": "off", "wait": "connecting to " + self.host, "on": "connected to " + self.host, "key": "the server does not accept the password",
                                "many": "too many wrong passwords, trying again in 15 minutes", "other": "another bridge with the same password took the place", "none": "the server does not answer"}[state])
        self.state = state or self.state
        for send in list(self.hub.locals):
            send(self.status())

    @staticmethod
    def here(host):
        return host.rsplit(":", 1)[0] in ("localhost", "127.0.0.1")

    @staticmethod
    def made(pw, host):
        return hashlib.pbkdf2_hmac("sha256", pw.encode(), b"c-dsp " + host.encode(), 50000).hex()

    def knows(self, pw):
        return bool(pw.strip()) and self.made(unicodedata.normalize("NFC", pw.strip()), self.host) in (self.key, self.next)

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
            # another address or password needs the one in use, once the server has taken it. Forgotten: delete tunnel.json
            if self.key and (pw or host != self.host) and not self.knows(str(v.get("old", ""))):
                return send(self.status("old"))
            if host != self.host:
                if self.key:
                    self.old = [self.host, self.key]
                self.host, self.key, self.next = host, None, None  # a key only works with the address it was made for
            if pw:
                k = self.made(pw, host)
                self.next = k if k != self.key else None
        self.on = on
        self.save()
        self.start()

    def start(self):
        self.polite = False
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
                except Exception as x:  # whatever it was: it tries again, and does not end here without a word
                    st = "lost" if self.state == "on" else "none"
                    if self.state != "none":
                        print("online  %s %s" % (type(x).__name__, x))
                if st != "key":
                    break
            if st == "key" and self.old and self.next:
                # Another address of the same server, which still has the key made for the old one. Tell it the new key there, and come back
                try:
                    st = await self.connect(self.old[1], self.old[0])
                except Exception:
                    st = "key"
                if st == "moved":
                    self.old = None
                    self.save()
                    print("online  new address accepted: " + self.host)
                    continue
            self.empty()
            wait = 1 if time.time() - t > 30 else min(30, wait * 2)
            self.tell(st if st in ("key", "many", "none", "other") else "wait")
            self.polite = st == "other"  # the newest bridge keeps the place. This one only comes back when there is none
            await asyncio.sleep({"key": 300, "many": 300, "other": 30}.get(st, wait))

    async def connect(self, key, old=None):
        host = old or self.host
        here, (name, _, port) = self.here(host), host.partition(":")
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
                     "User-Agent: c-dsp\r\nAuthorization: Bearer %s\r\n%s\r\n" % (host, nonce, key, "X-Polite: 1\r\n" if self.polite else "")).encode())
            code = int((await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 10)).split(b" ", 2)[1])
            if code != 101:
                return {403: "key", 409: "other", 429: "many"}.get(code, "none")
            self.w = w
            if old:
                self.out(1, json.dumps({"key": self.next}).encode())
            elif key == self.key and self.next:
                self.out(1, json.dumps({"key": self.next}).encode())
            elif key == self.next:
                self.key, self.next = key, None
                self.save()
            if not old:
                self.old = None
                self.save()
                self.tell("on")
            seen = [time.time()]

            async def alive():
                while True:
                    self.out(1, b"ping")
                    await asyncio.sleep(8)
                    if time.time() - seen[0] > 20:
                        print("online  the server stopped answering")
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
                    return "other" if d[:2] == b"\x0f\xa0" else "lost"  # 4000
                if op == 9:
                    self.out(10, d)
                if op > 2:
                    continue
                kind, buf = op or kind, buf + d if not op else d
                if not a & 128:
                    continue
                if kind == 1 and buf != b"pong":
                    m = json.loads(buf.decode())
                    if old:
                        if m.get("key") != "ok":
                            continue
                        self.key, self.next = self.next, None
                        return "moved"
                    self.told(m)
                elif kind == 2 and len(buf) > 2 and int.from_bytes(buf[:2], "big") in self.pages:
                    self.pages[int.from_bytes(buf[:2], "big")].put(buf[2:])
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
            print("online  new password accepted")
        if "pages" in m:
            now = {int(x) for x in m["pages"]}
            for n in set(self.pages) - now:
                self.gone(n)
            for n in now - set(self.pages):
                print("online  page %d opened" % n)
                self.come(n)
            self.tell()

    def come(self, n):
        self.pages[n] = Page(self.hub, "online", lambda x: self.out(2, struct.pack(">H", n) + x))

    def gone(self, n):
        self.pages.pop(n).gone()

    def empty(self):
        for n in list(self.pages):
            self.gone(n)


# ---------- Compare what the plugin and the app sent ----------
def compare(path):
    path = path or (sorted(glob.glob(os.path.join(LOGS, "*.jsonl"))) or [None])[-1]
    if not path:
        return print("There are no sessions in logs/ yet.")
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
    print("Session %s\nValues sent: plugin %d, app %d, both %d." % (os.path.basename(path), len(P), len(A), len(both)))
    if not both:
        return print("One of the two is missing: send everything from the app (Send and go live) and do Synchronize Config in the plugin, in the same session.")
    print("Same byte by byte: %d. Same after rounding: %d. Different: %d." % (len(same), len(near), len(bad)))
    def val(b):
        i = struct.unpack("<i", b)[0]
        return str(i) if abs(i) < 1000000 else "%.6g" % fl(b)
    def name(a):
        k = max((x for x in NAMES if x <= a), default=0)
        return NAMES.get(k, "?") + (" [%d]" % (a - k) if a != k else "")
    for a in bad[:200]:
        print("  %4d %-34s plugin %-12s app %s" % (a, name(a), val(P[a]), val(A[a])))
    for a in sorted(set(A) - set(P))[:20]:
        print("  %4d %-34s only the app" % (a, name(a)))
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


class Nobody:
    """Takes the place of the pages while a backup is made."""

    def lost(self):
        sys.exit("Stopped: the DSP went away.")

    def unsolicited(self, x):
        pass


async def backup(o):
    """The four presets as the DSP holds them, in one file. Never writes a value: the only thing it sends that is not a question is the change of preset."""
    dsp = the_dsp(o)
    dsp.find()
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", dsp.port))
    except OSError:
        sys.exit("Something is using the DSP already. Stop dsp_lab.py (Ctrl+C), close the official plugin, and run again.")
    finally:
        s.close()

    async def ask(*b):
        for _ in range(3):
            x = await dsp.request(seal([len(b) + 1, *b]))
            if x and x[0] == len(x) and len(x) > 4:
                return x
        raise OSError("The DSP did not answer %s." % bytes(b).hex())

    async def slot():
        return (await ask(5, 0xFF, 0xD8, 4))[4] & 3

    async def section(n):
        b, at = b"", None
        need = 7 + 4 * 1976 if n == 1 else 3
        while len(b) < need:
            x = await ask(8, n | (128 if b else 0), min(58, need - len(b)) if n == 1 or b else 3)
            a = int.from_bytes(x[2:5], "big")
            if at not in (None, a):
                raise OSError("The reading lost its place.")
            b += x[5:]
            at = a + len(x) - 5
            if n == 2 and need == 3:
                need = b[1] << 8 | b[2]
                if b[0] != 5 or not 3 <= need <= 3000:
                    raise OSError("The list of filters makes no sense.")
        return b

    async def go(p):
        x = await dsp.request(seal([4, 0x25, p, LOAD]))
        for _ in range(20):
            await asyncio.sleep(0.5)
            try:
                if await slot() == p:
                    return await asyncio.sleep(1)
            except OSError:
                pass
        raise OSError("The DSP did not change to preset %d (answer %s)." % (p + 1, x.hex() if x else "none"))

    try:
        await dsp.open(Nobody())
        first = await slot()
        out = {"when": time.strftime("%Y-%m-%d %H:%M:%S"), "in_use": first + 1, "stamps": (await ask(5, 0xFF, 0xC8, 16))[4:].hex(), "presets": {}}
        try:
            for p in [first] + [x for x in range(4) if x != first]:
                if p != first:
                    await go(p)
                for _ in range(3):
                    a, b = [(await section(1), await section(2)) for _ in range(2)]
                    if a == b:
                        break
                else:
                    raise OSError("Preset %d read differently each time." % (p + 1))
                name = b"".join([(await ask(5, 0xF0 | p << 1, k, 59))[4:63] for k in (0, 59)])
                out["presets"][p + 1] = {"values": a[0].hex(), "filters": a[1].hex(), "dirac": name.hex()}
                print("Preset %d   read twice, the same both times" % (p + 1))
        finally:
            if await slot() != first:
                await go(first)
        print("Back on preset %d" % (first + 1))
        os.makedirs(os.path.join(HERE, "backup"), exist_ok=True)
        path = os.path.join(HERE, "backup", time.strftime("presets_%Y-%m-%d_%H%M%S.json"))
        json.dump(out, open(path, "w"), indent=1)
        print("Saved in   " + path)
    except OSError as e:
        print("Stopped: %s Nothing was saved." % e)
    finally:
        if getattr(dsp, "w", None):
            await dsp.close()
        dsp.stop()


async def main(o):
    real = o.mode == "real"
    if o.reset and os.path.exists(STATE):
        os.remove(STATE)
    projects = Projects(o.dirac)
    dsp = the_dsp(o) if real else Fake(projects)
    dsp.no08, dsp.lag = o.no08, o.lag / 1000
    hub = Hub(dsp, o.write, o.cap)
    hub.echo = not o.no_echo
    try:
        web = await asyncio.start_server(hub.web, "0.0.0.0" if o.lan else "127.0.0.1", o.port)
    except OSError:
        sys.exit("Port %d is in use. Try --port 8081." % o.port)
    if real:
        dsp.find()
    hub.idle, hub.projects = o.idle, projects
    hub.tunnel.start()
    ip, tcp = lan_ip(), None
    host = (ip if real and o.lan else None if real else "127.0.0.1")  # what the plugin sends is not limited: with the real DSP, only if asked to open to the network
    if host:
        try:
            tcp = await asyncio.start_server(hub.plugin, host, o.tcp)
        except OSError:
            if not real:
                sys.exit("Port 5333 is in use. Close the official plugin, wait 5 seconds and run again.")
    url = "http://localhost:%d" % o.port
    print("\n%s\n  App:     %s" % (dsp.title + (", with writing" if real and o.write else ", read only for the app" if real else ""), url)
          + ("\n  On a phone or in the car: http://%s:%d" % (ip, o.port) if o.lan and ip else "\n  On a phone or in the car: only with --lan (now only this computer opens the app)" if not o.lan else "\n  No network: connect this computer to the Wi-Fi or the hotspot"))
    print("  Plugin:  " + ("type %s in the IP field and connect" % ip if real and tcp else "press Connect, without touching the IP field" if tcp else "only with --lan" if real and not o.lan else "not available, this computer is not on any network"))
    print("  USB:     on with the first page, off %g s after the last one" % o.idle)
    print("  Online:  " + ("https://" + hub.tunnel.host if hub.tunnel.on else "off (in the app: Setup, Online access)"))
    print("  Log:     %s\n" % hub.path)
    if not o.no_browser:
        webbrowser.open(url)
    # Asked to end (Ctrl+C, the terminal closed, kill): only this stops, not what reads the DSP, because there may be something to save. Asked again, all stops
    stop, loop = asyncio.Event(), asyncio.get_running_loop()
    ends = [getattr(signal, s) for s in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, s)]

    def enough():
        stop.set()
        for s in ends:
            loop.remove_signal_handler(s)
    try:
        for s in ends:
            loop.add_signal_handler(s, enough)
    except NotImplementedError:  # Windows
        pass
    try:
        await stop.wait()
        print("\nStopped.")
    finally:
        web.close()
        dsp.quit = True
        if hub.dirac.job and not hub.dirac.job.done():
            hub.dirac.asked = True
            await asyncio.wait([hub.dirac.job], timeout=20)
        if hub.tunnel.task:
            hub.tunnel.task.cancel()
        for p in list(hub.pages):
            p.out()
        if hub.gate:
            async with hub.gate:  # if it was closing already, let it finish
                if hub.is_open:
                    await hub.shut()
        dsp.stop()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", nargs="?", default="fake", choices=["fake", "real", "backup", "compare"])
    ap.add_argument("session", nargs="?", help="compare: which file of logs/ to use")
    ap.add_argument("--write", action="store_true", help="real: let the app write to the DSP")
    ap.add_argument("--cap", type=float, default=None, help="real: a volume limit of the bridge, in dB, on top of the one set in the app")
    ap.add_argument("--lan", action="store_true", help="let other devices on the same network open the app")
    ap.add_argument("--reset", action="store_true", help="fake: back to the factory state")
    ap.add_argument("--idle", type=float, default=10, help="seconds without pages until the USB is let go")
    ap.add_argument("--dirac", default="~/Dirac/projects", help="folder of the Dirac Live projects, for the measurements (read only)")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--helper", nargs="?", const="auto", help="real: go through the MiniDsp helper of the official plugin (slower), and where it is if not in Applications")
    ap.add_argument("--tcp", type=int, default=PORT, help=argparse.SUPPRESS)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--lag", type=float, default=0, help="fake: milliseconds the DSP takes to answer each frame")
    ap.add_argument("--no08", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--no-echo", action="store_true", help=argparse.SUPPRESS)
    o = ap.parse_args()
    if o.mode == "backup":
        try:
            asyncio.run(backup(o))
        except KeyboardInterrupt:
            print("\nStopped.")
        sys.exit()
    if o.mode == "compare":
        compare(o.session)
    else:
        try:
            asyncio.run(main(o))
        except KeyboardInterrupt:
            print("\nStopped.")
