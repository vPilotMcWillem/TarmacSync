# Vluchtbalk

**Bedoeling:** in de lucht zie je hoe ver je vlucht is en regel je vast je aankomst.

Onderdelen: vluchtbalk

Uiterlijk (kleuren, lijnen, letters): volgens `TarmacXP/brand/BRAND.md`.

Tekenen: alles wat dit onderdeel in X-Plane op het scherm zet, is getekend met OpenGL en ziet er op Mac en Windows hetzelfde uit. Nooit kale tekst of een kader van X-Plane zelf.

## Verhalen

- P1: Als vlieger wil ik zien hoe ver mijn vlucht is, zodat ik weet wat nog komt.
- P2: Als vlieger wil ik mijn aankomst al in de lucht kiezen, omdat ATC die dan doorgeeft.
- P3: Als vlieger wil ik de balk zelf neerzetten, zodat hij niet in de weg staat.

## Situaties

### 1. Je hele vlucht (P1)
- Situatie: je vliegt, van vertrek tot landing.
- Actie: je kijkt naar de vluchtbalk.
- Resultaat: je ziet vertrek, bestemming en de afstand die nog komt; het vliegtuigje is pas aan het einde als je er bent.
- Eisen: E1
- Status: voorlopig
- Bron: handleiding §4, The flight bar
- Controles: S-VLUCHTBALK-01, S-VLUCHTBALK-18
- Nagekeken: #341254

### 2. De balken wisselen vanzelf (P1)
- Situatie: je rijdt de baan op voor vertrek, of je bent net geland.
- Actie: je doet niets.
- Resultaat: 3 seconden na het loskomen, of al voorbij het holding point als je voor vertrek de baan op rijdt, staat de vluchtbalk er; 3 seconden na de landing komt de taxibalk terug; een stuiter telt niet.
- Eisen: E2, E5
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-TAXIBALK-28, S-VLUCHTBALK-14, S-VLUCHTBALK-19
- Nagekeken:

### 3. Aankomst kiezen (P2)
- Situatie: je bent in de lucht.
- Actie: je klikt op de baan, de afrit of de stand.
- Resultaat: de lijst gaat open, je keuze wordt bewaard en de lijst sluit; bij de afrit staat ‘auto’ bovenaan en het afritbord is er pas als er een baan is.
- Eisen: E3, E6
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-VLUCHTBALK-05, S-VLUCHTBALK-06
- Nagekeken:

### 4. De balk op je scherm (P3)
- Situatie: de balk staat in de weg of is te klein.
- Actie: je versleept hem, maakt hem groter, klapt hem in of sluit hem.
- Resultaat: versleep je hem, dan gaat hij mee; de strepen rechtsonder vergroten hem, het pictogram maakt er een vierkantje van 60 pixels van, het kruisje sluit hem (het vinkje blijft aan); plek en maat blijven bewaard, los van de taxibalk.
- Eisen: E4, E7
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-VLUCHTBALK-10, S-VLUCHTBALK-11, S-VLUCHTBALK-12
- Nagekeken:

## Eisen

- E1: De balk loopt over de hele vlucht.
- E2: De juiste balk staat er zonder dat je iets doet.
- E3: Baan, afrit en stand van de aankomst zijn in de lucht te kiezen.
- E4: De balk is te verslepen, te vergroten, in te klappen en te sluiten.
- E5: Staat de vluchtbalk uit, dan blijft de taxibalk op de grond staan, ook voorbij het holding point.
- E6: De balk toont ROUTE, DEP GATE, AIRCRAFT, CALLSIGN, ALT, GS, TO GO en, als het aankomstvliegveld bekend is, ARR RWY, EXIT en STAND (anders ARR GATE). Hoogte: GND op de grond, FL vanaf 18000 ft, anders ft; gegevens ouder dan 3 s worden ‘-’. TO GO in nm, onder 100 met één cijfer.
- E7: Is de balk smal, dan vallen weg in deze volgorde: AIRCRAFT, CALLSIGN, DEP GATE, ARR GATE, GS, ALT, EXIT, TO GO. Zonder vluchtplan staat er ‘No flight plan’.

## Uiterlijk

- Zelfde vlak, kruisje, pictogram, ‘byTarmacXP’, gele strepen en eerste plek als de taxibalk; standaard 92% dekkend en 130% tekst.
- Bovenste regel: namen in `grey`, waarden in `ink`, ARR GATE geel, CALLSIGN blauw; ARR RWY, EXIT en STAND als blauwe borden met gele letters (STAND vet).
- Onder: vertrek en bestemming aan de einden van een lijn met gele stippen; wat nog komt is blauw, een wit vliegtuigje wijst waar je bent.

## Techniek

- Bestanden: `main.py` (`draw_flight_bar`, `flight_bar_data`, `progress`, `flight_ahead`, `fbar_tick`, `phase`, `line_up`), `standalone.py` (`lined_up`), `TarmacSync_lib/barcanvas.py`.
- Tekenen: OpenGL in een venster van X-Plane zonder kader.
- De gegevens worden in de vluchtlus gemaakt (elke 0,4 s of bij de volgende ronde); tussen twee metingen loopt het vliegtuigje hooguit 2 s door, niet in pauze.
- Afstand: het punt van de SimBrief-route dat het dichtst bij je is.
- Bewaart `flight_bar`, `fbar_opacity`, `fbar_font`, `fbar_geo`, `fbar_min` in de prf.
- Mac en Windows: hetzelfde.

## Klaar als

- Boven de bestemming, nog in de lucht, staat het vliegtuigje niet aan het einde.
