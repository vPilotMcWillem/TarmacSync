# TarmacSync for SimBrief

A userscript for [dispatch.simbrief.com](https://dispatch.simbrief.com/) that fills in a **real flight number** for your planned route using the [AirLabs](https://airlabs.co) API. It also fills in the **departure and arrival gate and terminal** and the **baggage claim**, writes them with **status and delay** into the Dispatcher Remarks, and sets the **arrival stand for openSAM**. In X-Plane 12 the TarmacSync plugin shows your taxi route live as a **taxi bar**.

Works with any userscript manager: Tampermonkey, Violentmonkey, Tamperish, Greasemonkey, Safari's built-in *Userscripts*.

![TarmacSync infographic](Screenshots/TarmacSync_Infographic.png)

## Quick install (one-time)

Open the **[install page](https://vpilotmcwillem.github.io/TarmacSync/install.html)** and follow its four steps:

1. **Get Tampermonkey:** the free extension that runs the script. The page detects your browser and links the right one.
2. **Install TarmacSync:** click the button, then **Install** in Tampermonkey.
   *Manual alternative:* any userscript manager (Violentmonkey, Safari *Userscripts*, …) with the [raw `TarmacSync.user.js`](https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/TarmacSync.user.js).
3. **Load your key:** get a free API key at [airlabs.co](https://airlabs.co) (about 1,000 queries/month) and put it in [`apikey.ini`](apikey.ini) (`api_key=YOUR_KEY`). Open [dispatch.simbrief.com](https://dispatch.simbrief.com/), click **Load key** in the TarmacSync toolbar and select the file.
4. **Install the taxi bar (optional):** choose your X-Plane 12 folder (Chrome, Edge, Opera) or unpack the zip there (every browser). Needs XPPython3.

Ready: fill in Depart / Arrive as usual and click **Real Flights**.

The script stays installed and runs every time you visit SimBrief Dispatch.

## <img src="Screenshots/icons/pilot_to_your_stand_64.png" width="32" height="32" alt=""> openSAM users

TarmacSync puts the arrival stand in your Dispatcher Remarks (as `ARRIVAL_STAND=<gate>;`). openSAM reads it from your SimBrief OFP and readies the jetway at that stand after arrival. When AirLabs has no gate, TarmacSync fills in a real gate of that airport. The name must match a stand name in the airport's scenery.

## Using it

| Toolbar item | What it does |
|---|---|
| **Real Flights** | Looks up the flight and fills Flight Number, Airline, Gate, Terminal, Baggage Claim and Remarks |
| **Airline** | Optional IATA/ICAO code to prefer one airline on the route |
| **Mode: Schedules / Routes** | *Schedules*: live, precise data (about 10 h ahead only). *Routes*: weekly patterns, generic data, unlimited range |
| **Debug** | Downloads `debug.txt` with a full log of the run, for troubleshooting |
| **Load key / change key** | Load or replace your AirLabs API key (only shown when needed) |

Button feedback: `✓ <number>` = success, `x <reason>` = failed, `...` = lookup in progress.

If no real flight matches, TarmacSync falls back to a reverse-direction parity guess and then to an SBRF-format number, so the Flight Number field is never left empty.

## <img src="Screenshots/icons/sync_real_flight_data_64.png" width="32" height="32" alt=""> What TarmacSync fills in

Flight number · airline · departure gate and terminal · arrival gate and terminal · arrival stand (openSAM) · baggage claim · status and delay in the Dispatcher Remarks.

## <img src="Screenshots/icons/sync_taxi_bar_64.png" width="32" height="32" alt=""> Taxi bar in X-Plane 12

![TarmacSync taxi bar](Screenshots/TarmacSync_Taxi_Bar.png)

The TarmacSync plugin shows your taxi route as one straight bar at the bottom of the X-Plane screen, live: the blue route still to go, the yellow dashed line already taxied, and the taxiway you are on.

**Install:** step 4 of the [install page](https://vpilotmcwillem.github.io/TarmacSync/install.html). You need X-Plane 12 with XPPython3. **TarmacPilot** is optional: without it you choose the runway and stand in the settings. Updates come through the **SkunkCrafts Updater**. On and off: **Plugins → TarmacSync → Settings...** More in [plugin/README.md](plugin/README.md).

## Good to know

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
| ![Main](Screenshots/TarmacSync_main.png) | ![Infographic](Screenshots/TarmacSync_Infographic.png) |
| ![Schedules](Screenshots/TarmacSync_Choose_Scheduled.png) | ![Routes](Screenshots/TarmacSync_Choose_Routes.png) |

## Releases

The latest release contains the complete package as a zip: [Releases](../../releases/latest).

## Privacy

Your API key is stored only in your own browser (`localStorage`) and is only sent to `airlabs.co`. Never commit your real `apikey.ini` — the file in this repository contains a placeholder.

---

Like this project? You can support the development: [![Donate via PayPal](docs/donate.svg)](https://www.paypal.com/cgi-bin/webscr?cmd=_s-xclick&hosted_button_id=8DN9LYD5VP4NY)
