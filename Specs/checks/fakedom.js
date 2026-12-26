// Een kleine nagemaakte browser voor de gedragstesten: genoeg voor het userscript en de webpagina's van TarmacSync.
'use strict';
const vm = require('vm');

function matches(el, sel) {
  const re = /^([a-zA-Z*]*)((?:#[\w-]+|\.[\w-]+|\[[^\]]+\])*)(?::not\(\[type=hidden\]\))?$/.exec(sel.trim());
  if (!re) return false;
  if (re[1] && re[1] !== '*' && el.tagName !== re[1].toUpperCase()) return false;
  for (const part of re[2].match(/#[\w-]+|\.[\w-]+|\[[^\]]+\]/g) || []) {
    if (part[0] === '#') { if (el.id !== part.slice(1)) return false; }
    else if (part[0] === '.') { if (!el.classList.contains(part.slice(1))) return false; }
    else {
      const m = /^\[([\w-]+)(\^?)=?"?([^"\]]*)"?\]$/.exec(part);
      const v = String(el[m[1]] !== undefined ? el[m[1]] : (el.attributes[m[1]] || ''));
      if (m[2] ? !v.startsWith(m[3]) : v !== m[3]) return false;
    }
  }
  return true;
}

class Element {
  constructor(tag) {
    this.tagName = tag.toUpperCase(); this.id = ''; this.style = {}; this.attributes = {}; this.children = []; this.parentElement = null;
    this.listeners = {}; this.textContent = ''; this.isContentEditable = false; this._value = ''; this.files = [];
    const names = new Set();
    this.classList = {
      add: (...n) => n.forEach((x) => names.add(x)), remove: (...n) => n.forEach((x) => names.delete(x)), contains: (x) => names.has(x),
      toggle: (x, on) => { const want = on === undefined ? !names.has(x) : on; if (want) names.add(x); else names.delete(x); return want; },
    };
    Object.defineProperty(this, 'className', { get: () => [...names].join(' '), set: (v) => { names.clear(); String(v).split(' ').filter(Boolean).forEach((x) => names.add(x)); } });
  }
  get value() { return this._value; }
  set value(v) { this._value = String(v); }
  get childElementCount() { return this.children.length; }
  setAttribute(k, v) { this.attributes[k] = String(v); if (k === 'id') this.id = String(v); }
  getAttribute(k) { return k in this.attributes ? this.attributes[k] : null; }
  appendChild(c) { c.parentElement = this; this.children.push(c); return c; }
  append(...c) { c.forEach((x) => this.appendChild(x)); }
  replaceChildren(...c) { this.children = []; this.append(...c); }
  remove() { if (this.parentElement) this.parentElement.children = this.parentElement.children.filter((c) => c !== this); this.parentElement = null; }
  addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); }
  removeEventListener(t, f) { this.listeners[t] = (this.listeners[t] || []).filter((x) => x !== f); }
  dispatchEvent(e) { (this.listeners[e.type] || []).forEach((f) => f(e)); return true; }
  async fire(type, extra) { for (const f of this.listeners[type] || []) await f(Object.assign({ type, target: this, preventDefault() {}, stopPropagation() {} }, extra)); }
  click() { return this.fire('click'); }
  focus() {} showModal() { this.open = true; } close() { this.open = false; this.fire('close'); }
  *all() { for (const c of this.children) { yield c; yield* c.all(); } }
  querySelectorAll(sel) { const parts = sel.split(','); return [...this.all()].filter((e) => parts.some((p) => matches(e, p))); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}
class Input extends Element { get value() { return this._value; } set value(v) { this._value = String(v); } }
class Area extends Element { get value() { return this._value; } set value(v) { this._value = String(v); } }
class Select extends Element { get value() { return this._value; } set value(v) { this._value = String(v); } }
const make = (tag) => new (({ input: Input, textarea: Area, select: Select })[tag] || Element)(tag);

function store(start) {
  const data = Object.assign({}, start);
  return { data, getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); }, removeItem: (k) => { delete data[k]; } };
}

// het document: velden = {naam: [soort, waarde]}
function world(options) {
  const o = options || {};
  const root = make('html'), head = root.appendChild(make('head')), body = root.appendChild(make('body'));
  const windowListeners = {}, timers = [], intervals = [], log = { alerts: [], fetched: [], blobs: [], downloads: [] };
  const document = {
    head, body, documentElement: root, readyState: 'complete', listeners: {},
    createElementNS: (ns, t) => make(t), createElement: (t) => { const e = make(t); if (t === 'a') e.click = () => log.downloads.push(e.download); return e; },
    getElementById: (id) => [...root.all()].find((e) => e.id === id) || null,
    querySelector: (s) => root.querySelector(s), querySelectorAll: (s) => root.querySelectorAll(s),
    addEventListener() {}, removeEventListener() {},
  };
  const window = {
    HTMLInputElement: Input, HTMLTextAreaElement: Area, HTMLSelectElement: Select, opener: o.opener || null,
    alert: (t) => log.alerts.push(t), prompt: () => null,
    addEventListener: (t, f) => { (windowListeners[t] = windowListeners[t] || []).push(f); },
  };
  const context = {
    window, document, localStorage: store(o.storage), sessionStorage: store(), location: { href: 'https://dispatch.simbrief.com/x', search: o.search || '' },
    console: { log() {}, warn() {}, error() {} }, HTMLTextAreaElement: Area, URLSearchParams, Promise, JSON, Date, Math, Object, Array, String, Number, RegExp,
    Event: class { constructor(type) { this.type = type; } }, Blob: class { constructor(parts) { log.blobs.push(parts.join('')); } },
    URL: { createObjectURL: () => 'blob:x', revokeObjectURL() {} }, FileReader: class {},
    setTimeout: (f, ms) => { timers.push([f, ms]); return timers.length; }, setInterval: (f, ms) => { intervals.push([f, ms]); return intervals.length; },
    fetch: async (url, opts) => { log.fetched.push(String(url)); const data = o.route ? o.route(String(url), opts) : null; if (data === null || data === undefined) throw new Error('offline'); return { ok: true, status: 200, json: async () => data }; },
    innerWidth: 1920, innerHeight: 1080, addEventListener() {}, performance: { now: () => Date.now() }, encodeURIComponent, parseFloat, parseInt, isNaN,
  };
  log.frames = [];
  context.requestAnimationFrame = (f) => log.frames.push(f);
  context.Path2D = class { moveTo() {} lineTo() {} arc() {} closePath() {} rect() {} };
  if (o.plugin !== undefined) context.GM_xmlhttpRequest = (r) => { log.fetched.push(r.url); if (o.plugin === null) r.onerror(); else r.onload({ status: 200, responseText: JSON.stringify(o.plugin) }); };
  vm.createContext(context);
  const add = (tag, props, parent) => { const e = make(tag); Object.assign(e, props); (parent || body).appendChild(e); return e; };
  return { context, document, window, log, timers, intervals, windowListeners, add, run: (code) => vm.runInContext(code, context) };
}
const settle = async () => { for (let i = 0; i < 30; i++) await new Promise((r) => setImmediate(r)); };
module.exports = { world, settle };
