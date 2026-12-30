# Kaart

**Bedoeling:** op de kaart van het vliegveld zie je waar je heen moet, zodat je nergens verkeerd afslaat.

Onderdelen: kaart

Uiterlijk (kleuren, lijnen, letters): volgens `TarmacXP/brand/BRAND.md`.

Tekenen: alles wat dit onderdeel in X-Plane op het scherm zet, is getekend met OpenGL en ziet er op Mac en Windows hetzelfde uit. Nooit kale tekst of een kader van X-Plane zelf.

## Verhalen

- P1: Als vlieger wil ik mijn route op de kaart zien, zodat ik weet waar ik afsla.
- P2: Als vlieger wil ik zelf rondkijken op de kaart, zodat ik vooruit kan zien.
- P3: Als vlieger wil ik op elk vliegveld dezelfde kaart.

## Situaties

### 1. De kaart openen (P1)
- Situatie: de taxibalk staat er.
- Actie: je klikt op het vliegtuigje.
- Resultaat: de kaart klapt onder de balk uit, even breed (erboven als daar meer ruimte is); nog een klik sluit hem; bij elke start en na elk herladen is de kaart verborgen en staat alleen de taxibalk er.
- Eisen: E1, E6
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-KAART-01
- Nagekeken:

### 2. Je route volgen (P1)
- Situatie: de kaart is open en je rijdt.
- Actie: je kijkt op de kaart.
- Resultaat: je ziet je route als blauwe lijn, de holding points met twee rode streepjes en naam, het einde van de route als geel kruis (als daar geen holding point is), en de kaart draait mee met je neus.
- Eisen: E2, E7
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-KAART-12, S-KAART-17, S-KAART-21
- Nagekeken:

### 3. Rondkijken (P2)
- Situatie: de kaart is open.
- Actie: je zoomt of versleept de kaart en klikt daarna.
- Resultaat: zoomen gaat met [+], [-] of het muiswiel van 20 m tot 12 km (halve korte zijde); zonder eigen keuze past de hele route in beeld; een klik zonder slepen zet je toestel weer in het midden; de zoom blijft bewaard.
- Eisen: E3
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-KAART-03, S-KAART-05
- Nagekeken:

### 4. Het weer (P2)
- Situatie: de kaart is open.
- Actie: je kijkt onderaan.
- Resultaat: onderaan links staan wind, temperatuur en QNH (korter als er weinig plek is), rechts de schaal; het weer wordt eens per minuut nagekeken.
- Eisen: E4, E8
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-KAART-07
- Nagekeken:
### 6. De kaart groter en kleiner slepen (P2)
- Situatie: de kaart is open.
- Actie: je sleept aan de gele streepjes rechtsonder in de kaart.
- Resultaat: de kaart wordt traploos groter of kleiner, net als de taxibalk, en het beeld groeit mee; de maat blijft bewaard.
- Eisen: E11
- Status: vastgesteld
- Bron: eigenaar, 30-12-2026
- Controles: S-KAART-25
- Nagekeken:

### 5. Elk vliegveld hetzelfde (P3)
- Situatie: je vliegt van het ene vliegveld naar het andere.
- Actie: je opent de kaart.
- Resultaat: de kaart ziet er op elk vliegveld hetzelfde uit.
- Eisen: E5
- Status: vastgesteld
- Bron: besluit van de eigenaar (24-12), Issues/BESLUITEN.md
- Controles:
- Nagekeken: #94fcb5

## Eisen

- E1: De kaart is met één klik open en dicht.
- E2: De kaart toont je route en de holding points.
- E3: Zoomen en rondkijken kan, en je komt met een klik terug.
- E4: Het weer van het vliegveld staat op de kaart.
- E5: De kaart heeft één vaste standaard, op elk vliegveld gelijk.
- E6: Boven links staat de ICAO-code, rechts [+], [C] en [-]; zolang er geen kaart is staat er ‘Reading the airport...’ of ‘No map of this airport’. De balk inklappen sluit de kaart.
- E7: Namen alleen van je baan, je route en de zijwegen; de taxibaan van nu donker op geel; standnummers alleen van de terminal waar je bent en pas als je ver genoeg ingezoomd bent; namen bedekken elkaar en het toestel niet.
- E8: Zonder weerbericht van hooguit 2 uur oud blijft het weer leeg.
- E9: De taxibalk staat aan, de kaart is verborgen: bij elke start en na elk herladen verschijnt alleen de balk. De kaart gaat pas open met een klik op het vliegtuigje. (besluit eigenaar, 28-12-2026)
- E10: [C] zet je toestel op 33% van onderen en in het midden tussen links en rechts; daar blijft het bij draaien en zoomen. (eigenaar, 29-12-2026)
- E11: De kaart is traploos groter en kleiner te slepen aan de gele streepjes rechtsonder, net als de balk. De letters op de kaart groeien en krimpen daarbij mee. (eigenaar, 30-12-2026: "net als de bar", "de letter zoomt niet mee") De kaart en de balk schalen samen: ze zijn altijd even breed, welke van de twee je ook sleept. (eigenaar, 30-12-2026)
- E12: Op de rand van de kaart staat een noordpijl met 360 voor de pijlpunt, aan de kant waar het noorden ligt; hij wijst naar het noorden en draait mee met de kaart. De graden onderaan de kaart zijn de graden ten opzichte van die pijl, dus magnetisch, zoals in de cockpit. De pijl en 360 groeien mee zoals de letters en de standnummers. (eigenaar, 30-12-2026: "ik wil weten waar het noorden van de map is", "360 graden is slimmer", "graag ook de aanduiding noordpijl, dus de graden ten opzichte van de noordpijl")

## Uiterlijk

- Vlak in `navy_top`, even dekkend als de taxibalk, zonder kader.
- Verharding grijs, onverhard donkerder; banen op ware breedte (minstens 5 pixels) met witte rand en witte strepen; gele taxilijnen.
- Route: blauw (`route_a`) met donkere rand, bovenop de lijnen. Ingezoomd (tot 1500 m) grijze stippen op de standen.
- Borden: baan geel op blauw, taxibaan geel op donkergrijs, taxibaan van nu donker op geel; het baanbord schuift langs de baan zodat het in beeld blijft.
- Rechtsonder de drie gele streepjes van de balk, altijd zichtbaar; de schaal staat er links naast.
- Je toestel: het witte vliegtuigje van de balk, neus omhoog. Kop en voet in eigen lijnletters, die meegroeien met de balk en de tekstgrootte.

## Techniek

- Bestanden: `TarmacSync_lib/airmap.py` (`MapWindow`, `build`, `place_names`), `weather.py`, `units.py`, `main.py` (`map_tick`, `map_weather`, `map_inputs`).
- Tekenen: OpenGL in een venster van X-Plane zonder kader; wat vast ligt wordt één keer in meters gemaakt, per beeld alleen verschoven en gedraaid.
- De kaart zelf wordt buiten de vluchtlus gemaakt uit apt.dat (eigen vliegveld van X-Plane plus add-on) en bewaard in `Output/TarmacSync/cache`.
- Weer: het bericht van X-Plane, anders de bestanden in `Output/real weather`.
- Bewaart `map_zoom` (bij het sluiten) en `map_wh` (breedte en hoogte, bij het loslaten van de streepjes) in de prf; zonder eigen maat is de kaart even breed als de balk; of de kaart open was, wordt niet bewaard.
- Fouten: een tekenfout zet de kaart uit tot hij opnieuw geopend wordt; de balk blijft.
- Mac en Windows: hetzelfde.

## Klaar als

- Eén klik op het vliegtuigje opent de kaart, nog één klik sluit hem.
