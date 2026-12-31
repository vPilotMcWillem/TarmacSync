# Taxi smarter. Fly more realistically.

How often are you busy working out taxi routes in X-Plane, looking for the right taxiway, or changing your route because ATC wants something else?

It can be a lot easier.

TarmacSync prepares your taxi route for you: from your gate to the runway, and after landing from the runway to your stand. You see at a glance where to go, which taxiways to follow and where to stop.

Given another route? No problem. Click another taxiway or holding point, and TarmacSync works out the rest of the route again.

The airport comes to life too. Follow your route on an interactive airport map, and let it go along with the traffic on VATSIM, IVAO or live traffic.

And with SimBrief and real flight data you know not only where you are taxiing, but also which flight you are flying, which gate you leave from and which stand you arrive at.

> **You decide where to go. TarmacSync takes care of the route.**

Less searching, less adjusting by hand, and more time for what makes flight simulation so good: living a complete flight.

**TarmacSync: your airport operations, made easier.**

## 1. What you need

- **For the taxi bar and the map:** X-Plane 12 with the free XPPython3 plugin. It works with the most common aircraft.
- **For real flights in SimBrief (optional):** a web browser, a SimBrief account and a free AirLabs key.

You can use both parts together, or just one of them.

**Not installed yet?** Follow the separate [TarmacSync Install Guide](https://github.com/vPilotMcWillem/TarmacSync/releases/latest/download/TarmacSync_Install_Guide.pdf). You do it once.

## 2. Your first flight

**In SimBrief**

1. Fill in your departure, arrival and departure time as usual.
2. Click **Real Flights** at the bottom right.
3. More than one flight found? Click the one you want to fly.
4. Generate your flight plan.

**In X-Plane**

1. Load your aircraft at the gate. The taxi bar appears at the top of your screen, with your stand on the left and your runway on the right.
2. First time? Open **Plugins → TarmacXP → TarmacSync**, then **INTEGRATIONS → SimBrief**, and type your SimBrief Pilot ID. TarmacSync then knows your flight plan.
3. After the pushback the **TarmacRabbit** rolls ahead of you along your route: a light on the ground, blue by day and green at night. Taxi and follow it. The yellow sign is the taxiway you are on.
4. Stop at your holding point, the last sign before the runway.
5. When you go on to line up, the flight bar takes over and follows your flight.
6. After landing the taxi bar comes back and shows the way to your stand.

**No flight plan?** The taxi bar works without one too. It shows the airport where you are and picks the runway in use now. You can always choose another one.

## 3. Find a real flight

<img class="shot" style="width:auto;max-width:100%" src="../Screenshots/TarmacSync_Toolbar.png" alt="The TarmacSync toolbar on SimBrief: the TarmacSync icon, Real Flights, Debug, Mode: Schedules and the airline field with KL">

The toolbar is at the bottom right in SimBrief:

| Button | What it does |
|---|---|
| **Real Flights** | Finds your flight and fills it in |
| **Debug** | Downloads `debug.txt`, a log of what TarmacSync did on this page |
| **Load key** / **change key** | Paste your AirLabs key, or choose a text file with it. You only see it when it is needed |
| **Mode: Schedules** / **Mode: Routes** | Where the flights come from, see *Planning further ahead?* |
| **Airline field** | The airline you like to fly for. Empty: every airline |

One click on **Real Flights** fills in the flight number, the airline and, when they are known, the gate, terminal and baggage claim. When the button shows **✓** and a number, your flight is filled in. An **x** means that it did not work, with the reason behind it (chapter 9).

What has no field of its own in SimBrief, such as the status and a delay, goes into the Dispatcher Remarks.

> **Click Real Flights first, then add your own remarks.** TarmacSync replaces the flight number, the airline and everything in the Dispatcher Remarks.

### Choose your flight

<img class="shot" style="width:280px" src="../Screenshots/TarmacSync_Choose_KL.png" alt="Choose a flight with KL in the airline field: 4 flights found, all KL">

- **Click a flight** to fly that one.
- **Choose automatically** takes the flight closest to your departure time.
- **Cancel** changes nothing. The **✕**, the **Escape** key and a click beside the list do the same.

**Rather fly for one airline?** Type its code in the airline field, for example `KL` or `KLM`. Leave it empty to see every airline. When your airline does not fly this route, you see the others.

### Planning further ahead?

Click **Mode** in the toolbar to change it. TarmacSync remembers your choice.

| Mode | What you get | How far ahead |
|---|---|---|
| **Schedules** (default) | Real flights with their real times | Up to about 10 hours from now, no flights from the past |
| **Routes** | Flights that normally fly on that day of the week | Any day, but not tied to an exact date and time |

**Nothing found?** TarmacSync looks at the flights the other way round and makes a fitting number from those. Is there nothing there either, then it fills in a number of its own, such as `601A`. So you can always go on.

**Your searches:** one click on **Real Flights** uses 1 or 2 searches of your AirLabs key. Choosing a flight from the list uses none.

### Your arrival stand

TarmacSync puts your arrival stand in the flight plan. The taxi bar uses it, and so do TarmacPilot and openSAM, which gets the jetway ready for you.

No gate known? TarmacSync chooses one. Keep X-Plane running while you click **Real Flights**, and you get a stand from your own scenery that fits your aircraft. Is X-Plane not running, then the gate comes from OpenStreetMap. A gate you typed yourself is kept.

In the Dispatcher Remarks you see it as `ARRIVAL_STAND=...;`. There may also be a line `PICKED_GATES=...;`: those are the gates that TarmacSync chose itself. Leave both lines there.

## 4. The taxi bar

The taxi bar shows your whole route as one straight line. It is there as soon as you are on the ground.

- **White aircraft:** where you are. It moves along while you taxi.
- **Blue line:** still to go. **Yellow dashed line:** what you have taxied.
- **Signs under the line:** your taxiways, in order. The **yellow sign** is the taxiway you are on.
- **Left and right:** where you start and where you go, such as your stand, your holding point and your runway.
- **Above the line:** taxi out or taxi in and the airport, how long you have been taxiing (**CHRONO**), the time and distance to go, your arrival time and your speed.

With TarmacPilot's TaxiBot (engines off) a small square appears right of the taxi bar: click **START** after the pushback; while the tug pulls it says **TaxiBot Active**, with **RELEASE** to let it go.

### Make it fit your screen

- **Move:** drag the bar.
- **Resize:** drag the three yellow stripes at the bottom right.
- **Minimise:** click the TarmacSync icon. Click it again to open the bar.
- **Close:** click the **x**. The bar is back at your next flight, or after reloading the Python scripts. To have it back at once, switch it off and on again in the settings.
- **Opacity and text size:** set them for each bar in the settings, under **SCREEN**. **Reset** gives a bar its first size and place back.

This works the same for the flight bar.

### Are you on the right stand?

<img src="../Screenshots/TarmacSync_Other_Stand.png" style="width:50%;border-radius:6px" alt="The taxi bar with the warning triangle: the aircraft is on stand C8, and PLAN B24 is shown in red">

A warning triangle means that you are parked on another stand than the one in your SimBrief plan. The planned stand is shown in red. Move to that stand, or change the gate in SimBrief. You can also just start taxiing: the warning goes away.

### The flight bar

<img class="shot" src="../Screenshots/TarmacSync_Flight_Bar.png" alt="The flight bar on a flight from Amsterdam to Copenhagen">

In the air you see your flight from departure to destination, with your altitude, your speed and the distance to go. The runway, the exit and the stand of your arrival are in it too.

The two bars change over by themselves: the flight bar comes when you go on to line up, and the taxi bar is back after the landing. Do you leave the runway without taking off? Then the taxi bar comes back.

<img class="shot" style="width:91%" src="../Screenshots/TarmacSync_Taxi_Bar_Explained.png" alt="The taxi bar and the map explained, with numbers in the picture">

On the line of the bar:

- **GO:** the start of your route. At a stand you can click it to choose your pushback line (chapter 6).
- **A grey dot:** one taxiway becomes the next.
- **A double yellow stripe:** a holding point before a runway.
- **A narrow grey runway** with a white dashed line, its name below it (such as **xRWY 18C/36C**): a runway you cross.
- **A red dot:** only with the TaxiBot of TarmacPilot. Start your engines there, 500 m before the end of the route.

## 5. The airport map

<img class="shot" src="../Screenshots/TarmacSync_Taxi_Bar.png" alt="The taxi bar with the map open under it: from stand C8 to the holding point S4 of runway 24, with the red stripes of the holding points">

Not sure where to turn? **Click the aircraft in the taxi bar** and the map opens. Click it again to close the map.

- **Your route** is the blue line. The map turns along with your aircraft.
- **A thin double yellow line** is the holding point right before a runway on your route: you need a clearance there. The other holding points have **two red stripes**.
- **Zoom** with the mouse wheel or with **[+]** and **[-]**. Zoom in to see the stand numbers.
- **Look around** by dragging the map. Click the map to go back to your aircraft.
- **[C]** puts your aircraft at a third from the bottom, so you see more of what is ahead.
- **Resize:** drag the three yellow stripes at the bottom right.
- **The arrow with 360** on the edge of the map points to magnetic north.
- **The weather** at the airport is at the bottom left.

### TarmacRabbit

<img src="../Screenshots/TarmacSync_Rabbit.png" alt="TarmacRabbit: how the light works, and its colours, also for colour-blind pilots" width="100%">

TarmacRabbit is a light on the ground that runs ahead of you along your route. Follow it. At your stand you do not see it yet: after your pushback it comes when your engines run, or, with the TaxiBot of TarmacPilot, with your engines off, on Auto and Manual steering alike. You find its settings in **SCREEN → TarmacRabbit**.

| Setting | What it does | Range | Default |
|---|---|---|---|
| Colour vision | Picks both colours for you, also if you are colour-blind | Six choices, see below | Standard |
| Colour by day | The colour while it is day | Blue, green, yellow, white, dark blue, orange | Blue |
| Colour at night | The colour while it is night | Blue, green, yellow, white, dark blue, orange | Green |
| Size | How large the stripe is | 20 to 500 cm | 79 cm |
| Distance | How far ahead it lies when you stand still | 10 to 100 m | 32 m |
| Brightness | How much light it gives; it follows the outside light in X-Plane by itself | 50 to 200% | 64% |
| Glow | The soft edge around it | 10 to 100% | 10% |
| Speed dependent | On: the faster you taxi, the further ahead it lies. Off: it stays at your own distance | On or off | On |

**Colour vision** has three choices for everyone and three for colour-blind pilots:

| Colour vision | For | By day | At night |
|---|---|---|---|
| Standard | Everyone | Blue | Green |
| Blue and white | Everyone | Blue | White |
| Yellow and white | Everyone | Yellow | White |
| Red-green blind | You mix up red and green | Dark blue | Yellow |
| Blue-yellow blind | You mix up blue and yellow | Dark blue | Orange |
| Colour-blind | You see no colours | Dark blue | White |

Further ahead the stripe is longer and wider on the ground. From the cockpit it keeps about the same size and stays just as bright.

## 6. ATC gives you another route

Click what has to change and pick what ATC gave you. TarmacSync works out the rest of the route again, also while you taxi.

| What changes? | What you click |
|---|---|
| **The line for your pushback** | **GO**, while you are at the stand |
| **Another taxiway** | A taxiway sign with a **blue edge** |
| **Another holding point** | The **last sign** before the runway |
| **Another runway** | The **blue runway sign**. The runway with the most headwind is at the top |
| **Another stand** | The **blue stand sign**. You see the stands that fit your aircraft |
| **Another exit after landing** | The **first sign**, while you are still on the runway |

<img src="../Screenshots/TarmacSync_Choose_Runway_Stand.png" alt="Choose a runway or a stand in the taxi bar" width="100%">

### Which stands do you see?

X-Plane gives every stand a size. You see the stands that are big enough for your aircraft, and at most one size bigger. Small aircraft and business jets get the stands for general aviation, airliners those for airlines and cargo. Nothing that fits? Then the list becomes wider.

| Size | Wingspan | For example |
|---|---|---|
| A | up to 15 m | Cessna 172 |
| B | 15 to 24 m | CRJ200 |
| C | 24 to 36 m | A320, 737 |
| D | 36 to 52 m | 767 |
| E | 52 to 65 m | 777, A350 |
| F | 65 to 80 m | A380 |

### Your pushback line

Some airports tell you on which line to end your pushback, and which way to face. Click **GO** and pick it from the list. You see the name of the line, the direction and its place: **L** (left), **M** (middle) or **R** (right), as seen when you taxi. For example **C6,east,M**. A line without a name shows only the direction. With one line behind your stand you choose just the direction, for example **A,east**.

Your route then begins on that line. No list? Then no suitable line is known behind your stand.

**Good to know**

- The wind in the runway list comes from the newest weather report, of X-Plane or of your SimBrief plan. Runways with tailwind are grey, but you can still choose them.
- With another taxiway you see how much longer or shorter your route becomes, and which runways it crosses.
- What you choose stays chosen.
- You can change the taxiways that are still ahead of you.
- You can already choose your arrival runway, exit and stand in the air, in the flight bar.
- A new route is not a clearance. Always wait for ATC before you cross or enter a runway.

## 7. Go along with the traffic

TarmacSync looks at how other aircraft taxi and lets your route go the same way. You do not have to do anything:

- **Flying on VATSIM or IVAO?** Your route follows the traffic there.
- **Flying offline?** Your route follows the real traffic of this moment, from the free live maps adsb.fi and adsb.lol.
- **No live map?** Then it follows the traffic of LiveTraffic in your simulator.
- **No traffic at all?** Then the route comes from the airport data.

**On VATSIM with xPilot** it works by itself. **On IVAO**, or on VATSIM without xPilot, type your pilot ID once in **INTEGRATIONS → VATSIM** or **IVAO** in the settings.

A new route because of the traffic only comes while you stand still, and it never replaces what you chose yourself. Rather not? Switch it off in **FLIGHT → Real traffic**. There you also see which traffic is in use.

## 8. On a tablet or in your stream

TarmacSync has two web addresses. They work while X-Plane is running:

| Address | What it is for |
|---|---|
| `http://127.0.0.1:8737/bar` | The taxi bar, the map and the flight bar. **Use this one in avitab-browser** and in OBS |
| `http://127.0.0.1:8737/` | The start page, with a link to the bar. It also shows whether TarmacSync gets data from X-Plane |

The address of the bar is also in the settings, under **INTEGRATIONS → OBS**. Click **Copy** to copy it.

### On a tablet in the cockpit

You can use the taxi bar and the map on the AviTab tablet. You need [AviTab](https://github.com/fpw/avitab) and the free add-on [avitab-browser](https://forums.x-plane.org/files/file/93812-avitab-browser-a-web-browser-addon-for-the-avitab-plugin/).

1. Unpack avitab-browser and put its folder next to AviTab, in `X-Plane 12/Resources/plugins`.
2. Start X-Plane again and open the browser in AviTab.
3. Type `http://127.0.0.1:8737/bar` in the address bar.

**On a Mac** the browser in AviTab does not work. Open the same address in Safari.

<img class="shot" style="width:75%" src="../Screenshots/TarmacSync_Web_Bar.png" alt="The page at /bar: the taxi bar with the airport map under it, from stand B24 to runway 24">

### In your stream with OBS

1. Start X-Plane.
2. In OBS click **Sources → + → Browser**.
3. Type `http://127.0.0.1:8737/bar` as the URL, with width 1920 and height 1080.

Your viewers now see the bar over your game.

| You want | Use this address |
|---|---|
| The map under the bar | `http://127.0.0.1:8737/bar?map=1` |
| The bar at the bottom | `http://127.0.0.1:8737/bar?pos=bottom` |
| Both | `http://127.0.0.1:8737/bar?map=1&pos=bottom` |
| Only the bar in a normal browser | `http://127.0.0.1:8737/bar?map=0` |

Stream frames, start screens and more are ready for you as [one download](https://github.com/vPilotMcWillem/TarmacSync/raw/main/Streaming/TarmacSync_OBS.zip).

### On another device

The address works on the computer that runs X-Plane. Want to use a real tablet or a second computer?

1. Close X-Plane and open `X-Plane 12/Output/preferences/TarmacSync.prf` in a text editor.
2. Add a line with the address of your X-Plane computer, for example `host 192.168.1.150`.
3. Start X-Plane and use that address everywhere, for example `http://192.168.1.150:8737/bar`.

## 9. Problems and solutions

### In X-Plane

| What you see | What to do |
|---|---|
| The bar is not on the screen | Open **Plugins → TarmacXP → TarmacSync**, then **SCREEN → Taxi bar** (or **Flight bar**), switch it on and click **Reset** |
| **No flight plan** in the flight bar | Type your SimBrief Pilot ID in **INTEGRATIONS → SimBrief** and click **Fetch** in **FLIGHT → Plan and destination** |
| **Choose a runway** | Click that line and pick your runway |
| **No taxi route from here** | Taxi to a taxiway, or choose another runway or stand. Some airports have no taxi routes in X-Plane |
| On a Mac, **Reading the airport...** takes a minute | Install the free Python (3.10 or newer) from [python.org](https://www.python.org/downloads/) and start X-Plane again |

### In SimBrief

| What you see | What to do |
|---|---|
| No TarmacSync buttons | Check that the script is switched on in your browser extension, and reload the page |
| No buttons in Opera | Install [Tampermonkey Legacy](https://chromewebstore.google.com/detail/tampermonkey-legacy/lcmhijbkigalmkeommnijlpobloojgfn) and then install TarmacSync again |
| **No AirLabs API key set** | Click **Load key** and paste your key |
| The key does not work | Copy it again at [airlabs.co](https://airlabs.co), click **change key** and paste it |
| **x no flight** or **x nothing found** | Try **Mode: Routes**, or empty the airline field |
| **x CORS/network** | Check your internet connection and try again later |
| **x field not found** | SimBrief changed its page. Update TarmacSync, or tell us |
| It worked, and now it finds nothing any more | A free AirLabs key has about 1,000 searches a month. One click uses 1 or 2 |

### The flight number is not what you expected

TarmacSync found no flight for your route and made a number itself, see *Planning further ahead?* in chapter 3. In `debug.txt` you see where the number came from: `airlabs` is a real flight, `reverse` and `sbrf` are not.

### Still stuck? We are happy to help

[Tell us on GitHub](https://github.com/vPilotMcWillem/TarmacSync/issues/new/choose) what you expected and what happened. Is it about SimBrief? Click **Debug** in the toolbar and add the file you get. Is it about X-Plane? The lines that start with `TarmacSync:` in the XPPython3 log, in your X-Plane 12 folder, show what went wrong. **Never share your AirLabs key.**

## 10. Good to know

- **Works on its own, better together.** TarmacSync is part of the TarmacXP Suite. TarmacSync makes the route, and with **TarmacPilot** your aircraft taxis that route by itself. When TarmacPilot waits for a runway, you click **CLEARANCE** in the small square that appears left of the bar. **TarmacView** turns your view into the corner. You never need another product to use TarmacSync.
- **Free.** Do you like TarmacSync? You can support it with a [donation through PayPal](https://paypal.me/WillemvandenBerg). It is voluntary.
- **Open source**, under the [Mozilla Public License 2.0](https://www.mozilla.org/MPL/2.0/). Gates from OpenStreetMap: © OpenStreetMap contributors, ODbL 1.0. Flight data comes from AirLabs.
