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
- E9: De route begint bij de tug: bij het neuswiel, in de richting waarin het toestel staat, op elk vliegveld, ook na herladen en ook zonder TarmacPilot. Alleen vóór de pushback, met de neus op de stand, begint hij waar de pushback eindigt. Staat het toestel op een gele taxilijn, dan volgt de route die lijn tot hij bij de rest van de route komt; hij steekt niet over naar een andere lijn ernaast. Een taxilijn naast het toestel telt niet als een lijn erachter. Er wordt hiervoor niets onthouden. (eigenaar, 28-12-2026, S-036) De lijn gaat vanaf het neuswiel altijd naar voren, nooit naar achteren door het toestel (eigenaar, 28-12-2026). Vóór de pushback loopt de route nooit naar voren het gebouw in, hij begint op de eerste gele lijn. Na de pushback wordt de route vanuit het vliegtuig gemaakt, vanaf het neuswiel met de neus mee naar de eerste gele lijn (eigenaar, 29-12-2026).
- E10: TarmacSync bouwt de route en geeft hem door; de balk, de kaart, de stem en TarmacPilot gebruiken dezelfde route. (eigenaar, 28-12-2026, S-037)

## Uiterlijk

- Je ziet de route als taxibalk (zie Taxibalk), als blauwe lijn op de kaart en als blauwe lijn op de grond in X-Plane. Sync is verantwoordelijk voor de visual van de route (eigenaar, 29-12-2026).
- **Naam en standaard (eigenaar, 30-12-2026):** het Tarmac Navigation Wheel heet voortaan TarmacRabbit. Standaard: overdag blauw, 's nachts groen, Size 79 cm, Distance 32 m, Brightness 64%, Glow 10%, Speed dependent aan. Colour vision heeft drie keuzes voor iedereen (blauw/groen, blauw/wit, geel/wit) en drie voor kleurenblinden, overdag altijd donkerblauw #003366 en 's nachts: rood-groen geel, blauw-geel oranje, helemaal kleurenblind wit; geen donkere of grijze rand.
- **Vervangt de twee regels hieronder (eigenaar, 29-12-2026):** in plaats van een lange lijn rolt er één klein lichtgevend balletje, het Tarmac Navigation Wheel (TNW), 50 m voor het neuswiel soepel als een camera over de route; overdag blauw, 's nachts groen. Het vliegtuig volgt de route, niet het balletje.
- Blauwe lijn op de grond: één doorlopende lijn met vloeiende bogen, zoals de gele lijn, als één X-Plane-object voor de hele route (minste fps; eigenaar, 29-12-2026); precies op de route, vanaf het neuswiel vooruit over de ingestelde lengte en zichtbaar vanuit de cockpit (eigenaar, 29-12-2026); wat achter je ligt verdwijnt. Bij vertrek na de pushback en met de motoren aan (met TaxiBot: ook met de motoren uit). Instellingen, Route and traffic (Visuals): "Blue line on ground" (bij levering aan) en "Line length": Manual met een schuif van 25 tot 500 m (bij levering 75 m) of Adaptive, tot waar de volgende taxibaan begint en op de laatste tot het einde van de route (eigenaar, 29-12-2026). Bestanden: `TarmacSync_lib/groundline.py`, `line/`.
- 's Nachts ligt er op dezelfde plek een groene lichtstreep van 15 cm breed in plaats van de blauwe lijn, zonder eigen lampjes (eigenaar, 29-12-2026: "in de nach moet het green light zijn", "ik denk de derde"). Apart bestand `night.py`; de blauwe lijn van overdag blijft gelijk. Voorlopig, eigen invulling van Claude: nacht als de zon lager dan 4 graden onder de horizon staat, dag boven 2 graden eronder; lichtsterkte 60; lukt groen niet, dan blauw.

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
