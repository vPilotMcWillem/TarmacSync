# TarmacSync plugin — the taxi bar in X-Plane 12

![TarmacSync taxi bar](../Screenshots/TarmacSync_Taxi_Bar.png)

The taxi bar sits at the bottom of the X-Plane screen: your route as one straight line, live.

- **Blue route:** what is still to come.
- **Yellow dashed line:** what you have taxied.
- The sign of the taxiway you are on is **yellow**.
- At the top: TAXI OUT or TAXI IN, the airport, metres taxied (when there is room), metres to go and your ground speed.
- The aircraft moves along every frame, with your ground speed.
- **Warning icon:** you are parked on another stand than your SimBrief plan says; the planned stand is shown in red.
- **Map:** click the aircraft and the map of the airport unfolds, as wide as the bar; click it again to close it.

## Install
1. You need X-Plane 12 with **XPPython3**. **TarmacPilot** is optional: without it you choose runway, holding point or exit, stand and VIA yourself in the settings.
2. Open the [install page](https://vpilotmcwillem.github.io/TarmacSync/install.html) and use step 4: choose your X-Plane folder (Chrome, Edge, Opera) or unpack the zip there (every browser). By hand: copy `PI_TarmacSync.py` and the `TarmacSync` folder to `X-Plane 12/Resources/plugins/PythonPlugins/`.
3. Start X-Plane.

## Updates
The **SkunkCrafts Updater** keeps the `TarmacSync` folder up to date. `PI_TarmacSync.py` never changes.

## Settings
**Plugins → TarmacSync → Settings...**: switch the taxi bar and the flight bar on or off, and set their opacity and text size. Drag a bar to move it; its bottom right corner resizes it. At its top left, **x** closes the bar (switch it on again in the settings). Click the TarmacSync icon to make the bar a small square; click the square to open the bar again. The flight bar shows in the air, from take-off to touchdown; on the ground the taxi bar shows. They switch by themselves, a bounce on landing does not count.
