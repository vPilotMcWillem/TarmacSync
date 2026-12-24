# RFD — RealFlight Dispatcher — Changelog

**Versioning:** the first number (`2.0`) is the script's own version, as set in `RFD.user.js`'s `@version` header — it only changes when the script's code changes. The number after the dot (`.1`, `.2`, ...) is the package/release revision — it increments when supporting files (manual, changelog, screenshots, zip packaging) are updated while the script itself stays byte-for-byte identical.


## 2.5.0 — TarmacSync

- The messages on the button and in `debug.txt` that were still Dutch are now English.

## 2.4.0 — TarmacSync

- No arrival gate in AirLabs: with X-Plane running, the TarmacSync plugin gives a stand of your own scenery that is big enough for your aircraft, first one of your airline. Without X-Plane it is a gate from OpenStreetMap, as before.
- `PICKED_GATES=...;` in the remarks says which gates TarmacSync chose itself, so the plugin does not warn for them.
- RFD (RealFlight Dispatcher), the old name of this script, still installed? Its buttons are switched off and a message tells how to remove it. The API key and settings stay.

## 2.3.0 — TarmacSync

- The SimBrief toolbar, the flight picker and the install page now use the Tarmac colours and the icons of the TarmacXP icon set. The search itself is unchanged.
- Install page: new step that puts the X-Plane plugin in your X-Plane 12 folder (Chrome, Edge, Opera), or a zip to unpack there (every browser).

## 2.2.0 — TarmacSync

- No gate in AirLabs? TarmacSync now fills in a gate that really exists at that airport, taken from OpenStreetMap (`aeroway=gate`, else `parking_position`). It goes into the remarks as `DepGate:` / `ArrGate:` and into `ARRIVAL_STAND` for openSAM.

## TarmacSync (renamed)

- RFD — RealFlight Dispatcher for SimBrief is now **TarmacSync**, part of TarmacXP. The script is now `TarmacSync.user.js`; it works the same. Earlier entries below still use the old name.

## 2.1.0 — 2026-12-02

One-click installation, plus openSAM support in the Dispatcher Remarks (script version 2.1).

- **openSAM support: `ARRIVAL_STAND=<stand>;` in the Dispatcher Remarks.** Filled automatically with `arr_gate` when available (AirLabs, or the Arrival Gate field). openSAM reads this line from SimBrief's dispatch remarks and selects that stand automatically after arrival. With no gate known the line stays empty so you can fill in the stand yourself; an empty line from an earlier run is filled in as soon as a gate is available. The stand name must match a stand name in the airport's scenery, otherwise openSAM ignores it.
- **Automatic updates.** The script header now has `@updateURL` / `@downloadURL`, so Tampermonkey (and other userscript managers) check GitHub for a newer version and update the script by themselves. Installs from before this change get it by pressing **Install RFD** once more. Tampermonkey normally updates scripts silently, about once a day. Updates are only picked up when `@version` goes up.
- **Feedback on GitHub.** Bug reports and feature requests can now be sent as GitHub Issues, with a form for each (bug report asks for browser, version and the Debug log).
- **Departure and Arrival terminal + gate in the remarks.** `DepTerm`/`DepGate` and `ArrTerm`/`ArrGate` are now also written to the remarks when they were already placed in their own SimBrief fields.
- **New `install.html` installer page.** Detects the visitor's browser (Chrome, Edge, Firefox, Opera), links the matching Tampermonkey download, and installs the script with one click. It does not contain or download the script itself: the "Install RFD" button is a plain link to `RFD.user.js`, which Tampermonkey fetches and installs.
- **Script renamed `RFD_user.js` → `RFD.user.js`.** Tampermonkey only opens its install dialog for links ending in `.user.js`, so the old name could not be installed with one click. Anyone linking to the old file name must update the link.
- Opera notice built into the installer page (Tampermonkey Legacy, "Allow access to search engine results").
- "Copy link" fallback for *Tampermonkey → Utilities → Install from URL* when the install button does nothing.
- README "Quick install" now points to the installer page; `Documentation/RFD_MANUAL.md` uses the new file name.

## 2.0.1 — 2026-07-03

Script unchanged (still `RFD_user.js` v2.0). Package/documentation-only update:

- Added this `CHANGELOG.md` to the package.
- Removed the outdated `INSTALL.pdf` (leftover from an older, pre-AirLabs version of the script — described a completely different, simpler `simbrief-flightnumber.user.js` with no AirLabs integration, no API key, no Debug button; superseded entirely by `Documentation/RFD_MANUAL.md`).
- Removed 4 leftover debug screenshots that had accidentally ended up loose in the package root (unrelated to the curated screenshots in `Screenshots/`).
- Updated `Documentation/RFD_MANUAL.md` §8 (Troubleshooting) with the confirmed Opera/Tampermonkey compatibility issue and fix (install Tampermonkey Legacy instead — see below).
- Re-synced `RFD_package/RFD_user.js` with the canonical working copy (the package's copy had gone stale and was missing the "No data available" Dispatcher Remarks fallback; script content now identical, version still 2.0).
- Rebuilt the release zip without `__MACOSX`/`.DS_Store` clutter.

**Confirmed compatibility note (documented in the manual, not a code change):** regular Tampermonkey (5.3.x) requires Chromium 120+; on Opera builds older than that, script injection silently fails with no error and no console output. Workaround: install [Tampermonkey Legacy](https://chromewebstore.google.com/detail/tampermonkey-legacy/lcmhijbkigalmkeommnijlpobloojgfn) instead. Confirmed working without this issue in Chrome, Safari, and Brave.

## 2.0 — 2026-07-02

- Full English UI (buttons, alerts, prompts, menu commands).
- Real flight lookup via AirLabs, searching **primarily by route** (Depart → Arrive), with airline treated as an optional soft preference — never a hard requirement by default.
- **Airline preference** field in the toolbar (IATA or ICAO code), stored separately from SimBrief's own Airline field to avoid feedback loops.
- **Mode toggle**: switch between AirLabs "Schedules" (precise, real flights, ~10h ahead only) and "Routes" (weekday pattern, no exact date, unlimited range) at any time.
- **Flight picker popup** when multiple candidates match — pick one manually, choose automatically, or cancel (✕ / Escape / click-outside all supported).
- Automatic fallback cascade: real AirLabs match → reverse-direction parity guess → SBRF-format number — the Flight Number field is never left empty.
- Fills Gate, Terminal, Baggage Claim directly into SimBrief fields when available; Status/Delay and anything without its own field goes into Dispatcher Remarks.
- Correct airline/flight-number splitting for both 2-character IATA (e.g. `KL`, `9W`) and 3-character ICAO (e.g. `KLM`) codes.
- **Debug** button — downloads a `debug.txt` log of the full run (fields read, AirLabs calls made, candidates considered, chosen flight, errors) for easy troubleshooting/support.
- Neutral, cross-extension **API key storage** via `localStorage` — works identically across Tampermonkey, Violentmonkey, Tamperish, Safari's built-in Userscripts, etc. Key is loaded once via a local key file (e.g. `apikey.ini`) through a standard file picker, no `prompt()` dependency.
- "Load key" / "change key" buttons shown only when relevant (no key yet, or a key-related error occurred).
- SPA-navigation-resilient — toolbar re-adds itself automatically across in-app routes (`/options/new`, `/options/latest`, `/briefing/latest`, etc.) without needing a full page reload.
- Toolbar redesigned as a single flex container (bottom-right, even spacing, consistent left-to-right priority order).
