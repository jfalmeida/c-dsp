# Run from the repository root: python3 tests/t_backup.py
"""dsp_lab.py backup against a stand-in for the helper: what it saves is what the DSP holds, and nothing but questions and preset changes is sent."""
import os, sys, json, glob, stat, subprocess, tempfile, shutil
sys.path.insert(0, os.getcwd()); D = tempfile.mkdtemp(); bad = []
def ok(t, x, *m): print(('ok   ' if x else 'DIFF ') + t, *([] if x else m)); x or bad.append(t)
H = os.path.join(D, 'helper'); LOG = os.path.join(D, 'got')
open(H, 'w').write('''#!%s
import asyncio, sys, struct
sys.path.insert(0, %r); sys.argv = ['x']
import dsp_lab
from dsp_lab import Fake, Projects, split_frames
dsp_lab.STATE = %r
async def main():
    d = Fake()
    await d.open(None)
    d.mem[0xFFD8] = 1
    for p in range(4): d.sets[p][90] = struct.pack('<f', -p - 1.5)
    async def one(r, w):
        rest = b''
        while x := await r.read(4096):
            fs, _, rest = split_frames(rest + x)
            for f in fs:
                open(%r, 'a').write(f.hex() + '\\n'); y = await d.request(f)
                if y: w.write(y)
        asyncio.get_running_loop().stop()
    await asyncio.start_server(one, '127.0.0.1', 5333); await asyncio.Event().wait()
asyncio.run(main())
''' % (sys.executable, os.getcwd(), os.path.join(D, 'state.json'), LOG)); os.chmod(H, 0o755)
for f in ('dsp_lab.py', 'factory.xml'): shutil.copy(f, D)
q = subprocess.run([sys.executable, 'dsp_lab.py', 'backup', '--helper', H], cwd=D, capture_output=True, text=True, timeout=120); print(q.stdout[-900:], q.stderr[-600:])
F = glob.glob(D + '/backup/*.json'); ok('one file saved', len(F) == 1)
if F:
    import struct
    j = json.load(open(F[0])); g = [struct.unpack_from('<f', bytes.fromhex(j['presets'][str(p + 1)]['values']), 7 + 360)[0] for p in range(4)]
    ok('each preset its own values', g == [-1.5, -2.5, -3.5, -4.5], g); ok('sizes', all(len(x['values']) == 2 * 7911 and len(x['dirac']) == 2 * 118 for x in j['presets'].values()), [len(x['values']) for x in j['presets'].values()]); ok('preset in use', j['in_use'] == 2)
G = [x.strip() for x in open(LOG)]; W = [x for x in G if x[2:4] not in ('05', '08')]
ok('only preset changes besides questions, and back to the first', [x[:8] for x in W] == ['04250001', '04250201', '04250301', '04250101'], W)
sys.exit(len(bad))
