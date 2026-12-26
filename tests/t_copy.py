# Run from the repository root: python3 tests/t_copy.py
"""The copies of the presets kept by the bridge: always equal to what the DSP holds, and dropped when somebody else changed it."""
import os, sys, asyncio, random, struct
sys.path.insert(0, os.getcwd()); sys.argv = ['x']
import dsp_lab
from dsp_lab import Fake, Hub, seal
bad = []
def ok(t, x, *m): print(('ok   ' if x else 'DIFF ') + t, *([] if x else m)); x or bad.append(t)
async def main():
    d = Fake(); h = Hub(d, True, None); await d.open(h); n = [0]; real = d.request
    async def req(f): n[0] += f[1] == 8; return await real(f)
    d.request = req; pages = [object(), object()]; A, B = pages
    async def read(pg, who='app', split=0):
        out = []
        for sec in (1, 2):
            b = b''; need = 7911 if sec == 1 else 3
            while len(b) < need:
                async with h.turn: x, _ = await h.one(who, seal([4, 8, sec | (128 if b else 0), min(58, need - len(b)) if sec == 1 or b else 58]), pg)
                b += x[5:]
                if sec == 2 and need == 3: need = b[1] << 8 | b[2]
                if split: await asyncio.sleep(0)
            out.append(bytes(b[:need]))
        return out
    now = lambda p: [bytes(d.section(1)), bytes(d.section(2))]
    await h.one('app', seal([5, 5, 0xFF, 0xD8, 1]))
    a = await read(A); k = n[0]; ok('the first reading comes from the DSP', k == 146 and a == now(0), k)
    b = await read(B); ok('the second one from the copy, and equal', n[0] == k and b == a, n[0] - k)
    async def mix():
        x, y = await asyncio.gather(read(A, split=1), read(B, split=1)); return x == y == now(0)
    ok('two pages at once, each at its own place', await mix() and n[0] == k)
    h.copies = {}; k = n[0]; ok('two pages at once and no copy: read once', await mix() and n[0] == k + 146, n[0] - k); k = n[0]
    h.copies = {}; slow = d.request
    async def lag(f): await asyncio.sleep(.002); return await slow(f)
    d.request = lag; j = asyncio.gather(read(A), read(B)); await asyncio.sleep(.08); t0 = asyncio.get_running_loop().time()
    async with h.turn: x, _ = await h.one('app', seal([3, 0x17, 1]), B)
    ok('mute gets through while it reads', x == b'\1' and asyncio.get_running_loop().time() - t0 < .05); x, y = await j; ok('  and the reading is right', x == y == now(0))
    h.copies = {}; j = asyncio.gather(read(A), read(B)); await asyncio.sleep(.08)
    async with h.turn: await h.one('app', seal([9, 0x13, 0x80, 2, 0xCA, *struct.pack('<f', -6)]), B)
    x, y = await j; ok('a write in the middle of the reading', x == y == now(0)); d.request = req; k = n[0]
    R = random.Random(5); st = 1
    F = [x for x in dsp_lab.FILTERS]
    for i in range(400):
        fl = R.choice((0x80, 0xA0, 0xC0)); c = R.random()
        if c < .4: f = [9, 0x13, fl, *R.randrange(1976).to_bytes(2, 'big'), *struct.pack('<f', R.uniform(-20, 5))]
        elif c < .8: f = [27, 0x30, fl, *R.choice(F).to_bytes(2, 'big'), 0, 0, *struct.pack('<5f', *(R.uniform(-2, 2) for _ in range(5)))]
        elif c < .95: f = [5, 0x19, R.choice((0, 0x80)), *R.choice(F).to_bytes(2, 'big')]
        else: st += 1; f = [8, 4, 0xFF, 0xC8 + 4 * h.preset, *st.to_bytes(4, 'big')]
        await h.one('app', seal(f), A)
    ok('after 400 writes the copy is still what the DSP holds', await read(B) == now(0) and n[0] == k, n[0] - k)
    for p in (1, 0): await h.one('app', seal([4, 0x25, p, 1]), A); await read(A)
    ok('back on a preset already read: nothing asked', n[0] == k + 146, n[0] - k); k = n[0]
    d.mem[0xFFD8] = 1; ok('the knob changed it: the copy of the right preset', await read(A) == now(1) and n[0] == k); d.mem[0xFFD8] = 0; await h.one('app', seal([5, 5, 0xFF, 0xD8, 1]))
    d.sets[0][714] = struct.pack('<f', -33); d.mem[0xFFC8:0xFFCC] = b'\7\7\7\7'
    ok('a new stamp: read from the DSP again', await read(A) == now(0) and n[0] == k + 146, n[0] - k); k = n[0]
    await h.one('plugin', seal([9, 0x13, 0x80, 2, 0xCA, *struct.pack('<f', -4)])); ok('a write of the plugin: again', await read(A) == now(0) and n[0] == k + 146); k = n[0]
    async def none(f): return None
    d.request = none; await h.one('app', seal([9, 0x13, 0x80, 2, 0xCA, *struct.pack('<f', -5)]), A); d.request = req; ok('a write with no answer: again', await read(A) == now(0) and n[0] == k + 146)
    # A changes a gain, and B changes preset before A saved it: it has to be saved in the old preset, and only there
    h.write = True; await h.one('app', seal([4, 0x25, 0, 1]), A); g = [0xFF, 714 >> 8, 714 & 255, *struct.pack('<f', -7.5)]; other = d.sets[1][714]
    h.pending({'p': 0, 'f': [seal([9, 0x13, 0xC0, *g[1:]]).hex()], 'u': []}, A); await h.one('app', seal([9, 0x13, 0xA0, *g[1:]]), A)
    await h.one('app', seal([4, 0x25, 1, 1]), B); ok('a change not saved yet survives another page changing preset', d.sets[0][714] == struct.pack('<f', -7.5) and d.sets[1][714] == other and not h.unsaved)
    await h.one('app', seal([4, 0x25, 0, 1]), B); ok('  and the copy has it', await read(B) == now(0))
    async def no(f): return b'\xff' if f[1] == 0x13 else await req(f)
    d.request = no; await h.one('app', seal([9, 0x13, 0x80, 2, 0xCA, *struct.pack('<f', -1)]), A); d.request = req; ok('a write the DSP refuses is not in the copy', await read(A) == now(0))
    # Kept in a file for the next time, only with the real DSP
    import tempfile, json; dsp_lab.COPIES = os.path.join(tempfile.mkdtemp(), 'copies.json'); m = [0]; dead = [False]
    class R(dsp_lab.Real):
        def __init__(s): pass
        async def request(s, f):
            m[0] += f[1] == 8; return None if dead[0] else await real(f)
    async def again(what, want, reads):
        nonlocal h
        h = Hub(R(), True, None); h.limit = lambda: 0; m[0] = 0; got = await read(A); ok(what, got == now(d.mem[0xFFD8]) and m[0] == reads, m[0], got == now(d.mem[0xFFD8]))
    W = lambda v, fl=0xC0: seal([9, 0x13, fl, 2, 0xCA, *struct.pack('<f', v)]); on = lambda: json.load(open(dsp_lab.COPIES))
    d.request = real; await again('first time ever: read', 0, 146); await again('next time: from the file', 0, 0)
    await h.one('app', seal([5, 5, 0xFF, 0xD8, 1])); await h.one('app', W(-9, 0xA0), A); ok('only playing: the file stays', '0' in on())
    await h.one('app', W(-9), A); ok('while saving, the preset is not in the file', '0' not in on())
    await again('  stopped half way: read again', 0, 146); await h.one('app', seal([5, 5, 0xFF, 0xD8, 1])); await h.one('app', W(-11), A); await h.one('app', seal([8, 4, 0xFF, 0xC8, 9, 9, 9, 9]), A)
    await again('saved to the end: from the file, with the change', 0, 0)
    d.sets[0][714] = struct.pack('<f', -2); d.mem[0xFFC8:0xFFCC] = b'\5\5\5\5'; await again('changed by the plugin meanwhile: read again', 0, 146)
    open(dsp_lab.COPIES, 'w').write('{"0": {"values": "00"}}'); await again('a broken file: read again', 0, 146)
asyncio.run(main()); sys.exit(len(bad))
