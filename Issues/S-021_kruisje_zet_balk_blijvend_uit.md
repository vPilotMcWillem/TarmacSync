# S-021 Het kruisje van een balk zet de balk blijvend uit

- **Product en segment:** TarmacSync, Taxibalk
Segment: TarmacSync / Taxibalk
- **Status:** plan klaar
- **Bron:** overdracht 24-12, open vraag

**Wat er gebeurt:** het kruisje van de balk zet het vinkje in de instellingen uit; na een herstart is de balk nog weg.
**Oorzaak:** `TarmacSync/plugin/TarmacSync/main.py` (rond regel 1718) zet `sim_bar` of `flight_bar` uit.
**Voorstel:** alleen voor nu sluiten; na een herstart weer aan.
**Status:** wacht op jouw antwoord.

**Besluit eigenaar, 28-12-2026:** het kruisje sluit de balk, het zet hem niet uit. Het vinkje blijft aan; bij de volgende start of herlaad is de balk er weer.
