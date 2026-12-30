# Taxibalk

**Bedoeling:** tijdens het taxiën zie je je hele route en kies je zelf stand en baan, zodat je nooit vastzit aan een oud plan.

Onderdelen: taxibalk

Uiterlijk (kleuren, lijnen, letters): volgens `TarmacXP/brand/BRAND.md`.

Tekenen: alles wat dit onderdeel in X-Plane op het scherm zet, is getekend met OpenGL en ziet er op Mac en Windows hetzelfde uit. Nooit kale tekst of een kader van X-Plane zelf.

## Verhalen

- P1 (hoofdeis): Als piloot wil ik de hele taxihandling volledig kunnen managen, zodat de taxiprocedure met de minste ingrepen vlot en efficiënt verloopt als in de real world.
- P1: Als vlieger wil ik altijd een andere stand of baan kunnen kiezen, omdat ATC een andere route kan geven.
- P2: Als vlieger wil ik mijn hele route zien, zodat ik weet waar ik heen moet.
- P3: Als vlieger wil ik de balk zelf neerzetten, zodat hij niet in de weg staat.

## Situaties

### 1. ATC geeft een andere baan of stand (P1)
- Situatie: je staat klaar of taxiet, met of zonder TarmacPilot.
- Actie: je klikt op het bord van de stand of de baan.
- Resultaat: de lijst gaat open, je kiest iets anders en de lijst sluit; niets zit op slot.
- Eisen: E1
- Status: vastgesteld
- Bron: besluit van de eigenaar (25-12), Issues/BESLUITEN.md
- Controles: S-TAXIBALK-09, S-TAXIBALK-10, S-TAXIBALK-34, S-TAXIBALK-35
- Nagekeken: #4dc271

### 2. CLEARANCE en START met TarmacPilot (P1)
- Situatie: TarmacPilot wacht op jouw toestemming of op het starten van de TaxiBot.
- Actie: je kijkt naar de taxibalk.
- Resultaat: CLEARANCE en START staan bij TarmacPilot; de taxibalk zet er geen tweede bij.
- Eisen: E2
- Status: vastgesteld
- Bron: besluit van de eigenaar (25-12), Issues/BESLUITEN.md
- Controles: S-TAXIBALK-44
- Nagekeken: #83c2a9

### 3. Je route op de grond (P2)
- Situatie: je staat of rijdt op de grond, voor vertrek of na de landing.
- Actie: je zet de taxibalk aan.
- Resultaat: je ziet de hele route van stand tot holding point en na de landing van baan tot stand, met afstanden, snelheid en tijden; is er nog geen route, dan staat dezelfde balk er met één regel die zegt wat ontbreekt.
- Eisen: E3, E6, E7, E8, E16
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-TAXIBALK-01, S-TAXIBALK-02, S-TAXIBALK-27
- Nagekeken:

### 4. Verkeerde stand (P2)
- Situatie: je staat op een andere stand dan in je SimBrief-plan.
- Actie: je wacht voor het wegrijden.
- Resultaat: sta je stil (onder 1 kt) op een andere stand dan gepland, dan wordt het pictogram een rood waarschuwingsteken en staat in rood ‘PLAN <stand>’ erbij, ook als de balk klein is; het verdwijnt als je gaat taxiën.
- Eisen: E4, E9
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-TAXIBALK-08, S-TAXIBALK-37
- Nagekeken:

### 5. De balk op je scherm (P3)
- Situatie: de balk staat in de weg of is te klein.
- Actie: je versleept hem, maakt hem groter, klapt hem in of sluit hem.
- Resultaat: versleep je hem, dan gaat hij mee; de gele strepen rechtsonder vergroten hem (minstens 100 pixels breed), het pictogram maakt er een vierkantje van 60 pixels van, het kruisje sluit hem (het vinkje blijft aan); plek, maat en ingeklapt blijven bewaard.
- Eisen: E5, E10
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-TAXIBALK-20, S-TAXIBALK-21, S-TAXIBALK-22, S-TAXIBALK-23
- Nagekeken:

