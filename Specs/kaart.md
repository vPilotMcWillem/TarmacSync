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
- Resultaat: de kaart van het vliegveld gaat open; nog een klik sluit hem.
- Eisen: E1
- Status: voorlopig
- Bron: handleiding §5
- Controles: S-KAART-01
- Nagekeken: #3e61d3

### 2. Je route volgen (P1)
- Situatie: de kaart is open en je rijdt.
- Actie: je kijkt op de kaart.
- Resultaat: je ziet je route en de holding points, en de kaart draait mee met je neus.
- Eisen: E2
- Status: voorlopig
- Bron: handleiding §5
- Controles: S-KAART-12, S-KAART-17, S-KAART-21
- Nagekeken: #ac41f4

### 3. Rondkijken (P2)
- Situatie: de kaart is open.
- Actie: je zoomt of versleept de kaart en klikt daarna.
- Resultaat: de kaart zoomt en schuift; na de klik staat je vliegtuig weer in het midden.
- Eisen: E3
- Status: voorlopig
- Bron: handleiding §5
- Controles: S-KAART-03, S-KAART-05
- Nagekeken: #6c8dba

### 4. Het weer (P2)
- Situatie: de kaart is open.
- Actie: je kijkt onderaan.
- Resultaat: je ziet het weer van het vliegveld.
- Eisen: E4
- Status: voorlopig
- Bron: handleiding §5
- Controles: S-KAART-07
- Nagekeken: #4f0596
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

## Klaar als

- Eén klik op het vliegtuigje opent de kaart, nog één klik sluit hem.
