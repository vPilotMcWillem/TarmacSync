# Instellingen en installatie

**Bedoeling:** je zet TarmacSync zoals jij wilt, en het werkt op jouw computer.

Onderdelen: instellingen, installatie

Uiterlijk (kleuren, lijnen, letters): volgens `TarmacXP/brand/BRAND.md`.

Tekenen: alles wat dit onderdeel in X-Plane op het scherm zet, is getekend met OpenGL en ziet er op Mac en Windows hetzelfde uit. Nooit kale tekst of een kader van X-Plane zelf.

## Verhalen

- P1: Als gebruiker wil ik balken, tekst en eenheden zelf instellen.
- P2: Als gebruiker wil ik dat het ook op mijn computer werkt.

## Situaties

### 1. Zelf instellen (P1)
- Situatie: je wilt het anders zien.
- Actie: je opent de instellingen en verandert balk, tekstgrootte of eenheid.
- Resultaat: het verandert meteen en blijft bewaard.
- Eisen: E1
- Status: voorlopig
- Bron: handleiding §8
- Controles: S-INSTELLINGEN-02, S-INSTELLINGEN-03, S-INSTELLINGEN-04
- Nagekeken: #b56187

### 2. Een andere computer (P2)
- Situatie: de gebruiker heeft TarmacSync op zijn eigen pc.
- Actie: de gebruiker start X-Plane.
- Resultaat: TarmacSync vindt zijn eigen map en een Python die werkt.
- Eisen: E2
- Status: vastgesteld
- Bron: besluit van de eigenaar (26-12), Issues/BESLUITEN.md
- Controles: S-INSTALLATIE-01, S-ROUTE-18
- Nagekeken: #740f6a

## Eisen

- E1: Balken, tekstgrootte en eenheden zijn in te stellen en blijven bewaard.
- E2: Werkt niet alleen op de pc van de eigenaar.

## Klaar als

- Na herstarten staan je instellingen er nog.
