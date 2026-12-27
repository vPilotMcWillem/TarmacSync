# S-001 Vluchtbalk staat te vroeg aan het einde

- **Product en segment:** TarmacSync, vluchtbalk
- **Status:** reparatie ligt klaar, niet geinstalleerd; wacht op ja
- **Gemeld door:** de eigenaar, 25-12-2026

Segment: TarmacSync / Vluchtbalk

**Wat er gebeurt:** vóór de STAR staat het vliegtuigje al aan het einde van de balk. Nagebootst: boven de bestemming, nog in de lucht, staat er 0.0 nm.
**Hoort zo:** de balk loopt over de hele vlucht, van vertrek tot landing. (Spec nog voorlopig.)
**Oorzaak:** aangetoond. Het plan van SimBrief stopt bij het laatste punt van de STAR; daarna trekt TarmacSync een rechte lijn naar het vliegveld (`plugin/TarmacSync/main.py:98-150`). De plek op de balk is het dichtstbijzijnde punt van die lijn (`main.py:153-170`). Vlieg je langs of over het veld voor de aanvliegroute, dan telt dat als aangekomen. Test: `checks/check_vluchtbalk.py::test_the_aircraft_is_not_at_the_end_while_still_flying`.
**Plan (kleinste oplossing):** de eerder gemaakte reparatie overzetten: de aanvliegroute van de landingsbaan uit X-Plane achter het plan zetten (`TarmacSync_lib/approach.py`, `with_approach` en `progress` in `main.py`, de taak "approach" in `ownroute.py`, met haar test `test_approach.py`). Alleen die delen.
**Blijft gelijk:** de velden, de borden, de wissel tussen de balken en de taxibalk.
**Risico:** heeft een vliegveld in X-Plane geen aanvliegroute, dan blijft het zoals nu. Nog niet in X-Plane gezien.
**Test:** de falende test krijgt een vliegveld met aanvliegroute en slaagt dan, de test van de reparatie slaagt, en daarna zelf vliegen met een STAR langs het veld.
**Let op:** dit verandert Sync zelf, dus alleen na akkoord.

**Let op:** dit plan verandert TarmacSync zelf: alleen na akkoord van de eigenaar.

**Open werk:** `S-001_vluchtbalk.patch`. Gebouwd, niet geinstalleerd, wacht op ja van de eigenaar.
