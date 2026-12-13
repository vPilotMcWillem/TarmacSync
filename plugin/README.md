# TarmacSync plugin — the taxi bar in X-Plane 12

![TarmacSync taxi bar](../Screenshots/TarmacSync_Taxi_Bar.png)

While **TarmacPilot** shows a taxi route, the taxi bar sits at the bottom of the X-Plane screen: your route as one straight line, live.

- **Blue route:** what is still to come.
- **Yellow dashed line:** what you have taxied.
- The sign of the taxiway you are on is **yellow**.
- At the top: TAXI OUT or TAXI IN, the airport, metres taxied, metres to go and your ground speed.
- The aircraft moves along every frame, with your ground speed.

## Install
1. You need X-Plane 12 with **XPPython3** and **TarmacPilot**.
2. Copy `PI_TarmacSync.py` and the `TarmacSync` folder to `X-Plane 12/Resources/plugins/PythonPlugins/`.
3. Start X-Plane.

## Updates
The **SkunkCrafts Updater** keeps the `TarmacSync` folder up to date. `PI_TarmacSync.py` never changes.

## On and off
- Menu **Plugins → TarmacSync → Taxi bar in X-Plane**.
- Off by default: put the line `sim_bar 0` in `X-Plane 12/Output/preferences/TarmacSync.prf`.
