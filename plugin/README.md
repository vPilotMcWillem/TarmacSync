# TarmacSync plugin — the taxi bar in X-Plane 12

![TarmacSync taxi bar](../Screenshots/TarmacSync_Taxi_Bar.png)

The taxi bar sits at the top of the X-Plane screen: your route as one straight line, live. Drag it where you like.

**Reading the bar**

- **Left and right:** where you start and where you go. The runway is a blue sign with yellow letters. The stand is a blue sign too. Click a sign for the list of runways (best wind first) or of the stands that suit your aircraft.
- **White aircraft:** you. It moves along while you taxi.
- **Blue line:** still to go. **Yellow dashed line:** what you have taxied.
- **Yellow sign:** the taxiway you are on now.
- **Grey dot on the line:** one taxiway becomes the next.
- **Double yellow stripe:** a holding point before a runway.
- **Narrow grey runway** with a white dashed line, its name below it (such as **xRWY 18C/36C**): a runway you cross.
- **Top row:** the airport, the time, the distance to go and your ground speed.
- **Warning icon:** you are parked on another stand than your SimBrief plan says; the planned stand is shown in red.
- With no route yet, the bar says what is missing.

**Clicking**

- **Aircraft:** opens and closes the map of the airport.
- **Taxiway with a blue edge:** choose another one, for example from ATC.
- **Holding point** (the last sign): choose another holding point of your runway.
- **CLEARANCE** (only with TarmacPilot): a yellow button when you can confirm the runway clearance.

**The map** shows your route in blue, the names of the taxiways, your runway in a blue sign, the holding points of your runway with two red stripes, the stand numbers when you zoom in, and the real weather of the airport.

The route is TarmacPilot's while it shows one, else TarmacSync's own, planned from the airport data and the real taxi traffic.

## The flight bar

On by default, like the taxi bar. It shows from the holding point of your departure runway until the landing, with route, gates, aircraft, callsign, altitude, speed and distance to go. With the flight bar off, the taxi bar stays until you are airborne.

## OBS and tablet

`http://127.0.0.1:8737/bar` shows the taxi bar with the map under it and changes to the flight bar by itself. For a tablet in the cockpit use AviTab with the free add-on [avitab-browser](https://forums.x-plane.org/files/file/93812-avitab-browser-a-web-browser-addon-for-the-avitab-plugin/). Not on a Mac: open the address in Safari there. In OBS the same address shows only the bar (`?map=1` adds the map). More in chapter 20 of the guide.

## Install
1. You need X-Plane 12 with **XPPython3**. **TarmacPilot** is optional: without it TarmacSync plans the route itself (runways from SimBrief; another runway, holding point, exit or stand is a click in the bars).
2. Open the [TarmacXP install page](https://vpilotmcwillem.github.io/TarmacXP/install/) and choose **TarmacSync**: click **Choose X-Plane folder** at the top (Chrome, Edge, Opera), then **Install TarmacSync** in step 4, or unpack the zip from step 4 there (every browser). By hand: copy `PI_TarmacSync.py` and the `TarmacSync` folder to `X-Plane 12/Resources/plugins/PythonPlugins/`.
3. Start X-Plane.

## Updates
The **[SkunkCrafts Updater](https://updater.skunkcrafts.com)** keeps the `TarmacSync` folder up to date. `PI_TarmacSync.py` never changes.

## Settings
**Plugins → TarmacSync → Settings...**: your SimBrief Pilot ID, metric or imperial units (bars and map), TarmacPilot on or off, real traffic on or off with your VATSIM or IVAO pilot ID. Switch the taxi bar and the flight bar on or off, and set their opacity and text size. Drag a bar to move it; its bottom right corner resizes it. At its top left, **x** closes the bar (switch it on again in the settings). Click the TarmacSync icon to minimise the bar to just the icon; click it to open the bar again. Click the aircraft in the taxi bar to open or close the map. When both are on, the flight bar shows from the holding point of your departure runway until touchdown; the rest of the time on the ground the taxi bar shows. They switch by themselves, a bounce on landing does not count.
