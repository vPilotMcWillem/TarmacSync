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
- Resultaat: vluchtnummer, maatschappij, gates en de rest staan ingevuld.
- Eisen: E1
- Status: voorlopig
- Bron: handleiding §3
- Controles: S-SCRIPT-16
- Nagekeken: #f8dbe8

### 2. Zelf kiezen of annuleren (P1)
- Situatie: er zijn meer vluchten.
- Actie: je kiest er een of klikt Cancel.
- Resultaat: je keuze wordt ingevuld; Cancel verandert niets.
- Eisen: E2
- Status: voorlopig
- Bron: handleiding §3, Choose your flight
- Controles: S-SCRIPT-07, S-SCRIPT-18
- Nagekeken: #a0148e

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
- Resultaat: de balk heeft de baan en stand uit je plan.
- Eisen: E4
- Status: voorlopig
- Bron: handleiding §2
- Controles: S-SIMBRIEF-01, S-SIMBRIEF-07
- Nagekeken: #4841e6

## Eisen

- E1: Eén klik vult de echte vlucht in.
- E2: Je kiest zelf de vlucht en annuleren verandert niets.
- E3: Er is altijd een passende aankomststand en jouw gate blijft.
- E4: Het SimBrief-plan komt in X-Plane.

## Klaar als

- Na één klik op Real Flights staan de vluchtgegevens in SimBrief.
