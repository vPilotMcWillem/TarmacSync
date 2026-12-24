// The map under the taxi bar on /bar: the map of the X-Plane plugin (TarmacSync_lib/airmap.py) drawn on a canvas.
// Shapes, colours, sizes and the route come from /map.json; here they are only turned, zoomed and written.
'use strict';
(function () {
  const box = document.getElementById('map'), canvas = box.querySelector('canvas'), ctx = canvas.getContext('2d');
  const q = new URLSearchParams(location.search);
  const off = q.get('map') === '0' || (window.obsstudio && q.get('map') !== '1');
  const FAMILY = 'Inter, "Segoe UI", Arial, sans-serif';
  let G = null, S = null, R = null, key = '', routeKey = '', lineKey = null, weather = [];
  let from = null, to = null, since = 0, span = 1000, pos = null;
  let zoom = null;                      // the half range chosen on this page; null = as in X-Plane
  let half = 0, placed = null, dirty = true, W = 0, H = 0, dpr = 1;

  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const turnBy = (a, b) => ((b - a + 540) % 360) - 180;

  // ---- where it lies: as wide as the bar and under it (above it with ?pos=bottom); route.html scales as common.js does
  function layout() {
    const z = Math.min(innerWidth / 1920, innerHeight / 1080);
    const y = parseFloat(q.get('y') || '100'), h = parseFloat(q.get('h') || '170');
    const edge = (y + h) * z + 10, other = 12, side = Math.max(8, 36 * z);
    const bottom = q.get('pos') === 'bottom';
    box.style.left = box.style.right = side + 'px';
    box.style.top = (bottom ? other : edge) + 'px';
    box.style.bottom = (bottom ? edge : other) + 'px';
    box.barHeight = h * z;
    dirty = true;
  }

  function size() {
    const w = canvas.clientWidth, h = canvas.clientHeight, d = window.devicePixelRatio || 1;
    if (w !== W || h !== H || d !== dpr) {
      W = w; H = h; dpr = d; placed = null; dirty = true;
      canvas.width = Math.round(w * d); canvas.height = Math.round(h * d);
    }
  }

  function show(on) {
    if (on === box.classList.contains('show')) return;
    box.classList.toggle('show', on);
    document.body.classList.toggle('mapped', on);
    dirty = true;
  }

  // ---- the data
  function shapes(g) {
    const u = g.unit;
    const triangles = (part) => part.map(([x0, y0, x1, y1, f]) => {
      const p = new Path2D();
      for (let i = 0; i < f.length; i += 6) {
        p.moveTo(f[i] / u, f[i + 1] / u); p.lineTo(f[i + 2] / u, f[i + 3] / u); p.lineTo(f[i + 4] / u, f[i + 5] / u); p.closePath();
      }
      return [x0 / u, y0 / u, x1 / u, y1 / u, p];
    });
    const lines = (part) => part.map(([x0, y0, x1, y1, all]) => [x0 / u, y0 / u, x1 / u, y1 / u, polylines(all, u)]);
    return { icao: g.icao, style: g.style, fine: g.fine.map(triangles), coarse: g.coarse.map(triangles), lines: lines(g.lines),
      network: lines(g.network), runways: g.runways.map((r) => [r[0] / u, r[1] / u, r[2] / u, r[3] / u, r[4]]),
      stands: g.stands.map((p) => [p[0] / u, p[1] / u]), unit: u };
  }

  function polylines(all, u) {
    const p = new Path2D();
    for (const f of all) {
      p.moveTo(f[0] / u, f[1] / u);
      for (let i = 2; i < f.length; i += 2) p.lineTo(f[i] / u, f[i + 1] / u);
    }
    return p;
  }

  function routeShapes(r, u) {
    const at = (p) => p && [p[0] / u, p[1] / u];
    return { path: polylines(r.line, u), points: r.line.flatMap((f) => f.reduce((a, v, i) => (i % 2 ? a : a.concat([[v / u, f[i + 1] / u]])), [])),
      names: r.names.map(([text, p, kind, other]) => ({ text, p: at(p), kind, other: at(other) })),
      holds: r.holds.map(at), stripes: r.stripes.map(([x, y, ux, uy]) => [x / u, y / u, ux, uy]), end: at(r.end) };
  }

  async function poll() {
    let wait = 1000;
    try {
      if (!window.barFlight) {
        const m = await (await fetch(`/map.json?have=${key}&route=${routeKey}`, { cache: 'no-store' })).json();
        if (m.key == null) show(false);
        else {
          if (m.ground) { G = shapes(m.ground); key = String(m.key); lineKey = null; }
          if (G && String(m.key) === key) take(m);
        }
      } else show(false);
    } catch (e) { show(false); }          // X-Plane closed, or no map
    setTimeout(poll, wait);
  }

  function take(m) {
    const fresh = m.line_key !== lineKey;
    if (m.route) { R = routeShapes(m.route, G.unit); routeKey = String(m.route_key); placed = null; }
    if (!R) return;
    const now = performance.now(), here = { x: m.live.x, y: m.live.y, hdg: m.live.hdg };
    if (!pos || !box.classList.contains('show') || Math.hypot(here.x - pos.x, here.y - pos.y) > 300) pos = from = here;
    else from = pos;
    span = clamp(now - since, 500, 1500); since = now; to = here;
    S = m;
    show(true); layout(); size();
    if (fresh) {
      lineKey = m.line_key;
      if (zoom === null) half = m.zoom || (R.points.length ? fit(here) : G.style.START_M);
      placed = null;
    }
    if (zoom === null && m.zoom) half = m.zoom;
    if (!half) half = G.style.START_M;
    dirty = true;
  }

  // ---- the view (airmap.View, y down as on a canvas)
  const grown = () => clamp(box.barHeight / 68 * S.font, G.style.LETTER_MIN, G.style.LETTER_MAX);
  const bounds = () => { const k = grown(), t = G.style; return [t.SIDE_PX, t.HEAD_PX * k, W - t.SIDE_PX, H - t.FOOT_PX * k]; };

  function fit(at) {                    // the half range that shows the whole route with the aircraft in the middle
    const b = bounds(), w = b[2] - b[0], h = b[3] - b[1], small = Math.max(1, Math.min(w, h));
    const a = at.hdg * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
    let out = 80;
    for (const [x, y] of R.points) {
      const dx = x - at.x, dy = y - at.y;
      out = Math.max(out, Math.abs(dx * c - dy * s) * small / Math.max(1, w) * 1.16, Math.abs(dx * s + dy * c) * small / Math.max(1, h) * 1.16);
    }
    return Math.min(out, G.style.MAX_M);
  }

  function view() {
    const b = bounds(), scale = Math.min(b[2] - b[0], b[3] - b[1]) / (2 * half);
    const a = pos.hdg * Math.PI / 180, cs = Math.cos(a) * scale, sn = Math.sin(a) * scale;
    const mx = (b[0] + b[2]) / 2, my = (b[1] + b[3]) / 2, r = Math.hypot(b[2] - b[0], b[3] - b[1]) / (2 * scale);
    return { b, scale, cs, sn, mx, my, at: [pos.x, pos.y], heading: pos.hdg, box: [pos.x - r, pos.y - r, pos.x + r, pos.y + r],
      point(p) { const dx = p[0] - pos.x, dy = p[1] - pos.y; return [mx + dx * cs - dy * sn, my - (dx * sn + dy * cs)]; },
      inside(p, m = 0) { return b[0] + m <= p[0] && p[0] <= b[2] - m && b[1] + m <= p[1] && p[1] <= b[3] - m; } };
  }

  // ---- the names (airmap.place_names and along_runway)
  const font = (high) => { ctx.font = `600 ${high * 1.38}px ${FAMILY}`; };

  function along(v, p, other) {         // the runway sign stays on the map
    for (let i = 0; i <= G.style.RUNWAY_STEPS; i++) {
      const f = i / G.style.RUNWAY_STEPS, at = [p[0] + f * (other[0] - p[0]), p[1] + f * (other[1] - p[1])];
      if (v.inside(v.point(at), G.style.RUNWAY_EDGE_PX)) return at;
    }
    return p;
  }

  function place(v, aircraft, high) {
    const t = G.style, u = G.unit, tall = 0.9 * high, [ax, ay, r] = aircraft, b = v.b;
    const zb = box.querySelector('.zoom');            // no name under the [+] [-] buttons
    const out = [], at = {}, boxes = [[ax - r, ay - r, ax + r, ay + r],
      [zb.offsetLeft, zb.offsetTop, zb.offsetLeft + zb.offsetWidth, zb.offsetTop + zb.offsetHeight]];
    font(high);
    const width = (text) => ctx.measureText(text).width;
    let spot = null;
    const put = (text, x, y, kind) => {
      const w = width(text) / 2 + 0.5 * high, c = [x - w, y - tall, x + w, y + tall];
      if (c[0] < b[0] || c[1] < b[1] || c[2] > b[2] || c[3] > b[3]) return false;
      if (boxes.some((o) => c[0] < o[2] && o[0] < c[2] && c[1] < o[3] && o[1] < c[3])) return false;
      boxes.push(c);
      const p = v.point(spot);
      out.push({ text, spot, dx: x - p[0], dy: y - p[1], w, kind });
      (at[text] = at[text] || []).push([x, y]);
      return true;
    };
    const routed = (n) => (n.kind === 'route' || n.kind === 'hold') && n.text.toUpperCase() === S.current;
    const names = R.names.filter(routed).map((n) => Object.assign({}, n, { kind: 'now' })).concat(R.names.filter((n) => !routed(n)));
    for (const n of names) {
      spot = n.kind === 'runway' && n.other ? along(v, n.p, n.other) : n.p;
      const [x, y] = v.point(spot);
      if (!v.inside([x, y]) || (at[n.text] || []).some(([i, j]) => Math.hypot(x - i, y - j) <= t.NAME_APART_PX)) continue;
      const dx = width(n.text) / 2 + 0.5 * high + t.STRIPE_PX + 4, dy = tall + t.STRIPE_PX + 4;
      const beside = R.holds.some((h) => h[0] === spot[0] && h[1] === spot[1]);
      const ways = beside ? [[dx, 0], [-dx, 0], [0, -dy], [0, dy]] : [[0, 0]];
      if (!ways.some(([i, j]) => put(n.text, x + i, y + j, n.kind)) && Math.hypot(x - ax, y - ay) < 2 * r) {
        put(n.text, ax + r + width(n.text) / 2 + 0.5 * high + 2, y, n.kind);
      }
    }
    if (v.scale >= t.STAND_FROM) {
      for (const [text, sx, sy] of S.stands) {
        spot = [sx / u, sy / u];
        const [x, y] = v.point(spot);
        if (out.length < 120 && v.inside([x, y])) put(text, x, y - tall - 3, 'stand');
      }
    }
    return out;
  }

  function labels(v, aircraft, high) {  // placed again after a zoom or another route, and now and then while moving
    const now = performance.now(), mark = [half, W, H, grown(), S.current, S.route_key].join();
    let again = !placed || placed.mark !== mark;
    if (!again) {
      const moved = Math.hypot(v.at[0] - placed.at[0], v.at[1] - placed.at[1]) * v.scale, turned = Math.abs(turnBy(placed.heading, v.heading));
      again = moved > G.style.NAMES_MOVE_PX || turned > G.style.NAMES_TURN ||
        (now - placed.time > G.style.NAMES_AGAIN_S * 1000 && (moved > 1 || turned > 1));
    }
    if (again) placed = { mark, at: v.at, heading: v.heading, time: now, list: place(v, aircraft, high) };
    return placed.list;
  }

  // ---- drawing (airmap.MapWindow)
  const distance = (m) => {
    const imp = S.imperial, value = imp ? m * 3.28084 : m, per = imp ? 5280 : 1000;
    return value >= per ? (value / per).toFixed(1) + (imp ? ' mi' : ' km') : Math.floor(value) + (imp ? ' ft' : ' m');
  };

  function draw() {
    const t = G.style, k = grown(), v = view(), b = v.b;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    ctx.globalAlpha = clamp(S.opacity / 100, 0, 1);
    ctx.fillStyle = '#16243F'; ctx.fillRect(0, 0, W, H);
    ctx.globalAlpha = 1;
    ctx.save();
    ctx.beginPath(); ctx.rect(b[0], b[1], b[2] - b[0], b[3] - b[1]); ctx.clip();
    ground(v);
    names(v, k);
    ctx.restore();
    const high = t.LETTER_PX * k;
    font(high); ctx.textBaseline = 'alphabetic';
    const head = 8 * k + high, foot = H - 8 * k;
    ctx.fillStyle = t.GREY; ctx.textAlign = 'left'; ctx.fillText(G.icao, 10, head);
    ctx.fillStyle = t.WHITE; ctx.textAlign = 'right';
    const scale = distance(Math.floor(half)), right = W - 10 - logoRoom();
    ctx.fillText(scale, right, foot);
    const room = right - ctx.measureText(scale).width - 10 - 2 * high;
    const line = weather.find((w) => ctx.measureText(w).width <= room);
    ctx.textAlign = 'left';
    if (line) ctx.fillText(line, 10, foot);
  }

  const logo = document.getElementById('logo');
  const logoRoom = () => logo.offsetWidth ? logo.offsetWidth + 10 : 0;

  function ground(v) {
    const t = G.style, s = v.scale;
    const seen = (part) => part.filter(([x0, y0, x1, y1]) => x1 >= v.box[0] && x0 <= v.box[2] && y1 >= v.box[1] && y0 <= v.box[3]);
    ctx.save();
    ctx.transform(v.cs, -v.sn, -v.sn, -v.cs, v.mx - (v.at[0] * v.cs - v.at[1] * v.sn), v.my + (v.at[0] * v.sn + v.at[1] * v.cs));
    const [asphalt, unpaved] = half <= t.COARSE_FROM_M ? G.fine : G.coarse;
    for (const [part, colour] of [[unpaved, t.UNPAVED], [asphalt, t.ASPHALT]]) {
      ctx.fillStyle = colour;
      for (const c of seen(part)) ctx.fill(c[4]);
    }
    const stroke = (path, colour, px) => { ctx.strokeStyle = colour; ctx.lineWidth = px / s; ctx.stroke(path); };
    ctx.lineJoin = ctx.lineCap = 'round';
    for (const c of seen(G.network)) stroke(c[4], t.NETWORK, 2);
    for (const c of seen(G.lines)) stroke(c[4], t.YELLOW, 2);
    const strips = G.runways.map(([x0, y0, x1, y1, w]) => {
      const p = new Path2D(); p.moveTo(x0, y0); p.lineTo(x1, y1);
      return [p, Math.max(w * s, t.RUNWAY_MIN_PX)];
    });
    const dash = Math.max(t.RUNWAY_DASH_M, t.RUNWAY_DASH_PX / s);
    ctx.lineCap = 'butt';                                     // all edges first, then the runways, as airmap.runway_shape
    for (const [p, px] of strips) stroke(p, t.WHITE, px + 2 * t.RUNWAY_RIM_PX);
    for (const [p, px] of strips) stroke(p, t.RUNWAY, px);
    ctx.setLineDash([dash, dash]); ctx.lineDashOffset = dash;
    for (const [p] of strips) stroke(p, t.WHITE, 1.5);
    ctx.setLineDash([]); ctx.lineCap = 'round';
    stroke(R.path, t.ROUTE_EDGE, 6.5);
    stroke(R.path, t.ROUTE, 3.8);
    if (half <= 1500) {
      ctx.fillStyle = t.GREY;
      for (const [x, y] of G.stands) ctx.fillRect(x - 1 / s, y - 1 / s, 2 / s, 2 / s);
    }
    ctx.restore();
  }

  function segment(x0, y0, x1, y1, colour, px) {
    ctx.strokeStyle = colour; ctx.lineWidth = px; ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
  }

  function names(v, k) {
    const t = G.style;
    const plane = v.point([pos.x, pos.y]), r = k * Math.max(t.AIRCRAFT_PX, Math.min(22, t.AIRCRAFT_HALF_M * v.scale));
    const high = t.LETTER_PX * k * clamp(Math.pow(t.ZOOM_FROM_M / half, 0.35), 1, t.ZOOM_MAX), tall = 0.9 * high;
    for (const [px, py, ux, uy] of R.stripes) {
      const [x, y] = v.point([px, py]), [i2, j2] = v.point([px + 100 * ux, py + 100 * uy]);
      if (!v.inside([x, y], 6)) continue;
      const n = 1 / Math.max(1e-6, Math.hypot(i2 - x, j2 - y)), i = (i2 - x) * n, j = (j2 - y) * n;
      for (const s of [-1, 1]) {
        const cx = x + s * t.STRIPE_APART_PX * i, cy = y + s * t.STRIPE_APART_PX * j;
        segment(cx + t.STRIPE_PX * j, cy - t.STRIPE_PX * i, cx - t.STRIPE_PX * j, cy + t.STRIPE_PX * i, t.STRIPES, 2);
      }
    }
    if (R.end) {
      const [x, y] = v.point(R.end);
      if (v.inside([x, y], 6)) { segment(x - 6, y - 6, x + 6, y + 6, t.YELLOW, 2.5); segment(x - 6, y + 6, x + 6, y - 6, t.YELLOW, 2.5); }
    }
    const list = labels(v, [plane[0], plane[1], r], high).map((n) => {
      const p = v.point(n.spot);
      return Object.assign({ x: p[0] + n.dx, y: p[1] + n.dy }, n);
    }).filter((n) => v.inside([n.x - n.w, n.y - tall]) && v.inside([n.x + n.w, n.y + tall]));
    for (const n of list) {
      if (n.kind === 'stand') continue;
      ctx.fillStyle = n.kind === 'now' ? t.SIGN_NOW : n.kind === 'runway' ? t.SIGN_RUNWAY : t.SIGN;
      ctx.fillRect(n.x - n.w, n.y - tall, 2 * n.w, 2 * tall);
    }
    font(high); ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    for (const n of list) {
      ctx.fillStyle = n.kind === 'now' ? t.LETTERS_NOW : n.kind === 'stand' ? t.WHITE : t.YELLOW;
      ctx.fillText(n.text, n.x, n.y + 0.05 * high);
    }
    ctx.fillStyle = t.WHITE;
    for (const part of t.AIRCRAFT) {                          // one by one: the parts overlap
      ctx.beginPath();
      part.forEach(([x, y], i) => ctx[i ? 'lineTo' : 'moveTo'](plane[0] + x * r / 62, plane[1] + y * r / 62));
      ctx.fill();
    }
  }

  // ---- frames: only while something moves
  let last = 0;
  function frame(now) {
    requestAnimationFrame(frame);
    if (!box.classList.contains('show') || !to || now - last < 33) return;
    const f = clamp((now - since) / span, 0, 1);
    const next = { x: from.x + (to.x - from.x) * f, y: from.y + (to.y - from.y) * f, hdg: from.hdg + turnBy(from.hdg, to.hdg) * f };
    if (next.x !== pos.x || next.y !== pos.y || next.hdg !== pos.hdg) dirty = true;
    pos = next;
    size();
    if (dirty && W > 0 && H > 0) { dirty = false; last = now; weather = S.weather; draw(); }
  }

  function step(n) {                    // one step = the wheel or a button, as in X-Plane
    if (!G) return;
    zoom = half = clamp(half * Math.pow(0.82, n), G.style.MIN_M, G.style.MAX_M);
    dirty = true;
  }

  if (off) return;
  document.getElementById('in').addEventListener('click', () => step(1));
  document.getElementById('out').addEventListener('click', () => step(-1));
  box.addEventListener('wheel', (e) => { e.preventDefault(); step(e.deltaY < 0 ? 1 : -1); }, { passive: false });
  addEventListener('resize', layout);
  layout(); poll(); requestAnimationFrame(frame);
})();
