# S-028 Holding points en xRWY

**Segment:** Taxibalk en kaart
**Status:** uiterlijk van de taxibalk met xRWY goedgekeurd door de eigenaar 28-12; controle op andere vliegvelden niet geslaagd; herstel wacht op ja
**Gemeld:** 27-12-2026 door de eigenaar

**Hoe het hoort:** het holding point op de route direct voor een baan krijgt een dunne dubbele gele streep, op de kaart en in de taxibalk. De andere blijven zoals ze zijn. Elke baan die je kruist staat als xRWY in de balk.
**Wat er gebeurt:** het bordje en de streep ontbreken bij een baan die de route in de balk kruist (EHAM, B24 naar 36L via C3 en W5).
**Oorzaak:** de gekruiste banen kwamen niet uit de route van de balk zelf.
**Plan:** ze berekenen uit de eigen route en de vliegveldgegevens.
**Test:** de echte route B24 naar 36L, en routes op LIRF en KATL: geen kruising te weinig en geen te veel.
**Gezien:** de eigenaar zag het bordje en de gele strepen op 27-12-2026 in X-Plane, op de route B24 naar 36L: "taxibalk is goed". Op 28-12-2026 keurde de eigenaar het uiterlijk van de taxibalk met xRWY goed; dat uiterlijk verandert niet meer zonder akkoord.

**Controle, 27-12-2026 (475 routes, 47 vliegvelden): niet geslaagd.** B24 naar 36L klopt. Streep voor de vertrekbaan 335 van 344, voor een gekruiste baan 155 van 156. Fout: geen streep als je over de baan zelf naar het begin taxiet (EDDF A34 naar 07L), drie borden te veel, en op enkele routes een streep op de verkeerde plek (GMMN, OMDW, SBJF).

**Open werk:** `S-028_baan24_S6.patch`, de reparatie voor baan 24 via S6. Past op `develop`; in te lezen met `patch -p1`. Nog niet in X-Plane.
