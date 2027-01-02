# Run from the repository root: IDF_PATH=... python3 tests/t_xtc_storm.py [esp | lab] [first number] [rounds]
"""Crosstalk cancelling with everything going wrong at random: the key pressed again and again, answers that do not come, the knob, the remote that turns
Dirac off, and the power of the bridge or of both cut, all at any moment. No browser: it talks to the bridge as two pages do. After each round the faults
stop, and then it must always end the same way: one whole set in the flash, the same playing, with sound, the key telling the truth, and the other presets as they were."""
import os, sys, asyncio, json, random, struct, subprocess, tempfile, time
A = sys.argv[1:]; WHICH = [a for a in A if a in ('esp', 'lab')] or ['esp', 'lab']; N = [int(a) for a in A if a.isdigit()]; SEED, ROUNDS = (N + [1, 12][len(N):])[:2]
sys.path[:0] = [os.getcwd(), os.path.dirname(os.path.abspath(__file__))]
import t_xtc as x
from t_xtc import Usb, pair, ws, W, until, dsp_lab, HERE, O, PORT
bad = 0
def ok(t, v, *m):
    global bad; bad += not v; print(('ok   ' if v else 'DIFF ') + t, *([] if v else m), flush=True)
class Lossy(Usb):
    """loses: how many of its answers get lost, from 0 to 1. What was asked is done anyway, or not: half and half. Each answer takes 3 ms, as in the real one, so that what goes wrong falls in the middle of a change"""
    def __init__(self):
        super().__init__(); self.loses = 0; self.d.lag = .003; real = self.d.request
        async def request(f):
            if random.random() < self.loses: return None if random.random() < .5 else (await real(f), None)[1]
            return await real(f)
        self.d.request = request
class Client:
    """A page, as the bridge sees it. Comes back when the link falls"""
    def __init__(self): self.said, self.kept, self.w, self.n, self.busy = None, None, None, 0, 0; self.job = asyncio.ensure_future(self.run())
    async def run(self):
        while True:
            try:
                r, w = await asyncio.open_connection('127.0.0.1', PORT); w.write(b'GET /ws HTTP/1.1\r\nHost: a.local\r\nOrigin: http://a.local\r\nSec-WebSocket-Key: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n\r\n'); await r.readuntil(b'\r\n\r\n'); self.w = w; ask = asyncio.ensure_future(self.ask())
                try:
                    while True:
                        _, n = await r.readexactly(2); n = struct.unpack('>H', await r.readexactly(2))[0] if n == 126 else struct.unpack('>Q', await r.readexactly(8))[0] if n == 127 else n; m = await r.readexactly(n)
                        if m[:1] == b'\xfa': d = json.loads(m[1:]); self.busy = 0; self.kept, self.said = (d['kept'], self.said) if 'kept' in d else (self.kept, d)
                finally: ask.cancel(); self.w, self.busy = None, 0; w.close()
            except (OSError, EOFError): await asyncio.sleep(.05)
    async def ask(self):   # which preset is in use, and is Dirac on: the page asks all the time
        while True: self.n += 1; self.send(bytes([0xFC, self.n >> 8 & 255, self.n & 255, 255]) + dsp_lab.seal([5, 5, 0xFF, 0xD8, 4]) + dsp_lab.seal([5, 5, 0xFF, 0xE0, 1])); await asyncio.sleep(.25)
    def press(self, p):   # the page does not take a second press before the answer to the first
        if time.time() > self.busy: self.busy = time.time() + 5; self.send(bytes([0xFA, 1, p, not (self.said or {}).get('on')]))
    def send(self, d):
        if self.w: self.w.write(ws(d))
