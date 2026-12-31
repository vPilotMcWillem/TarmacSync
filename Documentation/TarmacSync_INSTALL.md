# Install TarmacSync

You do this once. After that TarmacSync is ready every time you fly.

TarmacSync has two parts:

- **The taxi bar and the map in X-Plane 12:** step 1.
- **Real flights in SimBrief (optional):** steps 2 to 4.

Open the **[TarmacXP install page](https://vpilotmcwillem.github.io/TarmacXP/install/)** and choose **TarmacSync**. The page takes you through the same four steps.

> **On a Mac with Safari?** Do steps 2 and 3 as shown under *Safari on a Mac*, and then go on with step 4.

## Step 1. Install the taxi bar in X-Plane 12

You need X-Plane 12 with the free [XPPython3](https://xppython3.readthedocs.io/) plugin. It works with the most common aircraft.

1. Close X-Plane.
2. **In Chrome, Edge or Opera:** click **Choose X-Plane folder** on the install page, choose your X-Plane 12 folder and click **Install TarmacSync** in step 1.
   **In another browser:** download the zip in step 1 and unpack it in your X-Plane 12 folder.
3. Start X-Plane and load your aircraft at a gate. The taxi bar appears at the top of the screen.
4. Open **Plugins → TarmacXP → TarmacSync**, then **INTEGRATIONS → SimBrief**, and type your SimBrief Pilot ID.

**On a Mac with an Apple chip:** also install the free Python (3.10 or newer) from [python.org](https://www.python.org/downloads/). TarmacSync then reads airports much faster.

**Only want the taxi bar?** Then you are ready. Steps 2 to 4 are optional: they add real flights in SimBrief.

## Step 2. Get Tampermonkey

Tampermonkey is a free browser extension that lets TarmacSync work inside SimBrief. Install it from the install page.

Do you already use another one, such as Violentmonkey or Greasemonkey? That works too. On a Mac with Safari you use the free app Userscripts.

## Step 3. Install TarmacSync in SimBrief

1. Click **Install TarmacSync** on the install page.
2. Click **Install** in the window that opens.

**Did you use RFD (RealFlight Dispatcher), the old version?** Remove it first: click the Tampermonkey icon, then **Dashboard**, then the bin next to *RFD - RealFlight Dispatcher*. Your key and settings stay.

## Step 4. Add your AirLabs key

AirLabs gives TarmacSync the real flights. A free account is enough.

1. Log in to SimBrief.
2. Sign up at [airlabs.co](https://airlabs.co) and copy your API key.
3. Paste the key on the install page and click **Save key and open SimBrief**.

You now see the TarmacSync toolbar at the bottom right in SimBrief:

<img class="shot" style="width:auto;max-width:100%" src="../Screenshots/TarmacSync_Toolbar.png" alt="The TarmacSync toolbar on SimBrief: the TarmacSync icon, Real Flights, Debug, Mode: Schedules and the airline field with KL">

**Do you see Load key in the toolbar?** Then the key is not saved yet. Click it, paste your key and click **Save key**. You can also click **Choose a file...** and pick a plain text file (.txt or .ini) with your key. Use another browser or computer? Paste the key there once too.

**That is all. Have a good flight!** How everything works is in the [TarmacSync How-to Guide](https://github.com/vPilotMcWillem/TarmacSync/releases/latest/download/TarmacSync_Guide.pdf).

## Safari on a Mac

1. Get the free app **Userscripts** in the [Mac App Store](https://apps.apple.com/app/userscripts/id1463298887) and open it once.
2. Does it say **Safari Extension Disabled**? Click **Open Safari Settings** and tick **Userscripts**.

<img class="shot" style="width:75%" src="../Screenshots/TarmacSync_Mac_Userscripts.png" alt="Left: Userscripts in the Mac App Store. Right: the app with the red dot, Safari Extension Disabled, and the button Open Safari Settings">

3. In the same window click **Edit Websites...** and set `vpilotmcwillem.github.io` and `dispatch.simbrief.com` to **Allow**. Is a website not in the list? Safari asks you when you open it.

<img class="shot" style="width:55%" src="../Screenshots/TarmacSync_Mac_Safari_Extensions.png" alt="Safari settings, Extensions: Userscripts is ticked; the button on the left under the permissions opens the list of websites">

4. On the install page click **Install TarmacSync**. Click the Userscripts icon **&lt;/&gt;** next to the address bar, and then the **yellow bar**.
5. **Scroll down** in that window and click **Install**.

<img class="shot" style="width:85%" src="../Screenshots/TarmacSync_Mac_Safari_Install.png" alt="1: allow this website. 2: click the yellow bar, Userscript Detected, Click to install. 3: scroll down and click Install">

**A small warning triangle on the icon?** Click the icon and choose **Always Allow on This Website**. Then reload the page.

## Settings

In X-Plane, open **Plugins → TarmacXP → TarmacSync**. Click a heading to open or close it. What you open stays open the next time, and what you change is saved by itself.

### INTEGRATIONS

| Part | Setting | What it does |
|---|---|---|
| **SimBrief** | SimBrief Pilot ID | With it TarmacSync knows your flight plan. Left empty, it uses the one you gave TarmacPilot |
| **VATSIM** | VATSIM pilot ID | For the traffic on VATSIM. Not needed with xPilot |
| **IVAO** | IVAO pilot ID | For the traffic on IVAO |
| **Navigraph** | None | Not available yet |
| **TarmacPilot** | On or off | On: TarmacPilot leads while it shows a route. *Not installed* is fine: TarmacSync works without it |
| **OBS** | Address, with **Copy** | The address of the bar, for OBS or a tablet |

### FLIGHT

| Part | Setting | What it does |
|---|---|---|
| **Plan and destination** | Flight plan, with **Fetch** | Gets your newest plan from SimBrief |
| | Departure airport and Arrival airport | Type them here when you fly without a flight plan |
| **Real traffic** | On or off | Your route goes along with the other traffic. Behind it you see which traffic is in use |

You choose the runway, the stand, the exit and the holding point in the bars themselves.

### SCREEN

| Part | Setting | What it does | Range | Default |
|---|---|---|---|---|
| **Taxi bar** | Taxi bar in X-Plane | Shows the bar or not | On or off | On |
| | Opacity | How see-through the background is | 10 to 100% | 92% |
| | Text size | How large the letters are | 50 to 200% | 130% |
| | Size and place | **Reset** gives the bar its first size and place back | | |
| **Flight bar** | The same four settings | For the flight bar | The same | The same |
| **TarmacRabbit** | TarmacRabbit | The light on the ground, on or off | On or off | On |
| | Colour vision | Both colours at once, also for colour-blind pilots | Six choices | Standard |
| | Colour by day | The colour by day | Six colours | Blue |
| | Colour at night | The colour at night | Six colours | Green |
| | Size | How large the light is | 20 to 500 cm | 79 cm |
| | Distance | How far ahead it lies when you stand still | 10 to 100 m | 32 m |
| | Brightness | How much light it gives | 50 to 200% | 64% |
| | Glow | The soft edge around it | 10 to 100% | 10% |
| | Speed dependent | Further ahead when you taxi faster | On or off | On |
| **Units** | Metric or imperial | For the taxi bar and its map. Wind is always in knots | | Metric |

What the six choices of **Colour vision** are is in the [TarmacSync How-to Guide](https://github.com/vPilotMcWillem/TarmacSync/releases/latest/download/TarmacSync_Guide.pdf).

### SOUND

| Part | Setting | What it does | Default |
|---|---|---|---|
| **Voice Collin** | Spoken call-outs | Collin tells you your route, each once per flight | On |

### What you hear

TarmacSync speaks with the voice **Collin Speak**. It works offline, and says everything once per flight:

- **"Taxi route ready, runway two four"** when your route is there;
- **"Taxiway Alpha"** when you come onto a taxiway;
- **"Turn left ahead, taxiway Bravo"** just before a bend;
- **"Holding point Sierra seven ahead"** just before you have to stop;
- **"Arrival runway two six left, stand one five five"** in the air, near your destination.

With **TarmacPilot** installed, TarmacSync still tells you the route. TarmacPilot only tells you what concerns the driving, so you never hear it twice.

### Other add-ons with call-outs

Other add-ons, and some aircraft, have their own spoken call-outs too. You may then hear the same thing twice, or two voices at the same moment. In that case, choose which one you want to hear and switch the call-outs off in the other. In TarmacSync you do that in **SOUND → Voice Collin → Spoken call-outs**.

## Updates

- **In SimBrief:** TarmacSync updates itself. Your browser extension looks for a new version from time to time.
- **In X-Plane:** use the free [SkunkCrafts Updater](https://updater.skunkcrafts.com). It keeps your settings.
- **By hand:** close X-Plane and copy the new files over the old ones. Your settings stay.

## Where the files are

```
X-Plane 12/Resources/plugins/PythonPlugins/
├── PI_TarmacSync.py        <- the starter
└── TarmacSync/             <- everything else
    ├── main.py
    ├── TarmacSync_lib/     <- the code
    ├── TarmacSync_web/     <- the pages for OBS and tablets
    ├── changelog.txt
    └── LICENSE
```

Your settings are in `X-Plane 12/Output/preferences/TarmacSync.prf`. The runway, stand and exit you chose are in `X-Plane 12/Output/TarmacSync/selection.json`.

## Remove TarmacSync

- **From SimBrief:** delete TarmacSync in the dashboard of your browser extension. Your AirLabs key is kept in your browser: clear the site data of `dispatch.simbrief.com` to remove it too.
- **From X-Plane:** close X-Plane. In `X-Plane 12/Resources/plugins/PythonPlugins`, delete the folder `TarmacSync` and the file `PI_TarmacSync.py`. Your settings gone too? Also delete `Output/preferences/TarmacSync.prf` and the folder `Output/TarmacSync`.

## Need help?

Look at *Problems and solutions* in the [TarmacSync How-to Guide](https://github.com/vPilotMcWillem/TarmacSync/releases/latest/download/TarmacSync_Guide.pdf), or [ask us on GitHub](https://github.com/vPilotMcWillem/TarmacSync/issues/new/choose). **Never share your AirLabs key.**
