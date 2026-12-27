# SimBrief en echte vluchten

**Bedoeling:** je vliegt een echte vlucht met de juiste gegevens, en X-Plane kent hem.

Onderdelen: simbrief, simbriefscript

Uiterlijk (kleuren, lijnen, letters): volgens `TarmacXP/brand/BRAND.md`.

Tekenen: alles wat dit onderdeel in X-Plane op het scherm zet, is getekend met OpenGL en ziet er op Mac en Windows hetzelfde uit. Nooit kale tekst of een kader van X-Plane zelf.

## Verhalen

- P1: Als vlieger wil ik met één klik een echte vlucht in SimBrief.
- P2: Als vlieger wil ik altijd een aankomststand die past.
- P3: Als vlieger wil ik dat TarmacSync in X-Plane mijn vluchtplan kent.

## Situaties

### 1. Echte vlucht invullen (P1)
- Situatie: je maakt een plan in SimBrief.
- Actie: je klikt op Real Flights.
- Resultaat: vluchtnummer, maatschappij, gates, terminal, bagageband en status staan ingevuld; de knop toont even ‘✓ <nummer>’ of ‘x <reden>’.
- Eisen: E1, E5, E6
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-SCRIPT-16
- Nagekeken:

### 2. Zelf kiezen of annuleren (P1)
- Situatie: er zijn meer vluchten.
- Actie: je kiest er een of klikt Cancel.
- Resultaat: in het venster ‘Choose a flight (<aantal> found):’ kies je een vlucht of ‘Choose automatically’; het kruisje, Escape, een klik ernaast of Cancel vult niets in.
- Eisen: E2, E7
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-SCRIPT-07, S-SCRIPT-18
- Nagekeken:

### 3. Aankomststand (P2)
- Situatie: er is geen echte gate bekend, of je typte er zelf een.
- Actie: je klikt op Real Flights.
- Resultaat: je krijgt een passende stand; een gate die je zelf typte blijft staan.
- Eisen: E3
- Status: voorlopig
- Bron: handleiding §3, Your arrival stand
- Controles: S-SCRIPT-10, S-SCRIPT-20
- Nagekeken: #121a93

### 4. Plan in X-Plane (P3)
- Situatie: je Pilot ID staat in de instellingen.
- Actie: je laadt je toestel.
- Resultaat: de balk heeft de baan en de gates uit je plan; een nieuwer plan komt er vanzelf in: op de grond elke 10 minuten, stil op een stand elke 2 minuten, en bij het laden van toestel of vliegveld.
- Eisen: E4, E8
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-SIMBRIEF-01, S-SIMBRIEF-07
- Nagekeken:

## Eisen

- E1: Eén klik vult de echte vlucht in.
- E2: Je kiest zelf de vlucht en annuleren verandert niets.
- E3: Er is altijd een passende aankomststand en jouw gate blijft.
- E4: Het SimBrief-plan komt in X-Plane.
- E5: Onderaan rechts op SimBrief staan: het TarmacSync-pictogram, Real Flights, Debug, Load key (of change key tot de sleutel bewezen werkt), Mode: Schedules of Routes, en een veld Airline (4 tekens). Zonder sleutel zegt een melding dat je op Load key klikt.
- E6: Load key opent een venster ‘Paste your AirLabs API key’ met Save key, Choose a file... en Cancel; een sleutel met spaties of een RTF-bestand wordt geweigerd. Debug bewaart debug.txt.
- E7: Staat het oude RFD-script er nog, dan zijn zijn knoppen verborgen en legt een kadertje met Later uit hoe je het verwijdert.
- E8: Zonder Pilot ID (ook niet dat van TarmacPilot) is er geen plan; een mislukte download wordt na 5 s nog één keer geprobeerd, daarna telt het plan op de schijf.

## Uiterlijk

- SimBrief-pagina: knoppenrij vast rechtsonder, 100 pixels van de onderkant, in de huiskleuren met ronde hoeken; Real Flights blauw als hoofdknop, de stand van Mode in geel.
- Keuzevenster en sleutelvenster: donkerblauw paneel midden op een verdonkerde pagina; het kadertje voor RFD heeft een gele rand.
- In X-Plane zie je het plan alleen op de balken en in de instellingen.

## Techniek

- Bestanden: `TarmacSync.user.js` (`apply`, `resolve`, `pickFlight`, `openKeyDialog`); `main.py` (`fetch`, `load_newest_plan`, `parse_ofp`, `follow_plan`, `adopt_plan`).
- Tekenen: gewone webonderdelen in de browser; de knoppenrij wordt elke seconde teruggezet als de pagina hem wist.
- De sleutel en de keuzes van het script blijven in de opslag van de browser.
- Stand zonder gate: eerst `/stand.json` van TarmacSync (8 s), anders OpenStreetMap; gekozen gates staan in PICKED_GATES.
- In X-Plane wordt het plan in een eigen draad opgehaald (wachttijd 20 s) en bewaard in `Output/TarmacSync/simbrief_latest.xml`; het nieuwste bestand, ook uit `Output/FMS plans`, telt.
- Commando `tarmacsync/fetch` haalt het plan meteen op.
- Mac en Windows: hetzelfde.

## Klaar als

- Na één klik op Real Flights staan de vluchtgegevens in SimBrief.
