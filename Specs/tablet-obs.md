# Tablet en OBS

**Bedoeling:** je ziet de balken ook op een tablet of in je uitzending.

Onderdelen: webpaginas

Uiterlijk (kleuren, lijnen, letters): volgens `TarmacXP/brand/BRAND.md`.

Tekenen: alles wat dit onderdeel in X-Plane op het scherm zet, is getekend met OpenGL en ziet er op Mac en Windows hetzelfde uit. Nooit kale tekst of een kader van X-Plane zelf.

## Verhalen

- P1: Als vlieger wil ik de balken en de kaart op een tablet of in OBS.
- P2: Als vlieger wil ik dat niet iedereen op het netwerk kan meekijken.

## Situaties

### 1. Eén adres (P1)
- Situatie: X-Plane draait.
- Actie: je opent het adres op een tablet of in OBS.
- Resultaat: je ziet de taxibalk, en in de lucht vanzelf de vluchtbalk.
- Eisen: E1
- Status: voorlopig
- Bron: handleiding §9; changelog 1.2.12
- Controles: S-WEB-01, S-WEB-11, S-WEB-19
- Nagekeken: #77f1d8

### 2. Kaart op de tablet (P1)
- Situatie: de kaart staat onder de balk.
- Actie: je tikt op [+] of [-].
- Resultaat: de kaart zoomt.
- Eisen: E2
- Status: voorlopig
- Bron: changelog 1.2.12
- Controles: S-WEB-18
- Nagekeken: #dba3b4

### 3. Alleen deze computer (P2)
- Situatie: je hebt niets veranderd.
- Actie: iemand anders probeert het adres.
- Resultaat: het adres werkt alleen op de computer met X-Plane, tot je zelf iets anders instelt.
- Eisen: E3
- Status: voorlopig
- Bron: handleiding §9, On another device
- Controles: S-WEB-02
- Nagekeken: #510926

## Eisen

- E1: Eén adres toont de juiste balk.
- E2: De kaart is te zoomen.
- E3: Standaard alleen op de eigen computer.

## Klaar als

- Op één adres staan taxibalk en vluchtbalk, en ze wisselen vanzelf.
