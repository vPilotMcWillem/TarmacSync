// ==UserScript==
// @name         TarmacSync (for SimBrief)
// @namespace    https://dispatch.simbrief.com/
// @version      2.6
// @description  Fills in a real flight number on dispatch.simbrief.com (AirLabs data), with gate, terminal, baggage, status and delay. Load your API key with the button on the page.
// @match        https://dispatch.simbrief.com/*
// @updateURL    https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/TarmacSync.user.js
// @downloadURL  https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/TarmacSync.user.js
// @run-at       document-idle
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_deleteValue
// @grant        GM_registerMenuCommand
// @grant        GM_xmlhttpRequest
// @connect      airlabs.co
// @connect      overpass-api.de
// @connect      127.0.0.1
// ==/UserScript==

(function () {
  'use strict';

  // ----------------------------------------------------------------------
  // DEBUG LOG — verzamelt alle [SBRF]-logregels zodat je ze als debug.txt
  // kunt downloaden via de knop, in plaats van handmatig console-tekst te
  // moeten kopiëren/plakken.
  // ----------------------------------------------------------------------
  const debugLog = [];
  const _origConsoleLog = console.log.bind(console);
  const _origConsoleWarn = console.warn.bind(console);
  const _origConsoleError = console.error.bind(console);

  function captureIfSbrf(level, args) {
    if (args.length && typeof args[0] === 'string' && args[0].indexOf('[SBRF]') === 0) {
      const line = '[' + new Date().toISOString() + '] [' + level + '] ' + args.map((a) => {
        if (typeof a === 'string') return a;
        try { return JSON.stringify(a); } catch (e) { return String(a); }
      }).join(' ');
      debugLog.push(line);
      if (debugLog.length > 2000) debugLog.shift(); // begrenzen
    }
  }

  console.log = function (...args) { captureIfSbrf('LOG', args); _origConsoleLog(...args); };
  console.warn = function (...args) { captureIfSbrf('WARN', args); _origConsoleWarn(...args); };
  console.error = function (...args) { captureIfSbrf('ERROR', args); _origConsoleError(...args); };

  function downloadDebugLog() {
    const header = [
      'TarmacSync - debug log',
      'Generated: ' + new Date().toISOString(),
      'URL: ' + location.href,
      '----------------------------------------',
    ];
    const body = debugLog.length ? debugLog : ['(no log lines yet - click "Real Flights" first)'];
    const content = header.concat(body).join('\n');
    const blob = new Blob([content], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'debug.txt';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  // ----------------------------------------------------------------------
  // API KEY OPSLAG — NEUTRAAL, werkt met elke userscript-extensie.
  // Gebruikt gewone browser localStorage (geen speciale GM-API vereist,
  // dus onafhankelijk van welke extensie iemand gebruikt). Instellen kan
  // altijd via de zichtbare knop "API key" op de pagina zelf.
  // Bestaande Tampermonkey-gebruikers met een oude key (via GM_getValue)
  // worden automatisch gemigreerd zodat niemand zijn key kwijtraakt.
  // ----------------------------------------------------------------------
  const LS_KEY_NAME = 'sbrf_airlabs_api_key';
  const LS_MIGRATED_FLAG = 'sbrf_gm_migrated';
  const LS_KEY_STATUS = 'sbrf_key_status'; // 'ok' | 'error' | (nog onbekend)
  const LEGACY_GM_KEY_NAME = 'airlabs_api_key';

  // Migratie vanuit oude GM-opslag (Tampermonkey) gebeurt maar ÉÉN KEER ooit,
  // bewaakt door LS_MIGRATED_FLAG. Zonder deze vlag zou een oude/foutieve GM-
  // waarde telkens terugkomen zodra localStorage handmatig gewist wordt om te
  // troubleshooten — precies de bug die hier speelde.
  function getApiKey() {
    let key = localStorage.getItem(LS_KEY_NAME) || '';
    if (!key && !localStorage.getItem(LS_MIGRATED_FLAG)) {
      try {
        if (typeof GM_getValue === 'function') {
          const legacy = GM_getValue(LEGACY_GM_KEY_NAME, '') || '';
          if (legacy) {
            key = legacy;
            localStorage.setItem(LS_KEY_NAME, key);
          }
        }
      } catch (e) { /* negeren, extensie ondersteunt dit niet */ }
      localStorage.setItem(LS_MIGRATED_FLAG, '1'); // nooit meer automatisch migreren
    }
    return key;
  }

  function setApiKey(value) {
    localStorage.setItem(LS_KEY_NAME, value);
    localStorage.setItem(LS_MIGRATED_FLAG, '1'); // nieuwe key -> nooit meer terugvallen op oude GM-waarde
    localStorage.removeItem(LS_KEY_STATUS); // status onbekend tot een nieuwe AirLabs-call het bewijst
    // Ook naar GM-opslag schrijven als die beschikbaar is (Tampermonkey),
    // puur voor compatibiliteit met oudere installaties van dit script.
    try { if (typeof GM_setValue === 'function') GM_setValue(LEGACY_GM_KEY_NAME, value); } catch (e) { /* negeren */ }
  }

  // ----------------------------------------------------------------------
  // AIRLABS-ENDPOINT VOORKEUR — door de gebruiker zelf te wisselen via een
  // knopje op de pagina (geen CONFIG-aanpassing in de code meer nodig).
  //  'schedules' = echte actuele/komende vluchten (max ~10u vooruit, 0u terug).
  //  'routes'    = weekschema (elke datum/richting, geen concrete kalenderdatum).
  // ----------------------------------------------------------------------
  const LS_ENDPOINT_MODE = 'sbrf_endpoint_mode';

  function getEndpointMode() {
    return localStorage.getItem(LS_ENDPOINT_MODE) || CONFIG.endpoint;
  }

  function setEndpointMode(mode) {
    localStorage.setItem(LS_ENDPOINT_MODE, mode);
  }

  // ----------------------------------------------------------------------
  // VOORKEURS-AIRLINE — los instelbaar via een tekstveldje in de knoppenbalk,
  // ONAFHANKELIJK van wat er toevallig in SimBrief's eigen Airline-veld staat
  // (dat veld schrijft het script zelf ook naar toe, dus die zou anders zijn
  // eigen vorige uitkomst weer als filter gebruiken — een "plakkerig" effect).
  // Leeg = geen voorkeur, dan doen alle airlines gewoon mee.
  // ----------------------------------------------------------------------
  const LS_PREFERRED_AIRLINE = 'sbrf_preferred_airline';

  function getPreferredAirline() {
    return (localStorage.getItem(LS_PREFERRED_AIRLINE) || '').toUpperCase();
  }

  function setPreferredAirline(value) {
    localStorage.setItem(LS_PREFERRED_AIRLINE, (value || '').toUpperCase().trim());
  }

  function promptForApiKey(forceEmpty) {
    const current = forceEmpty ? '' : getApiKey();
    const value = window.prompt('Enter your AirLabs API key:', current);
    if (value === null) return; // cancelled
    setApiKey(value.trim());
    window.alert(value.trim() ? 'AirLabs API key saved.' : 'AirLabs API key cleared.');
  }

  // Menu command: only works on extensions that support it (e.g.
  // Tampermonkey). No problem if this doesn't work — the on-page
  // button (addKeyButton) always works, regardless of the extension.
  try {
    if (typeof GM_registerMenuCommand === 'function') {
      GM_registerMenuCommand('Set AirLabs API key', () => promptForApiKey(false));
      GM_registerMenuCommand('Clear AirLabs API key', () => { setApiKey(''); window.alert('AirLabs API key cleared.'); });
    }
  } catch (e) { /* ignore */ }

  // ----------------------------------------------------------------------
  // CONFIG
  // ----------------------------------------------------------------------
  const CONFIG = {
    // Welke AirLabs-endpoint:
    //  'schedules' = echte actuele/komende vluchten (tot ~10u vooruit vanaf nu). 1.3-gedrag.
    //  'routes'    = weekschema (elke datum/richting, maar geen concrete kalenderdatums).
    endpoint: 'schedules',

    // Welk vluchtnummer kiezen als de route er meerdere geeft:
    //  'timeMatch'    = vlucht met vertrektijd het dichtst bij de SimBrief-departure (aanbevolen).
    //  'airlineMatch' = eerst nummer dat hoort bij de Airline uit het veld, anders eerste.
    //  'first'        = altijd de eerste uit de lijst.
    pickStrategy: 'timeMatch',

    // SimBrief-departuretijd is UTC (Zulu)? true => vergelijk met dep_time_utc van AirLabs.
    // false => vergelijk met lokale dep_time.
    simbriefTimeIsUtc: true,

    // Airline (IATA, bv KL) ook in het Airline-veld zetten? Flight Number krijgt altijd alleen het nummer.
    setAirlineField: true,

    // Strikt op airline matchen? false = primair zoeken op Depart/Arrive-route;
    // airline is dan een VOORKEUR (pak 'm als 'ie bestaat op die route), geen
    // harde eis. true = alleen exact dezelfde airline-code als in het veld
    // (DY != D8) — vindt niets als die airline die route niet vliegt.
    strictAirline: false,

    // CASCADE-instellingen:
    // Scenario 2: als deze richting niets geeft maar de omgekeerde wel, nummer afleiden met pariteit-omklap.
    enableReverseFallback: true,
    parityFlip: +1, // 1009 -> 1010 (+1) of 1008 (-1). +1 = standaard.
    // Scenario 3: als beide richtingen niets geven, jouw SBRF-formaat gebruiken.
    enableSbrfFallback: true,
    sbrfYearDigits: 1, // 2026 -> "6"
    sbrfPadDayTo2: true, // 1 -> "01"

    // Veldlabels zoals ze op de pagina staan (terugval).
    airlineLabel: 'Airline',
    flightNumberLabel: 'Flight Number',
    departLabel: 'Depart',
    arriveLabel: 'Arrive',
    departureTimeLabel: 'Departure Time',
    depGateLabel: 'Departure Gate',
    arrGateLabel: 'Arrival Gate',
    depTerminalLabel: 'Departure Terminal',
    arrTerminalLabel: 'Arrival Terminal',
    arrBaggageLabel: 'Baggage Claim',

    // Vaste SimBrief-veldnamen (sbapiform, officieel — Navigraph Developer Portal:
    // https://developers.navigraph.com/docs/simbrief/using-the-api).
    // Hierop wordt EERST gezocht — betrouwbaarder dan labels.
    // Let op: SimBrief heeft GEEN los "Departure Time"-veld — dat zit in 3
    // aparte velden: date (datum), deph (uur), depm (minuut).
    selectors: {
      airline: ['[name="airline"]', '#airline', '[name="cs_airline"]'],
      flightNumber: ['[name="fltnum"]', '#fltnum', '[name="flightnum"]'],
      depart: ['[name="orig"]', '#orig', '[name="origin"]'],
      arrive: ['[name="dest"]', '#dest', '[name="destination"]'],
      date: ['[name="date"]', '#date'],
      deph: ['[name="deph"]', '#deph'],
      depm: ['[name="depm"]', '#depm'],
      // Terugval voor als de bovenstaande drie niet gevonden worden (bv. oudere
      // SimBrief-layout met één samengesteld tekstveld voor datum + tijd).
      departureTime: ['[name="deptime"]', '[name="std"]'],
      depGate: ['[name="origgate"]', '[name="dep_gate"]'],
      arrGate: ['[name="destgate"]', '[name="arr_gate"]'],
      depTerminal: ['[name="origterminal"]', '[name="dep_terminal"]'],
      arrTerminal: ['[name="destterminal"]', '[name="arr_terminal"]'],
      arrBaggage: ['[name="destbaggage"]', '[name="arr_baggage"]'],
    },
  };

  // ----------------------------------------------------------------------
  // Veld-helpers (zelfde aanpak als het datum-script: zoek op labeltekst)
  // ----------------------------------------------------------------------
  function findFieldByLabel(labelText) {
    const all = document.querySelectorAll('*');
    let labelEl = null;
    for (const el of all) {
      if (el.childElementCount === 0 && el.textContent.trim() === labelText) {
        labelEl = el;
        break;
      }
    }
    if (!labelEl) {
      console.warn('[SBRF] Label not found:', labelText);
      return null;
    }
    // Loop omhoog en pak het veld pas uit de KLEINSTE cel die precies één invoerveld bevat.
    // Zo wordt niet per ongeluk een naburig veld (bv Registration) gepakt.
    let container = labelEl;
    for (let i = 0; i < 6 && container; i++) {
      const inputs = container.querySelectorAll(
        'input:not([type=hidden]), select, [contenteditable=true]'
      );
      if (inputs.length === 1 && inputs[0] !== labelEl) return inputs[0];
      if (inputs.length > 1) break; // te grote container -> stop, niet gokken
      container = container.parentElement;
    }
    console.warn('[SBRF] No unique field for label:', labelText);
    return null;
  }

  // Zoek een veld: eerst op vaste SimBrief-selectors, dan op labeltekst.
  function getField(key, label) {
    const sels = (CONFIG.selectors && CONFIG.selectors[key]) || [];
    for (const sel of sels) {
      const el = document.querySelector(sel);
      if (el) return el;
    }
    if (!label) return null; // geen label om op terug te vallen -> stop, niet gokken
    return findFieldByLabel(label);
  }

  function readField(label) {
    const f = findFieldByLabel(label);
    if (!f) return '';
    return (f.value || f.textContent || '').trim();
  }

  // Lees via key (selector-voorrang).
  function readKey(key, label) {
    const f = getField(key, label);
    if (!f) return '';
    return (f.value || f.textContent || '').trim();
  }

  function setFieldValue(field, value) {
    if (field.isContentEditable) {
      field.textContent = value;
    } else {
      const proto = field.tagName === 'SELECT'
        ? window.HTMLSelectElement.prototype
        : (field.tagName === 'TEXTAREA' ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype);
      const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
      setter.call(field, value);
    }
    field.dispatchEvent(new Event('input', { bubbles: true }));
    field.dispatchEvent(new Event('change', { bubbles: true }));
    field.dispatchEvent(new Event('blur', { bubbles: true }));
  }

  // ----------------------------------------------------------------------
  // Dispatcher Remarks -> manualrmk (ROBUST FIX)
  // Nu uitgebreid: zet gate/terminal/baggage EERST in de echte SimBrief-velden
  // (als die bestaan); status/delay en alles wat geen eigen veld heeft gaat in remarks.
  // ----------------------------------------------------------------------
  function setDispatcherRemarks(flight, fromLookup) {
    flight = flight || {};

    // 1) Probeer terminal/gate/baggage rechtstreeks in SimBrief-velden te zetten.
    const directFields = [
      { key: 'depTerminal', label: CONFIG.depTerminalLabel, value: flight.dep_terminal, tag: 'DepTerm' },
      { key: 'depGate', label: CONFIG.depGateLabel, value: flight.dep_gate, tag: 'DepGate' },
      { key: 'arrTerminal', label: CONFIG.arrTerminalLabel, value: flight.arr_terminal, tag: 'ArrTerm' },
      { key: 'arrGate', label: CONFIG.arrGateLabel, value: flight.arr_gate, tag: 'ArrGate' },
      { key: 'arrBaggage', label: CONFIG.arrBaggageLabel, value: flight.arr_baggage, tag: 'Baggage' },
    ];

    const setDirectly = {};
    for (const f of directFields) {
      if (!f.value) continue;
      const field = getField(f.key, f.label);
      if (field) {
        setFieldValue(field, String(f.value));
        setDirectly[f.key] = true;
        console.log('[SBRF] ' + f.tag + ' set:', f.value);
      }
    }

    // 2) Bouw de remarks-regel met alles wat geen eigen veld kreeg, plus status/delay.
    const remarksField = document.getElementById('manualrmk');
    if (!remarksField) {
      console.warn('[SBRF] #manualrmk not found (page not loaded yet?)');
      return;
    }

    const parts = [];

    // Gate-regel (zoals voorheen), alleen de delen die niet al rechtstreeks gezet zijn.
    const depGateField = setDirectly.depGate ? null : findFieldByLabel('Departure Gate');
    const arrGateField = setDirectly.arrGate ? null : findFieldByLabel('Arrival Gate');
    const depGate = flight.dep_gate || (depGateField?.value || depGateField?.textContent || '').trim();
    const arrGate = flight.arr_gate || (arrGateField?.value || arrGateField?.textContent || '').trim();
    if (!setDirectly.depGate && depGate) parts.push('DepGate: ' + depGate);
    if (!setDirectly.arrGate && arrGate) parts.push('ArrGate: ' + arrGate);

    if (!setDirectly.depTerminal && flight.dep_terminal) parts.push('DepTerm: ' + flight.dep_terminal);
    if (!setDirectly.arrTerminal && flight.arr_terminal) parts.push('ArrTerm: ' + flight.arr_terminal);
    if (!setDirectly.arrBaggage && flight.arr_baggage) parts.push('Baggage: ' + flight.arr_baggage);

    // Status/vertraging hebben geen eigen SimBrief-veld -> altijd in remarks.
    if (flight.status) parts.push('Status: ' + flight.status);
    if (flight.dep_delayed) parts.push('Delay dep: ' + flight.dep_delayed + 'm');
    if (flight.arr_delayed) parts.push('Delay arr: ' + flight.arr_delayed + 'm');

    if (!parts.length) {
      console.warn('[SBRF] No gate/terminal/baggage/status data available');
      // Alleen zichtbaar melden na een echte, bewuste lookup (klik op "Real
      // Flights") — niet bij de passieve check die al bij het laden van de
      // pagina draait, want dan zou remarks al overschreven worden vóórdat
      // de gebruiker ooit iets gedaan heeft.
      if (fromLookup && remarksField) {
        const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
        setter.call(remarksField, 'No data available');
        remarksField.dispatchEvent(new Event('input', { bubbles: true }));
        remarksField.dispatchEvent(new Event('change', { bubbles: true }));
      }
      return;
    }

    // Altijd overschrijven met de actuele data (geen ophoping van oude/dubbele regels).
    const value = parts.join(' | ');

    // CRUCIAL: native setter (SimBrief React-proof)
    const setter = Object.getOwnPropertyDescriptor(
      HTMLTextAreaElement.prototype,
      'value'
    ).set;

    setter.call(remarksField, value);

    remarksField.dispatchEvent(new Event('input', { bubbles: true }));
    remarksField.dispatchEvent(new Event('change', { bubbles: true }));

    console.log('[SBRF] manualrmk set:', value);
  }

  // ----------------------------------------------------------------------
  // AirLabs lookup
  // ----------------------------------------------------------------------
  // SimBrief geeft ICAO (EHAM/EGLL). AirLabs routes accepteert dep_icao/arr_icao.
  function buildUrl(depIcao, arrIcao, airlineIata, apiKey) {
    const p = new URLSearchParams();
    p.set('dep_icao', depIcao);
    p.set('arr_icao', arrIcao);
    // Airline NIET server-side meesturen: dat zou AirLabs zelf al laten
    // filteren vóórdat onze eigen voorkeurslogica (pickFlight) de kans krijgt
    // om terug te vallen op een andere airline. Primair zoeken = op route
    // (dep/arr); airline-matching gebeurt volledig client-side als voorkeur.
    p.set('api_key', apiKey);
    return 'https://airlabs.co/api/v9/' + getEndpointMode() + '?' + p.toString();
  }

  // Haal "HH:MM" uit een tekst en geef minuten-sinds-middernacht terug.
  function toMinutes(text) {
    if (!text) return null;
    const m = text.match(/(\d{1,2}):(\d{2})/);
    if (!m) return null;
    return parseInt(m[1], 10) * 60 + parseInt(m[2], 10);
  }

  // Parse een datum in meerdere mogelijke SimBrief-formaten -> Date (voor weekdag).
  // Ondersteunt: ISO (2026-06-29), DD/MM/YYYY, DD-MM-YYYY en het oude vrije-tekst
  // formaat "29 Jun 2026 - 12:05" (terugval voor label-gebaseerd zoeken).
  function parseDate(text) {
    if (!text) return null;
    text = String(text).trim();

    let m = text.match(/^(\d{4})-(\d{1,2})-(\d{1,2})/); // ISO: 2026-06-29
    if (m) return new Date(parseInt(m[1], 10), parseInt(m[2], 10) - 1, parseInt(m[3], 10));

    m = text.match(/^(\d{1,2})[/-](\d{1,2})[/-](\d{4})/); // 29/06/2026 of 29-06-2026
    if (m) return new Date(parseInt(m[3], 10), parseInt(m[2], 10) - 1, parseInt(m[1], 10));

    m = text.match(/(\d{1,2})\s+([A-Za-z]{3,})\s+(\d{4})/); // "29 Jun 2026 - 12:05"
    if (m) {
      const months = { jan:0,feb:1,mar:2,apr:3,may:4,jun:5,jul:6,aug:7,sep:8,oct:9,nov:10,dec:11 };
      const mon = months[m[2].slice(0, 3).toLowerCase()];
      if (mon !== undefined) return new Date(parseInt(m[3], 10), mon, parseInt(m[1], 10));
    }
    return null;
  }

  // Officiële SimBrief-velden 'deph' (uur) en 'depm' (minuut) uitlezen en
  // combineren tot minuten-sinds-middernacht. Werkt met zowel <select> als
  // tekst/number-invoer, want readKey() pakt altijd .value/.textContent.
  function getDeparturMinutesFromSplitFields() {
    const h = readKey('deph', '');
    const min = readKey('depm', '');
    if (h === '' || min === '') return null;
    const hh = parseInt(h, 10);
    const mm = parseInt(min, 10);
    if (isNaN(hh) || isNaN(mm)) return null;
    return ((hh * 60 + mm) % 1440 + 1440) % 1440;
  }

  // Weekdag als AirLabs-code (mon/tue/.../sun).
  function weekdayCode(d) {
    return ['sun','mon','tue','wed','thu','fri','sat'][d.getDay()];
  }

  // Circulair tijdverschil in minuten (23:50 vs 00:10 = 20 min).
  function circDiff(a, b) {
    let d = Math.abs(a - b) % 1440;
    return Math.min(d, 1440 - d);
  }

  // ----------------------------------------------------------------------
  // Tarmac house style: colours from TarmacXP/brand/brand.json, icons from the
  // TarmacXP icon set as inline SVG (nothing is loaded from elsewhere).
  // ----------------------------------------------------------------------
  const BRAND = {
    navyTop: '#16243F', navyBottom: '#0A0F1C', edge: '#2C4170', panelHi: '#1E2C4A',
    blue: '#1E8CFF', blueDark: '#0F5FD6', routeA: '#0FB5E8', routeB: '#3D8BFF',
    yellow: '#FFB323', ink: '#EDFAFF', grey: '#B3BCBD',
  };
  const ICONS = {
    // brand icons: start (made by tools/brand_icons.py, do not edit)
    sync: ["svg",{"viewBox":"0 0 512 512","width":"512","height":"512"},["defs",{},["linearGradient",{"id":"bg","x1":"0","y1":"0","x2":"0","y2":"1"},["stop",{"offset":"0","stop-color":"#16243F"}],["stop",{"offset":"1","stop-color":"#0A0F1C"}]],["linearGradient",{"id":"rt","x1":"0","y1":"1","x2":"1","y2":"0"},["stop",{"offset":"0","stop-color":"#0FB5E8"}],["stop",{"offset":"1","stop-color":"#3D8BFF"}]],["filter",{"id":"gl","x":"-30%","y":"-30%","width":"160%","height":"160%"},["feGaussianBlur",{"stdDeviation":"8"}],["feComponentTransfer",{"result":"b"},["feFuncA",{"type":"linear","slope":"1.7","intercept":"-.5"}]],["feMerge",{},["feMergeNode",{"in":"b"}],["feMergeNode",{"in":"SourceGraphic"}]]],["clipPath",{"id":"c"},["rect",{"width":"512","height":"512","rx":"112"}]],["radialGradient",{"id":"fd","cx":"256","cy":"256","r":"256","gradientUnits":"userSpaceOnUse"},["stop",{"offset":".75","stop-color":"#fff"}],["stop",{"offset":".97","stop-color":"#000"}]],["filter",{"id":"ko","x":"-20%","y":"-20%","width":"140%","height":"140%"},["feMorphology",{"in":"SourceAlpha","operator":"dilate","radius":"8"}]],["filter",{"id":"sf"},["feGaussianBlur",{"stdDeviation":".6"}]],["mask",{"id":"m","maskUnits":"userSpaceOnUse","x":"0","y":"0","width":"512","height":"512"},["rect",{"width":"512","height":"512","fill":"url(#fd)"}],["g",{"filter":"url(#ko)"},["g",{"filter":"url(#gl)"},["rect",{"x":"140","y":"100","width":"232","height":"330","rx":"30","fill":"none","stroke":"#EDFAFF","stroke-width":"26"}],["rect",{"x":"196","y":"74","width":"120","height":"56","rx":"18","fill":"#EDFAFF"}],["polyline",{"points":"200,370 236,286 296,250 312,170","fill":"none","stroke":"url(#rt)","stroke-width":"18","stroke-linecap":"round","stroke-linejoin":"round"}],["circle",{"cx":"200","cy":"370","r":"17","fill":"#FFB323"}],["circle",{"cx":"236","cy":"286","r":"12","fill":"#EDFAFF"}],["circle",{"cx":"296","cy":"250","r":"12","fill":"#EDFAFF"}],["circle",{"cx":"312","cy":"170","r":"17","fill":"#FFB323"}]]]]],["g",{"clip-path":"url(#c)"},["rect",{"width":"512","height":"512","fill":"url(#bg)"}],["g",{"mask":"url(#m)","opacity":".9"},["g",{"filter":"url(#sf)"},["path",{"d":"M0 560 C 140 288, 265 145, 560 110","fill":"none","stroke":"#FFB323","stroke-width":"12"}],["path",{"d":"M140 560 C 140 372, 335 285, 560 250","fill":"none","stroke":"#FFB323","stroke-width":"12"}]]],["g",{"filter":"url(#gl)"},["rect",{"x":"140","y":"100","width":"232","height":"330","rx":"30","fill":"none","stroke":"#EDFAFF","stroke-width":"26"}],["rect",{"x":"196","y":"74","width":"120","height":"56","rx":"18","fill":"#EDFAFF"}],["polyline",{"points":"200,370 236,286 296,250 312,170","fill":"none","stroke":"url(#rt)","stroke-width":"18","stroke-linecap":"round","stroke-linejoin":"round"}],["circle",{"cx":"200","cy":"370","r":"17","fill":"#FFB323"}],["circle",{"cx":"236","cy":"286","r":"12","fill":"#EDFAFF"}],["circle",{"cx":"296","cy":"250","r":"12","fill":"#EDFAFF"}],["circle",{"cx":"312","cy":"170","r":"17","fill":"#FFB323"}]]]],
    flight: ["svg",{"viewBox":"0 0 512 512","width":"512","height":"512"},["defs",{},["linearGradient",{"id":"bg","x1":"0","y1":"0","x2":"0","y2":"1"},["stop",{"offset":"0","stop-color":"#16243F"}],["stop",{"offset":"1","stop-color":"#0A0F1C"}]],["linearGradient",{"id":"rt","x1":"0","y1":"1","x2":"1","y2":"0"},["stop",{"offset":"0","stop-color":"#0FB5E8"}],["stop",{"offset":"1","stop-color":"#3D8BFF"}]],["filter",{"id":"gl","x":"-30%","y":"-30%","width":"160%","height":"160%"},["feGaussianBlur",{"stdDeviation":"7","result":"b"}],["feMerge",{},["feMergeNode",{"in":"b"}],["feMergeNode",{"in":"SourceGraphic"}]]],["clipPath",{"id":"c"},["rect",{"width":"512","height":"512","rx":"112"}]]],["g",{"clip-path":"url(#c)"},["rect",{"width":"512","height":"512","fill":"url(#bg)"}],["path",{"d":"M130 70 L320 70 L392 142 L392 442 L130 442 Z","fill":"none","stroke":"#EDFAFF","stroke-width":"26","stroke-linecap":"round","stroke-linejoin":"round","filter":"url(#gl)"}],["path",{"d":"M180 180 L330 180 M180 250 L330 250 M180 320 L280 320","fill":"none","stroke":"#EDFAFF","stroke-width":"16","stroke-linecap":"round","opacity":".6"}],["path",{"d":"M300 360 L340 400 L430 300","fill":"none","stroke":"url(#rt)","stroke-width":"26","stroke-linecap":"round","stroke-linejoin":"round","filter":"url(#gl)"}]],["rect",{"x":"1.5","y":"1.5","width":"509","height":"509","rx":"110","fill":"none","stroke":"#2C4170","stroke-width":"3"}]],
    log: ["svg",{"viewBox":"0 0 512 512","width":"512","height":"512"},["defs",{},["linearGradient",{"id":"bg","x1":"0","y1":"0","x2":"0","y2":"1"},["stop",{"offset":"0","stop-color":"#16243F"}],["stop",{"offset":"1","stop-color":"#0A0F1C"}]],["linearGradient",{"id":"rt","x1":"0","y1":"1","x2":"1","y2":"0"},["stop",{"offset":"0","stop-color":"#0FB5E8"}],["stop",{"offset":"1","stop-color":"#3D8BFF"}]],["filter",{"id":"gl","x":"-30%","y":"-30%","width":"160%","height":"160%"},["feGaussianBlur",{"stdDeviation":"7","result":"b"}],["feMerge",{},["feMergeNode",{"in":"b"}],["feMergeNode",{"in":"SourceGraphic"}]]],["clipPath",{"id":"c"},["rect",{"width":"512","height":"512","rx":"112"}]]],["g",{"clip-path":"url(#c)"},["rect",{"width":"512","height":"512","fill":"url(#bg)"}],["path",{"d":"M96 120 L416 120 M96 196 L210 196 M96 272 L180 272 M96 348 L210 348","fill":"none","stroke":"#EDFAFF","stroke-width":"16","stroke-linecap":"round","opacity":".6"}],["circle",{"cx":"300","cy":"272","r":"86","fill":"none","stroke":"#EDFAFF","stroke-width":"26","stroke-linecap":"round","stroke-linejoin":"round","filter":"url(#gl)"}],["path",{"d":"M364 336 L430 402","fill":"none","stroke":"url(#rt)","stroke-width":"26","stroke-linecap":"round","stroke-linejoin":"round","filter":"url(#gl)"}]],["rect",{"x":"1.5","y":"1.5","width":"509","height":"509","rx":"110","fill":"none","stroke":"#2C4170","stroke-width":"3"}]],
    key: ["svg",{"viewBox":"0 0 512 512","width":"512","height":"512"},["defs",{},["linearGradient",{"id":"bg","x1":"0","y1":"0","x2":"0","y2":"1"},["stop",{"offset":"0","stop-color":"#16243F"}],["stop",{"offset":"1","stop-color":"#0A0F1C"}]],["linearGradient",{"id":"rt","x1":"0","y1":"1","x2":"1","y2":"0"},["stop",{"offset":"0","stop-color":"#0FB5E8"}],["stop",{"offset":"1","stop-color":"#3D8BFF"}]],["filter",{"id":"gl","x":"-30%","y":"-30%","width":"160%","height":"160%"},["feGaussianBlur",{"stdDeviation":"7","result":"b"}],["feMerge",{},["feMergeNode",{"in":"b"}],["feMergeNode",{"in":"SourceGraphic"}]]],["clipPath",{"id":"c"},["rect",{"width":"512","height":"512","rx":"112"}]]],["g",{"clip-path":"url(#c)"},["rect",{"width":"512","height":"512","fill":"url(#bg)"}],["circle",{"cx":"176","cy":"336","r":"84","fill":"none","stroke":"#EDFAFF","stroke-width":"26","stroke-linecap":"round","stroke-linejoin":"round","filter":"url(#gl)"}],["path",{"d":"M238 274 L410 102 M338 174 L392 228 M396 116 L436 156","fill":"none","stroke":"url(#rt)","stroke-width":"26","stroke-linecap":"round","stroke-linejoin":"round","filter":"url(#gl)"}]],["rect",{"x":"1.5","y":"1.5","width":"509","height":"509","rx":"110","fill":"none","stroke":"#2C4170","stroke-width":"3"}]],
    mode: ["svg",{"viewBox":"0 0 512 512","width":"512","height":"512"},["defs",{},["linearGradient",{"id":"bg","x1":"0","y1":"0","x2":"0","y2":"1"},["stop",{"offset":"0","stop-color":"#16243F"}],["stop",{"offset":"1","stop-color":"#0A0F1C"}]],["linearGradient",{"id":"rt","x1":"0","y1":"1","x2":"1","y2":"0"},["stop",{"offset":"0","stop-color":"#0FB5E8"}],["stop",{"offset":"1","stop-color":"#3D8BFF"}]],["filter",{"id":"gl","x":"-30%","y":"-30%","width":"160%","height":"160%"},["feGaussianBlur",{"stdDeviation":"7","result":"b"}],["feMerge",{},["feMergeNode",{"in":"b"}],["feMergeNode",{"in":"SourceGraphic"}]]],["clipPath",{"id":"c"},["rect",{"width":"512","height":"512","rx":"112"}]]],["g",{"clip-path":"url(#c)"},["rect",{"width":"512","height":"512","fill":"url(#bg)"}],["path",{"d":"M256 90 L256 440","fill":"none","stroke":"#EDFAFF","stroke-width":"26","stroke-linecap":"round","stroke-linejoin":"round","filter":"url(#gl)"}],["path",{"d":"M256 130 L390 130 L430 170 L390 210 L256 210 Z","fill":"none","stroke":"url(#rt)","stroke-width":"26","stroke-linecap":"round","stroke-linejoin":"round","filter":"url(#gl)"}],["path",{"d":"M256 250 L122 250 L82 290 L122 330 L256 330 Z","fill":"none","stroke":"#EDFAFF","stroke-width":"26","stroke-linecap":"round","stroke-linejoin":"round","filter":"url(#gl)"}],["path",{"d":"M200 440 L312 440","fill":"none","stroke":"#EDFAFF","stroke-width":"26","stroke-linecap":"round","stroke-linejoin":"round","filter":"url(#gl)"}]],["rect",{"x":"1.5","y":"1.5","width":"509","height":"509","rx":"110","fill":"none","stroke":"#2C4170","stroke-width":"3"}]],
    // brand icons: end
  };
  let iconCount = 0;

  // Builds a brand icon; every copy gets its own ids, so removing one never breaks another.
  function icon(name, size) {
    const prefix = 'sbrf' + (++iconCount) + '-';
    const build = (part) => {
      const node = document.createElementNS('http://www.w3.org/2000/svg', part[0]);
      Object.keys(part[1]).forEach((k) => {
        const value = part[1][k].replace(/url\(#/g, 'url(#' + prefix);
        node.setAttribute(k, k === 'id' ? prefix + value : value);
      });
      part.slice(2).forEach((child) => node.appendChild(build(child)));
      return node;
    };
    const svg = build(ICONS[name]);
    svg.setAttribute('aria-hidden', 'true');
    Object.assign(svg.style, { width: size + 'px', height: size + 'px', flex: 'none', display: 'block' });
    return svg;
  }

  // Hover, focus and placeholder cannot be set as inline styles.
  function addBrandStyle() {
    if (document.getElementById('tsync-style')) return;
    const style = document.createElement('style');
    style.id = 'tsync-style';
    style.textContent = '.tsync-b:hover{filter:brightness(1.25)}'
      + '.tsync-b:focus-visible,#tsync-airline-pref:focus{outline:2px solid ' + BRAND.yellow + '!important;outline-offset:1px}'
      + '#tsync-airline-pref::placeholder{color:' + BRAND.grey + '!important;opacity:1}';
    document.head.appendChild(style);
  }

  // One look for every button: icon (or null) + label. primary = the blue main button.
  function brandButton(btn, iconName, label, primary) {
    btn.type = 'button';
    btn.classList.add('tsync-b');
    Object.assign(btn.style, {
      display: 'inline-flex', alignItems: 'center', gap: '7px', height: '32px', boxSizing: 'border-box', margin: '0',
      padding: iconName ? '0 10px 0 4px' : '0 10px', fontSize: '11px', fontWeight: '600', lineHeight: '1', whiteSpace: 'nowrap', textTransform: 'none',
      background: primary ? 'linear-gradient(' + BRAND.blue + ',' + BRAND.blueDark + ')' : BRAND.navyTop,
      color: BRAND.ink, border: '1px solid ' + (primary ? BRAND.blue : BRAND.edge),
      borderRadius: '6px', boxShadow: '0 2px 6px rgba(0,0,0,.3)', cursor: 'pointer',
    });
    const text = document.createElement('span');
    text.className = 'tsync-label';
    text.textContent = label;
    btn.replaceChildren(...(iconName ? [icon(iconName, 24)] : []), text);
  }

  function setButtonLabel(btn, label) {
    btn.querySelector('.tsync-label').textContent = label;
  }

  // Toont een keuzelijst (knoppen, geen typen nodig) als er meerdere vluchten
  // in aanmerking komen. Geeft de gekozen rij terug, of null bij annuleren
  // (dan valt de aanroeper terug op automatisch kiezen).
  function showFlightPicker(rows) {
    return new Promise((resolve) => {
      const overlay = document.createElement('div');
      Object.assign(overlay.style, {
        position: 'fixed', inset: '0', background: 'rgba(5,8,15,.7)',
        zIndex: 100000, display: 'flex', alignItems: 'center', justifyContent: 'center',
      });

      const panel = document.createElement('div');
      Object.assign(panel.style, {
        background: 'linear-gradient(' + BRAND.navyTop + ',' + BRAND.navyBottom + ')', color: BRAND.ink,
        border: '1px solid ' + BRAND.edge, borderRadius: '10px', padding: '16px',
        maxWidth: '92vw', maxHeight: '80vh', overflowY: 'auto', minWidth: '320px',
        fontFamily: 'sans-serif', boxShadow: '0 4px 20px rgba(0,0,0,.4)',
      });

      const titleRow = document.createElement('div');
      Object.assign(titleRow.style, {
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px',
      });
      const title = document.createElement('div');
      title.textContent = 'Choose a flight (' + rows.length + ' found):';
      Object.assign(title.style, { fontWeight: '700', fontSize: '15px', flex: '1', marginLeft: '10px' });
      titleRow.appendChild(icon('sync', 30));
      titleRow.appendChild(title);

      // Explicit close button (X) — cancels completely, fills in nothing.
      const closeX = document.createElement('button');
      closeX.textContent = '✕';
      closeX.title = 'Close (fill in nothing)';
      Object.assign(closeX.style, {
        border: 'none', background: 'transparent', fontSize: '18px', lineHeight: '1',
        cursor: 'pointer', color: BRAND.grey, padding: '0 0 0 12px',
      });
      titleRow.appendChild(closeX);
      panel.appendChild(titleRow);

      function cleanup() {
        overlay.remove();
        document.removeEventListener('keydown', onKeyDown);
      }
      function onKeyDown(e) {
        if (e.key === 'Escape') { cleanup(); resolve('CANCEL'); }
      }
      document.addEventListener('keydown', onKeyDown);

      // Klik op de donkere achtergrond (buiten het paneel) = ook annuleren.
      overlay.addEventListener('click', (e) => {
        if (e.target === overlay) { cleanup(); resolve('CANCEL'); }
      });
      closeX.addEventListener('click', () => { cleanup(); resolve('CANCEL'); });

      rows.forEach((r) => {
        const code = r.flight_iata || r.flight_icao || '?';
        const dep = r.dep_time_utc || r.dep_time || '?';
        const arr = r.arr_time_utc || r.arr_time || '?';
        const btn = document.createElement('button');
        btn.textContent = code + '  |  dep ' + dep + ' -> arr ' + arr + (r.status ? '  |  ' + r.status : '');
        Object.assign(btn.style, {
          display: 'block', width: '100%', textAlign: 'left', marginBottom: '6px',
          padding: '9px 12px', border: '1px solid ' + BRAND.edge, borderRadius: '6px',
          background: BRAND.panelHi, color: BRAND.ink, cursor: 'pointer', fontSize: '13px',
        });
        btn.classList.add('tsync-b');
        btn.addEventListener('click', () => { cleanup(); resolve(r); });
        panel.appendChild(btn);
      });

      const autoBtn = document.createElement('button');
      brandButton(autoBtn, null, 'Choose automatically', true);
      Object.assign(autoBtn.style, { width: '100%', height: '36px', marginTop: '8px', justifyContent: 'center', fontSize: '13px' });
      autoBtn.addEventListener('click', () => { cleanup(); resolve('AUTO'); });
      panel.appendChild(autoBtn);

      const cancelBtn = document.createElement('button');
      brandButton(cancelBtn, null, 'Cancel (fill in nothing)', false);
      Object.assign(cancelBtn.style, { width: '100%', height: '36px', marginTop: '8px', justifyContent: 'center', fontSize: '13px' });
      cancelBtn.addEventListener('click', () => { cleanup(); resolve('CANCEL'); });
      panel.appendChild(cancelBtn);

      overlay.appendChild(panel);
      document.body.appendChild(overlay);
    });
  }

  async function pickFlight(rows, airlineIata, depMinutes, weekday) {
    if (!rows || !rows.length) return null;

    // Log alle kandidaten zodat we kunnen controleren.
    console.log('[SBRF] Candidates:', rows.map(r => ({
      f: r.flight_iata,
      al: r.airline_iata,
      dep: r.dep_time, dep_utc: r.dep_time_utc, days: r.days,
    })));

    // Primair zoeken op route (dep/arr). `airlineIata` komt hier ALLEEN van de
    // losse, expliciete voorkeurs-airline (knoppenbalk) — nooit van SimBrief's
    // eigen Airline-veld, dus geen "plakkerig" terugkoppel-effect meer.
    // CONFIG.strictAirline: true = harde eis (niets anders wordt getoond).
    // strictAirline: false (standaard) = voorkeur met terugval: toon eerst
    // alleen matches voor de voorkeursairline; zijn die er niet, toon dan
    // gewoon alle airlines op de route.
    // Vergelijk zowel met de IATA-code (r.airline_iata, bv "KL") als de
    // ICAO-code (r.airline_icao, bv "KLM") — de gebruiker kan beide invullen.
    function matchesAirline(r, code) {
      const u = code.toUpperCase();
      return (r.airline_iata || '').toUpperCase() === u
        || (r.airline_icao || '').toUpperCase() === u;
    }

    let pool = rows;
    if (airlineIata && CONFIG.strictAirline) {
      pool = rows.filter(r => matchesAirline(r, airlineIata));
      if (!pool.length) {
        console.log('[SBRF] No exact airline match for', airlineIata, '-> skipped.');
        return null;
      }
    } else if (airlineIata) {
      const f = rows.filter(r => matchesAirline(r, airlineIata));
      if (f.length) pool = f;
    }

    // Dan op weekdag (alleen als de data days bevat, bv routes-endpoint).
    if (weekday) {
      const f = pool.filter(r => Array.isArray(r.days) && r.days.includes(weekday));
      if (f.length) pool = f;
    }

    if (pool.length === 1) return pool[0];

    // Meerdere kandidaten -> laat de gebruiker kiezen via een knoppenlijst
    // (geen prompt/typen nodig). "CANCEL" (X, Escape, klik buiten paneel, of
    // de Annuleren-knop) breekt de HELE actie af — vult niets in. "AUTO" valt
    // terug op de automatische keuzestrategie hieronder.
    if (pool.length > 1) {
      const chosen = await showFlightPicker(pool);
      if (chosen === 'CANCEL') return 'CANCEL';
      if (chosen && chosen !== 'AUTO') return chosen;
      console.log('[SBRF] User chose "automatic" -> falling back to', CONFIG.pickStrategy);
    }

    if (CONFIG.pickStrategy === 'first') return pool[0];

    if (CONFIG.pickStrategy === 'timeMatch' && depMinutes != null) {
      let best = null, bestDiff = Infinity;
      for (const r of pool) {
        const t = toMinutes(CONFIG.simbriefTimeIsUtc ? r.dep_time_utc : r.dep_time);
        if (t == null) continue;
        const diff = circDiff(t, depMinutes);
        if (diff < bestDiff) { bestDiff = diff; best = r; }
      }
      if (best) {
        console.log('[SBRF] Best time match, diff', bestDiff, 'min ->', best.flight_iata);
        return best;
      }
    }

    // fallback
    return pool[0];
  }

  // Split een vluchtcode (bv. "KL643", "9W1234", "KLM643") in airline-code en
  // vluchtnummer. Airline-code is 2 tekens (IATA, mag een cijfer bevatten,
  // bv. 9W/5J/U2) of 3 tekens (ICAO, altijd drie letters). De rest is altijd
  // het vluchtnummer.
  function splitAirlineAndNumber(rawCode) {
    const code = String(rawCode || '').toUpperCase().replace(/\s+/g, '');
    if (!code) return { airline: '', number: '' };

    const three = code.slice(0, 3);
    const restAfterThree = code.slice(3);
    if (/^[A-Z]{3}$/.test(three) && /^\d{1,4}$/.test(restAfterThree)) {
      return { airline: three, number: restAfterThree };
    }

    const two = code.slice(0, 2);
    const restAfterTwo = code.slice(2);
    if (/^\d{1,4}$/.test(restAfterTwo)) {
      return { airline: two, number: restAfterTwo };
    }

    // Terugval: pak alle niet-cijfers vooraan (max 3) als airline, de cijfers erna als nummer.
    const m = code.match(/^([A-Z0-9]{2,3}?)(\d{1,4})$/);
    if (m) return { airline: m[1], number: m[2] };
    return { airline: two, number: restAfterTwo };
  }

  // Eén richting opvragen bij AirLabs. Geeft {ok, number, airline, count, raw} of {ok:false}.
  async function queryDirection(dep, arr, airline, depMinutes, weekday, apiKey) {
    const url = buildUrl(dep, arr, airline, apiKey);
    console.log('[SBRF] AirLabs call:', dep, '->', arr, url.replace(apiKey, '***'));

    let data;
    try {
      const res = await fetch(url, { method: 'GET' });
      data = await res.json();
    } catch (e) {
      console.error('[SBRF] Fetch failed (probably CORS/iOS):', e);
      return { ok: false, reason: 'CORS/network', fatal: true };
    }
    if (data && data.error) {
      console.error('[SBRF] AirLabs error:', data.error);
      // Alleen bij een key-gerelateerde fout de "wijzig key"-knop weer tonen;
      // andere fouten (bv. geen resultaten) zeggen niets over de key zelf.
      const code = (data.error.code || '').toLowerCase();
      if (code.indexOf('api_key') !== -1 || code.indexOf('key') !== -1) {
        localStorage.setItem(LS_KEY_STATUS, 'error');
      }
      return { ok: false, reason: data.error.message || 'API error' };
    }

    // Elke geslaagde (foutloze) AirLabs-respons bewijst dat de key werkt.
    localStorage.setItem(LS_KEY_STATUS, 'ok');

    const rows = (data && data.response) || [];
    const pick = await pickFlight(rows, airline, depMinutes, weekday);
    if (pick === 'CANCEL') return { ok: false, reason: 'cancelled by user', cancelled: true };
    if (!pick) return { ok: false, reason: 'no flight' };

    // Neem flight_iata, anders flight_icao. Split airline (2-3 tekens) / nummer (de rest).
    const code = (pick.flight_iata || pick.flight_icao || '').toUpperCase().replace(/\s+/g, '');
    if (!code) return { ok: false, reason: 'no flight code in data' };
    const { airline: al, number } = splitAirlineAndNumber(code);
    if (!number) return { ok: false, reason: 'no flight number in "' + code + '"' };

    return {
      ok: true,
      number,
      airline: (al || pick.airline_iata || pick.airline_icao || airline || '').toUpperCase(),
      count: rows.length,
      raw: pick, // <-- volledige AirLabs-rij (terminal/gate/baggage/status/delay)
    };
  }

  // Pariteit omklappen (even<->oneven): n + parityFlip.
  function flipParity(numStr) {
    const n = parseInt(numStr, 10);
    if (isNaN(n)) return numStr;
    return String(n + CONFIG.parityFlip);
  }

  // SBRF-formaat: [jaarcijfer][dag-van-maand][maandletter A-L].
  function sbrfNumber(depDate) {
    if (!depDate) return null;
    const y = String(depDate.getFullYear()).slice(-CONFIG.sbrfYearDigits);
    let d = String(depDate.getDate());
    if (CONFIG.sbrfPadDayTo2) d = d.padStart(2, '0');
    const letter = String.fromCharCode(65 + depDate.getMonth());
    return y + d + letter;
  }

  // De volledige cascade.
  async function resolve(apiKey) {
    // Diagnose: wat leest hij per veld?
    console.log('[SBRF] Field check:',
      'Airline=', JSON.stringify(readKey('airline', CONFIG.airlineLabel)),
      '| FlightNumber=', JSON.stringify(readKey('flightNumber', CONFIG.flightNumberLabel)),
      '| Depart=', JSON.stringify(readKey('depart', CONFIG.departLabel)),
      '| Arrive=', JSON.stringify(readKey('arrive', CONFIG.arriveLabel)));

    // Voor het zoeken/filteren gebruiken we UITSLUITEND de losse voorkeurs-
    // airline (knoppenbalk) — NIET het SimBrief Airline-veld zelf, want het
    // script schrijft daar ook naar toe. Zou het dat veld weer als filter
    // gebruiken, dan pakt het telkens zijn eigen vorige uitkomst ("plakkerig"
    // effect). Leeg = geen voorkeur = alle airlines doen mee.
    const airline = getPreferredAirline();
    const dep = readKey('depart', CONFIG.departLabel).toUpperCase();
    const arr = readKey('arrive', CONFIG.arriveLabel).toUpperCase();

    // Vertrektijd: op de echte dispatch-pagina zit dit gewoon in het 'date'-veld
    // als samengestelde tekst (bv. "01 Jul 2026 - 14:20") — datum én tijd samen.
    // 'deph'/'depm' bestaan daar niet (dat was een verkeerde aanname op basis
    // van de Navigraph-developerdocs voor externe formulier-integraties, niet
    // de live site zelf). Volgorde: eerst deph/depm (als ze ooit wél bestaan),
    // dan de tijd uit het 'date'-veld zelf, en als laatste terugval op het oude
    // losse "Departure Time"-label.
    const dateText = readKey('date', '');
    let depMinutes = getDeparturMinutesFromSplitFields();
    let depDate = parseDate(dateText);

    if (depMinutes == null) depMinutes = toMinutes(dateText);

    if (depMinutes == null || depDate == null) {
      const depTimeText = readKey('departureTime', CONFIG.departureTimeLabel);
      if (depMinutes == null) depMinutes = toMinutes(depTimeText);
      if (depDate == null) depDate = parseDate(depTimeText);
    }

    const weekday = depDate ? weekdayCode(depDate) : null;
    console.log('[SBRF] Departure: date=', JSON.stringify(dateText), '-> minutes=', depMinutes, ', weekday=', weekday);

    if (!dep || !arr) {
      if (CONFIG.enableSbrfFallback) {
        const n = sbrfNumber(depDate);
        if (n) return { ok: true, value: n, airline, source: 'sbrf' };
      }
      return { ok: false, reason: 'Depart/Arrive empty' };
    }

    // --- Scenario 1: echte vlucht voor déze dep->arr ---
    const fwd = await queryDirection(dep, arr, airline, depMinutes, weekday, apiKey);
    if (fwd.cancelled) return { ok: false, reason: 'cancelled by user' };
    if (fwd.ok) {
      return { ok: true, value: fwd.number, airline: fwd.airline, source: 'airlabs', count: fwd.count, raw: fwd.raw };
    }

    // --- Scenario 2: niets voor deze richting, wel voor de omgekeerde -> pariteit omklappen ---
    if (CONFIG.enableReverseFallback && !fwd.fatal) {
      const rev = await queryDirection(arr, dep, airline, depMinutes, weekday, apiKey);
      if (rev.cancelled) return { ok: false, reason: 'cancelled by user' };
      if (rev.ok) {
        const flipped = flipParity(rev.number);
        console.log('[SBRF] Reverse direction', rev.number, '-> parity flip', flipped);
        return { ok: true, value: flipped, airline: rev.airline, source: 'reverse' };
      }
    }

    // --- Scenario 3: niets gevonden -> SBRF-formaat ---
    if (CONFIG.enableSbrfFallback) {
      const n = sbrfNumber(depDate);
      if (n) {
        console.log('[SBRF] Nothing found -> SBRF', n);
        return { ok: true, value: n, airline, source: 'sbrf' };
      }
    }

    return { ok: false, reason: fwd.reason || 'nothing found' };
  }

  // Draait X-Plane met de TarmacSync-plugin, dan kiest die een stand uit de eigen
  // scenery die past bij het toestel en de airline. Geeft de naam, of '' (X-Plane uit,
  // niets passends, of een extensie zonder GM_xmlhttpRequest).
  function pluginStand(icao, airline) {
    if (typeof GM_xmlhttpRequest !== 'function' || !/^[A-Z0-9]{4}$/.test(icao || '')) return Promise.resolve('');
    const field = document.querySelector('[name="type"], #type, [name="basetype"]');
    const text = field ? [field.value, field.selectedOptions && field.selectedOptions[0] && field.selectedOptions[0].textContent].join(' ') : '';
    const type = (text.toUpperCase().match(/\b[A-Z][A-Z0-9]{2,3}\b/) || [''])[0];
    return new Promise((done) => {
      const none = () => done('');
      GM_xmlhttpRequest({
        method: 'GET', timeout: 8000,
        url: 'http://127.0.0.1:8737/stand.json?' + new URLSearchParams({ icao, type, airline: airline || '' }),
        onload: (res) => {
          try { done(res.status === 200 ? String(JSON.parse(res.responseText).stand || '').trim() : ''); } catch (e) { none(); }
        },
        onerror: none, ontimeout: none, onabort: none
      });
    });
  }

  // Een echte gate van een vliegveld uit OpenStreetMap. Gates gaan voor
  // parking positions. Geeft {ref, terminal} of null (geen data, geen verbinding).
  async function osmGate(icao) {
    if (!/^[A-Z0-9]{4}$/.test(icao || '')) return null;
    const q = '[out:json][timeout:20];area["icao"="' + icao + '"]["aeroway"="aerodrome"]->.a;'
      + '(nwr(area.a)["aeroway"~"^(gate|parking_position)$"]["ref"];);out tags;';
    try {
      const res = await fetch('https://overpass-api.de/api/interpreter', {
        method: 'POST', body: 'data=' + encodeURIComponent(q),
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' }
      });
      if (!res.ok) { console.warn('[SBRF] OpenStreetMap returned', res.status, 'for', icao); return null; }
      const els = ((await res.json()).elements || []).filter(e => e.tags && String(e.tags.ref || '').trim());
      const gates = els.filter(e => e.tags.aeroway === 'gate');
      const pool = gates.length ? gates : els;
      if (!pool.length) { console.warn('[SBRF] No gates in OpenStreetMap for', icao); return null; }
      const t = pool[Math.floor(Math.random() * pool.length)].tags;
      return { ref: String(t.ref).trim(), terminal: String(t.terminal || '').trim() };
    } catch (e) {
      console.warn('[SBRF] OpenStreetMap not reachable:', e);
      return null;
    }
  }

  async function apply() {
    const apiKey = getApiKey();
    if (!apiKey) {
      window.alert('No AirLabs API key set.\nClick the "Load key" button and paste your API key.');
      return { ok: false, reason: 'no API key' };
    }
    // Diagnose zonder de key zelf te loggen: lengte + eerste/laatste 2 tekens
    // (als tekencodes, zodat onzichtbare spaties/newlines/BOM zichtbaar worden).
    console.log('[SBRF] API key check: length=', apiKey.length,
      '| first2 codes=', JSON.stringify(Array.from(apiKey.slice(0, 2)).map(c => c.charCodeAt(0))),
      '| last2 codes=', JSON.stringify(Array.from(apiKey.slice(-2)).map(c => c.charCodeAt(0))));

    const fnField = getField('flightNumber', CONFIG.flightNumberLabel);
    if (!fnField) {
      console.warn('[SBRF] Flight Number field not found.');
      return { ok: false, reason: 'field not found' };
    }
    const r = await resolve(apiKey);
    if (!r.ok) return r;

    // Airline apart in het Airline-veld (alleen bij echte airline-bronnen).
    if (CONFIG.setAirlineField && r.airline && r.source !== 'sbrf') {
      const alField = getField('airline', CONFIG.airlineLabel);
      if (alField) setFieldValue(alField, r.airline);
    }

    setFieldValue(fnField, r.value);
    console.log('[SBRF] Flight Number:', r.value, '| source:', r.source);

    // Alleen bij scenario 1 (echte AirLabs-match voor déze dep->arr) hebben we
    // betrouwbare terminal/gate/baggage/status/delay-data voor deze vlucht.
    if (r.source === 'airlabs' && r.raw) {
      setDispatcherRemarks(r.raw, true);

      // Departure én Arrival (terminal + gate) ook in de remarks zetten, ook als
      // ze al in een eigen SimBrief-veld zijn ingevuld. Alleen wat beschikbaar is.
      const rmk = document.getElementById('manualrmk');
      if (rmk) {
        const val = (rawVal, key, label) => String(rawVal || readKey(key, label) || '').trim();
        const add = (tag, v, list) => { if (v && !rmk.value.includes(tag + ':')) list.push(tag + ': ' + v); };
        const dep = [];
        add('DepTerm', val(r.raw.dep_terminal, 'depTerminal', CONFIG.depTerminalLabel), dep);
        add('DepGate', val(r.raw.dep_gate, 'depGate', CONFIG.depGateLabel), dep);
        const arrLine = [];
        add('ArrTerm', val(r.raw.arr_terminal, 'arrTerminal', CONFIG.arrTerminalLabel), arrLine);
        add('ArrGate', val(r.raw.arr_gate, 'arrGate', CONFIG.arrGateLabel), arrLine);

        const lines = [rmk.value, dep.join(' | '), arrLine.join(' | ')];
        setFieldValue(rmk, lines.filter(Boolean).join('\n'));
      }

      // UITGESCHAKELD: het wijzigen van #date triggert SimBrief's eigen
      // onchange-handlers (checkdate_asp4/update_map_altnwx/updatedaynight),
      // die kennelijk andere velden (o.a. Flight Number) herberekenen/resetten.
      // Blijft uit tot duidelijk is hoe dat neveneffect te voorkomen is.
      // updateDepartureDateTime(r.raw);
    }

    // Geen gate van AirLabs? Dan kiest TarmacSync een gate die echt bestaat op dat
    // vliegveld. Aankomst: eerst een passende stand uit de scenery van X-Plane; anders uit
    // OpenStreetMap (aeroway=gate of parking_position met een ref). PICKED_GATES zegt de
    // plugin welke gates gekozen zijn en dus niet uit de echte vlucht komen.
    let osmArrGate = '';
    const picked = {};
    const osmRmk = document.getElementById('manualrmk');
    if (osmRmk) {
      for (const side of ['Dep', 'Arr']) {
        const known = side === 'Dep'
          ? (r.raw && r.raw.dep_gate) || readKey('depGate', CONFIG.depGateLabel)
          : (r.raw && r.raw.arr_gate) || readKey('arrGate', CONFIG.arrGateLabel);
        if (String(known || '').trim() || new RegExp('\\b' + side + 'Gate\\s*:', 'i').test(osmRmk.value)) continue;
        const icao = side === 'Dep'
          ? readKey('depart', CONFIG.departLabel).toUpperCase()
          : readKey('arrive', CONFIG.arriveLabel).toUpperCase();
        const own = side === 'Arr' ? await pluginStand(icao, (r.raw && r.raw.airline_icao) || r.airline) : '';
        const g = own ? { ref: own, terminal: '' } : await osmGate(icao);
        if (!g) continue;
        picked[side.toUpperCase()] = g.ref;
        const parts = [];
        if (g.terminal && !new RegExp('\\b' + side + 'Term\\s*:', 'i').test(osmRmk.value)) parts.push(side + 'Term: ' + g.terminal);
        parts.push(side + 'Gate: ' + g.ref);
        setFieldValue(osmRmk, (osmRmk.value ? osmRmk.value + '\n' : '') + parts.join(' | '));
        if (side === 'Arr') osmArrGate = g.ref;
        console.log('[SBRF] ' + side + 'Gate picked from ' + (own ? 'the X-Plane scenery' : 'OpenStreetMap') + ' for', icao + ':', g.ref);
      }
      const sides = Object.keys(picked);
      if (sides.length) {
        const old = osmRmk.value.match(/PICKED_GATES=([^;\n]*);?/);
        const keep = old ? old[1].split(',').filter((p) => p.trim() && !sides.includes(p.trim().slice(0, 3))) : [];
        const line = 'PICKED_GATES=' + keep.concat(sides.map((k) => k + ' ' + picked[k])).join(',') + ';';
        setFieldValue(osmRmk, old ? osmRmk.value.replace(old[0], line) : osmRmk.value + '\n' + line);
      }
    }

    // ARRIVAL_STAND-regel: automatisch gevuld met arr_gate als die beschikbaar is
    // (AirLabs of het Arrival Gate-veld). Is er nog geen gate, dan blijft hij leeg
    // zodat je de stand later zelf kunt invullen; een lege regel uit een eerdere
    // run wordt bijgewerkt zodra er wel een gate is.
    const stand = String((r.raw && r.raw.arr_gate) || readKey('arrGate', CONFIG.arrGateLabel) || osmArrGate || '').trim();
    const standRmk = document.getElementById('manualrmk');
    if (standRmk) {
      const standLine = 'ARRIVAL_STAND=' + stand + ';';
      const standRe = /ARRIVAL_STAND=[^;\n]*;?/;
      if (standRe.test(standRmk.value)) {
        if (stand) setFieldValue(standRmk, standRmk.value.replace(standRe, standLine));
      } else {
        setFieldValue(standRmk, (standRmk.value ? standRmk.value + '\n' : '') + standLine);
      }
    }

    return r;
  }

  // Zet "2026-07-01 17:15" (AirLabs-formaat) om naar "01Jul26 17:15" — het
  // formaat dat SimBrief's echte #date-veld verwacht (zie placeholder
  // "01Jan70 00:00": dag+maand(3 letters)+jaar(2 cijfers), spatie, tijd).
  function formatSimbriefDateTime(isoLikeText) {
    const m = String(isoLikeText || '').match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/);
    if (!m) return null;
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    const day = String(parseInt(m[3], 10)).padStart(2, '0');
    const monthName = months[parseInt(m[2], 10) - 1];
    if (!monthName) return null;
    const yy = m[1].slice(-2);
    return `${day}${monthName}${yy} ${m[4]}:${m[5]}`;
  }

  // Werk het Departure Time/EOBT-veld bij naar de werkelijke vertrektijd van
  // de gekozen AirLabs-vlucht, zodat het vluchtplan intern consistent is
  // (niet alleen het vluchtnummer klopt, ook de geplande tijd).
  function updateDepartureDateTime(flight) {
    const raw = CONFIG.simbriefTimeIsUtc ? flight.dep_time_utc : flight.dep_time;
    const formatted = formatSimbriefDateTime(raw);
    if (!formatted) {
      console.warn('[SBRF] Could not convert departure time for Departure Time:', raw);
      return;
    }
    const dateField = getField('date', '');
    if (!dateField) {
      console.warn('[SBRF] Departure Time/EOBT field not found — date/time not updated.');
      return;
    }
    setFieldValue(dateField, formatted);
    console.log('[SBRF] Departure Time/EOBT updated to:', formatted);
  }

  // ----------------------------------------------------------------------
  // Knoppenbalk
  // ----------------------------------------------------------------------
  // Eén flex-container in plaats van losse position:fixed-knoppen met
  // handmatige pixel-offsets — zo staat de tussenruimte altijd gelijk,
  // ongeacht de breedte van elke knop, en bepaalt de DOM-volgorde de
  // links-naar-rechts leesvolgorde (belangrijkste knop eerst/links).
  function getToolbar() {
    let bar = document.getElementById('tsync-toolbar');
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'tsync-toolbar';
      Object.assign(bar.style, {
        position: 'fixed', bottom: '100px', right: '16px', zIndex: 99999,
        display: 'flex', flexDirection: 'row', gap: '10px', alignItems: 'center',
      });
      const mark = document.createElement('span');
      mark.title = 'TarmacSync';
      mark.appendChild(icon('sync', 32));
      bar.appendChild(mark);
      addBrandStyle();
      document.body.appendChild(bar);
    }
    return bar;
  }

  // RFD (RealFlight Dispatcher) is de oude naam van dit script. Staat het er nog naast, dan
  // werken er twee tegelijk. Een script kan een ander script niet verwijderen (dat mag alleen
  // de gebruiker), dus: de knoppen van RFD verbergen en zeggen hoe het weg kan. RFD heeft de
  // id's sbrf-..., TarmacSync tsync-...; de API key en instellingen zijn dezelfde en blijven.
  const LS_RFD_LATER = 'tsync_rfd_later';
  function retireRfd() {
    if (document.getElementById('tsync-rfd-off') || !document.querySelector('#sbrf-toolbar, #sbrf-btn')) return;
    const off = document.createElement('style');
    off.id = 'tsync-rfd-off';
    off.textContent = '[id^="sbrf-"]{display:none!important}';
    document.head.appendChild(off);
    console.warn('[SBRF] Old RFD version found: its buttons are hidden.');
    if (sessionStorage.getItem(LS_RFD_LATER)) return;
    const box = document.createElement('div');
    box.id = 'tsync-rfd-note';
    Object.assign(box.style, {
      position: 'fixed', bottom: '146px', right: '16px', zIndex: 99999, width: '340px', boxSizing: 'border-box', padding: '14px 16px',
      background: BRAND.navyTop, color: BRAND.ink, border: '1px solid ' + BRAND.yellow, borderRadius: '10px',
      font: '13px/1.45 sans-serif', boxShadow: '0 4px 20px rgba(0,0,0,.4)',
    });
    const title = document.createElement('strong');
    title.textContent = 'Remove the old version (RFD)';
    const text = document.createElement('p');
    text.style.margin = '6px 0 10px';
    text.textContent = 'RFD - RealFlight Dispatcher is still installed next to TarmacSync. Its buttons are switched off. '
      + 'To remove it: click the Tampermonkey icon, open Dashboard, and click the bin at "RFD - RealFlight Dispatcher (for SimBrief)". '
      + 'Your API key and settings stay.';
    const later = document.createElement('button');
    brandButton(later, null, 'Later', false);
    later.addEventListener('click', () => { sessionStorage.setItem(LS_RFD_LATER, '1'); box.remove(); });
    box.append(title, text, later);
    document.body.appendChild(box);
  }

  function addButton() {
    if (document.getElementById('tsync-btn')) return;
    const btn = document.createElement('button');
    btn.id = 'tsync-btn';
    brandButton(btn, 'flight', 'Real Flights', true);
    btn.addEventListener('click', async () => {
      setButtonLabel(btn, '...');
      const r = await apply();
      setButtonLabel(btn, r.ok ? ('✓ ' + r.value) : ('x ' + (r.reason || 'error')));
      setTimeout(() => setButtonLabel(btn, 'Real Flights'), 2500);
    });
    getToolbar().appendChild(btn);
  }

  // Knop om alle verzamelde [SBRF]-logregels als debug.txt te downloaden
  // (via de normale browser-downloadfunctie), zodat je niet meer handmatig
  // console-tekst hoeft te kopiëren/plakken.
  function addDebugButton() {
    if (document.getElementById('tsync-debug-btn')) return;
    const btn = document.createElement('button');
    btn.id = 'tsync-debug-btn';
    brandButton(btn, 'log', 'Debug', false);
    btn.addEventListener('click', () => downloadDebugLog());
    getToolbar().appendChild(btn);
  }

  // Knopje om zelf te wisselen tussen 'schedules' (precies, max ~10u vooruit)
  // en 'routes' (weekdag-patroon, geen tijdslimiet) — kost per klik 1-2
  // queries (net als nu), in plaats van altijd beide endpoints te bevragen.
  function addEndpointModeButton() {
    let btn = document.getElementById('tsync-mode-btn');
    if (!btn) {
      btn = document.createElement('button');
      btn.id = 'tsync-mode-btn';
      brandButton(btn, 'mode', 'Mode:', false);
      const value = document.createElement('span');
      value.className = 'tsync-value';
      value.style.color = BRAND.yellow;
      btn.appendChild(value);
      btn.addEventListener('click', () => {
        setEndpointMode(getEndpointMode() === 'schedules' ? 'routes' : 'schedules');
        updateEndpointModeButtonLabel(btn);
      });
      getToolbar().appendChild(btn);
    }
    updateEndpointModeButtonLabel(btn);
  }

  function updateEndpointModeButtonLabel(btn) {
    const mode = getEndpointMode();
    btn.querySelector('.tsync-value').textContent = mode === 'routes' ? 'Routes' : 'Schedules';
    btn.title = mode === 'routes'
      ? 'Weekday pattern, no time limit, less precise. Click to switch to Schedules.'
      : 'Real current flight, max ~10h ahead. Click to switch to Routes.';
  }

  // Separate text field for the preferred airline (IATA, e.g. "KL", or ICAO,
  // e.g. "KLM"). Just a page input, no prompt() — that didn't work reliably
  // in earlier tests. Leave empty = no preference, all airlines are
  // considered. Saves on every change (input event), no separate "confirm"
  // button needed.
  function addPreferredAirlineInput() {
    if (document.getElementById('tsync-airline-pref')) return;
    const input = document.createElement('input');
    input.id = 'tsync-airline-pref';
    input.type = 'text';
    input.placeholder = 'Airline';
    input.value = getPreferredAirline();
    input.maxLength = 4;
    input.title = 'Preferred airline for the search (IATA e.g. KL, or ICAO e.g. KLM). Empty = all airlines.';
    Object.assign(input.style, {
      width: '84px', height: '32px', boxSizing: 'border-box', margin: '0', padding: '0 10px', fontSize: '11px', fontWeight: '600',
      textTransform: 'uppercase', border: '1px solid ' + BRAND.edge, borderRadius: '6px',
      background: BRAND.navyBottom, color: BRAND.ink, boxShadow: '0 2px 6px rgba(0,0,0,.3)',
    });
    input.addEventListener('input', () => setPreferredAirline(input.value));
    getToolbar().appendChild(input);
  }

  // Haal een API key uit tekstbestand-inhoud. Ondersteunt zowel een
  // "key=waarde" / "api_key=waarde" regel (bv. apikey.ini) als een
  // bestand dat alleen de kale key bevat.
  function extractApiKeyFromText(text) {
    if (!text) return '';
    const trimmed = String(text).trim();
    const m = trimmed.match(/api[_-]?key\s*[:=]\s*(\S+)/i);
    if (m) return m[1].trim();
    return trimmed.split(/\r?\n/)[0].trim();
  }

  // Knop om de API key te laden uit een lokaal tekstbestand (bv. apikey.ini)
  // via de standaard bestandskiezer van het besturingssysteem.
  // Nodig omdat een window.prompt()-invoerveld niet overal werkt/getoond wordt.
  // Bouwt de verborgen bestandskiezer + inleeslogica. onLoaded() wordt
  // aangeroepen na een succesvolle key-import (zodat de aanroeper de knop
  // eventueel kan vervangen/verkleinen).
  function createKeyFileInput(onLoaded) {
    const fileInput = document.createElement('input');
    fileInput.type = 'file';
    fileInput.accept = '.txt,.ini,.cfg,.json,.md';
    fileInput.style.display = 'none';
    fileInput.addEventListener('change', () => {
      const file = fileInput.files && fileInput.files[0];
      fileInput.value = '';
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        if (/^\s*\{\\rtf/.test(reader.result)) {
          window.alert('"' + file.name + '" is an RTF file, that does not work.\nSave it as plain text (.txt), or paste your key in the field.');
          return;
        }
        const key = extractApiKeyFromText(reader.result);
        if (key) {
          setApiKey(key);
          window.alert('AirLabs API key saved from file: ' + file.name);
          if (onLoaded) onLoaded();
        } else {
          window.alert('Could not find an API key in "' + file.name + '".');
        }
      };
      reader.onerror = () => window.alert('Could not read the file.');
      reader.readAsText(file);
    });
    document.body.appendChild(fileInput);
    return fileInput;
  }

  // Venster voor de key: plakken en opslaan, of een bestand kiezen. Een oude
  // key blijft staan tot er een nieuwe is (Cancel verandert dus niets).
  function openKeyDialog(fileInput, onSaved) {
    const old = document.getElementById('tsync-key-dialog');
    if (old) old.remove();
    const dlg = document.createElement('dialog');
    dlg.id = 'tsync-key-dialog';
    dlg.setAttribute('aria-labelledby', 'tsync-key-title');
    const font = 'system-ui, -apple-system, "Segoe UI", sans-serif';
    Object.assign(dlg.style, {
      width: 'min(440px, 92vw)', boxSizing: 'border-box', margin: 'auto', padding: '20px', border: '1px solid ' + BRAND.edge,
      borderRadius: '12px', background: BRAND.navyBottom, color: BRAND.ink, font: '15px/1.5 ' + font, textAlign: 'left',
    });
    const el = (tag, text, style) => { const e = document.createElement(tag); e.textContent = text; Object.assign(e.style, style || {}); return e; };
    const title = el('label', 'Paste your AirLabs API key', { display: 'block', fontWeight: '700', fontSize: '17px', marginBottom: '10px', color: BRAND.ink });
    title.id = 'tsync-key-title';
    title.htmlFor = 'tsync-key-input';
    const input = document.createElement('input');
    input.id = 'tsync-key-input';
    input.type = 'text';
    input.autocomplete = 'off';
    input.spellcheck = false;
    Object.assign(input.style, {
      display: 'block', width: '100%', height: '42px', boxSizing: 'border-box', padding: '0 12px', margin: '0', border: '1px solid ' + BRAND.edge,
      borderRadius: '8px', background: '#fff', color: '#111', font: '15px ui-monospace, Menlo, Consolas, monospace',
    });
    const error = el('p', '', { margin: '8px 0 0', color: '#FFB323', minHeight: '1.5em' });
    error.setAttribute('role', 'alert');
    const button = (text, main) => {
      const b = el('button', text, {
        height: '40px', padding: '0 16px', margin: '0', borderRadius: '8px', cursor: 'pointer', font: '600 15px ' + font,
        border: '1px solid ' + (main ? '#1E8BFF' : BRAND.edge), background: main ? '#1370E6' : 'transparent', color: '#fff',
      });
      b.type = 'button';
      return b;
    };
    const row = el('div', '', { display: 'flex', flexWrap: 'wrap', gap: '10px', marginTop: '8px' });
    const save = button('Save key', true), choose = button('Choose a file...', false), cancel = button('Cancel', false);
    const note = el('p', 'A file must be plain text (.txt or .ini). RTF does not work. No key yet? Get a free one at airlabs.co.', { margin: '14px 0 0', fontSize: '13px', opacity: '.85' });
    const close = () => { if (dlg.open) dlg.close(); };
    const store = () => {
      const key = extractApiKeyFromText(input.value);
      if (!key || /\s/.test(key)) { error.textContent = key ? 'A key has no spaces. Paste only the key.' : 'Paste your key first.'; input.focus(); return; }
      setApiKey(key);
      close();
      if (onSaved) onSaved();
    };
    save.addEventListener('click', store);
    choose.addEventListener('click', () => { close(); fileInput.click(); });
    cancel.addEventListener('click', close);
    dlg.addEventListener('keydown', (e) => { e.stopPropagation(); if (e.key === 'Enter' && e.target === input) { e.preventDefault(); store(); } });
    dlg.addEventListener('close', () => dlg.remove());
    row.append(save, choose, cancel);
    dlg.append(title, input, error, row, note);
    document.body.appendChild(dlg);
    dlg.showModal();
    input.focus();
  }

  // Key van de installatiepagina: die opent SimBrief en geeft de geplakte key
  // rechtstreeks aan dit venster (postMessage). Alleen die ene website mag dat;
  // de key komt dus nooit in een adres of op een server.
  const INSTALL_ORIGIN = 'https://vpilotmcwillem.github.io';
  function receiveKeyFromInstaller() {
    const opener = window.opener;
    if (!opener) return;
    window.addEventListener('message', (e) => {
      if (e.origin !== INSTALL_ORIGIN || !e.data || e.data.type !== 'tsync-key') return;
      const key = extractApiKeyFromText(e.data.key);
      if (!key || /\s/.test(key)) return;
      setApiKey(key);
      console.log('[SBRF] AirLabs API key received from the install page.');
      opener.postMessage({ type: 'tsync-key-saved' }, INSTALL_ORIGIN);
      addKeyImportButton();
    });
    opener.postMessage({ type: 'tsync-ready' }, INSTALL_ORIGIN);
  }

  // Twee varianten, allebei naast "Debug" en onder "Real Flights" (niet meer
  // in de hoek rechtsonder, want daar zit een knop van een andere applicatie):
  // - Grote "Key laden"-knop als er nog GEEN key is.
  // - Kleine "wijzig key"-knop zolang de key nog niet BEWEZEN goed werkt (nog
  //   geen geslaagde AirLabs-call gehad, of de laatste call gaf een key-fout).
  //   Zodra een AirLabs-call succesvol is, verdwijnt de knop vanzelf weer.
  function addKeyImportButton() {
    if (getApiKey()) {
      const existing = document.getElementById('tsync-key-btn');
      if (existing) existing.remove();
      if (localStorage.getItem(LS_KEY_STATUS) === 'ok') {
        const old = document.getElementById('tsync-change-key-btn');
        if (old) old.remove();
      } else {
        addChangeKeyButton();
      }
      return;
    }
    const oldChange = document.getElementById('tsync-change-key-btn');
    if (oldChange) oldChange.remove();
    if (document.getElementById('tsync-key-btn')) return;

    const btn = document.createElement('button');
    btn.id = 'tsync-key-btn';
    brandButton(btn, 'key', 'Load key', false);
    const saved = () => { btn.remove(); fileInput.remove(); };
    const fileInput = createKeyFileInput(saved);
    btn.addEventListener('click', () => openKeyDialog(fileInput, saved));
    getToolbar().appendChild(btn);
  }

  function addChangeKeyButton() {
    if (document.getElementById('tsync-change-key-btn')) return;
    const btn = document.createElement('button');
    btn.id = 'tsync-change-key-btn';
    brandButton(btn, 'key', 'change key', false);
    const fileInput = createKeyFileInput(() => { /* zichtbaarheid wordt door addKeyImportButton() bepaald */ });
    btn.addEventListener('click', () => openKeyDialog(fileInput));
    getToolbar().appendChild(btn);
  }

  function init() {
    retireRfd();
    addButton();
    addDebugButton();
    addKeyImportButton();
    addEndpointModeButton();
    addPreferredAirlineInput();
    try { receiveKeyFromInstaller(); } catch (e) { console.warn('[SBRF] Install page not reachable:', e); }
    if (!getApiKey()) {
      console.warn('[SBRF] No AirLabs API key set. Click "Load key" in the toolbar.');
    }
    // Fallback: als de knop niet wordt geklikt, alvast proberen de bestaande
    // gate-velden van de pagina zelf in remarks te zetten (geen AirLabs-data).
    setTimeout(() => setDispatcherRemarks(), 1500);
  }

  if (document.readyState === 'complete' || document.readyState === 'interactive') {
    init();
  } else {
    window.addEventListener('DOMContentLoaded', init);
  }

  // SimBrief is een React SPA: navigeren naar bv. /options/new gebeurt via
  // client-side routing, ZONDER volledige page-reload. Dit script draait dan
  // niet opnieuw vanzelf, en de React-app kan onze knoppen bij het opnieuw
  // renderen verwijderen. Daarom elke seconde controleren en zo nodig opnieuw
  // toevoegen — addButton()/addKeyImportButton()/addDebugButton() doen niets
  // als de knop er al staat, dus dit is veilig om te blijven herhalen.
  setInterval(() => {
    retireRfd();
    addButton();
    addDebugButton();
    addKeyImportButton();
    addEndpointModeButton();
    addPreferredAirlineInput();
  }, 1000);
})();
