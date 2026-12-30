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
4. Open **Plugins → TarmacSync → Settings... → Accounts → SimBrief** and type your SimBrief Pilot ID.

**On a Mac with an Apple chip:** also install the free Python (3.10 or newer) from [python.org](https://www.python.org/downloads/). TarmacSync then reads airports much faster.

**Only want the taxi bar?** Then you are ready. Steps 2 to 4 are optional: they add real flights in SimBrief.

## Step 2. Get Tampermonkey

Tampermonkey is a free browser extension that lets TarmacSync work inside SimBrief. Install it from the install page.

Do you already use another one, such as Violentmonkey? That works too.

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

**Do you see Load key in the toolbar?** Then the key is not saved yet. Click it, paste your key and click **Save key**. Use another browser or computer? Paste the key there once too.

**That is all. Have a good flight!** How everything works is in the [TarmacSync Guide](https://github.com/vPilotMcWillem/TarmacSync/releases/latest/download/TarmacSync_Guide.pdf).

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

In X-Plane, open **Plugins → TarmacSync → Settings...** and click a heading to open it.

| You want to | Go to |
|---|---|
| Use your SimBrief flight plan | **Accounts → SimBrief** |
| Switch the taxi bar on or off, or change its text size | **Screen → Taxi bar** |
| Switch the flight bar on or off, or change its text size | **Screen → Flight bar** |
| Hear the call-outs, or not | **Sound → Voice → Spoken call-outs** |
| Choose metric or imperial | **Screen → Units** |
| Follow other traffic, or not | **Flight → Real traffic** |
| Tarmac Navigation Wheel on or off, its colours, size and brightness | **Screen → Tarmac Navigation Wheel** |
| Work together with TarmacPilot | **Connections → TarmacPilot** |
| Find the address for a tablet or OBS | **Connections → OBS** |

### What you hear

TarmacSync speaks with the voice **Collin Speak**. It works offline, and says everything once per flight:

- **"Taxi route ready, runway two four"** when your route is there;
- **"Taxiway Alpha"** when you come onto a taxiway;
- **"Turn left ahead, taxiway Bravo"** just before a bend;
- **"Holding point Sierra seven ahead"** just before you have to stop;
- **"Arrival runway two six left, stand one five five"** in the air, near your destination.

With **TarmacPilot** installed, TarmacSync still tells you the route. TarmacPilot only tells you what concerns the driving, so you never hear it twice.

### Other add-ons with call-outs

Other add-ons, and some aircraft, have their own spoken call-outs too. You may then hear the same thing twice, or two voices at the same moment. In that case, choose which one you want to hear and switch the call-outs off in the other. In TarmacSync you do that in **Settings → Sound → Voice → Spoken call-outs**.

## Updates

- **In SimBrief:** TarmacSync updates itself.
- **In X-Plane:** use the free [SkunkCrafts Updater](https://updater.skunkcrafts.com). It keeps your settings.

## Remove TarmacSync

- **From SimBrief:** delete TarmacSync in the dashboard of your browser extension.
- **From X-Plane:** close X-Plane. In `X-Plane 12/Resources/plugins/PythonPlugins`, delete the folder `TarmacSync` and the file `PI_TarmacSync.py`.

## Need help?

Look at *Problems and solutions* in the [TarmacSync Guide](https://github.com/vPilotMcWillem/TarmacSync/releases/latest/download/TarmacSync_Guide.pdf), or [ask us on GitHub](https://github.com/vPilotMcWillem/TarmacSync/issues/new/choose). **Never share your AirLabs key.**