### 6. Ander holding point tijdens het taxiën (P1)
- Situatie: je taxiet naar de baan en hebt al een deel gereden.
- Actie: je kiest een ander holding point.
- Resultaat: het vliegtuigje in de balk gaat verder waar het was en het gereden deel blijft staan; alleen het stuk dat nog komt verandert.
- Eisen: E11
- Status: vastgesteld
- Bron: besluit van de eigenaar (27-12), Issues/S-029
- Controles:
- Nagekeken:

## Eisen

- E1: Stand en baan zijn altijd te kiezen.
- E2: Er is maar één knop CLEARANCE en één knop START, en die zijn van TarmacPilot.
- E3: De balk toont de route van begin tot eind, voor vertrek en na de landing.
- E4: Een verkeerde stand wordt gemeld voordat je wegrijdt.
- E5: De balk is te verslepen, te vergroten, in te klappen en te sluiten.
- E6: Vertrek: TAXI OUT en het vliegveld, LIVE, CHRONO, TO GO en ARRIVAL in het midden, rechts TAXIED, TO GO en de snelheid in kt; na de landing TAXI IN. Is er te weinig plek, dan valt eerst TAXIED weg en daarna de tijden.
- E7: Wachtregel zonder route: ‘Waiting for X-Plane...’, ‘Reading <vliegveld>...’, ‘<vliegveld> is not in any apt.dat’, ‘No airport here’, ‘Choose a runway’, ‘Choose a stand’, ‘Planning the route...’, ‘No taxi route from here’, ‘At the holding point of RWY <baan>’ of ‘At stand <stand>’. Een klik op ‘Choose ...’ opent die lijst, op een andere regel de instellingen.
- E8: De vertrekroute is klaar binnen 30 m van het holding point, de aankomstroute als je stilstaat bij de stand.
- E9: De waarschuwing geldt alleen voor de vertrekstand, met een SimBrief-plan, en niet voor een gate die het SimBrief-script zelf koos.
- E10: Bij de eerste start staat de balk aan, bovenaan in het midden, 36 pixels van de rand, half zo breed als het scherm; valt hij buiten het scherm of verandert de schermmaat, dan komt hij weer op zijn plek.
- E11: Kies je tijdens het taxiën een ander holding point, dan gaat de voortgang van het vliegtuigje in de balk gewoon verder; de balk begint niet opnieuw (eigenaar, 27-12-2026).
- E12: De piloot kan de hele taxihandling volledig managen, zodat de taxiprocedure met de minste ingrepen vlot en efficiënt verloopt als in de real world (eigenaar, 28-12-2026). Hoofdeis: de andere eisen voor het taxiën dienen deze.
- E13: Een gekruiste baan staat in de balk op zijn echte plek en in verhouding, met de gele streep van het holding point op zijn echte plek ervoor. Sta je voor het holding point, dan staat het vliegtuigje ook in de balk ervoor (eigenaar, 28-12-2026, S-032).
- E14: Het kruisje sluit de balk, het zet hem niet uit: het vinkje blijft aan en bij de volgende start, herlaad of nieuwe vlucht is de balk er weer. (besluit eigenaar, 28-12-2026; nieuwe vlucht: melding eigenaar, 29-12-2026)
- E15: Alle labels van de route zijn te zien, in de volgorde waarin je rijdt, zoals ATC ze noemt. Een taxibaan die je alleen kort oversteekt (hooguit 60 m, met voor en na dezelfde taxibaan) krijgt geen label: A3, A over 20 m, A3 is gewoon A3. Is een stukje te smal voor zijn label, dan schuift het label op naar de vrije ruimte ernaast; punten, strepen, de gekruiste baan en het vliegtuigje blijven op hun echte plek. De naam van een gekruiste baan (xRWY) verdringt nooit een taxibaan. Alleen als de balk zo klein is gemaakt dat niet alles past, vallen de verste labels weg; de taxibaan van nu en de eerstvolgende blijven. (eigenaar, 28-12-2026, S-035)
- E16: Is er een route, dan staat aan het begin, onder de lijn in de rij van de taxibaanlabels, het label GO; de route begint daar (eigenaar, 29-12-2026). Alleen op een balk die daarvoor te klein is, gaan de taxibaan van nu en de eerstvolgende voor (E15).

