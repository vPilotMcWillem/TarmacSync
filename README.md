# TarmacSync for SimBrief

[![Install TarmacSync](docs/install_button.svg)](https://vpilotmcwillem.github.io/TarmacXP/install/)

![TarmacSync infographic](Screenshots/TarmacSync_Infographic_Map.png)

A userscript for [dispatch.simbrief.com](https://dispatch.simbrief.com/) that fills in a **real flight number** for your planned route using the [AirLabs](https://airlabs.co) API. It also fills in the **departure and arrival gate and terminal** and the **baggage claim**, writes them with **status and delay** into the Dispatcher Remarks, and sets the **arrival stand for openSAM**. In X-Plane 12 the TarmacSync plugin shows your taxi route live as a **taxi bar**.

Works with any userscript manager: Tampermonkey, Violentmonkey, Tamperish, Greasemonkey, the free *Userscripts* app for Safari. The taxi bar in X-Plane 12 works with the most common aircraft.

## Quick install (one-time)

Open the **[TarmacXP install page](https://vpilotmcwillem.github.io/TarmacXP/install/)**, choose **TarmacSync** and follow its four steps.

- **Taxi bar:** needs [XPPython3](https://xppython3.readthedocs.io/).
- **Manual alternative for the script (optional):** any userscript manager (Violentmonkey, Safari *Userscripts*, …) with the [raw `TarmacSync.user.js`](https://raw.githubusercontent.com/vPilotMcWillem/TarmacSync/main/TarmacSync.user.js).
- **Your AirLabs key (optional):** get a free key at [airlabs.co](https://airlabs.co) (about 1,000 queries/month). The template [`apikey.ini`](apikey.ini) has the line `api_key=YOUR_KEY`.

Ready: fill in Depart / Arrive as usual and click **Real Flights**. The script stays installed and runs every time you visit SimBrief Dispatch.

After installing, this toolbar is on SimBrief; click **Real Flights**.

![The TarmacSync toolbar on SimBrief](Screenshots/TarmacSync_Toolbar.png)

Several flights found? Click one, or click **Choose automatically** (the departure time closest to yours). **Cancel (fill in nothing)** fills in nothing.

With the airline field empty you see the flights of all airlines:

<img src="Screenshots/TarmacSync_Choose_All_Airlines.png" width="300" alt="Choose a flight with the airline field empty: a long list with the flights of all airlines">

With an airline code filled in, here `KL`, you see only that airline:

<img src="Screenshots/TarmacSync_Choose_KL.png" width="300" alt="Choose a flight with KL in the airline field: 4 flights found, all KL">

## What it does

### <img src="Screenshots/icons/sync_rabbit_64.png" width="32" height="32" alt=""> TarmacRabbit, the light that shows you the way

A light runs ahead of your nose wheel along your taxi route. Keep your eyes outside and follow it. It has clear colours for colour-blind pilots too.

![TarmacRabbit: how it works](Screenshots/TarmacSync_Rabbit.png)

### <img src="Screenshots/icons/sync_real_flight_data_64.png" width="32" height="32" alt=""> What TarmacSync fills in

Flight number · airline · departure gate and terminal · arrival gate and terminal · arrival stand (openSAM) · baggage claim · status and delay in the Dispatcher Remarks.

### <img src="Screenshots/icons/pilot_to_your_stand_64.png" width="32" height="32" alt=""> openSAM users

TarmacSync puts the arrival stand in your Dispatcher Remarks (as `ARRIVAL_STAND=<gate>;`). openSAM reads it from your SimBrief OFP and readies the jetway at that stand after arrival. When AirLabs has no gate and X-Plane is running, TarmacSync fills in a stand of your own scenery that fits your aircraft, first one of your airline. Without X-Plane it is a real gate of that airport from OpenStreetMap; its name must match a stand name in the airport's scenery.

### <img src="Screenshots/icons/sync_taxi_bar_64.png" width="32" height="32" alt=""> Taxi bar in X-Plane 12

![TarmacSync taxi bar](Screenshots/TarmacSync_Taxi_Bar.png)

The taxi bar shows your way from the gate to the runway, and after landing from the runway to your stand. It is one straight line, live, in X-Plane.

**How to use it**

1. Make your flight plan in SimBrief and load your aircraft at the gate. The runways come from your plan, and TarmacSync plans the route.
2. The bar is there at once: your stand on the left, your runway on the right in a **blue sign with yellow letters**.
3. Taxi. The white aircraft moves along the line. **Blue** is still to go, **yellow dashed** is what you have taxied. The **yellow sign** is the taxiway you are on.
4. Stop at your holding point, the last sign before the runway.

**The marks on the line**

- **Grey dot:** one taxiway becomes the next.
- **Double yellow stripe:** a holding point before a runway.
- **Narrow grey runway** with a white dashed line, its name below it (such as **xRWY 18C/36C**): a runway you cross.

**What you can click**

- **The aircraft:** the map of the airport opens under the bar. Click it again to close the map.
- **A taxiway with a blue edge:** choose another one, for when ATC gives you another way. The rest of the route is planned again by itself.
- **The holding point:** choose another holding point of the same runway. You see how much runway is left from each one.
- **The TarmacSync icon:** the bar is minimised to just the icon. Click it to open the bar again.

**What the map shows**

- Your route in blue, your runway in a blue sign, and the names of the taxiways on your way.
- **Click a blue sign to choose:** the runway sign lists all runways, best wind first; the stand sign lists the stands that suit your aircraft (its size class A to F, and airline or general aviation).

![Choose a runway or a stand in the taxi bar](Screenshots/TarmacSync_Choose_Runway_Stand.png)

- Every holding point of your runway with **two small red stripes** and its name.
- The stand numbers of your terminal when you zoom in: mouse wheel, or **[+]** and **[-]**.
- The real weather of the airport at the bottom: QNH, temperature and wind.

![The taxi bar and the map explained](Screenshots/TarmacSync_Taxi_Bar_Explained.png)

**On another stand than in SimBrief?** The TarmacSync icon becomes a warning triangle, with the planned stand in red. Here you are on stand C8, and SimBrief planned B24.

<img src="Screenshots/TarmacSync_Other_Stand.png" width="388" alt="The taxi bar with the warning triangle: the aircraft is on stand C8, and PLAN B24 is shown in red">

**Real traffic:** the route goes the way the real traffic goes: VATSIM or IVAO when you fly online, else a live traffic map, else LiveTraffic. You can switch it off in the settings.

**Flight bar** (on by default, like the taxi bar): from the moment you pass the holding point of your departure runway until the landing it takes the place of the taxi bar, with your route, gates, aircraft, callsign, altitude, speed and distance to go. With the flight bar off, the taxi bar stays until you are airborne.

![TarmacSync flight bar](Screenshots/TarmacSync_Flight_Bar.png)

**Install:** open the [TarmacXP install page](https://vpilotmcwillem.github.io/TarmacXP/install/), choose **TarmacSync**, step 4. You need X-Plane 12 with XPPython3. **TarmacPilot** is optional: the taxi bar and the map work without it. Updates come through the **[SkunkCrafts Updater](https://updater.skunkcrafts.com)**. On and off: **Plugins → TarmacSync → Settings...** More in [plugin/README.md](plugin/README.md).

## Works with the TarmacXP Suite

TarmacSync works on its own, and together with the other Tarmac products. With **TarmacPilot** the taxi bar shows TarmacPilot's route, and the stand in your SimBrief plan (`ARRIVAL_STAND=`) is the stand TarmacPilot taxis to. **TarmacView** has no direct link. More in the [user guide](Documentation/TarmacSync_Guide.pdf).

## Settings

### In the browser

The toolbar on SimBrief Dispatch (bottom right):

| Toolbar item | What it does |
|---|---|
| **Real Flights** | Looks up the flight and fills Flight Number, Airline, Gate, Terminal, Baggage Claim and Remarks |
| **Airline** | Optional IATA/ICAO code to prefer one airline on the route |
| **Mode: Schedules / Routes** | *Schedules*: live, precise data (about 10 h ahead only). *Routes*: weekly patterns, generic data, unlimited range |
| **Debug** | Downloads `debug.txt` with a full log of the run, for troubleshooting |
| **Load key / change key** | Paste your AirLabs API key, or choose a text file with it (only shown when needed) |

Button feedback: `✓ <number>` = success, `x <reason>` = failed, `...` = lookup in progress.

If no real flight matches, TarmacSync falls back to a reverse-direction parity guess and then to an SBRF-format number, so the Flight Number field is never left empty.

### In X-Plane

**Plugins → TarmacSync → Settings...**: your SimBrief Pilot ID, metric or imperial units, TarmacPilot on or off, real traffic, the taxi bar and the flight bar on or off, and their opacity and text size. Click a blue sign in the bars to choose another runway (best wind first), exit or stand. Drag a bar to move it; its bottom right corner resizes it. At its top left, **x** closes the bar (switch it on again in the settings). Click the TarmacSync icon to minimise the bar to just the icon; click it to open the bar again. Click the aircraft in the taxi bar to open or close the map.

## Updates

Installed through the [TarmacXP install page](https://vpilotmcwillem.github.io/TarmacXP/install/), TarmacSync updates itself: Tampermonkey checks GitHub about once a day and installs a newer version automatically. If you installed an older version, press **Install TarmacSync** on the TarmacXP install page once more to get automatic updates.

The plugin: the **[SkunkCrafts Updater](https://updater.skunkcrafts.com)** keeps the `TarmacSync` folder up to date.

## Troubleshooting and debug log

Something does not work? See *Problems and solutions* in the [user guide](Documentation/TarmacSync_Guide.pdf). The **Debug** button in the toolbar downloads `debug.txt` with a full log of the run.

- **10-hour window:** in *Schedules* mode AirLabs only looks about 10 hours into the future (and never into the past). Planning further ahead triggers the fallback logic, or use *Routes* mode.
- **Overwrite warning:** the Flight Number and Remarks fields are replaced without confirmation.
- **API quota:** every click costs 1–2 queries; a free account covers roughly 500–1,000 SimBrief flights per month.
- **Opera:** older Opera builds (Chromium below 120) silently fail with regular Tampermonkey. Install [Tampermonkey Legacy](https://chromewebstore.google.com/detail/tampermonkey-legacy/lcmhijbkigalmkeommnijlpobloojgfn) instead.
- **Privacy:** Your API key is stored only in your own browser (`localStorage`) and is only sent to `airlabs.co`. Never commit your real `apikey.ini` — the file in this repository contains a placeholder.

## Support

Found a bug or have an idea? [Open an issue](https://github.com/vPilotMcWillem/TarmacSync/issues/new/choose) and pick **Bug report** or **Feature request**. For a bug, please attach the `debug.txt` from the **Debug** button in the TarmacSync toolbar. **Never post your AirLabs API key.**

## What changed

- **Plugin 1.2.16:** a new, simpler user guide, with a separate install guide, and the new logo "Live taxi routes". The settings window shows the version and the license at the bottom. The taxi bar and the map work the same as 1.2.15.
- **Plugin 1.2.15:** the pictures and the guide show the new map. The plugin works the same as 1.2.14.
- **Plugin 1.2.14:** a clearer map with white edged runways, and the yellow lines of X-Plane's own airport when a scenery add-on has none; a departure route always stops before the runway, the right stand when its number is twice in the airport data, and the right airport when two are close together.
- **Plugin 1.2.13:** the bar and the map always show the airport where your aircraft is in X-Plane, also without a SimBrief plan, with the runway in use now; an airport is read much faster on a Mac.
- **Plugin 1.2.12:** TarmacSync plans the taxi route itself: taxi bar, map and blue line without TarmacPilot, also at the gate. The runways come from your SimBrief plan. Its route goes with the real taxi traffic (VATSIM or IVAO, else the live traffic map, else LiveTraffic). The bar is always there on the ground and says what is missing. A click on the holding point lists the other holding points. QNH, temperature and wind under the map, metric or imperial units. With TarmacPilot: a CLEARANCE button in the bar. The runway and the stand are blue signs in the bars: a click lists all runways, best wind first, or the stands that suit your aircraft. Departure and Arrival are no longer in the settings.
- **Plugin 1.2.11:** a warning icon in the taxi bar while you are parked on another stand than your SimBrief plan says. The plan is read at once when you load an airport or an aircraft. No real arrival gate? Then a stand of your own scenery that fits your aircraft and airline.
- **Plugin 1.2.10:** the text on the map grows along with the taxi bar, its text size setting and zooming in. The aircraft on the map is the one of the bar.
- **Plugin 1.2.9:** click the aircraft in the taxi bar and the map of the airport unfolds, as wide as the bar, with your route, the names of its taxiways, the runway and the stand numbers. The top row of the bar keeps the letter size of the other rows.
- **Plugin 1.2.8:** the settings window explains how to minimise a bar: click the icon.
- **Plugin 1.2.7:** with TarmacPilot you can click a taxiway in the taxi bar and take another one, for when ATC gives another way online; the rest of the route is planned again by itself. And click the TarmacSync icon in the taxi bar or the flight bar to minimise it, and click the small square to open it again. The - button is gone; the x (close) stays. Dragging works on the icon too.
- **Plugin 1.2.6:** the taxi bar and the flight bar have an x (close) and a - (minimise) at the top left. A minimised bar is a small square with the icon; click it to open the bar again. The flight bar shows in the air, from take-off to touchdown; on the ground the taxi bar shows. They switch by themselves, a bounce on landing does not count.
- **Plugin 1.2.5:** the taxi bar and the flight bar can also be switched from the TarmacPilot settings window (Integrations); a change works at once, without a restart.
- **Plugin 1.2.4:** smaller and tidier: everything sits in the `TarmacSync` folder. Without TarmacPilot you choose runway, holding point or exit, stand and VIA yourself.
- **Script 2.6:** paste your AirLabs key on the install page or in a window on SimBrief; a text file (.txt or .ini) still works. An RTF file does not work; TarmacSync now says so.
- **Script 2.5:** all messages on the button and in `debug.txt` are in English.
- **Script 2.4:** no arrival gate in AirLabs? With X-Plane running, TarmacSync gives a stand of your own scenery that fits your aircraft. The remarks say which gates were chosen by TarmacSync. The buttons of RFD, the old version, are switched off when it is still installed.
- **Script 2.3:** the toolbar, flight picker and install page in the Tarmac colours; install step for the X-Plane plugin.

All versions: [CHANGELOG.md](CHANGELOG.md) (SimBrief script) and [changelog.txt](plugin/TarmacSync/changelog.txt) (X-Plane plugin).

## Documentation

- [User guide (PDF)](Documentation/TarmacSync_Guide.pdf): your first flight, the taxi bar and the map, another route from ATC, problems and solutions
- [TarmacXP install page](https://vpilotmcwillem.github.io/TarmacXP/install/) and the [infographic](Screenshots/TarmacSync_Infographic_Map.png)
- [Changelog](CHANGELOG.md)
- The latest release contains the complete package as a zip: [Releases](../../releases/latest)

## License

TarmacSync is licensed under the [Mozilla Public License, version 2.0](LICENSE). The license text is also in the `TarmacSync` plugin folder. Gates taken from OpenStreetMap are © OpenStreetMap contributors, ODbL 1.0.

## OBS and tablet

The plugin has two addresses: `http://127.0.0.1:8737/bar` for the bar, also in avitab-browser, and `http://127.0.0.1:8737/` for the start page with a link and the status. The bar page shows the taxi bar with the airport map open under it, the flight bar once you are past the holding point, and the taxi bar again after the landing.

- **Tablet in the cockpit:** in AviTab with the free add-on [avitab-browser](https://forums.x-plane.org/files/file/93812-avitab-browser-a-web-browser-addon-for-the-avitab-plugin/), type the address in the address bar. Not on a Mac: open the address in Safari there. Zoom with **[+]** and **[-]** or the mouse wheel.
- **OBS:** add a **Browser** source with the same address (1920 x 1080). It shows only the bar, on a transparent background; `?map=1` adds the map, `?pos=bottom` puts the bar at the bottom.

![The /bar page: the taxi bar with the map under it](Screenshots/TarmacSync_Web_Bar.png)

The address works on the X-Plane computer only, unless you set `host` (see *On another device* in the guide). The [Streaming folder](https://github.com/vPilotMcWillem/TarmacSync/tree/main/Streaming) also has a stream frame (`Streaming/TarmacSync_stream_frame_1080p.png` and `_4K.png`), a start screen (`Streaming/TarmacSync_start_screen.png`), more scenes and the animated overlay `Streaming/overlay.html?p=sync`.

## Support the project

TarmacSync is free. If you like it, you can support its development:

<a href="https://paypal.me/WillemvandenBerg"><img src="docs/TarmacSync_donate.png" alt="Donate with PayPal" width="220"></a>
