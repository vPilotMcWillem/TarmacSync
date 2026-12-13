# TarmacSync for SimBrief — User Manual

A userscript for `dispatch.simbrief.com` that fills in a real (or as realistic as possible) flight number via the AirLabs API, and also fills in Gate/Terminal/Baggage/Status/Delay when that data is available. Flights can optionally be filtered/preferred by airline (IATA or ICAO code) — see §4a.

**Works with any JS userscript extension** (Tamperish, Tampermonkey, Violentmonkey, Greasemonkey, Safari's built-in "Userscripts" extension, etc.) — the script uses only standard browser APIs (`localStorage`, `fetch`, `FileReader`, `Blob`) for its core functionality. It optionally talks to Tampermonkey-style `GM_*` storage functions for one-time legacy migration, but every such call is guarded (`typeof ... === 'function'`), so it degrades gracefully and never breaks on extensions that don't support them.

> ⚠️ **Critical limitation — read this first.** In "Schedules" mode (the default), AirLabs only returns flights up to **~10 hours ahead of the actual current real-world time** — and **zero hours in the past** (no historical/already-departed flights at all). This has nothing to do with your SimBrief flight's planned date/time. If you plan a flight further into the future than that (which is normal — most dispatches are prepared well in advance), the lookup will find few or no candidates and the script falls back to the reverse-direction or SBRF-format guess. See §5a below for the alternative ("Routes" mode) and its trade-off — and the "Mode" button that lets you switch between them at any time.

---

## Quick Install

> **This is a one-time setup.** Steps 1–4 only need to happen once. After that, the script stays installed and runs automatically every time you visit `dispatch.simbrief.com` — no reinstalling, no re-pasting, even after restarting your browser or computer — as long as you don't uninstall the extension or delete the script yourself.

1. Install any userscript manager (Tamperish, Tampermonkey, Violentmonkey, Safari's "Userscripts", etc.).
2. Create a new script → paste in the full contents of `TarmacSync.user.js` → save.
3. Sign up at `https://airlabs.co` → copy your API key → save it into a plain text file (e.g. `apikey.ini`), just the key, nothing else.
4. Open `https://dispatch.simbrief.com/` → click **"Load key"** in the toolbar → pick your key file.
5. Fill in Depart / Arrive / Departure time as usual → click **"Real Flights"**.

Done. Full detail in §1–§4 below if anything doesn't go as expected.

## Quick Reference

| Toolbar item | What it does |
|---|---|
| **Real Flights** (blue) | Runs the lookup and fills in Flight Number / Airline / Gate / Terminal / Baggage / Remarks |
| **Debug** | Downloads `debug.txt` — full log of the last run(s) |
| **Load key** / **change key** | Load or replace your AirLabs API key (only shown when relevant) |
| **Mode: Schedules / Routes** | Toggle AirLabs data source — precise-but-narrow vs. broad-but-generic (§5a) |
| **Airline preference field** | Optional IATA/ICAO code to prefer one airline on the route (§4a) — leave empty for "any airline" |

| Popup / prompt | Meaning |
|---|---|
| Flight selection popup | Multiple candidates found — click one, or "Choose automatically" / "Cancel" / ✕ / Escape |
| `✓ <number>` on the button | Success |
| `x <reason>` on the button | Failed — see §8 Troubleshooting |

| What never gets touched | Why |
|---|---|
| Departure Time / EOBT | Intentionally not written — see §6 |
| Depart / Arrive | Only read, never overwritten — you fill these in yourself |
| Aircraft Type, Route, Callsign, Pax, Crew fields | AirLabs doesn't provide this data — see §6 |

Jump to: [§3 API key](#3-setting-the-api-key) · [§4 Using it](#4-using-it) · [§4a Airline preference](#4a-airline-preference-optional) · [§5a Schedules vs Routes](#5a-how-far-ahead--behind-can-airlabs-look-and-what-does-it-cost) · [§8 Troubleshooting](#8-troubleshooting)

---

## 1. What you need

- A browser with any userscript manager installed (Tamperish, Tampermonkey, Violentmonkey, Safari's native "Userscripts" extension, etc.).
- A free or paid **AirLabs** account with an API key. Sign up at `https://airlabs.co` → dashboard → copy your API key.
  Note: the free plan gives roughly **1,000 queries/month**. Each click on the button uses 1 or 2 calls (forward direction + optional reverse-direction fallback) — see §5a for the exact math.
- The file `TarmacSync.user.js`.
- A plain text file containing your API key (e.g. `apikey.ini`) — see §3.

## 2. Installing the script

1. Open your userscript manager's dashboard.
2. Import/create a new script and paste in the full contents of `TarmacSync.user.js` (or use "Import from file" if your extension supports it).
3. Save. The script is active on `https://dispatch.simbrief.com/*` — this includes `/options/new`, `/options/latest`, `/briefing/latest`, and any other route on that domain, including SPA (in-app) navigation without a full page reload (the script re-checks its buttons every second and re-adds them if the page's own React re-render removed them).

## 3. Setting the API key

The API key is stored in the browser's own `localStorage` — a standard, neutral storage mechanism that works identically regardless of which extension you use. No file on disk is read directly by the script (browsers cannot do that for security reasons); instead, you point the script at a text file **once**, via the operating system's normal file picker, and the script reads its contents through you.

**Your key file:** recommended format is `apikey.ini`, with a self-explanatory `api_key=` line (a blank template ships alongside the script):
```ini
api_key=YOUR_AIRLABS_KEY
```
A plain text file containing just the key (nothing else) also works, if you prefer.

**To load it:**
1. Go to `https://dispatch.simbrief.com/`.
2. If no key is stored yet, a **"Load key"** button appears in the toolbar (see §4).
3. Click it, choose your key file in the picker. You'll see a confirmation: *"AirLabs API key saved from file: ..."*.
4. Once the key has been used successfully at least once (a real, error-free AirLabs API call), the button disappears — you don't need it while things work.

**Changing/fixing the key:** as long as the key hasn't been proven to work yet (or if a later call returns a key-related error), a small, subtle **"change key"** button stays visible in the toolbar, so you can reload a corrected file at any time — no manual `localStorage` clearing needed. Clicking either button always fully clears any previously stored key (both `localStorage` and legacy Tampermonkey `GM` storage) before loading the new one, so a bad old value can never silently survive migration.

Without a stored key, the main button shows an error and does nothing — no AirLabs call is made.

## 4. Using it

1. Open a dispatch on `dispatch.simbrief.com` and fill in Depart / Arrive / Departure date+time as you normally would.
2. A single toolbar appears, bottom-right, with equal spacing between items, ordered **left to right by importance**:

   | Order | Item | Purpose |
   |---|---|---|
   | 1 (leftmost, blue) | **Real Flights** | Main action button |
   | 2 | **Debug** | Download a `debug.txt` log |
   | 3 | **Load key** / **change key** | Only visible when relevant (see §3) |
   | 4 (rightmost) | **Mode: Schedules / Mode: Routes** | Toggle AirLabs endpoint (see §5a) |

   All items are the same size and color (dark grey) except **Real Flights**, which stays blue. Next to the toolbar there's also a small **Airline preference** text field — see §4a.

3. Click **"Real Flights"**. The button briefly shows "..." and then:
   - **✓ &lt;number&gt;** = success — flight number (and airline/gate/terminal/baggage/remarks, where available) has been filled in.
   - **x &lt;reason&gt;** = failed, with a short error reason.
4. **If multiple flights match**, a selection popup appears with clickable buttons for each candidate (flight number, departure/arrival time, status). At the bottom:
   - **"Choose automatically"** — picks the best time-match automatically and fills it in.
   - **"Cancel (fill in nothing)"** — aborts completely, fills in nothing.
   - You can also close the popup with the **✕** in the top-right corner, the **Escape** key, or by clicking the dark background outside the panel — all three act as "Cancel".
5. For details, click **"Debug"** to download a `debug.txt` log of everything the script did on this page (field values read, AirLabs calls made, errors, chosen flight, the exact URL called) — no need to manually copy text from the browser console.

## 4a. Airline preference (optional)

A small text field next to the toolbar lets you set a **preferred airline** — IATA (2 chars, e.g. `KL`, may include a digit like `9W`) or ICAO (3 letters, e.g. `KLM`). Both formats work; the script checks AirLabs' data against either.

- **Leave it empty** (default): no preference — every airline flying the Depart→Arrive route is a candidate.
- **Fill it in**: the script first checks whether *that* airline flies the route. If yes, only those flights are offered as candidates. If no matching flights exist for that airline, it falls back to showing every airline again — this is expected behavior, not a bug (it simply means that airline doesn't operate this specific route in AirLabs' data).

This preference is saved separately (via `localStorage`) and is **deliberately independent of SimBrief's own "Airline" field** — the script also *writes* to that field after finding a flight, so using it as a filter too would create a feedback loop where the script keeps re-matching whatever airline it last picked itself. Set your preference here instead; SimBrief's own Airline field is left purely as a display/output field.

## 5a. How far ahead / behind can AirLabs look, and what does it cost?

The **"Mode"** button in the toolbar toggles this at any time (saved automatically, no code editing needed):

| Mode | What it gives you | Time coverage |
|---|---|---|
| **Schedules** (default) | Real, currently scheduled flights with concrete times | **Forward:** max ~10 hours ahead of the actual current moment. **Backward:** none — no historical/departed flights at all. |
| **Routes** | A weekly pattern (which weekdays a route/airline combo typically flies) | No specific calendar date/time at all — just a day-of-week match, so effectively unlimited in either direction, but never tied to your exact planned date. |

**Practical consequence:** because most SimBrief dispatches are prepared well ahead of the actual flight, "Schedules" will often find few or no candidates for a flight departing more than ~10 hours from now — that's expected, not a bug. The script then falls back to the reverse-direction/SBRF guess (see §5). Switch to "Routes" mode if you'd rather get a weekday-pattern-based match for flights outside that window, at the cost of no longer knowing the *exact* date/time was matched.

**Quota cost:** each click on "Real Flights" costs **1 or 2 AirLabs queries** — 1 for the forward direction, plus 1 more only if that finds nothing and the reverse-direction fallback kicks in. Selecting a flight from the popup, or clicking "Choose automatically"/"Cancel", costs nothing extra — the data was already fetched. On the free plan (~1,000 queries/month), that's roughly **500–1,000 SimBrief flights per month**, depending on how often the reverse-direction fallback is needed.

We considered **FlightAware AeroAPI** as an alternative (it has genuine future/historical schedules, unlike AirLabs) but its real tiers start at **$200+/month** (a free "Personal" tier only gives ~$5/month credit) — not viable for this use case. Scraping FlightAware's public website was also considered and rejected: it would violate their terms of service, regardless of whether it's technically possible to bypass the browser's CORS restriction via manager-specific APIs. **OpenSky Network** (genuinely free/unlimited) was also considered, but it only tracks aircraft that are *already flying* (live ADS-B data) or landed within the last 1–2 hours — it has **no future schedule data at all**, so it can't answer "what flight number departs at this future time" no matter how much free quota it offers. AirLabs remains the right tool for this specific job.

## 5. What the script CAN do

- Fill in a **real, currently scheduled AirLabs flight number** for the Depart→Arrive route you entered, picking the flight whose departure time is closest to your SimBrief departure time (or the one you pick yourself from the selection popup, if there are multiple candidates).
- Search **primarily by route** (Depart/Arrive) — airline is never a hard requirement unless you explicitly want it to be (see §4a and the `strictAirline` setting in the script).
- If nothing is found for your direction but something **is** found for the **reverse direction**, derive a plausible number by flipping parity (e.g. 1009 → 1010).
- If nothing is found at all, generate an **SBRF-format number** (year digit + day + month letter, e.g. `601A`) so the field is never left empty.
- Fill in the **Airline** field separately from the flight number (unless the number came from the SBRF fallback).
- Split airline code and flight number correctly regardless of format — 2-character IATA codes (which may include a digit, e.g. `9W`, `5J`, `U2`) or 3-character ICAO codes (always letters, e.g. `KLM`).
- Fill **Gate, Terminal, and Baggage Claim** directly into the matching SimBrief fields when AirLabs returns that data for a real direct match.
- Anything without its own SimBrief field (status, delay, and any gate/terminal/baggage data that couldn't be set directly) goes into the **Dispatcher Remarks** field, clearly labeled: `DepGate: 48 | ArrGate: 16 | DepTerm: N | ArrTerm: B | Baggage: 4 | Status: scheduled | Delay dep: 12m`.
- Keep working across in-app (SPA) navigation between `/options/new`, `/options/latest`, `/briefing/latest`, etc., without needing a page reload.
- Read the departure date/time correctly from SimBrief's actual `date` field (which holds a combined date+time string like `"01 Jul 2026 - 14:20"`), for accurate time-based flight matching.
- Let you cancel a multi-candidate selection popup cleanly (✕ / Escape / click-outside / "Cancel") without filling in anything.

## 6. What the script does NOT do (and why)

AirLabs' `/schedules` endpoint simply does not return the following data, so the script cannot fill these in no matter what:

- **Aircraft Type**, Registration, Fin number, SELCAL
- Route, Alternate airport, Runways, Taxi-out/Taxi-in times
- Callsign (could theoretically be derived from Airline + Flight Number, but is not currently implemented)
- Passenger count, Captain, Dispatcher, Pilot ID

**Departure Time / EOBT is intentionally NOT written** — this was attempted (syncing the field to the real flight's actual departure time) but reverted: SimBrief's own `onchange` handler on that field (`checkdate_asp4()`, `update_map_altnwx()`, `updatedaynight()`) recalculates other parts of the page when the date changes, which ended up wiping the just-filled Flight Number field. Until a safe way to do this without side effects is found, the script only *reads* this field (to match flight times) and never writes to it.

Other limitations:
- **No guaranteed 100% accurate flight number** — fallback scenarios (reverse-direction or SBRF format) are an educated guess, not a confirmed AirLabs flight.
- **No gate/terminal/baggage data on fallback scenarios** — those fields are only filled on a real direct match (scenario 1).
- **Requires an internet connection** — a CORS/network failure is reported as "x CORS/netwerk".
- **Nothing happens automatically without a click** — you must press "Real Flights" yourself.

## 7. Important — fields get overwritten without warning

⚠️ **Existing values are overwritten without a confirmation prompt.**

- The **Flight Number** field and (where applicable) the **Airline** field are overwritten on every click with the newly fetched value, even if something was already filled in.
- The **Dispatcher Remarks** field (`manualrmk`) is **fully replaced** (not appended to) on every click with the new gate/terminal/baggage/status/delay information. Any manual notes you had there **will be lost**.
- Gate/Terminal/Baggage fields are only overwritten if AirLabs actually returns that data for a real direct match; otherwise they're left untouched.
- **Departure Time/EOBT is never touched** (see §6).

**Recommendation:** fill in Depart/Arrive/Departure time first, click the button, and only add your own remarks in Dispatcher Remarks afterward — not before.

## 8. Troubleshooting

| Message | Cause | Fix |
|---|---|---|
| "No AirLabs API key set" | No key loaded yet | Click "Load key", pick your key file |
| `unknown_api_key` (in Debug log) | The key content is wrong (typo, extra characters, wrong file) | Re-check your key file's exact content — check for stray characters at the end. Click "change key" and reload it. |
| `x CORS/netwerk` | No connection, or AirLabs is blocking the request | Check your internet connection, try again later |
| `x geen vlucht` / `x niets gevonden` | No route/flight found at AirLabs for this combination | Normal for lesser-known routes, or if your preferred airline doesn't fly this route; the script falls back to the SBRF format |
| Airline preference seems ignored, all airlines shown | The preferred airline genuinely has no flights on this specific route in AirLabs' data | Expected fallback behavior, not a bug — check the downloaded `debug.txt`'s "Kandidaten" list to confirm |
| `x veld niet gevonden` | SimBrief changed its page layout | The selectors in `CONFIG.selectors` in the script need updating |
| Flight number looks wrong | A fallback scenario (reverse direction / SBRF) was used, not a direct match | Check the downloaded `debug.txt` for the `source` used (`airlabs` / `reverse` / `sbrf`) |
| Departure Time/EOBT never updates | By design (see §6) | Not a bug — update it yourself if needed |
| Buttons overlap another extension's on-page button | Rare layout collision | The toolbar is a single flex container (see `getToolbar()` in the script) anchored bottom-right; adjust its `bottom`/`right` values if needed |
| No buttons appear at all, only in **Opera** | Regular Tampermonkey (5.3.x) requires a Chromium version of 120+; if Opera's underlying Chromium engine is older, Tampermonkey silently fails to inject any script at all — no error, no console output | Install **[Tampermonkey Legacy](https://chromewebstore.google.com/detail/tampermonkey-legacy/lcmhijbkigalmkeommnijlpobloojgfn)** from the Chrome Web Store instead (also installable in Opera) — an older-manifest build with no modern-Chromium requirement. After installing, enable "Allow access to search engine results" on its extension page, then reinstall the TarmacSync script as usual |

## 9. Compatibility — does every JS extension support this?

**Yes, for the core functionality.** The script deliberately avoids depending on any userscript-manager-specific API for anything essential:

- API key storage → plain `localStorage` (universal web standard).
- Loading the key → a standard `<input type="file">` + `FileReader` (universal web standard, works via the OS's normal file picker).
- Downloading the debug log → a standard `Blob` + object URL download link (universal web standard).
- AirLabs API calls → plain `fetch()` (universal web standard; works as long as AirLabs' server allows cross-origin requests from the browser, which it does).
- The flight-picker popup, endpoint-mode toggle, and airline-preference field → plain DOM elements, no special API needed.

The only manager-specific calls (`GM_getValue`, `GM_setValue`, `GM_deleteValue`, `GM_registerMenuCommand`) are legacy, optional, and **wrapped in `typeof` checks and `try`/`catch`** — they're used only to migrate an old Tampermonkey-stored key once, and to offer an extra menu-command shortcut on managers that support it. If an extension doesn't support them (e.g. Safari's native "Userscripts" extension, or Tamperish), those calls are silently skipped and the script works exactly the same via `localStorage`.

Tested/confirmed with: **[Tamperish](https://github.com/username0x0a/Tamperish)** (macOS/Safari only — a native Safari extension, not a store-installed one; setup is: pick a local "Tampers" folder once, then drop scripts into domain-named subfolders, e.g. `dispatch.simbrief.com/`). Expected to work identically with: **Tampermonkey, Violentmonkey, Greasemonkey, Safari's built-in "Userscripts" extension**, and any other manager that supports `@match` and `document-idle` — since none of those are manager-specific requirements.

**Windows note:** Tamperish itself is Safari/macOS-only (no Windows build exists, or is planned — it's a native Safari extension). On Windows, use **Tampermonkey** or **Violentmonkey** instead (Chrome/Edge/Firefox) — setup goes through the extension's own dashboard rather than a local folder, but is equally quick (see §2).