## Uiterlijk

- Plaats: bovenaan in het midden (eerste keer), daarna waar je hem zet. Zelf getekend, zonder venster van X-Plane.
- Vlak: afgeronde hoeken, donkerblauw (`navy_top`), standaard 92% dekkend, rand in `edge`.
- Links boven een kruisje (licht op onder de muis), daaronder het TarmacSync-pictogram. Rechts gedraaid ‘byTarmacXP’ in `grey`. Rechtsonder drie gele strepen.
- Bovenste regel: titel in `grey`, LIVE in `live_green`, waarden van de tijden in `ink`.
- Midden: een dikke lijn met een gele stip aan beide einden; wat nog komt is blauw (`route_b`), wat gereden is geel gestreept; een wit vliegtuigje (neus naar rechts) schuift vloeiend mee.
- Taxibanen: een punt op de lijn waar de ene taxibaan in de andere overgaat, nooit een streepje: een streep dwars op de lijn is altijd een holding point (besluit eigenaar, 28-12-2026); en de naam in een vakje eronder; de taxibaan van nu donker op geel, gereden namen wit, komende grijs; een taxibaan die je kunt wijzigen heeft een blauwe rand en licht op onder de muis. Elke taxibaan van de route heeft een label (zie de eis hierover). Het holding point staat tegen de baan aan. Onder het begin van de route staat altijd het label GO, als een gewoon label dat niet aanklikbaar is; de andere labels schuiven ervoor op.
- Aan de einden: borden met gele letters op blauw (`name_blue_dark`): links de stand of de baan, rechts de baan of de stand; het standbord vet, met alleen het nummer. Een aanklikbaar bord heeft een lichtblauwe rand en wordt lichter onder de muis. Eronder ‘STAND’ of het holding point.
- Wachtbalk: ‘TAXI - <vliegveld>’, rechts de borden van baan en stand, het vliegtuigje midden op een grijze lijn, eronder de wachtregel in een vakje met blauwe rand.
- Ingeklapt: alleen het pictogram, zonder rand.
- Alles schaalt mee met de balk; de letters ook met Text size (standaard 130%).

## Techniek

- Bestanden: `main.py` (`draw_taxi_bar`, `draw_waiting_bar`, `bar_frame`, `bar_tick`, `taxi_now`, `waiting_bar`, `stand_check`, `bar_mouse`), `TarmacSync_lib/barcanvas.py` (`Canvas`, `Window`, `paint`), `letters.py`, `standalone.py`, `ownroute.py`.
- Tekenen: OpenGL in een venster van X-Plane zonder kader; hoeken worden bewaard en alleen opnieuw gemaakt als iets verandert; lijn en vliegtuigje bewegen elk beeld.
- Vluchtlus: elke 0,5 s (0,1 s bij een open lijst of rekenwerk); de balkgegevens eens per seconde; lezen van vliegvelden en routes in een apart programma.
- Leest datarefs voor plaats, koers, snelheid, op de grond, lokale tijd, type en onderstel. Geeft zelf `tarmacsync/taxi_bar_on`.
- Bewaart in `Output/preferences/TarmacSync.prf`: `sim_bar`, `bar_opacity`, `bar_font`, `bar_geo`, `bar_min`. Dat bestand wordt elke seconde nagelezen op `sim_bar`.
- Fouten: een tekenfout komt één keer in het logboek en na 5 s wordt opnieuw getekend; een fout bij de route geeft de wachtbalk.
- Mac en Windows: hetzelfde.

## Klaar als

- Stand en baan: op elk moment op de grond te kiezen, in alle gevallen hierboven.
