# Andere route kiezen

**Bedoeling:** geeft ATC iets anders, dan kies je dat en de route volgt, ook als TarmacPilot rijdt.

Onderdelen: lijsten, samenwerking

Uiterlijk (kleuren, lijnen, letters): volgens `TarmacXP/brand/BRAND.md`.

Tekenen: alles wat dit onderdeel in X-Plane op het scherm zet, is getekend met OpenGL en ziet er op Mac en Windows hetzelfde uit. Nooit kale tekst of een kader van X-Plane zelf.

Hoofdeis: `taxibalk.md`, E12.

## Verhalen

- P1: Als vlieger wil ik altijd een andere baan of stand kunnen kiezen, omdat ATC een andere route kan geven.
- P2: Als vlieger wil ik ook een andere taxibaan, holding point of afrit kiezen, omdat ATC die kan geven.
- P3: Als vlieger wil ik in de lijst snel zien wat past, zodat ik niet verkeerd kies.

## Situaties

### 1. Andere vertrekbaan (P1)
- Situatie: je staat aan de gate of taxiet en TarmacPilot rijdt mee.
- Actie: je kiest een andere vertrekbaan.
- Resultaat: het kan altijd, en de balk en TarmacPilot nemen de nieuwe baan.
- Eisen: E1
- Status: vastgesteld
- Bron: besluit van de eigenaar (25-12), Issues/BESLUITEN.md
- Controles: S-SAMEN-01, S-SAMEN-04
- Nagekeken: #600a43

### 2. Andere stand (P1)
- Situatie: je staat of rijdt op de grond, voor vertrek of na de landing.
- Actie: je kiest een andere stand.
- Resultaat: het kan altijd, en TarmacPilot neemt die stand over.
- Eisen: E1
- Status: vastgesteld
- Bron: besluit van de eigenaar (25-12), Issues/BESLUITEN.md
- Controles: S-SAMEN-03, S-SAMEN-08
- Nagekeken: #e5fe50

### 3. Andere aankomst vanuit de lucht (P1)
- Situatie: je vliegt en ATC geeft een andere baan of stand.
- Actie: je kiest die op de vluchtbalk, ook een tweede keer.
- Resultaat: TarmacPilot neemt elke keuze over, met de taxibalk aan of uit.
- Eisen: E1
- Status: vastgesteld
- Bron: besluit van de eigenaar (25-12), Issues/BESLUITEN.md
- Controles: S-SAMEN-07, S-SAMEN-09, S-SAMEN-12, S-SAMEN-14
- Nagekeken: #1a0d57

### 4. Andere taxibaan (P2)
- Situatie: je taxiet en ATC geeft een andere weg.
- Actie: je klikt op de taxibaan en kiest.
- Resultaat: boven de lijst staat ‘Instead of <naam>:’ met per weg hoeveel langer hij is en welke banen hij kruist; na je keuze gaat de rest van de route langs de nieuwe weg.
- Eisen: E2, E5
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-TAXIBALK-12, S-LIJSTEN-11, S-LIJSTEN-18
- Nagekeken:

### 5. Ander holding point (P2)
- Situatie: ATC geeft een ander holding point.
- Actie: je klikt op het laatste vakje en kiest.
- Resultaat: de lijst ‘Holding point RWY <baan>:’ toont per holding point hoeveel baan overblijft (op 10 m, of in ft en mi); na je keuze gaat de route daarheen.
- Eisen: E2, E6
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-TAXIBALK-11, S-LIJSTEN-08, S-SAMEN-02
- Nagekeken:

### 6. Andere afrit (P2)
- Situatie: je rolt nog uit op de baan.
- Actie: je klikt op het eerste vakje.
- Resultaat: de lijst ‘Exit RWY <baan>:’ toont de andere afritten die nog vóór je liggen en naar je stand leiden, met hoe ver ze zijn.
- Eisen: E2
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-LIJSTEN-10, S-LIJSTEN-17
- Nagekeken:

