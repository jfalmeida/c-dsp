// Tunings for the tests. make.py puts them in tests/test.html, never in the app
// Same as the file saved by the plugin on a DSP with nothing changed: outputs open, 1:1 routing, no filters
function factory() {
  const c = blank();
  c.name = 'Factory default';
  c.outs.forEach(o => (o.on = true));
  c.rt[6][0].on = c.rt[7][1].on = true;
  return c;
}
function oldTune() {
  const c = blank(),
    O = c.outs;
  c.name = 'ODR (old tune)';
  ['Front L', 'Front R', 'Rear L', 'Rear R'].forEach((n, i) => (c.ins[i].dn = n));
  ['in F L', 'In F R', 'In R L', 'In R R'].forEach((n, i) => (c.ins[i].name = n));
  c.ins.forEach((s, i) => {
    s.on = i < 2;
    s.lp.by = i < 4;
    s.hp = fx(i < 2 ? 80 : i < 4 ? 200 : 100, 'LR_4', i > 3);
    if (i < 4) s.lh = s.ll = i ^ 1;
  });
  c.rt.flat().forEach(x => (x.on = false));
  [
    [0, 0],
    [0, 2],
    [0, 4],
    [1, 1],
    [1, 3],
    [1, 5],
    [8, 6],
  ].forEach(([i, o]) => (c.rt[i][o].on = true));
  c.rt[2][7] = cell(true, -6);
  c.rt[3][7] = cell(true, -6, true);
  c.rt[2][3].gain = c.rt[3][2].gain = -3;
  c.mx.flat().forEach(x => (x.on = false));
  [
    [0, 0],
    [1, 1],
    [2, 2],
    [3, 3],
    [4, 4],
    [5, 5],
    [6, 9],
    [7, 6],
    [7, 7],
  ].forEach(([i, o]) => (c.mx[i][o].on = true));
  [
    ['Tw L', 'tw', -5, 267],
    ['Tw R', 'tw', -5, 198],
    ['Mid L', 'mid', 0, 256],
    ['Mid R', 'mid', 0, 190],
    ['Wf L', 'wf', -7, 225, 1],
    ['Wf R', 'wf', -7, 169],
    ['RF L', 'rear', -14, 576],
    ['RF R', 'rear', -9, 576, 1],
    ['Front S', 'sub', 0, 0],
    ['Back S', 'sub', -13.4, 0, 1],
  ].forEach(([n, r, g, d, v], i) =>
    Object.assign(O[i], { name: n, role: r, gain: g, delay: d, inv: !!v, on: i !== 8, lq: i < 6 ? i ^ 1 : -1, lx: i < 8 ? i ^ 1 : -1 }),
  );
  for (const i of [0, 1]) {
    O[i].hp = fx(2000, 'LR_2', false);
    O[i].lp = fx(20000, 'BS');
    O[i].peq[8] = pk(8000, 2, 4.3);
    O[i].peq[9] = pk(6300, 3, 0.7, 'SH');
  }
  for (const i of [2, 3]) {
    O[i].hp = fx(315, 'LR_4', false);
    O[i].lp = fx(2000, 'LR_2', false);
    O[i].peq.splice(
      5,
      5,
      pk(1000, 0, 0.707, 'PK', true),
      pk(1400, -4, 4.3, 'PK', true),
      pk(1250, 3, 4.3, 'PK', true),
      pk(5500, 5, 0.7, 'SH', true),
      pk(315, 3, 4, 'PK', true),
    );
  }
  for (const i of [4, 5]) {
    O[i].hp = fx(315, 'LR_2');
    O[i].lp = fx(315, 'LR_4', false);
    O[i].peq.splice(8, 2, pk(152, 8, 3.9991712750351422, 'PK', true), pk(90, 13, 0.7, 'SL', true));
  }
  for (const i of [6, 7]) {
    O[i].hp = fx(200, 'LR_4');
    O[i].lp = fx(5000, 'LR_8', false);
  }
  O[6].peq[9] = pk(6000, 6, 0.7, 'SH', true);
  O[8].hp = fx(40, 'LR_4');
  O[8].lp = fx(80, 'LR_4');
  O[8].peq.splice(8, 2, pk(72, -7, 4, 'PK', true), pk(80, 12, 0.7, 'SL', true));
  O[9].lp = fx(80, 'LR_4', false);
  O[9].peq.splice(7, 3, pk(80, -2, 3.9991712750351422, 'PK', true), pk(25, 5, 4, 'PK', true), pk(40, 5, 4));
  O.forEach(o => o.peq.reverse());
  return c;
}
function newBase() {
  const c = oldTune();
  c.name = 'New base';
  c.outs.forEach((o, i) => {
    o.peq = o.peq.map(() => pk());
    o.delay = 0;
    o.inv = i === 7;
    if (o.on) o.gain = o.role === 'tw' ? -15 : -10;
    if (o.role === 'rear') o.on = false;
  });
  for (const i of [0, 1]) c.outs[i].hp = fx(5000, 'LR_4', false);
  for (const i of [2, 3]) c.outs[i].lp = fx(5000, 'LR_4', false);
  return c;
}
