# S-005 De webpagina volgt de balken in X-Plane niet helemaal

- **Product en segment:** TarmacSync, tablet en OBS
- **Status:** plan klaar
- **Gevonden door:** nalezen en de automatische test, 26-12-2026

Segment: TarmacSync / Tablet en OBS

**Wat er gebeurt:**
1. Zonder route is er op de webpagina geen taxibalk: geen wachtregel en geen CLEARANCE.
2. De taxibalk is daar altijd even dekkend (92%), wat je ook instelt.
3. De vluchtbalk toont de gate uit SimBrief, niet de stand die je koos.

**Hoort zo:** nog te beslissen.
**Oorzaak:** aangetoond. De webpagina's tekenen zelf: 1. `TarmacSync_web/route.html:33`; 2. `route.html:40`; 3. `TarmacSync_web/flight.html:46`.
**Plan (mijn advies):** 1. de wachtregel ook tonen, zonder knop (op de webpagina kun je niet klikken); 2. de ingestelde doorzichtigheid volgen; 3. de gekozen stand tonen.
**Blijft gelijk:** het adres, de indeling en OBS zonder achtergrond.
**Risico:** een bestaande OBS-opstelling ziet er iets anders uit.
**Test:** de drie punten op de pagina controleren tegen de instellingen en de keuze.
**Let op:** dit verandert Sync zelf, dus alleen na akkoord.

**Nog te beslissen (3):** Zonder route een wachtregel en CLEARANCE op de webpagina; Doorzichtigheid op de webpagina volgens je instellingen; Gekozen aankomststand op de vluchtbalk van de webpagina.

**Let op:** besluit 25-12: "Van TarmacSync afblijven. Alles wat gebouwd wordt is een aanvulling OP Sync, niet IN Sync." Verandert dit plan TarmacSync zelf, dan alleen na uitdrukkelijk ja.
