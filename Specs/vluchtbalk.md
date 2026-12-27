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
- Resultaat: voorbij het holding point neemt de vluchtbalk het over, na de landing komt de taxibalk terug; een stuiter telt niet.
- Eisen: E2
- Status: voorlopig
- Bron: changelog 1.2.12 en 1.2.6; handleiding §2
- Controles: S-TAXIBALK-28, S-VLUCHTBALK-14, S-VLUCHTBALK-19
- Nagekeken: #ab5e84

### 3. Aankomst kiezen (P2)
- Situatie: je bent in de lucht.
- Actie: je klikt op de baan, de afrit of de stand.
- Resultaat: de lijst gaat open, je keuze wordt bewaard en de lijst sluit.
- Eisen: E3
- Status: voorlopig
- Bron: handleiding §6
- Controles: S-VLUCHTBALK-05, S-VLUCHTBALK-06
- Nagekeken: #1a911d

### 4. De balk op je scherm (P3)
- Situatie: de balk staat in de weg of is te klein.
- Actie: je versleept hem, maakt hem groter, klapt hem in of sluit hem.
- Resultaat: de balk doet dat en is weer terug te halen.
- Eisen: E4
- Status: voorlopig
- Bron: handleiding §4, Make it fit your screen
- Controles: S-VLUCHTBALK-10, S-VLUCHTBALK-11, S-VLUCHTBALK-12
- Nagekeken: #9eca21

## Eisen

- E1: De balk loopt over de hele vlucht.
- E2: De juiste balk staat er zonder dat je iets doet.
- E3: Baan, afrit en stand van de aankomst zijn in de lucht te kiezen.
- E4: De balk is te verslepen, te vergroten, in te klappen en te sluiten.

## Klaar als

- Boven de bestemming, nog in de lucht, staat het vliegtuigje niet aan het einde.
