// In-browser walk checks for viewer.html (served from out/). Load from the page console:
//   await import('./walk_test.js?' + Date.now()); await WTEST.all();
// Uses the viewer's own walk code (walkStep, WT.floorAt / WT.blocked), so it tests exactly what a visitor gets.
const T = window.THREE, S = 0.5, TILE = 4;
let CLK = performance.now() + 5000;
const tick = () => walkStep(CLK += 33);

function walkTo(x, y, max = 600) {               // steer towards plan point (x, y) like a player holding W
  let best = 1e9, stall = 0;
  for (let i = 0; i < max; i++) {
    const dx = x - W.feet.x, dy = y - (-W.feet.z), d = Math.hypot(dx, dy);
    if (d < 0.25) { W.keys.KeyW = false; return true; }
    if (d < best - 0.01) { best = d; stall = 0; } else if (++stall > 25) { W.keys.KeyW = false; return false; }
    W.yaw = Math.atan2(-dx, dy); W.keys.KeyW = true; tick();
  }
  W.keys.KeyW = false; return false;
}

function stairs(data) {                            // every flight up and down
  const out = []; startWalk();
  for (const st of data.stairs.filter(s => s.level !== 'L2')) for (const down of [false, true]) {
    const R = down ? st.route.slice().reverse() : st.route;
    W.feet.set(R[0][0], (down ? st.z1 : st.z0) + .05, -R[0][1]); W.vy = 0; tick();
    let ok = true; for (const w of R.slice(1)) if (!walkTo(w[0], w[1])) { ok = false; break; }
    for (let i = 0; i < 30; i++) tick();
    const want = down ? st.z0 : st.z1;
    out.push({id: st.id + (down ? ' down' : ' up'), ok: ok && Math.abs(W.feet.y - want) < 0.15, y: +W.feet.y.toFixed(2)});
  }
  return out;
}

function walkIn() {                                 // default start, hold W: do we get inside?
  startWalk(); for (let i = 0; i < 400; i++) { W.keys.KeyW = true; tick(); } W.keys.KeyW = false;
  return {at: [W.feet.x, -W.feet.z, W.feet.y].map(v => +v.toFixed(1)), room: W.room};
}

function fill(data) {                               // flood fill on a 0.5 m grid from the entrance (async)
  startWalk(); const start = W.feet.clone();
  const xs = data.rooms.map(r => r.p[0]), ys = data.rooms.map(r => r.p[1]);
  const BX = [Math.min(...xs) - 14, Math.max(...xs) + 14], BY = [Math.min(...ys) - 14, Math.max(...ys) + 14];
  const F = {nodes: new Map(), rev: new Map(), falls: [], startKey: null};
  const key = p => Math.round(p.x / S) + ',' + Math.round(p.z / S) + ',' + Math.round(p.y * 5);
  const tkey = p => Math.floor(p.x / TILE) + ',' + Math.floor(p.z / TILE) + ',' + Math.round(p.y / 2.5);
  const buckets = new Map();
  const push = (p, fk) => { const k = key(p);
    if (fk) { if (!F.rev.has(k)) F.rev.set(k, []); F.rev.get(k).push(fk); }
    if (F.nodes.has(k)) return k;
    F.nodes.set(k, p); const t = tkey(p); if (!buckets.has(t)) buckets.set(t, []); buckets.get(t).push(p); return k; };
  WT.near(start); const f0 = WT.floorAt(start); if (f0) start.y = f0.point.y; F.startKey = push(start.clone(), null);
  let cur = null; W.on = false;          // pause walk mode: the render loop must not re-centre the collision sets

  return new Promise(res => {
    const step = () => { const t0 = performance.now();
      while (performance.now() - t0 < 120) {
        if (!cur || !buckets.get(cur) || !buckets.get(cur).length) {
          buckets.delete(cur); if (!buckets.size) { W.on = true; return res(F); }
          let best = null, bd = 1e9; const c = cur ? cur.split(',').map(Number) : [0, 0, 0];
          for (const k of buckets.keys()) { const q = k.split(',').map(Number);
            const d = Math.abs(q[0] - c[0]) + Math.abs(q[1] - c[1]) + 3 * Math.abs(q[2] - c[2]); if (d < bd) { bd = d; best = k; } }
          cur = best; WT.near(buckets.get(cur)[0]);
        }
        const p = buckets.get(cur).pop(), pk = key(p);
        for (const [dx, dz] of [[S, 0], [-S, 0], [0, S], [0, -S]]) {
          const gx = p.x + dx, gy = -(p.z + dz); if (gx < BX[0] || gx > BX[1] || gy < BY[0] || gy > BY[1]) continue;
          if (WT.blocked(p, new T.Vector3(Math.sign(dx), 0, Math.sign(dz)), S)) continue;
          const q = new T.Vector3(p.x + dx, p.y, p.z + dz), fl = WT.floorAt(q); if (!fl) continue;
          if (fl.point.y < p.y - 0.6) F.falls.push([p.x, -p.z, p.y, fl.point.y].map(v => +v.toFixed(1)));
          q.y = fl.point.y; push(q, pk);
        }
      }
      mc.port2.postMessage(0); };                     // yield without timer throttling (works in a hidden tab)
    const mc = new MessageChannel(); mc.port1.onmessage = step;
    step();
  });
}

