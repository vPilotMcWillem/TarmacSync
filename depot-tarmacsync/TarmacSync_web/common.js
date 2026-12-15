// Shared by flight.html and route.html: polls the plugin once a second and calls render(state).
const Q = new URLSearchParams(location.search);
// Designed for a 1920 x 1080 browser source; in a 4K source (3840 x 2160) everything scales up and stays sharp.
const fit = () => document.documentElement.style.zoom = Math.min(innerWidth / 1920, innerHeight / 1080);
fit(); addEventListener('resize', fit);
function poll(render) {
  const tick = async () => {
    try {
      const r = await fetch('/state.json', { cache: 'no-store' });
      render(await r.json());
    } catch (e) { render(null); }          // X-Plane closed: hide
  };
  tick(); setInterval(tick, 1000);
}
const fresh = (s) => s && s.live && (Date.now() / 1000 - s.live.t) < 3;
const altText = (ft) => ft >= 18000 ? 'FL' + String(Math.round(ft / 100)).padStart(3, '0') : Math.round(ft / 10) * 10 + ' ft';
const nm = (v) => v == null ? '—' : (v >= 100 ? Math.round(v) : v.toFixed(1)) + ' nm';
