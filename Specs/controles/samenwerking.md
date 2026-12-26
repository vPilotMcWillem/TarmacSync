# Samenwerking met TarmacPilot

Wat er gebeurt als je in Sync kiest terwijl TarmacPilot rijdt.

Modules: `plugin/TarmacSync/main.py`

Testgroep: `checks/check_samenwerking.py`

| ID | Regel | Bron | Controle |
|---|---|---|---|
| S-SAMEN-01 | Een andere vertrekbaan op de balk: TarmacPilot volgt en de balk toont die baan. | besluit van de eigenaar (25-12) | `samen:check_samen_sync.py::test_runway_chain_from_bar_to_pilot_and_back` |
| S-SAMEN-02 | Een ander holding point wordt gevolgd. | besluit van de eigenaar (25-12); handleiding §6 | `samen:check_samen_sync.py::test_holding_point_is_followed` |
| S-SAMEN-03 | Een andere vertrekstand: TarmacPilot neemt die over. | besluit van de eigenaar (25-12) | `samen:check_samen_sync.py::test_another_departure_stand_is_followed` `nu:je kunt de vertrekstand kiezen, maar TarmacPilot neemt die niet over` |
| S-SAMEN-04 | Kiezen kan tijdens het rijden, na de klaring en bij het holding point; TarmacPilot volgt. | besluit van de eigenaar (25-12) | `samen:check_samen_sync.py::test_choose_while_rolling` `samen:check_samen_sync.py::test_choose_after_clearance_given` `samen:check_samen_sync.py::test_choose_at_the_holding_point` |
| S-SAMEN-05 | Sta je klaar op de baan en staat de vluchtbalk aan, dan is de vertrekbaan niet meer te kiezen. | besluit van de eigenaar (25-12) | `samen:check_samen_sync.py::test_lined_up_departure_runway_is_gone_from_the_bars` `beslissen:Moet je de vertrekbaan nog kunnen kiezen als je al op de baan klaarstaat en de vluchtbalk er staat?` |
| S-SAMEN-06 | Van de baan af is de keuze terug. | besluit van de eigenaar (25-12) | `samen:check_samen_sync.py::test_back_off_the_runway_the_choice_is_back` |
| S-SAMEN-07 | In de lucht volgt TarmacPilot de aankomstbaan en stand. | besluit van de eigenaar (25-12) | `samen:check_samen_sync.py::test_in_the_air_arrival_runway_and_stand_are_followed` |
| S-SAMEN-08 | Op de grond volgt TarmacPilot een andere aankomststand. | besluit van de eigenaar (25-12) | `samen:check_samen_sync.py::test_arrival_stand_on_the_ground_is_followed` |
| S-SAMEN-09 | Ook met de taxibalk uit volgt TarmacPilot de keuze op de vluchtbalk. | besluit van de eigenaar (25-12) | `samen:check_samen_sync.py::test_with_taxi_bar_off_pilot_follows_the_flight_bar` `nu:staat de taxibalk uit, dan volgt TarmacPilot niet` |
| S-SAMEN-10 | Kies je tijdens pushback of TaxiBot, dan volgt TarmacPilot zodra dat klaar is. | besluit van de eigenaar (25-12) | `samen:check_samen_sync.py::test_during_pushback_or_taxibot_the_choice_is_followed_afterwards` |
| S-SAMEN-11 | Kies je terwijl je op de baan bent, dan volgt TarmacPilot zodra je eraf bent. | besluit van de eigenaar (25-12) | `samen:check_samen_sync.py::test_on_the_runway_the_choice_is_followed_afterwards` |
| S-SAMEN-12 | TarmacPilot volgt elke keuze, ook als je dezelfde baan of stand nog eens aanklikt. | besluit van de eigenaar (25-12) | `samen:check_samen_sync.py::test_every_click_is_followed_also_the_same_runway_again` `nu:dezelfde baan of stand nog eens aanklikken doet niets bij TarmacPilot` |
| S-SAMEN-13 | Staat TarmacPilot op een ander vliegveld, dan gaat de keuze verloren. | alleen uit de code | `samen:check_samen_sync.py::test_pilot_at_another_airport_ignores_and_forgets_the_choice` `beslissen:Mag je keuze verloren gaan als TarmacPilot op dat moment op een ander vliegveld staat?` |
| S-SAMEN-14 | TarmacPilot neemt de aankomstkeuze over, ook als het plan niet in Output/FMS plans staat. | besluit van de eigenaar (25-12) | `samen:check_samen_sync.py::test_arrival_choice_is_taken_also_without_a_plan_in_fms_plans` `nu:zonder plan in Output/FMS plans neemt TarmacPilot de aankomstkeuze niet over` |
| S-SAMEN-15 | Weigert TarmacPilot de route, dan houdt hij de oude terwijl Sync jouw keuze toont. | alleen uit de code | `samen:check_samen_sync.py::test_refused_by_pilot_keeps_his_route_while_sync_shows_the_choice` `beslissen:Kan TarmacPilot jouw keuze niet rijden, moet de balk dan terug naar de oude keuze met een melding?` |
| S-SAMEN-16 | Sync zegt aan TarmacPilot of de taxibalk aan staat (dan geen eigen wayfinder). | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_ownroute.py::test_dataref_says_whether_the_taxi_bar_is_on` |
| S-SAMEN-17 | TarmacPilot leidt alleen als hij geïnstalleerd is, aan staat en zijn bestand vers is. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_ownroute.py::test_tarmacpilot_leads_only_while_installed_and_fresh` |

## Hangt af van

- TarmacPilot
- Keuzes in Output/TarmacSync/selection.json

## Nog niet in X-Plane gezien

- De hele keten met TarmacPilot: niet in X-Plane gezien.
