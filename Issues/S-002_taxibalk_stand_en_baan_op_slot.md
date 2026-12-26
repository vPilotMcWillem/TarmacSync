# S-002 Stand en baan op slot als TarmacPilot een route naar de balk stuurt

- **Product en segment:** TarmacSync, taxibalk
- **Status:** plan klaar
- **Gevonden door:** de automatische test, 26-12-2026

Segment: TarmacSync / Taxibalk

**Wat er gebeurt:** stuurt TarmacPilot zelf een route naar de balk, dan kun je stand en baan niet aanklikken. De huidige TarmacPilot stuurt zo'n route niet, dus nu merk je dit niet.
**Hoort zo:** stand en baan zijn altijd te kiezen. (Vastgesteld: besluit overdracht 25-12.)
**Oorzaak:** aangetoond. TarmacSync zet kiezen uit zodra de route van TarmacPilot komt (`plugin/TarmacSync/main.py:1585`, gebruikt op regel 824). Test: `checks/check_taxibalk.py::test_stand_and_runway_stay_choosable_also_with_a_route_of_pilot`.
**Plan (kleinste oplossing):** de blauwe borden van stand en baan altijd aanklikbaar laten; de keuze gaat langs dezelfde weg die TarmacPilot al volgt.
**Blijft gelijk:** uiterlijk en werking van de balk.
**Risico:** na je keuze staat heel even nog de oude route van TarmacPilot op de balk.
**Test:** de falende test slaagt en de andere tests van de taxibalk blijven goed.
**Let op:** dit verandert Sync zelf, dus alleen na akkoord.

**Let op:** besluit 25-12: "Van TarmacSync afblijven. Alles wat gebouwd wordt is een aanvulling OP Sync, niet IN Sync." Verandert dit plan TarmacSync zelf, dan alleen na uitdrukkelijk ja.
