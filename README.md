# TarmacSync for SimBrief

A userscript for [dispatch.simbrief.com](https://dispatch.simbrief.com/) that fills in a **real flight number** for your planned route using the [AirLabs](https://airlabs.co) API. Where available it also fills in **Gate, Terminal, Baggage Claim** and writes **Status / Delay** into the Dispatcher Remarks.

Works with any userscript manager: Tampermonkey, Violentmonkey, Tamperish, Greasemonkey, Safari's built-in *Userscripts*.

![TarmacSync infographic](Screenshots/TarmacSync_Infographic.png)

## Quick install (one-time)

1. Open the **[one-click installer page](https://vpilotmcwillem.github.io/TarmacSync/install.html)** (or download [`install.html`](install.html) and open it). It detects your browser, links the right Tampermonkey, and installs the script with one click.
   *Manual alternative:* install a userscript manager (Tampermonkey, Violentmonkey, Safari *Userscripts*, …), then open the [raw `TarmacSync.user.js`](https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/TarmacSync.user.js) and press **Install**.
3. Sign up at [airlabs.co](https://airlabs.co) for a free API key (about 1,000 queries/month).
4. Put the key in [`apikey.ini`](apikey.ini) (`api_key=YOUR_KEY`).
5. Open [dispatch.simbrief.com](https://dispatch.simbrief.com/), click **Load key** in the TarmacSync toolbar and select the file.
6. Fill in Depart / Arrive as usual and click **Real Flights**.

The script stays installed and runs every time you visit SimBrief Dispatch.

## openSAM users

TarmacSync writes `ARRIVAL_STAND=<gate>;` into the Dispatcher Remarks when the arrival gate is known. openSAM reads this line from your SimBrief OFP and selects that stand automatically after arrival. If no gate is known the line stays empty and you can type the stand in yourself. The name must match a stand name in the airport's scenery.

## Using it

| Toolbar item | What it does |
|---|---|
| **Real Flights** | Looks up the flight and fills Flight Number, Airline, Gate, Terminal, Baggage Claim and Remarks |
| **Airline preference** | Optional IATA/ICAO code to prefer one airline on the route |
| **Mode: Schedules / Routes** | *Schedules*: live, precise data (about 10 h ahead only). *Routes*: weekly patterns, generic data, unlimited range |
| **Debug** | Downloads `debug.txt` with a full log of the run, for troubleshooting |
| **Load key / change key** | Load or replace your AirLabs API key (only shown when needed) |

Button feedback: `✓ <number>` = success, `x <reason>` = failed, `...` = lookup in progress.

If no real flight matches, TarmacSync falls back to a reverse-direction parity guess and then to an SBRF-format number, so the Flight Number field is never left empty.

## What TarmacSync does and does not fill

| Filled | Never touched |
|---|---|
| Flight number, airline, gate, terminal, baggage claim, dispatcher remarks | Aircraft type, route, payload, departure time (EOBT), Depart / Arrive |

## Limitations to know about

- **10-hour window:** in *Schedules* mode AirLabs only looks about 10 hours into the future (and never into the past). Planning further ahead triggers the fallback logic, or use *Routes* mode.
- **Overwrite warning:** the Flight Number and Remarks fields are replaced without confirmation.
- **API quota:** every click costs 1–2 queries; a free account covers roughly 500–1,000 SimBrief flights per month.
- **Opera:** older Opera builds (Chromium below 120) silently fail with regular Tampermonkey. Install [Tampermonkey Legacy](https://chromewebstore.google.com/detail/tampermonkey-legacy/lcmhijbkigalmkeommnijlpobloojgfn) instead.

## Documentation

- [User manual](Documentation/TarmacSync_MANUAL.md) — install, API key, usage, troubleshooting, compatibility
- [PDF guide](Documentation/TarmacSync_Guide.pdf)
- [Changelog](CHANGELOG.md)

## Updates

Installed through the [installer page](https://vpilotmcwillem.github.io/TarmacSync/install.html), TarmacSync updates itself: Tampermonkey checks GitHub about once a day and installs a newer version automatically. If you installed an older version, press **Install TarmacSync** on the installer page once more to get automatic updates.

## Problems and requests

Found a bug or have an idea? [Open an issue](https://github.com/vPilotMcWillem/TarmacSync/issues/new/choose) and pick **Bug report** or **Feature request**. For a bug, please attach the `debug.txt` from the **Debug** button in the TarmacSync toolbar. **Never post your AirLabs API key.**

## Screenshots

| | |
|---|---|
| ![Main](Screenshots/TarmacSync_main.png) | ![Quick overview](Screenshots/TarmacSync_Quick_Guide.png) |
| ![Schedules](Screenshots/TarmacSync_Choose_Scheduled.png) | ![Routes](Screenshots/TarmacSync_Choose_Routes.png) |

## Releases

The latest release contains the complete package as a zip: [Releases](../../releases/latest).

## Privacy

Your API key is stored only in your own browser (`localStorage`) and is only sent to `airlabs.co`. Never commit your real `apikey.ini` — the file in this repository contains a placeholder.