function back(F) {                                  // nodes from which you can walk back to the entrance
  const inc = new Map();                            // F.rev: child -> [parents] i.e. edges parent -> child
  for (const [k, ps] of F.rev) for (const p of ps) { if (!inc.has(k)) inc.set(k, []); inc.get(k).push(p); }
  const R = new Set([F.startKey]), st = [F.startKey];
  while (st.length) { const b = st.pop(); for (const a of (inc.get(b) || [])) if (!R.has(a)) { R.add(a); st.push(a); } }
  return R;
}

function near(F, x, y, z, dz = 0.45) {               // closest surveyed point to plan point (x, y) at height z
  let best = null, bd = 1e9;
  for (const [k, p] of F.nodes) { const d = Math.hypot(p.x - x, -p.z - y); if (d < bd && Math.abs(p.y - z) < dz) { bd = d; best = [k, p]; } }
  return best ? {d: +bd.toFixed(2), at: [best[1].x, -best[1].z, best[1].y].map(v => +v.toFixed(2)), key: best[0]} : null;
}

function path(F, k) {                                // discovery path back to the start: where it changes height
  const out = []; let cur = k, n = 0;
  while (cur && cur !== F.startKey && n++ < 5000) { const p = F.nodes.get(cur); const par = (F.rev.get(cur) || [])[0];
    if (!par) break; const q = F.nodes.get(par); if (Math.abs(q.y - p.y) > 0.3) out.push([q.x, -q.z, q.y, '->', p.y].map(v => typeof v === 'number' ? +v.toFixed(2) : v)); cur = par; }
  return out.reverse();
}

function inPoly(x, y, P) {                          // ray-casting point-in-polygon, plan coords
  let c = false;
  for (let i = 0, j = P.length - 1; i < P.length; j = i++)
    if ((P[i][1] > y) !== (P[j][1] > y) && x < (P[j][0] - P[i][0]) * (y - P[i][1]) / (P[j][1] - P[i][1]) + P[i][0]) c = !c;
  return c;
}

function rooms(data, F, R) {                        // reached = you can stand somewhere inside the room's outline
  const out = [];
  for (const r of data.rooms) {
    const z = r.p[2], amph = r.name === 'Amphitheatre';
    let reach = false, back = false;
    for (const [k, p] of F.nodes) {
      if (Math.abs(p.y - z) > (amph ? 4 : 0.45) || !inPoly(p.x, -p.z, r.poly)) continue;
      reach = true; if (R.has(k)) { back = true; break; }
    }
    out.push({room: r.level + ' ' + r.name, reach, back});
  }
  return out;
}

window.WTEST = {
  walkTo, stairs, walkIn, fill, rooms, back, near, path,
  async all() {
    const data = await (await fetch('walk_test.json?' + Date.now())).json();
    const st = stairs(data), wi = walkIn(), F = await fill(data), R = back(F), rm = rooms(data, F, R); window.WF = {F, R, data};
    const bad = rm.filter(r => !r.reach || !r.back);
    return {stairs: st.filter(s => s.ok).length + '/' + st.length, stairFails: st.filter(s => !s.ok), walkIn: wi,
            nodes: F.nodes.size, falls: F.falls.length, fallSample: F.falls.slice(0, 8),
            rooms: (rm.length - bad.length) + '/' + rm.length + ' reachable and back', bad};
  },
};
