# Gesproken meldingen

**Bedoeling:** je hoort wat belangrijk is, zodat je naar buiten kunt blijven kijken.

Onderdelen: meldingen

Uiterlijk (kleuren, lijnen, letters): volgens `TarmacXP/brand/BRAND.md`.

Tekenen: alles wat dit onderdeel in X-Plane op het scherm zet, is getekend met OpenGL en ziet er op Mac en Windows hetzelfde uit. Nooit kale tekst of een kader van X-Plane zelf.

## Verhalen

- P1: Als vlieger wil ik horen wanneer de route klaar is en wanneer ik moet stoppen.
- P2: Als vlieger wil ik niets dubbel horen.
- P3: Als vlieger wil ik de stem uit kunnen zetten.

## Situaties

### 1. Eén keer horen (P1)
- Situatie: je vlucht van gate tot aankomst.
- Actie: je taxiet en vliegt.
- Resultaat: je hoort dat de route klaar is, dat het holding point komt en je aankomstbaan en stand, elk één keer, ook na herladen.
- Eisen: E1
- Status: voorlopig
- Bron: handleiding §8, What you hear
- Controles: S-MELDINGEN-01, S-MELDINGEN-02, S-MELDINGEN-03, S-MELDINGEN-06
- Nagekeken: #01942f

### 2. Met TarmacPilot (P2)
- Situatie: TarmacPilot is er ook.
- Actie: je taxiet.
- Resultaat: elk vertelt zijn eigen meldingen, na elkaar en nooit dubbel.
- Eisen: E2
- Status: voorlopig
- Bron: handleiding §8
- Controles: S-MELDINGEN-05
- Nagekeken: #293cbc

### 3. Uitzetten (P3)
- Situatie: je wilt geen stem.
- Actie: je zet Spoken call-outs uit.
- Resultaat: je hoort niets meer.
- Eisen: E3
- Status: voorlopig
- Bron: handleiding §8
- Controles: S-MELDINGEN-04
- Nagekeken: #7c1509

## Eisen

- E1: Elke melding klinkt één keer per vlucht.
- E2: TarmacSync vertelt wat van TarmacSync is: route klaar, bochten en taxibaannamen, holding point nadert, aankomstbaan en stand. TarmacPilot vertelt wat van TarmacPilot is: rijden, stoppen, CLEARANCE, TaxiBot, parkeerrem en wie de controle heeft. Elke melding hoor je één keer, en ze praten nooit door elkaar. (eigenaar, 28-12-2026)
- E3: De meldingen zijn uit te zetten.
- E4: De vaste stem van Tarmac is Collin_Speak, op Mac en Windows, voor elke gebruiker ter wereld gelijk. Hij leest de tekst live voor, zonder internet, en zit in het pakket van dit product. Er wordt nooit een stem van de computer gebruikt; kan Collin niet starten, dan blijft het stil en staat de reden in het log. (eigenaar, 28-12-2026)

## Klaar als

- Elke melding klinkt precies één keer per vlucht.
