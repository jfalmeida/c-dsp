"""Changing preset has to change what plays, not only the number (found on the real DSP on 29 December 2026: command 25 with 0 at the end does not load)."""
import asyncio, os, struct, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")]
import dsp_lab as D
D.STATE = D.COPIES = os.devnull
seal = D.seal
def ok(what, good): print("%-75s %s" % (what, "ok" if good else "DIFF"))
async def main():
    d = D.Fake(); d.attached = True; h = D.Hub(d, True, None); h.is_open = True
    a, one, two = 721, struct.pack("<i", 100), struct.pack("<i", 200)
    d.sets[0][a], d.sets[1][a] = one, two; await d.request(seal([4, 0x25, 0, 1]))
    await d.request(seal([4, 0x25, 1, 0])); ok("the fake does as the real one: with 0 only the number changes", d.mem[0xFFD8] == 1 and d.word(a) == one)
    await h.true_preset(); ok("the bridge notices when it opens the USB, and loads the preset", d.mem[0xFFD8] == 1 and d.word(a) == two)
    n = d.request; sent = []
    async def spy(f): sent.append(f); return await n(f)
    d.request = spy; await h.true_preset(); ok("  and leaves a right one alone", not any(f[1] == 0x25 for f in sent))
    d.request = n; await h.one("app", seal([4, 0x25, 0, 0])); ok("an old page that still sends 0 changes the sound too", d.mem[0xFFD8] == 0 and d.word(a) == one)
    await h.one("plugin", seal([4, 0x25, 1, 0])); ok("  but what the official plugin sends is not touched", d.mem[0xFFD8] == 1 and d.word(a) == one)
    bad = [2]
    async def fails(f):
        if f[1] == 0x25 and bad[0]: bad[0] -= 1; return b"\xff"
        return await n(f)
    d.request = fails; r = await h.one("app", seal([4, 0x25, 0, 2])); ok("a preset that fails to load twice is not told as good", r[0] is None)
    bad[0] = 1; r = await h.one("app", seal([4, 0x25, 0, 2])); ok("  and one failure is tried again", r[0] == b"\x02\xab" and d.word(a) == one)
asyncio.run(main())
