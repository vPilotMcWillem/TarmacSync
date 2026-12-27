# Eigen taxiroute en verkeer

**Bedoeling:** TarmacSync maakt zelf je route, zodat je ook zonder ander programma weet waar je heen moet.

Onderdelen: liveroute, verkeer

Uiterlijk (kleuren, lijnen, letters): volgens `TarmacXP/brand/BRAND.md`.

Tekenen: alles wat dit onderdeel in X-Plane op het scherm zet, is getekend met OpenGL en ziet er op Mac en Windows hetzelfde uit. Nooit kale tekst of een kader van X-Plane zelf.

## Verhalen

- P1: Als vlieger wil ik een route van gate naar baan en terug naar de stand, ook zonder TarmacPilot.
- P2: Als vlieger wil ik dat de route met het verkeer meegaat, zonder dat mijn eigen keuze verandert.

## Situaties

### 1. Route zonder TarmacPilot (P1)
- Situatie: je hebt alleen TarmacSync.
- Actie: je staat aan de gate, of je bent geland.
- Resultaat: de route naar de baan staat er, en na de landing die naar je stand.
- Eisen: E1
- Status: voorlopig
- Bron: handleiding §2 en §11
- Controles: S-ROUTE-01, S-ROUTE-05
- Nagekeken: #a55cee

### 2. Zonder vluchtplan (P1)
- Situatie: je hebt geen SimBrief-plan.
- Actie: je laadt je toestel aan een gate.
- Resultaat: de balk toont het vliegveld waar je staat en neemt de baan die nu in gebruik is.
- Eisen: E2
- Status: voorlopig
- Bron: handleiding §2
- Controles: S-ROUTE-13, S-ROUTE-14
- Nagekeken: #ed8ab7

### 3. Van de route af (P1)
- Situatie: je rijdt een andere weg dan de lijn.
- Actie: je rijdt door.
- Resultaat: er komt vanzelf een nieuwe route.
- Eisen: E3
- Status: voorlopig
- Bron: changelog 1.2.12
- Controles: S-ROUTE-03
- Nagekeken: #549993

### 4. Meegaan met het verkeer (P2)
- Situatie: je vliegt op VATSIM of IVAO, of zonder net.
- Actie: je taxiet.
- Resultaat: de route gaat zoals het verkeer daar taxiet.
- Eisen: E4
- Status: voorlopig
- Bron: handleiding §7
- Controles: S-VERKEER-04, S-VERKEER-05, S-VERKEER-06
- Nagekeken: #fcb2a8

### 5. Jouw keuze blijft (P2)
- Situatie: je hebt zelf iets gekozen of je rijdt.
- Actie: het verkeer verandert.
- Resultaat: een nieuwe route komt alleen als je stilstaat en vervangt nooit je eigen keuze.
- Eisen: E5
- Status: voorlopig
- Bron: handleiding §7
- Controles: S-VERKEER-08, S-VERKEER-09
- Nagekeken: #4dd309

## Eisen

- E1: Vertrek- en aankomstroute zonder ander programma.
- E2: Ook zonder vluchtplan een balk voor het juiste vliegveld.
- E3: Van de route af geeft een nieuwe route.
- E4: De route volgt het verkeer.
- E5: Het verkeer verandert niets tijdens het rijden of aan je keuze.

## Klaar als

- Aan de gate en na de landing staat er een route, zonder TarmacPilot.