### 7. Wat past (P3)
- Situatie: je opent de lijst van banen of standen.
- Actie: je kijkt in de lijst.
- Resultaat: de banen staan met de meeste tegenwind bovenaan, met ‘headwind’ of ‘tailwind’ en ‘crosswind’ in kt; de lijst met stands toont alleen wat bij je toestel past, plus de gekozen stand.
- Eisen: E3, E7
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-LIJSTEN-01, S-LIJSTEN-05
- Nagekeken:

### 8. Lijst en balk horen bij elkaar (P3)
- Situatie: je hebt de balk doorzichtiger gezet.
- Actie: je opent een lijst.
- Resultaat: de lijst is even doorzichtig als zijn eigen balk.
- Eisen: E4
- Status: vastgesteld
- Bron: besluit van de eigenaar (26-12), Issues/BESLUITEN.md
- Controles: S-TAXIBALK-17, S-VLUCHTBALK-08
- Nagekeken: #f92426

## Eisen

- E1: Baan en stand zijn altijd te kiezen en TarmacPilot volgt.
- E2: Taxibaan, holding point en afrit zijn te kiezen.
- E3: De lijst helpt kiezen: wind en passende stands.
- E4: Een lijst is even doorzichtig als zijn balk.
- E5: Kan het niet, dan staat er een korte zin (‘No other way here’, ‘Too close to turn’, ‘The route has changed’, ‘No answer’) die na 4 s verdwijnt; op antwoord wordt hooguit 30 s gewacht.
- E6: Een klik ergens op de balk sluit de open lijst; nog een klik op hetzelfde bord houdt hem dicht.
- E7: De banenlijst noemt de wind in de titel (‘RWY <vliegveld> - wind 230/15:’, ‘wind calm’ of ‘no wind report’); de standenlijst heet ‘Stand <vliegveld> for <type>:’ of zegt ‘too small for <type>’, is hooguit 10 breed en 14 hoog en schuift met het muiswiel.
- E8: Een nieuwe vlucht begint schoon: keuzes van baan, holding point, taxibaan, afrit en stand van de vorige vlucht komen niet terug, ook niet met hetzelfde SimBrief-plan. Alleen de Python-scripts herladen is geen nieuwe vlucht (eigenaar, 28-12-2026).

## Uiterlijk

- De lijst staat onder het bord waarop je klikte, of erboven als er geen ruimte is, altijd binnen het scherm.
- De lijst van stand en baan begint aan de kant van de balk waar zijn bord staat (links of rechts), loopt van daaruit naar het midden en blijft binnen de breedte van de balk (eigenaar, 30-12-2026; vervangt S-033 van 28-12-2026).
- Donkerblauw vlak met afgeronde hoeken en een blauwe rand (`route_b`), letters groter dan in de balk, titel in `grey`.
- Regel onder de muis in `slate`; wat nu gekozen is in `yellow`; een baan met rugwind grijs; kruisende banen geel.
- Standen in een raster, de gekozen stand geel, rechts een grijze schuifbalk als niet alles past.

## Techniek

- Bestanden: `main.py` (`choice_open`, `choice_fill`, `pick_open`, `pick_tick`, `pick_choose`, `draw_pick`), `TarmacSync_lib/choices.py` (`runway_rows`, `grid`, `draw_grid`), `aptdata.py` (`suited`), `ownroute.py` (`ask`, `answer`).
- Tekenen: OpenGL in een eigen venster van X-Plane zonder kader.
- Keuzes staan in `Output/TarmacSync/selection.json` en blijven staan als je tijdens een vlucht alleen de Python-scripts herlaadt; een nieuwe vlucht of een nieuw vluchtplan begint met een schone lei.
- Een nieuwe baan wist het gekozen holding point of de afrit.
- Met een route van TarmacPilot gaat de vraag om een andere taxibaan via bestanden in `Output/TarmacPilot`.
- Fouten: een tekenfout van de lijst komt één keer in het logboek; de balk blijft werken.
- Mac en Windows: hetzelfde.

## Klaar als

- Elke keuze van baan of stand komt aan bij TarmacPilot, in alle gevallen hierboven.
