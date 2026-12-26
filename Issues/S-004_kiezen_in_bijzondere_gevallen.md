# S-004 Kiezen in drie bijzondere gevallen is nog niet beslist

- **Product en segment:** TarmacSync, andere route kiezen
- **Status:** plan klaar
- **Gevonden door:** de automatische test, 26-12-2026

Segment: TarmacSync / Andere route kiezen

**Wat er gebeurt:**
1. Sta je klaar op de baan en is de vluchtbalk er, dan kun je de vertrekbaan niet meer kiezen.
2. Staat TarmacPilot op een ander vliegveld, dan is je keuze weg.
3. Kan TarmacPilot je keuze niet rijden, dan toont TarmacSync toch jouw keuze terwijl hij de oude rijdt.

**Hoort zo:** nog te beslissen. Uitgangspunt: geen slot op stand en RWY (besluit overdracht 25-12).
**Oorzaak:** aangetoond. 1. de taxibalk gaat weg zodra je opgelijnd bent (`plugin/TarmacSync/main.py:2280`); 2. TarmacPilot vinkt de keuze af zonder haar uit te voeren; 3. TarmacPilot houdt de oude route en meldt niets terug.
**Plan (mijn advies):** 1. tot de start de vertrekbaan op de vluchtbalk laten kiezen; 2. de keuze bewaren tot TarmacPilot op dat vliegveld is; 3. op de balk melden dat TarmacPilot dit niet kan, en de oude baan tonen.
**Blijft gelijk:** kiezen en volgen in alle gewone gevallen.
**Risico:** punt 1 en 3 voegen iets toe aan de balk; dat moet klein blijven.
**Test:** per punt een test met beide kanten.

**Ook gezien, niet als aparte fout opgenomen:** in de lucht kies je alleen voor de aankomst; met de balk dicht of geminimaliseerd zijn er geen borden om op te klikken; tijdens pushback, TaxiBot of op de baan voert TarmacPilot de keuze pas daarna uit.

**Nog te beslissen (3):** Klaar op de baan de vertrekbaan nog kiezen; Keuze terwijl TarmacPilot op een ander vliegveld staat; TarmacPilot kan de keuze niet rijden.

**Let op:** besluit 25-12: "Van TarmacSync afblijven. Alles wat gebouwd wordt is een aanvulling OP Sync, niet IN Sync." Verandert dit plan TarmacSync zelf, dan alleen na uitdrukkelijk ja.
