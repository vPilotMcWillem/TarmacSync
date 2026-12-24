# TarmacSync for SimBrief: user manual

A userscript for `dispatch.simbrief.com` that fills in a real (or as realistic as possible) flight number via the AirLabs API, the departure and arrival gate and terminal, baggage claim, status and delay, and the arrival stand for openSAM. In X-Plane 12 the TarmacSync plugin shows your taxi route live as a taxi bar (chapter 10). Flights can optionally be filtered/preferred by airline (IATA or ICAO code) — see chapter 4.

**Works with any JS userscript extension** (Tamperish, Tampermonkey, Violentmonkey, Greasemonkey, the free "Userscripts" app for Safari, etc.) — the script uses only standard browser APIs (`localStorage`, `fetch`, `FileReader`, `Blob`) for its core functionality. It optionally talks to Tampermonkey-style `GM_*` storage functions for one-time legacy migration, but every such call is guarded (`typeof ... === 'function'`), so it degrades gracefully and never breaks on extensions that don't support them.

> ⚠️ **Critical limitation — read this first.** In "Schedules" mode (the default), AirLabs only returns flights up to **~10 hours ahead of the actual current real-world time** — and **zero hours in the past** (no historical/already-departed flights at all). This has nothing to do with your SimBrief flight's planned date/time. If you plan a flight further into the future than that (which is normal — most dispatches are prepared well in advance), the lookup will find few or no candidates and the script falls back to the reverse-direction or SBRF-format guess. See chapter 6 below for the alternative ("Routes" mode) and its trade-off — and the "Mode" button that lets you switch between them at any time.

## 1. What you need

- A browser with any userscript manager installed (Tamperish, Tampermonkey, Violentmonkey, the free "Userscripts" app for Safari, etc.).
- A free or paid **AirLabs** account with an API key. Sign up at `https://airlabs.co` → dashboard → copy your API key.
  Note: the free plan gives roughly **1,000 queries/month**. Each click on the button uses 1 or 2 calls (forward direction + optional reverse-direction fallback) — see chapter 6 for the exact math.
- The file `TarmacSync.user.js` (the TarmacXP install page installs it for you).
- Your free AirLabs API key — see chapter 2.
- Optional, for the taxi bar in X-Plane 12: X-Plane 12 with the free **XPPython3** plugin (chapter 10). It works with the most common aircraft.

## 2. Install

> **This is a one-time setup.** Steps 1–4 only need to happen once. After that the script stays installed and runs automatically every time you visit `dispatch.simbrief.com`, even after restarting your browser or computer, as long as you do not uninstall the extension or delete the script yourself.

