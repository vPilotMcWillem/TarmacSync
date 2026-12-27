# Andere route kiezen

**Bedoeling:** geeft ATC iets anders, dan kies je dat en de route volgt, ook als TarmacPilot rijdt.

Onderdelen: lijsten, samenwerking

Uiterlijk (kleuren, lijnen, letters): volgens `TarmacXP/brand/BRAND.md`.

Tekenen: alles wat dit onderdeel in X-Plane op het scherm zet, is getekend met OpenGL en ziet er op Mac en Windows hetzelfde uit. Nooit kale tekst of een kader van X-Plane zelf.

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
- Resultaat: de rest van de route gaat langs de nieuwe weg.
- Eisen: E2
- Status: voorlopig
- Bron: handleiding §6
- Controles: S-TAXIBALK-12, S-LIJSTEN-11, S-LIJSTEN-18
- Nagekeken: #da6e78

### 5. Ander holding point (P2)
- Situatie: ATC geeft een ander holding point.
- Actie: je klikt op het laatste vakje en kiest.
- Resultaat: je ziet hoeveel baan er overblijft en de route gaat daarheen.
- Eisen: E2
- Status: voorlopig
- Bron: handleiding §6; changelog 1.2.12
- Controles: S-TAXIBALK-11, S-LIJSTEN-08, S-SAMEN-02
- Nagekeken: #a455cd

### 6. Andere afrit (P2)
- Situatie: je rolt nog uit op de baan.
- Actie: je klikt op het eerste vakje.
- Resultaat: je ziet de afritten die nog voor je liggen en kiest er een.
- Eisen: E2
- Status: voorlopig
- Bron: handleiding §6; changelog 1.2.12
- Controles: S-LIJSTEN-10, S-LIJSTEN-17
- Nagekeken: #6113b0

### 7. Wat past (P3)
- Situatie: je opent de lijst van banen of standen.
- Actie: je kijkt in de lijst.
- Resultaat: de baan met de meeste tegenwind staat bovenaan en bij stands zie je wat bij je toestel past.
- Eisen: E3
- Status: voorlopig
- Bron: handleiding §6
- Controles: S-LIJSTEN-01, S-LIJSTEN-05
- Nagekeken: #dc322f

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

## Klaar als

- Elke keuze van baan of stand komt aan bij TarmacPilot, in alle gevallen hierboven.
