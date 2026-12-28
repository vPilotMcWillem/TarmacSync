# Eigen taxiroute en verkeer

**Bedoeling:** Sync genereert een route (track) vanaf de startplek van het vliegtuig tot de runway. Een blauwe lijn visualiseert diezelfde track. Sync automatiseert de wijzigingen in die track. (eigenaar, 28-12-2026)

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
- Resultaat: de route over echte taxibanen naar het holding point van je baan staat er, en na de landing meteen die naar je stand (in de lucht al voorbereid).
- Eisen: E1, E6
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-ROUTE-01, S-ROUTE-05
- Nagekeken:

### 2. Zonder vluchtplan (P1)
- Situatie: je hebt geen SimBrief-plan.
- Actie: je laadt je toestel aan een gate.
- Resultaat: de balk toont het vliegveld waar je staat (dat gaat vóór het plan) en neemt de baan die nu in gebruik is: uit echte starts, anders VATSIM of IVAO, anders de wind.
- Eisen: E2, E7
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-ROUTE-13, S-ROUTE-14
- Nagekeken:

### 3. Van de route af (P1)
- Situatie: je rijdt een andere weg dan de lijn.
- Actie: je rijdt door.
- Resultaat: ben je meer dan 60 m van de lijn, dan komt er vanzelf een nieuwe route, hooguit eens per 4 seconden.
- Eisen: E3
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-ROUTE-03
- Nagekeken:

### 4. Meegaan met het verkeer (P2)
- Situatie: je vliegt op VATSIM of IVAO, of zonder net.
- Actie: je taxiet.
- Resultaat: de route volgt eerst het net waarop je vliegt (VATSIM vóór IVAO), anders het echte verkeer van nu, anders LiveTraffic, anders alleen de vliegvelddata.
- Eisen: E4, E8
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-VERKEER-04, S-VERKEER-05, S-VERKEER-06
- Nagekeken:

### 5. Jouw keuze blijft (P2)
- Situatie: je hebt zelf iets gekozen of je rijdt.
- Actie: het verkeer verandert.
- Resultaat: een nieuwe route door het verkeer komt alleen als je stilstaat (onder 1 kt) en nooit over je eigen keuze van holding point of taxibaan.
- Eisen: E5
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-VERKEER-08, S-VERKEER-09
- Nagekeken:

## Eisen

- E1: Vertrek- en aankomstroute zonder ander programma.
- E2: Ook zonder vluchtplan een balk voor het juiste vliegveld.
- E3: Van de route af geeft een nieuwe route.
- E4: De route volgt het verkeer.
- E5: Het verkeer verandert niets tijdens het rijden of aan je keuze.
- E6: De laatste route staat de volgende keer meteen op de balk.
- E7: Een baan die je zelf koos wordt nooit vervangen.
- E8: In de instellingen staat welke bron in gebruik is, bijvoorbeeld ‘airport data only (no traffic)’ of ‘off: airport data only’.
- E9: De route begint bij de tug: bij het neuswiel, in de richting waarin het toestel staat, op elk vliegveld, ook na herladen en ook zonder TarmacPilot. Alleen vóór de pushback, met de neus op de stand, begint hij waar de pushback eindigt. Staat het toestel op een gele taxilijn, dan volgt de route die lijn tot hij bij de rest van de route komt; hij steekt niet over naar een andere lijn ernaast. Een taxilijn naast het toestel telt niet als een lijn erachter. Er wordt hiervoor niets onthouden. (eigenaar, 28-12-2026, S-036) De lijn gaat vanaf het neuswiel altijd naar voren, nooit naar achteren door het toestel (eigenaar, 28-12-2026).
- E10: TarmacSync bouwt de route en geeft hem door; de balk, de kaart, de stem en TarmacPilot gebruiken dezelfde route. (eigenaar, 28-12-2026, S-037)

## Uiterlijk

- Je ziet de route alleen als taxibalk (zie Taxibalk) en als blauwe lijn op de kaart; er staat niets op de grond in X-Plane.

## Techniek

- Bestanden: `TarmacSync_lib/ownroute.py` (`Planner`, `make`), `standalone.py`, `routeworker.py`, `findpython.py`, `store.py`, `aptdata.py`, `traffic.py`, `route/`.
- Rekenen en verkeer ophalen gebeurt in een apart programma dat met de plugin stopt; lukt dat niet, dan in X-Plane zelf.
- De vluchtlus vraagt de stand van zaken eens per seconde; een nieuw antwoord staat meteen op de balk.
- Buiten de computer: adsb.fi, adsb.lol, VATSIM en IVAO, alleen met Real traffic aan; alleen de plaats van het vliegveld gaat mee.
- Bewaart per vliegveld in `Output/TarmacSync/cache`, hooguit de 20 laatst gebruikte.
- Fouten: komt er geen route, dan staat de eenvoudige balk of de wachtregel er.
- Verschil: op de Mac is een geïnstalleerde Python nodig; certificaten komen dan van de Mac.

## Klaar als

- Aan de gate en na de landing staat er een route, zonder TarmacPilot.
