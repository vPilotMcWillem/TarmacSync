# Taxibalk

**Bedoeling:** tijdens het taxiën zie je je hele route en kies je zelf stand en baan, zodat je nooit vastzit aan een oud plan.

Onderdelen: taxibalk

Uiterlijk (kleuren, lijnen, letters): volgens `TarmacXP/brand/BRAND.md`.

Tekenen: alles wat dit onderdeel in X-Plane op het scherm zet, is getekend met OpenGL en ziet er op Mac en Windows hetzelfde uit. Nooit kale tekst of een kader van X-Plane zelf.

## Verhalen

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
- Resultaat: je ziet je hele route van stand tot baan, en na de landing van baan tot stand.
- Eisen: E3
- Status: voorlopig
- Bron: handleiding §2 en §4
- Controles: S-TAXIBALK-01, S-TAXIBALK-02, S-TAXIBALK-27
- Nagekeken: #a045e9

### 4. Verkeerde stand (P2)
- Situatie: je staat op een andere stand dan in je SimBrief-plan.
- Actie: je wacht voor het wegrijden.
- Resultaat: de balk waarschuwt je, tot je gaat taxiën.
- Eisen: E4
- Status: voorlopig
- Bron: handleiding §4, Are you on the right stand
- Controles: S-TAXIBALK-08, S-TAXIBALK-37
- Nagekeken: #f06e19

### 5. De balk op je scherm (P3)
- Situatie: de balk staat in de weg of is te klein.
- Actie: je versleept hem, maakt hem groter, klapt hem in of sluit hem.
- Resultaat: de balk doet dat en is weer terug te halen.
- Eisen: E5
- Status: voorlopig
- Bron: handleiding §4, Make it fit your screen
- Controles: S-TAXIBALK-20, S-TAXIBALK-21, S-TAXIBALK-22, S-TAXIBALK-23
- Nagekeken: #9eca21

## Eisen

- E1: Stand en baan zijn altijd te kiezen.
- E2: Er is maar één knop CLEARANCE en één knop START, en die zijn van TarmacPilot.
- E3: De balk toont de route van begin tot eind, voor vertrek en na de landing.
- E4: Een verkeerde stand wordt gemeld voordat je wegrijdt.
- E5: De balk is te verslepen, te vergroten, in te klappen en te sluiten.

## Klaar als

- Stand en baan: op elk moment op de grond te kiezen, in alle gevallen hierboven.