Open the [TarmacXP install page](https://vpilotmcwillem.github.io/TarmacXP/install/), choose **TarmacSync** and follow its four steps:

1. **Get Tampermonkey**, or any other userscript manager (Tamperish, Violentmonkey, etc.). On a Mac with Safari: the free "Userscripts" app (Tampermonkey for Safari is paid).
2. **Install TarmacSync:** click the button → click **Install** in your userscript manager. Did you use **RFD (RealFlight Dispatcher)**, the old version? Remove it first: Tampermonkey icon → **Dashboard** → the bin at *RFD - RealFlight Dispatcher*. Your key and settings stay. If it is still there, TarmacSync switches its buttons off and tells you.
3. **Load your key:** sign up at `https://airlabs.co` → copy your API key → paste it on the page → **Save key and open SimBrief**.
4. **Install the taxi bar (optional):** choose your X-Plane 12 folder, or unpack the zip there (chapter 10).

**Safari on a Mac**

1. Get the free app **Userscripts** (by Justin Wasack) in the [Mac App Store](https://apps.apple.com/app/userscripts/id1463298887) and open it once.
2. Does it say **Safari Extension Disabled**? Click **Open Safari Settings** and tick **Userscripts**.
3. In the same window click **Edit Websites...** and set `vpilotmcwillem.github.io` and `dispatch.simbrief.com` to **Allow**. Is a site not in the list yet? Safari asks when you open it.
4. On the install page click **Install TarmacSync**. You stay on that page. Click the Userscripts icon **&lt;/&gt;** next to the address bar, then the **yellow bar** *Userscript Detected: Click to install*. **Scroll down** in that window and click **Install**.
5. Is there a small warning triangle on the Userscripts icon? Click the icon, choose **Always Allow on This Website** and click it again. Safari asks this once on the install page and once on `dispatch.simbrief.com`; reload SimBrief after it.

<img class="shot" src="https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/Screenshots/TarmacSync_Mac_Userscripts.png" alt="Left: Userscripts in the Mac App Store. Right: the app with the red dot, Safari Extension Disabled, and the button Open Safari Settings">

<img class="shot" style="width:75%" src="https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/Screenshots/TarmacSync_Mac_Safari_Extensions.png" alt="Safari settings, Extensions: Userscripts is ticked; the button on the left under the permissions opens the list of websites">

<img class="shot" src="https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/Screenshots/TarmacSync_Mac_Safari_Install.png" alt="1: allow this website. 2: click the yellow bar, Userscript Detected, Click to install. 3: scroll down and click Install">

### Install the script

1. Open the [TarmacXP install page](https://vpilotmcwillem.github.io/TarmacXP/install/), choose **TarmacSync** and click **Install TarmacSync** (step 2), then **Install** in your userscript manager.
   *Manual alternative:* create a new script in your manager and paste in the full contents of `TarmacSync.user.js`.
2. Save. The script is active on `https://dispatch.simbrief.com/*` — this includes `/options/new`, `/options/latest`, `/briefing/latest`, and any other route on that domain, including SPA (in-app) navigation without a full page reload (the script re-checks its buttons every second and re-adds them if the page's own React re-render removed them).

### Set the API key

The API key is stored in the browser's own `localStorage` — a standard, neutral storage mechanism that works identically regardless of which extension you use. The script never reads a file on your disk by itself: you paste the key, or choose the file yourself.

**The easy way:** paste your key in step 3 of the [TarmacXP install page](https://vpilotmcwillem.github.io/TarmacXP/install/) and click **Save key and open SimBrief**. Log in to SimBrief first. The key goes straight to SimBrief in your own browser, not to the website.

**Or in SimBrief itself:**

1. Copy your key at `https://airlabs.co`.
2. Go to `https://dispatch.simbrief.com/` and click **"Load key"** in the toolbar (see chapter 4). The button shows as long as no key is stored.
3. Paste the key and click **Save key**. This works the same on Windows, Mac and Linux.

You do this once: an update keeps your key. In another browser or on another computer you paste it again.

Once the key has worked (a real, error-free AirLabs API call), the button disappears.

**Rather use a file?** Click **Choose a file...** in the same window. **Save the file as plain text (.txt or .ini): an .rtf file does not work.** The recommended format is `apikey.ini`, with a self-explanatory `api_key=` line (a blank template ships alongside the script):
```ini
api_key=YOUR_AIRLABS_KEY
```
A plain text file containing just the key (nothing else) also works, if you prefer.

On a Mac, choose **Format → Make Plain Text** in TextEdit before you save; otherwise it becomes an .rtf file.

**Changing/fixing the key:** as long as the key hasn't been proven to work yet (or if a later call returns a key-related error), a small, subtle **"change key"** button stays visible in the toolbar, so you can enter another key at any time. The old key stays until you save a new one; **Cancel** changes nothing.

Without a stored key, the main button shows an error and does nothing — no AirLabs call is made.

### Install the taxi bar (optional)

1. You need X-Plane 12 with **XPPython3**. **TarmacPilot** is optional: without it TarmacSync plans your taxi route itself.
2. Close X-Plane. Open the [TarmacXP install page](https://vpilotmcwillem.github.io/TarmacXP/install/) and choose **TarmacSync**. In Chrome, Edge or Opera: click **Choose X-Plane folder** at the top, choose your X-Plane 12 folder, then click **Install TarmacSync** in step 4. In every browser: download the zip in step 4 and unpack it in that folder. By hand: copy `PI_TarmacSync.py` and the `TarmacSync` folder into `X-Plane 12/Resources/plugins/PythonPlugins/` (chapter 10).
3. Start X-Plane.

## 3. Quick start

Fill in Depart / Arrive / Departure time as usual, then click **Real Flights**.

Done. Full detail in chapters 4 to 6 if anything does not go as expected.

| Popup / prompt | Meaning |
|---|---|
| Flight selection popup | Multiple candidates found — click one, or "Choose automatically" / "Cancel" / ✕ / Escape |
| `✓ <number>` on the button | Success |
| `x <reason>` on the button | Failed — see chapter 13 Troubleshooting |

## 4. Using TarmacSync

<img class="shot" style="width:auto;max-width:100%" src="https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/Screenshots/TarmacSync_Toolbar.png" alt="The TarmacSync toolbar on SimBrief: the TarmacSync icon, Real Flights, Debug, Mode: Schedules and the airline field with KL">

On `dispatch.simbrief.com` one toolbar appears, bottom right, with equal spacing between items, ordered **left to right by importance**. **Real Flights** is bright blue, the other buttons are dark blue.

- **TarmacSync icon:** marks the start of the toolbar.
- **Real Flights:** the main button; looks up your flight and fills it in.
- **Debug:** downloads a `debug.txt` log.
- **Load key** / **change key:** not in the picture, because it only shows when needed: **Load key** as long as there is no API key, **change key** until a lookup with your key has worked (chapter 2). It sits between **Debug** and **Mode**.
- **Mode: Schedules** / **Mode: Routes:** click to switch the AirLabs data source (chapter 6).
- **Airline field:** your preferred airline, for example `KL`; empty means every airline (see below).

How to use it:

1. Open a dispatch and fill in Depart / Arrive / Departure date+time as you normally would.
2. Click **"Real Flights"**. The button briefly shows "..." and then **✓ &lt;number&gt;** (success: the flight number and, where available, airline, gate, terminal, baggage and remarks are filled in) or **x &lt;reason&gt;** (failed, with a short error reason).
3. **More than one flight?** A list opens, see *Choosing a flight* below. With only one, it is filled in straight away.
4. For details, click **"Debug"** to download a `debug.txt` log of everything the script did on this page (field values read, AirLabs calls made, errors, chosen flight, the exact URL called) — no need to manually copy text from the browser console.

### Airline preference (optional)

The **Airline** field at the end of the toolbar lets you set a **preferred airline** — IATA (2 chars, e.g. `KL`, may include a digit like `9W`) or ICAO (3 letters, e.g. `KLM`). Both formats work; the script checks AirLabs' data against either.

- **Leave it empty** (default): no preference — every airline flying the Depart→Arrive route is a candidate.
- **Fill it in**: the script first checks whether *that* airline flies the route. If yes, only those flights are offered as candidates. If no matching flights exist for that airline, it falls back to showing every airline again — this is expected behavior, not a bug (it simply means that airline doesn't operate this specific route in AirLabs' data).

This preference is saved separately (via `localStorage`) and is **deliberately independent of SimBrief's own "Airline" field** — the script also *writes* to that field after finding a flight, so using it as a filter too would create a feedback loop where the script keeps re-matching whatever airline it last picked itself. Set your preference here instead; SimBrief's own Airline field is left purely as a display/output field.

**Choosing a flight**

Every line in the list shows the flight number, the departure and arrival time and the status.

- **Click a flight:** that flight is filled in.
- **Choose automatically:** takes the flight whose departure time is closest to the one you entered in SimBrief.
- **Cancel (fill in nothing):** nothing is filled in. The **✕** in the top-right corner, the **Escape** key and a click on the dark background do the same.

With the **Airline** field empty, the list holds the flights of all airlines between your departure and arrival. A long list scrolls.

<img class="shot" style="width:280px" src="https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/Screenshots/TarmacSync_Choose_All_Airlines.png" alt="Choose a flight with the airline field empty: a long list with the flights of all airlines">

With `KL` in the field, the list holds only the KL flights:

<img class="shot" style="width:280px" src="https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/Screenshots/TarmacSync_Choose_KL.png" alt="Choose a flight with KL in the airline field: 4 flights found, all KL">

## 5. What TarmacSync can do

- Fill in a **real, currently scheduled AirLabs flight number** for the Depart→Arrive route you entered, picking the flight whose departure time is closest to your SimBrief departure time (or the one you pick yourself from the selection popup, if there are multiple candidates).
- Search **primarily by route** (Depart/Arrive) — airline is never a hard requirement unless you explicitly want it to be (see chapter 4 and the `strictAirline` setting in the script).
- If nothing is found for your direction but something **is** found for the **reverse direction**, derive a plausible number by flipping parity (e.g. 1009 → 1010).
- If nothing is found at all, generate an **SBRF-format number** (year digit + day + month letter, e.g. `601A`) so the field is never left empty.
- Fill in the **Airline** field separately from the flight number (unless the number came from the SBRF fallback).
- Split airline code and flight number correctly regardless of format — 2-character IATA codes (which may include a digit, e.g. `9W`, `5J`, `U2`) or 3-character ICAO codes (always letters, e.g. `KLM`).
- Fill **Gate, Terminal, and Baggage Claim** directly into the matching SimBrief fields when AirLabs returns that data for a real direct match.
- Anything without its own SimBrief field (status, delay, and any gate/terminal/baggage data that couldn't be set directly) goes into the **Dispatcher Remarks** field, clearly labeled: `DepGate: 48 | ArrGate: 16 | DepTerm: N | ArrTerm: B | Baggage: 4 | Status: scheduled | Delay dep: 12m`.
- Keep working across in-app (SPA) navigation between `/options/new`, `/options/latest`, `/briefing/latest`, etc., without needing a page reload.
- Read the departure date/time correctly from SimBrief's actual `date` field (which holds a combined date+time string like `"01 Jul 2026 - 14:20"`), for accurate time-based flight matching.
- Let you cancel a multi-candidate selection popup cleanly (✕ / Escape / click-outside / "Cancel") without filling in anything.

## 6. Schedules and Routes: how far ahead can AirLabs look?

The **"Mode"** button in the toolbar toggles this at any time (saved automatically, no code editing needed):

| Mode | What it gives you | Time coverage |
|---|---|---|
| **Schedules** (default) | Real, currently scheduled flights with concrete times | **Forward:** max ~10 hours ahead of the actual current moment. **Backward:** none — no historical/departed flights at all. |
| **Routes** | A weekly pattern (which weekdays a route/airline combo typically flies) | No specific calendar date/time at all — just a day-of-week match, so effectively unlimited in either direction, but never tied to your exact planned date. |

**Practical consequence:** because most SimBrief dispatches are prepared well ahead of the actual flight, "Schedules" will often find few or no candidates for a flight departing more than ~10 hours from now — that's expected, not a bug. The script then falls back to the reverse-direction/SBRF guess (see chapter 5). Switch to "Routes" mode if you'd rather get a weekday-pattern-based match for flights outside that window, at the cost of no longer knowing the *exact* date/time was matched.

**Quota cost:** each click on "Real Flights" costs **1 or 2 AirLabs queries** — 1 for the forward direction, plus 1 more only if that finds nothing and the reverse-direction fallback kicks in. Selecting a flight from the popup, or clicking "Choose automatically"/"Cancel", costs nothing extra — the data was already fetched. On the free plan (~1,000 queries/month), that's roughly **500–1,000 SimBrief flights per month**, depending on how often the reverse-direction fallback is needed.

We considered **FlightAware AeroAPI** as an alternative (it has genuine future/historical schedules, unlike AirLabs) but its real tiers start at **$200+/month** (a free "Personal" tier only gives ~$5/month credit) — not viable for this use case. Scraping FlightAware's public website was also considered and rejected: it would violate their terms of service, regardless of whether it's technically possible to bypass the browser's CORS restriction via manager-specific APIs. **OpenSky Network** (genuinely free/unlimited) was also considered, but it only tracks aircraft that are *already flying* (live ADS-B data) or landed within the last 1–2 hours — it has **no future schedule data at all**, so it can't answer "what flight number departs at this future time" no matter how much free quota it offers. AirLabs remains the right tool for this specific job.

## 7. openSAM: the arrival stand

TarmacSync writes the arrival gate as `ARRIVAL_STAND=<gate>;` into the Dispatcher Remarks. openSAM reads it from your SimBrief OFP and readies the jetway at that stand after arrival.

**No gate in AirLabs?** Then TarmacSync chooses one:

- **X-Plane is running, with the TarmacSync plugin:** a stand of your own scenery, with exactly the name your scenery uses. It is big enough for your aircraft; a stand of your airline goes first, then one that is open to every airline. Cargo and private stands are left out. Whether a stand is occupied, or is for Schengen flights, is not known.
- **X-Plane is not running, or nothing fits:** a real gate of that airport from OpenStreetMap. Its name must match a stand name in the airport's scenery.
- A gate you typed yourself is kept.

The line `PICKED_GATES=...;` in the remarks names the gates that TarmacSync chose itself. Leave it there: it tells the plugin that they are not real flight data.

## 8. Fields get overwritten without warning

⚠️ **Existing values are overwritten without a confirmation prompt.**

- The **Flight Number** field and (where applicable) the **Airline** field are overwritten on every click with the newly fetched value, even if something was already filled in.
- The **Dispatcher Remarks** field (`manualrmk`) is **fully replaced** (not appended to) on every click with the new gate/terminal/baggage/status/delay information. Any manual notes you had there **will be lost**.
- Gate/Terminal/Baggage fields are only overwritten if AirLabs actually returns that data for a real direct match; otherwise they're left untouched.

**Recommendation:** fill in Depart/Arrive/Departure time first, click the button, and only add your own remarks in Dispatcher Remarks afterward — not before.

## 9. Compatibility: does every userscript extension work?

**Yes, for the core functionality.** The script deliberately avoids depending on any userscript-manager-specific API for anything essential:

- API key storage → plain `localStorage` (universal web standard).
- Loading the key → a standard `<input type="file">` + `FileReader` (universal web standard, works via the OS's normal file picker).
- Downloading the debug log → a standard `Blob` + object URL download link (universal web standard).
- AirLabs API calls → plain `fetch()` (universal web standard; works as long as AirLabs' server allows cross-origin requests from the browser, which it does).
- The flight-picker popup, endpoint-mode toggle, and airline-preference field → plain DOM elements, no special API needed.

The only manager-specific calls (`GM_getValue`, `GM_setValue`, `GM_deleteValue`, `GM_registerMenuCommand`) are legacy, optional, and **wrapped in `typeof` checks and `try`/`catch`** — they're used only to migrate an old Tampermonkey-stored key once, and to offer an extra menu-command shortcut on managers that support it. If an extension doesn't support them (e.g. the "Userscripts" app for Safari, or Tamperish), those calls are silently skipped and the script works exactly the same via `localStorage`.

Tested/confirmed with: **[Tamperish](https://github.com/username0x0a/Tamperish)** (macOS/Safari only — a native Safari extension, not a store-installed one; setup is: pick a local "Tampers" folder once, then drop scripts into domain-named subfolders, e.g. `dispatch.simbrief.com/`). Expected to work identically with: **Tampermonkey, Violentmonkey, Greasemonkey, the "Userscripts" app for Safari**, and any other manager that supports `@match` and `document-idle` — since none of those are manager-specific requirements.

**Windows note:** Tamperish itself is Safari/macOS-only (no Windows build exists, or is planned — it's a native Safari extension). On Windows, use **Tampermonkey** or **Violentmonkey** instead (Chrome/Edge/Firefox) — setup goes through the extension's own dashboard rather than a local folder, but is equally quick (see chapter 2).

## 10. Taxi bar in X-Plane 12

The TarmacSync plugin shows your taxi route at the top of the X-Plane screen as one straight bar, live. Click the aircraft in the bar and
the map unfolds under it:

<img class="shot" src="https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/Screenshots/TarmacSync_Taxi_Bar.png" alt="The taxi bar with the map open under it: from stand C8 to the holding point S4 of runway 24, with the red stripes of the holding points">

What you see in the bar:

- **White aircraft:** where you are on the route. It moves along while you taxi.
- **Blue line:** the part of the route still to go.
- **Yellow dashed line:** the part you have taxied. It appears behind the aircraft when you start rolling.
- **Signs under the line:** the taxiways of your route, in order. The **yellow sign** is the taxiway you are on now (A4E in the picture). When you turn onto the next taxiway, that sign turns yellow.
- **Left and right:** where you start and where you go: here stand C8 and the holding point S4 of runway 24. The runway is a blue sign with yellow letters; the sign of your holding point stands next to it. Your stand is a blue sign too. A click on a sign opens a list to choose from (chapter 10).
- **Top row:** TAXI OUT or TAXI IN and the airport, the time you have been taxiing (CHRONO), the time to go, the arrival time, the distance to go and your ground speed. With enough room it also shows the distance you have taxied.

The plugin also has a flight bar (route, aircraft, callsign, altitude, speed and distance to go). Both bars are on by default; you can switch each of them off in the settings. The flight bar shows from the holding point of your departure runway (as you go on to line up) until touchdown; the rest of the time on the ground the taxi bar shows. If you abandon the take-off and leave the runway, the taxi bar comes back. With the flight bar switched off, the taxi bar stays until you are airborne. They switch by themselves, a bounce on landing does not count. The aircraft on its line moves smoothly from origin to destination.

<img class="shot" src="https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/Screenshots/TarmacSync_Flight_Bar.png" alt="The flight bar on a flight from Amsterdam to Copenhagen">

Closing and minimising, the same for both bars:

- The **x** at the top left closes the bar. It stays closed until you switch it on again in the settings.
- A click on the **TarmacSync icon** minimises the bar: only the icon stays. Click it to open the bar again in its old size; drag it to move it.

<img class="shot" style="width:96%" src="https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/Screenshots/TarmacSync_Taxi_Bar_Explained.png" alt="The taxi bar and the map explained, with numbers in the picture">

**You do not see the bar? Put it back:**

1. Choose **Plugins → TarmacSync → Settings...**.
2. Open **Progress bars** and then **Taxi bar** (or **Flight bar**).
3. Tick **Taxi bar in X-Plane** (or **Flight bar in X-Plane**), if it is off.
4. Click **Reset**, next to **Size and place**. The bar opens in its first size, at the top of the screen.

The taxi bar shows on the ground, the flight bar from the holding point to the landing.

### The warning icon: another stand than in SimBrief

<img src="https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/Screenshots/TarmacSync_Other_Stand.png" style="width:50%;border-radius:6px" alt="The taxi bar with the warning triangle: the aircraft is on stand C8, and PLAN B24 is shown in red">

While you are parked, TarmacSync compares your stand with the departure gate of your newest SimBrief plan. Is it another one, then:

- the **TarmacSync icon** in the taxi bar becomes a **warning triangle** with a red edge, also when the bar is minimised;
- below your stand the planned one is shown in **red**, for example **PLAN B24**.

Park on the planned stand, or change the gate in SimBrief. The plan is read again when you load an airport or an aircraft, and every 2 minutes while you are parked. The warning goes away when you start to taxi. There is no warning when TarmacSync chose the gate itself (chapter 7), or when your scenery has no stand with that name.

### The map: click the aircraft

Click the **aircraft** in the taxi bar: the map of the airport unfolds under the bar, as wide as the bar. Click it again to
close the map. With no room under the bar it unfolds upwards.

- **Your route** is blue. The map turns with your nose and follows your aircraft.
- **The airport:** the pavement is grey, the taxi lines are yellow and every runway has a white edge and centre line. X-Plane's own airport comes first; a scenery add-on adds to it.
- **Your runway** has a blue sign with yellow letters. It stays on the map while part of the runway is in view.
- **Holding points:** two small red stripes across the taxiway, with the name beside them; all those of your runway and direction. Your route ends at the one you chose.
- **Signs:** the taxiways of your route and the ways that join it: yellow on dark grey. The taxiway you are on
  is dark on yellow, the same one as in the bar; when you have passed it, the next one turns yellow.
- **Stand numbers** show when you zoom in, only those of the terminal you are at. A name that would cover another one is left out; zoom in to see it.
- **The text grows along** with the size of the bar, with **text size** under Taxi bar in the settings, and when you zoom in.
- **Mouse wheel** or **[+]** and **[-]** = zoom, **drag** = move, **click** = your aircraft in the middle again.

The map moves with the bar and closes with it, also when the flight bar takes over at line-up. When you minimise the bar the map closes too; the icon then opens only the bar. Click the aircraft for the map. Everything comes from the
airport data of X-Plane (`apt.dat`). An airport without painted lines in that data shows its taxi network instead. The
blue route is TarmacPilot's (v1.0.26 or later) when it shows one, else the route TarmacSync plans itself.

### Real traffic: your route goes their way

The route TarmacSync plans itself takes the real taxi traffic into account, as TarmacPilot does. In this order:

1. **Flying online:** the taxi traffic on VATSIM or IVAO. xPilot connected is enough for VATSIM; for IVAO (or without xPilot) type your pilot ID in the settings.
2. Else **the real traffic of now**, from the free live map adsb.fi (adsb.lol when it does not answer).
3. Else **LiveTraffic**, the traffic in your simulator.
4. Else the airport data alone. Without internet the route simply comes from the airport data.

The way the traffic drives goes before keeping to the right-hand taxiway. A new route because of the traffic only replaces yours while you stand still, and never goes over a holding point, VIA or taxiway you chose yourself. **Settings > Route and traffic > Real traffic** switches it off; the grey words beside it show what is in use. While TarmacPilot leads, TarmacSync looks at no traffic itself. Only the place of the airport is sent to the live map; your pilot ID stays on your computer.

### The holding point: click the last sign

On the way out the last sign of the bar is your holding point. Click it: the list shows the other holding points of your runway and direction, with the runway left from each. Pick the one ATC gave you. After landing, while you are still on the runway, the first sign lists the other exits ahead.

### Another taxiway from ATC: click it in the taxi bar

This works with TarmacSync's own route and with a route of TarmacPilot (v1.0.25 or later).

**Why:** when you fly online (VATSIM, IVAO), ATC can give you another way than the one that was planned. With this you follow
the instruction of ATC with two clicks, also while you taxi.

- Taxiways with a **blue edge** in the taxi bar can be changed. Click one: a list opens with the taxiways you can take there
  instead, how much longer or shorter the route becomes, and the runways it crosses extra.
- Pick the taxiway ATC gave you. **Everything after it is planned again by itself**, to the same holding point or stand. The
  blue line, the wayfinder and the bar follow, usually within some seconds. Until then the old route stays.
- Did ATC give more changes? Click the next taxiway and pick again.
- The list closes as soon as you pick a taxiway. Click another taxiway in the bar and the list opens there instead; click the
  same one again to close it without a change.

Only taxiways ahead of you can be changed, as long as there is time to make the turn. The list holds only taxiways that
really connect, fit your aircraft and lead to where you go. If no good line can be made, your route stays as it was and
the list says so. A choice is **no clearance**: with TarmacPilot, it still stops at every holding point until you click
CLEARANCE, and a runway clearance given for the old route has to be given again.

Both bars can be switched in the TarmacSync settings window, and also in the **TarmacPilot** settings window under Integrations (rows shown there only when TarmacSync is installed). It is the same setting in the same file, `Output/preferences/TarmacSync.prf` (`sim_bar`, `flight_bar`), and a change in either place works within a second, without a restart.

### With and without TarmacPilot

TarmacSync works fully on its own. You get the same taxi bar, map and blue route line with only TarmacSync installed.

- **Weather on the map:** at the bottom left the QNH, temperature and wind of that airport, from its real METAR of at most two hours old (nothing when there is none).
- **X-Plane comes first:** the bar and the map show the airport where your aircraft is, also when your SimBrief plan starts somewhere else. Without a runway from the plan the bar takes the runway in use now: from the real take-offs, else from VATSIM or IVAO, else from the wind (the weather report, or the wind in X-Plane), and shows the route from your stand. So it also works without SimBrief: after the landing you get the airport where you are and a stand that fits your aircraft. Click the runway to choose another one; your choice stays. Back at the airport of the plan, its gate and runway count again.
- **Without TarmacPilot:** TarmacSync plans the route itself from the airport data (`apt.dat`). Taxi out: from your stand (behind the pushback) to the holding point of your runway. The bar is there at once, also while you stand at the gate. After the pushback the route is planned again from where you are. Taxi in: from the runway exit to your stand; it is prepared in the air. If you leave the route clearly, a new one is planned.
- **Your choices:** the runways come from your SimBrief plan and the stands from your dispatcher remarks. You choose another one in the bars themselves: click a blue sign and pick from the list. **RWY** lists all runways, the one with the most headwind first (runways with tailwind are greyed out, the chosen one is yellow; without a wind report the list says so). The **stand** lists the stands that suit your aircraft: big enough, at most one class bigger, and airline or general aviation to match; scroll with the mouse wheel. In the air the runway, exit and stand of your arrival are blue signs in the flight bar. What you choose is never overwritten. Without a flight plan you type the airports in the settings.

<img src="https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/Screenshots/TarmacSync_Choose_Runway_Stand.png" alt="Choose a runway or a stand in the taxi bar" width="100%">

  **Which stands suit your aircraft?** X-Plane's airport data gives every stand a size class. TarmacSync shows the stands of the class of your aircraft and one class bigger. Small and business aircraft get general aviation stands, airliners get airline and cargo stands. When nothing suits, the list becomes wider step by step; are all stands too small, the list says so. An aircraft type TarmacSync does not know sees all stands.

  | Class | Wingspan | For example |
  |---|---|---|
  | A | up to 15 m | Cessna 172 |
  | B | 15 to 24 m | CRJ200 |
  | C | 24 to 36 m | A320, 737 |
  | D | 36 to 52 m | 767 |
  | E | 52 to 65 m | 777, A350 |
  | F | 65 to 80 m | A380 |

- **No route possible** (the airport data has no taxi network there): the simple bar with Gate → VIA → HP → RWY shows once you roll.
- **The bar is always there on the ground** while it is switched on. With nothing to show yet, it is a calm bar with the airport and your stand, if known, and one line that says what is missing, for example **No flight plan yet** or **Choose a runway**. Click that line to open the settings or the list; click the aircraft for the map.
- **With TarmacPilot:** TarmacPilot leads while it shows a route; the taxi bar shows that route. When TarmacPilot asks for the runway clearance, a yellow **CLEARANCE** button shows in the top row of the bar (open the bar to see it when it is minimised). A click is the same as TarmacPilot's clearance command. TarmacSync's own route has no clearance: it does not steer.

While the TarmacSync taxi bar is switched on, TarmacPilot can leave its own wayfinder away. With TarmacPilot switched off under Connections, TarmacPilot keeps its wayfinder.

### On a tablet in the cockpit (AviTab)

The same bars and the map are a web page, so you can use them on a tablet in the cockpit. With [AviTab](https://github.com/fpw/avitab) and the free add-on [avitab-browser](https://github.com/rswilem/avitab-browser):

**Not on a Mac:** the browser in AviTab does not work there. Open the same address in Safari while X-Plane runs.

AviTab has no browser of its own. Download avitab-browser, unpack it and put the folder `avitab-browser` in `X-Plane 12/Resources/plugins/`, next to AviTab. Then start X-Plane again.

1. Open the browser in AviTab.
2. Type `http://127.0.0.1:8737/bar` in the address bar.

You see the taxi bar with the map open under it. Past the holding point the flight bar takes its place, and after the landing the taxi bar comes back. Zoom the map with **[+]** and **[-]** or the mouse wheel. `?pos=bottom` puts the bar at the bottom: `http://127.0.0.1:8737/bar?pos=bottom`. The address works on the X-Plane computer only; for another device see chapter 20.

<img class="shot" src="https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/Screenshots/TarmacSync_Web_Bar.png" alt="The page at /bar: the taxi bar with the airport map under it, from stand B24 to runway 24">

### Folder layout

```
X-Plane 12/Resources/plugins/PythonPlugins/
├── PI_TarmacSync.py        <- small starter; never changes
└── TarmacSync/             <- everything else
    ├── main.py
    ├── TarmacSync_lib/     <- code
    ├── TarmacSync_web/     <- the web pages for OBS and tablets (chapter 20)
    ├── changelog.txt
    ├── TarmacSync_Guide.pdf   <- the guide
    ├── TarmacSync_MANUAL.md   <- this manual
    └── LICENSE
```

To update by hand, copy the new files over the old ones. Your choices and settings are kept in `X-Plane 12/Output/preferences/TarmacSync.prf` and `X-Plane 12/Output/TarmacSync/selection.json`.

**On and off:** menu **Plugins → TarmacSync → Settings...**, or the line `sim_bar 0` in `TarmacSync.prf`.

## 11. Settings

### In the browser (toolbar on SimBrief)

| Toolbar item | What it does |
|---|---|
| **Real Flights** (blue) | Runs the lookup and fills in Flight Number / Airline / Gate / Terminal / Baggage / Remarks |
| **Debug** | Downloads `debug.txt` — full log of the last run(s) |
| **Load key** / **change key** | Paste your AirLabs API key, or choose a text file with it (only shown when relevant) |
| **Mode: Schedules / Routes** | Toggle AirLabs data source — precise-but-narrow vs. broad-but-generic (chapter 6) |
| **Airline** field | Optional IATA/ICAO code to prefer one airline on the route (chapter 4) — leave empty for "any airline" |

### In X-Plane (Plugins → TarmacSync → Settings...)

The window has four groups. All are closed the first time: click a heading to open or close it. What you open stays open the next time.

| Group | Part | What you can do |
|---|---|---|
| **Flight** | SimBrief | Your SimBrief Pilot ID, and fetch the flight plan. Without the ID no flight plan is used. Without a flight plan: the airports. Runway, exit and stand are chosen in the bars (chapter 10) |
| **Progress bars** | Taxi bar | On or off, opacity, text size, reset of size and place |
| | Flight bar | On or off, opacity, text size, reset of size and place |
| | Units | Metric or imperial for the taxi bar and its map (distances, temperature and pressure). Wind is always in knots; the flight bar keeps ft, kt and nm |
| **Route and traffic** | Real traffic | On or off, with the source in use; your VATSIM and IVAO pilot ID |
| **Connections** | TarmacPilot | On or off ("not installed" when you do not have it; that is fine) |
| | OBS | The address of the bar page (**Bar**), for OBS or a tablet (chapter 20) |

The airports, runways and stands come from your SimBrief plan; change only what you want different.

Drag a bar to move it. Drag the **three yellow stripes** in its bottom right corner to resize it.

## 12. Updates

- **The script:** installed through the TarmacXP install page, TarmacSync updates itself. Tampermonkey checks GitHub about once a day and installs a newer version automatically. If you installed an older version, press **Install TarmacSync** on the TarmacXP install page once more to get automatic updates.
- **The plugin:** the **[SkunkCrafts Updater](https://updater.skunkcrafts.com)** keeps the `TarmacSync` folder up to date. `PI_TarmacSync.py` never changes.

## 13. Troubleshooting and debug log

| Message | Cause | Fix |
|---|---|---|
| Mac: "Reading the airport..." takes a minute | A Mac with an Apple chip stops the Python that comes with XPPython3 | Install the free Python (3.10 or newer) from [python.org](https://www.python.org/downloads/) and start X-Plane again. TarmacSync finds it by itself |
| The taxi bar or flight bar is not on the screen | It is closed, minimised or moved out of view | **Plugins → TarmacSync → Settings... → Progress bars → Taxi bar** (or **Flight bar**): tick it, then click **Reset** next to **Size and place** |
| "No AirLabs API key set" | No key loaded yet | Click "Load key" and paste your key |
| `unknown_api_key` (in Debug log) | The key content is wrong (typo, extra characters, wrong file) | Copy the key again at airlabs.co, click "change key" and paste it. |
| `x CORS/network` | No connection, or AirLabs is blocking the request | Check your internet connection, try again later |
| `x no flight` / `x nothing found` | No route/flight found at AirLabs for this combination | Normal for lesser-known routes, or if your preferred airline doesn't fly this route; the script falls back to the SBRF format |
| Airline preference seems ignored, all airlines shown | The preferred airline genuinely has no flights on this specific route in AirLabs' data | Expected fallback behavior, not a bug — check the downloaded `debug.txt`'s "Candidates" list to confirm |
| `x field not found` | SimBrief changed its page layout | The selectors in `CONFIG.selectors` in the script need updating |
| Flight number looks wrong | A fallback scenario (reverse direction / SBRF) was used, not a direct match | Check the downloaded `debug.txt` for the `source` used (`airlabs` / `reverse` / `sbrf`) |
| Buttons overlap another extension's on-page button | Rare layout collision | The toolbar is a single flex container (see `getToolbar()` in the script) anchored bottom-right; adjust its `bottom`/`right` values if needed |
| No buttons appear at all, only in **Opera** | Regular Tampermonkey (5.3.x) requires a Chromium version of 120+; if Opera's underlying Chromium engine is older, Tampermonkey silently fails to inject any script at all — no error, no console output | Install **[Tampermonkey Legacy](https://chromewebstore.google.com/detail/tampermonkey-legacy/lcmhijbkigalmkeommnijlpobloojgfn)** from the Chrome Web Store instead (also installable in Opera) — an older-manifest build with no modern-Chromium requirement. After installing, enable "Allow access to search engine results" on its extension page, then reinstall the TarmacSync script as usual |

### Debug log

Click **Debug** in the toolbar to download `debug.txt`: everything the script did on this page (field values read, AirLabs calls made, errors, chosen flight, the exact URL called). **Never post your AirLabs API key.** For the plugin, the lines that start with `TarmacSync:` in the XPPython3 log in your X-Plane 12 folder show what went wrong.

## 14. Support

Questions, problems or ideas: open an issue on GitHub and pick **Bug report** or **Feature request**:
https://github.com/vPilotMcWillem/TarmacSync/issues/new/choose

Please include:
- your browser and userscript manager, and for the plugin your X-Plane version;
- what you expected and what happened;
- for a bug, the `debug.txt` from the **Debug** button.

## 15. What changed

- **Script 2.6:** paste your AirLabs key on the install page or in a window on SimBrief; a text file (.txt or .ini) still works. An RTF file does not work; TarmacSync now says so.
- **Script 2.5:** all messages on the button and in `debug.txt` are in English.
- **Script 2.4:** no arrival gate in AirLabs? With X-Plane running, TarmacSync gives a stand of your own scenery that fits your aircraft. The remarks say which gates were chosen by TarmacSync. The buttons of RFD, the old version, are switched off when it is still installed. (chapters 2 and 7)
- **Script 2.3:** the SimBrief toolbar, the flight picker and the install page use the Tarmac colours and the TarmacXP icons. New install step for the X-Plane plugin. The search itself is unchanged.
- **Script 2.2:** no gate in AirLabs? A real gate of that airport is taken from OpenStreetMap and goes into the remarks and into `ARRIVAL_STAND` for openSAM.
- **Script 2.1:** one-click install page, automatic updates, openSAM support through `ARRIVAL_STAND=<stand>;`, and GitHub issue forms.
- **Plugin 1.2.15:** the pictures and the guide show the new map. The plugin works the same as 1.2.14.
- **Plugin 1.2.14:** a clearer map with white edged runways, and the yellow lines of X-Plane's own airport when a scenery add-on has none; a departure route always stops before the runway, the right stand when its number is twice in the airport data, and the right airport when two are close together.
- **Plugin 1.2.13:** the bar and the map always show the airport where your aircraft is in X-Plane, also without a SimBrief plan, with the runway in use now; an airport is read much faster on a Mac.
- **Plugin 1.2.12:** TarmacSync plans the taxi route itself: taxi bar, map and blue line without TarmacPilot, also at the gate. The runways come from your SimBrief plan. Its route goes with the real taxi traffic. The bar is always there on the ground and says what is missing. A click on the holding point lists the other holding points. QNH, temperature and wind under the map, metric or imperial units. With TarmacPilot: a CLEARANCE button in the bar. (chapter 10) The runway and the stand are blue signs in the bars: a click lists all runways, best wind first, or the stands that suit your aircraft. Departure and Arrival are no longer in the settings.
- **Plugin 1.2.11:** a warning icon in the taxi bar while you are parked on another stand than your SimBrief plan says. The plan is read at once when you load an airport or an aircraft. No real arrival gate? Then a stand of your own scenery that fits your aircraft and airline. (chapters 7 and 10)
- **Plugin 1.2.10:** the text on the map grows along with the taxi bar, its text size setting and zooming in. The aircraft on the map is the one of the bar.
- **Plugin 1.2.9:** click the aircraft in the taxi bar and the map of the airport unfolds, as wide as the bar, with your route, the names of its taxiways, the runway and the stand numbers. The top row of the bar keeps the letter size of the other rows. (chapter 10)
- **Plugin 1.2.8:** the settings window explains how to minimise a bar: click the icon.
- **Plugin 1.2.7:** with TarmacPilot you can click a taxiway in the taxi bar and take another one, for when ATC gives another way online; the rest of the route is planned again by itself (chapter 10). And click the TarmacSync icon in the taxi bar or the flight bar to minimise it, and click the small square to open it again. The - button is gone; the x (close) stays. Dragging works on the icon too.
- **Plugin 1.2.6:** the taxi bar and the flight bar have an x (close) and a - (minimise) at the top left. A minimised bar is a small square with the icon; click it to open the bar again. The flight bar shows in the air, from take-off to touchdown; on the ground the taxi bar shows. They switch by themselves, a bounce on landing does not count.
- **Plugin 1.2.5:** the taxi bar and the flight bar can also be switched from the TarmacPilot settings window (Integrations); a change works at once, without a restart.
- **Plugin 1.2.4:** smaller and tidier: everything sits in the `TarmacSync` folder (`TarmacSync_lib` and `TarmacSync_web`). Without TarmacPilot you choose runway, holding point or exit, stand and VIA yourself. With TarmacPilot nothing changes.
- **Plugin 1.2.0:** movable and resizable taxi bar, flight bar, settings window, works without TarmacPilot, OBS pages.
- **Plugin 1.1.0:** taxi bar live in X-Plane 12, updates through the SkunkCrafts Updater.

The full lists are in `CHANGELOG.md` (SimBrief script) and `plugin/TarmacSync/changelog.txt` (X-Plane plugin).

## 16. Remove TarmacSync

- **The script:** delete TarmacSync in the dashboard of your userscript manager. Your API key is stored in the browser for `dispatch.simbrief.com`; clear the site data there if you want it gone too.
- **The plugin:** close X-Plane and delete `PI_TarmacSync.py` and the `TarmacSync` folder in `Resources/plugins/PythonPlugins`. If you also want your choices gone, delete `Output/preferences/TarmacSync.prf` and the folder `Output/TarmacSync`.

## 17. License

TarmacSync is licensed under the [Mozilla Public License, version 2.0](https://www.mozilla.org/MPL/2.0/). The license text is in the file `LICENSE`: in the root of the project and in the `TarmacSync` plugin folder. Gates taken from OpenStreetMap are © OpenStreetMap contributors, Open Database License (ODbL) 1.0. Flight data comes from AirLabs under your own account and its terms. The route planner is TarmacPilot's (MPL 2.0) and holds a method of OpenTaxi (MIT): see `THIRD_PARTY_NOTICES.md` in the `TarmacSync` plugin folder.

## 18. The TarmacXP Suite

Tarmac is a suite for X-Plane 12: **TarmacPilot** (taxis your aircraft), **TarmacView** (your view looks into the turn), **TarmacSync** (real flight data in SimBrief and the taxi bar) and **TarmacXP**, the brand and OBS kit. Every product works **on its own**: you never need another one. They also work **together**. Where they do, it happens by itself, as described here.

| Product | Together with TarmacSync |
|---|---|
| **TarmacPilot** | The taxi bar shows TarmacPilot's route. TarmacPilot writes it to `Output/TarmacPilot/taxi_route.json` (at most once a second, while it shows a route) and TarmacSync reads it. For the map it reads the route line from `Output/TarmacPilot/taxi_line.json`. A click on a taxiway goes back to TarmacPilot in `Output/TarmacPilot/taxi_ask.json`. This is on by default when `PI_TarmacPilot.py` is installed; switch it with **TarmacPilot** in the TarmacSync settings. Without a Pilot ID of its own, TarmacSync also uses the SimBrief Pilot ID that TarmacPilot saved. Without TarmacPilot TarmacSync plans the route itself (chapter 10). |
| **SimBrief and TarmacPilot** | The script writes `ARRIVAL_STAND=<gate>;` into the Dispatcher Remarks. TarmacPilot reads the same line from your flight plan as your arrival stand, just like openSAM does (chapter 7). So click **Real Flights** before you load the plan in X-Plane. |
| **TarmacView** | No direct link. You can use both at the same time. |
| **TarmacXP** | The brand behind the OBS frames, start screens and scenes in the `Streaming` folder of TarmacSync (chapter 20). |

## 19. Support the project

TarmacSync is free. If you like it and want to support its development, you can donate with PayPal: [paypal.me/WillemvandenBerg](https://paypal.me/WillemvandenBerg). Donating is voluntary and changes nothing in the software.

## 20. Streaming with OBS

The plugin serves the bars as web pages on your own computer, and the `Streaming` folder of TarmacSync has ready-made pictures in the style of the brand project **TarmacXP**.

### Live bars (Browser source)

1. In OBS click **Sources → + → Browser**.
2. Untick **Local file**.
3. As **URL** use `http://127.0.0.1:8737/bar` (X-Plane must be running). It shows the taxi bar at the top, the flight bar from the holding point until the landing, then the taxi bar again.
4. Set **Width** to 1920 and **Height** to 1080.

In OBS only the bar is shown, on a transparent background. Add `?map=1` for the map under it, and `?pos=bottom` to put the bar at the bottom (both: `/bar?map=1&pos=bottom`). In a normal browser the map is there already (`?map=0` hides it). The old addresses `/taxi` and `/flight` keep working.

`http://127.0.0.1:8737/` shows the link and the current status. These addresses work on the X-Plane computer only. OBS or a tablet on another device? Put the line `host 192.168.1.150` (the address of the X-Plane computer) in `TarmacSync.prf`, restart X-Plane, and use that address instead of `127.0.0.1`, on every device.

### Pictures

| What | Where in TarmacSync |
|---|---|
| Stream frame, middle transparent (1920 x 1080 and 3840 x 2160) | `Streaming/TarmacSync_stream_frame_1080p.png`, `Streaming/TarmacSync_stream_frame_4K.png` |
| Start screen (3840 x 2160) | `Streaming/TarmacSync_start_screen.png` |
| Starting soon, be right back, ending, offline, lower third, logo bug, webcam frame, stinger | `Streaming/` |
| Animated overlay for a browser source | `Streaming/overlay.html?p=sync` |

In OBS: **Sources → + → Image**, choose the file and put it above your game capture. Everything is in the [Streaming folder of the TarmacSync repository](https://github.com/vPilotMcWillem/TarmacSync/tree/main/Streaming), the pictures and the stinger also as one download: `Streaming/TarmacSync_OBS.zip`.