async def trial(kind):
    print('== %s, from %d' % (kind, SEED)); D = tempfile.mkdtemp(); K = os.path.join(D, 'keep'); os.makedirs(K); OUT = os.path.join(O, 'storm_%s_%d.txt' % (kind, SEED)); open(OUT, 'w'); dsp_lab.LEARNED = dsp_lab.STATE = os.path.join(D, 'none'); U = Lossy(); srv = await asyncio.start_server(U.serve, '127.0.0.1', 5334)
    def bridge():
        c = [os.path.join(HERE, '..', 'esp32', 'host', 'bridge'), str(PORT), K, os.path.join(HERE, 'test.html')] if kind == 'esp' else [sys.executable, '-u', 'dsp_lab.py', 'real', '--write', '--no-browser', '--port', str(PORT)]
        return subprocess.Popen(c, stdout=open(OUT, 'a'), stderr=subprocess.STDOUT, env=dict(os.environ, DSP_LAB_PAGE=os.path.join(HERE, 'test.html'), DSP_LAB_USBHOST='/bin/cat', DSP_LAB_PAIRS=K, DSP_LAB_TUNNEL=os.path.join(D, 'tunnel.json')))
    q = bridge(); c, c2 = Client(), Client(); has = lambda s, f: [a for a in s if f(a) != s[a]]; d = U.d
    def knob(p):
        if d.mem[0xFFD8] & 3 != p: U.turn(p)
    try:
        sets = {}
        for p in (0, 1):
            d.mem[0xFFD8] = p; P, *sets[p] = pair(U, 1000 + p, p); c.kept = None
            ok('the sets of preset %d are kept' % (p + 1), await until(lambda: c.w and c.said, 20)); c.send(b'\xfa\2' + bytes([p]) + P); await until(lambda: c.kept is not None); ok('  yes', c.kept)
        knob(0); base = [dict(s) for s in d.sets]; done = dict(key=0, lost=0, knob=0, dirac=0, bridge=0, both=0); strays = 0; slow = 0
        for n in range(SEED, SEED + ROUNDS):
            random.seed(n); R = random.Random(n); story = []
            for _ in range(R.randint(3, 8)):
                e = R.choices(list(done), (5, 2, 2, 1, 1, 1))[0]; done[e] += 1; story.append(e)
                if e == 'key': R.choice((c, c2)).press(d.mem[0xFFD8] & 3)
                elif e == 'lost': U.loses = R.choice((0, .01, .05))
                elif e == 'knob': knob(R.randint(0, 1))
                elif e == 'dirac': d.mem[0xFFE0] ^= 1
                else:
                    q.kill(); q.wait()
                    if e == 'both': d.ram.clear(); d.mem[0xFFE0] = 0
                    q = bridge()
                    if R.random() < .7: await until(lambda: c.w, 10)
                await asyncio.sleep(max(R.choice((.01, .05, .15, .3, .6, 1.2)), .1 * (e == 'knob')))   # a hand on the knob is not faster
            U.loses = 0; d.mem[0xFFE0] = 0
            for p in (d.mem[0xFFD8] & 3, 1 - (d.mem[0xFFD8] & 3)):   # the one in use, and then the other
                knob(p); t = time.time()
                def whole():
                    s = [k for k in (0, 1) if not has(sets[p][k], lambda a: U.flash(a, p)) and not has(sets[p][k], U.plays)]
                    return s and d.mem[0xFFDB] == 0 and all(k.said and k.said.get('p') == p and k.said.get('on') == bool(s[0]) for k in (c, c2))
                good = False
                while not good and time.time() < t + 15: good = await until(whole, 15) and not (await asyncio.sleep(.3)) and whole()   # and it stays
                slow = max(slow, time.time() - t)
                if not good:
                    f = [len(has(s, lambda a: U.flash(a, p))) for s in sets[p]]; pl = [len(has(s, U.plays)) for s in sets[p]]
                    if 0 < min(f) <= 14: strays += 1; print('     %d: a write that the knob sent to preset %d: %s %s' % (n, p + 1, f, c.said)); d.sets[p].update(sets[p][0]); d.ram.clear()
                    else: ok('round %d, preset %d: whole, with sound, and the key tells it' % (n, p + 1), False, story, 'flash', f, 'plays', pl, 'muted', d.mem[0xFFDB], c.said, os.listdir(K)); d.sets[p].update(sets[p][0]); d.ram.clear(); d.mem[0xFFDB] = 0
            odd = {(p, a) for p in range(4) for a, v in d.sets[p].items() if v != base[p].get(a, bytes(4) if a < 1976 else U.d.dirac(p).get(a, bytes(4))) and a not in sets.get(p, [{}])[0]}; ok('round %d' % n, not odd, sorted(odd)[:5], story)
            for p, a in odd: d.sets[p].pop(a) if a not in base[p] else d.sets[p].update({a: base[p][a]})
        await asyncio.sleep(1); ok('nothing left half done', not [k for k in os.listdir(K) if k[0] in 'yh'], os.listdir(K)); ok('no write left in another preset', not strays, strays); print('     ', done, 'astray', strays, 'longest wait %.1f s' % slow)
    finally: c.job.cancel(); c2.job.cancel(); q.kill(); q.wait(); srv.close()
    t = open(OUT).read(); ok('no faults in the bridge', 'Sanitizer' not in t and 'runtime error' not in t and 'Traceback' not in t, t[max(t.find('Traceback'), 0):][:2500])
async def main():
    for k in WHICH: await trial(k)
    sys.exit(bad > 0)
if __name__ == "__main__": asyncio.run(main())
