# Third-party notices

## TarmacPilot
`TarmacSync_lib/route/` holds generated copies of TarmacPilot's route planner, by the same author, under the Mozilla Public
License 2.0 (see `LICENSE`).

`route/livemap.py`, `route/vatsim.py`, `route/ivao.py`, `route/presence.py`, `route/opensky.py` and `route/localtraffic.py`
are TarmacPilot's code for the real traffic.

## Real traffic (route/livemap.py)
Live aircraft positions come from adsb.fi (https://adsb.fi), for personal, non-commercial use, and from adsb.lol
(https://adsb.lol) when adsb.fi does not answer. Their own terms apply. Nothing of their data is stored in this package;
only the position of the airport is sent.

When you fly online the public data feeds of VATSIM (https://vatsim.net) or IVAO (https://ivao.aero) are read; their own
terms apply.

## LTAPI (route/ltapi.py)
The record layout of LiveTraffic's interface is that of LTAPI, https://github.com/TwinFan/LTAPI, MIT licence text,
(c) Birger Hoppe. The licence text below (MIT) applies to it with that copyright line.

## OpenTaxi
The A* search in `TarmacSync_lib/route/opentaxi_astar.py` is adapted from OpenTaxi's AStarPlanner:
https://github.com/ATMRI-NTU/OpenTaxi

MIT License

Copyright (c) 2025 OpenTaxi Contributors

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation
files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy,
modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the
Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE,
ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
