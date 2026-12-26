# Vluchtbalk

De balk in de lucht: hoe ver je bent en welke baan, afrit en stand je bij aankomst wilt.

Modules: `plugin/TarmacSync/main.py` `plugin/TarmacSync/TarmacSync_lib/barcanvas.py`

Testgroep: `checks/check_vluchtbalk.py` `plugin/TarmacSync/TarmacSync_lib/tests/test_flightbar.py`

| ID | Regel | Bron | Controle |
|---|---|---|---|
| S-VLUCHTBALK-01 | De balk toont vertrek en bestemming, hoogte, snelheid, afstand tot de bestemming, en de aankomstbaan, afrit en stand. | handleiding §4 The flight bar; §6 | `eigen:check_vluchtbalk.py::test_bar_shows_route_height_speed_and_distance` |
| S-VLUCHTBALK-02 | Vanaf 18000 ft staat de hoogte als FL, eronder in ft. | alleen uit de code | `eigen:check_vluchtbalk.py::test_bar_shows_route_height_speed_and_distance` `eigen:check_vluchtbalk.py::test_height_below_18000_feet_is_in_feet` |
| S-VLUCHTBALK-03 | Zonder vluchtplan staat er ‘No flight plan’. | handleiding §10 | `eigen:check_vluchtbalk.py::test_without_a_plan` |
| S-VLUCHTBALK-04 | Is de balk smal, dan vallen eerst vliegtuig, roepnaam, gates, snelheid en hoogte weg; de borden blijven. | alleen uit de code | `eigen:check_vluchtbalk.py::test_narrow_bar_drops_fields_and_keeps_the_signs` |
| S-VLUCHTBALK-05 | Klik op het bord van baan of stand: lijst open, keuze bewaard, lijst dicht. | handleiding §6 | `eigen:check_vluchtbalk.py::test_sign_opens_list_choice_is_saved_and_list_closes` |
| S-VLUCHTBALK-06 | De lijst van afritten begint met ‘auto’. | alleen uit de code | `eigen:check_vluchtbalk.py::test_exit_list` |
| S-VLUCHTBALK-07 | Een tweede klik op het bord sluit de lijst. | alleen uit de code | `eigen:check_vluchtbalk.py::test_second_click_closes` |
| S-VLUCHTBALK-08 | De lijst is even doorzichtig als de vluchtbalk, ook als de taxibalk anders staat. | besluit van de eigenaar (26-12) | `eigen:check_vluchtbalk.py::test_list_as_opaque_as_the_flight_bar` |
| S-VLUCHTBALK-09 | De eerste plek is dezelfde als die van de taxibalk. | changelog 1.2.12 | `eigen:check_vluchtbalk.py::test_same_first_place_as_the_taxi_bar` |
| S-VLUCHTBALK-10 | Slepen en groter maken werkt en wordt onthouden. | handleiding §4 Make it fit your screen | `eigen:check_vluchtbalk.py::test_drag_resize_and_remember` |
| S-VLUCHTBALK-11 | Klik op het pictogram: vierkantje; klik erop: weer open. | handleiding §4 Make it fit your screen | `eigen:check_vluchtbalk.py::test_minimise_and_open` |
| S-VLUCHTBALK-12 | Het kruisje sluit de balk; in de instellingen zet je hem weer aan. | handleiding §4 Make it fit your screen | `eigen:check_vluchtbalk.py::test_x_closes_and_settings_bring_it_back` |
| S-VLUCHTBALK-13 | Reset zet hem terug. | alleen uit de code | `eigen:check_vluchtbalk.py::test_reset` |
| S-VLUCHTBALK-14 | Na de landing komt na 3 seconden de taxibalk terug. | handleiding §2 stap 5-6 | `eigen:check_vluchtbalk.py::test_touchdown_brings_the_taxi_bar_after_three_seconds` |
| S-VLUCHTBALK-15 | Het vliegtuigje op de lijn loopt met de grondsnelheid door tussen twee metingen, hooguit 2 seconden, niet in pauze. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_flightbar.py::test_the_aircraft_on_the_line_moves_on_between_two_samples` `waarde:plugin/TarmacSync/main.py::AHEAD_S = 2.0` |
| S-VLUCHTBALK-16 | De balk neemt elke nieuwe positie van de vluchtlus over. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_flightbar.py::test_the_flight_bar_takes_every_live_sample` |
| S-VLUCHTBALK-17 | Een klik op het vliegtuigje van de vluchtbalk opent geen kaart. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_flightbar.py::test_a_click_on_the_aircraft_of_the_flight_bar_opens_no_map` |
| S-VLUCHTBALK-18 | De vluchtbalk loopt over de hele vlucht: het vliegtuigje is pas bij het einde als je geland bent. | besluit van de eigenaar (25-12); handleiding §4 | `eigen:check_vluchtbalk.py::test_the_aircraft_is_not_at_the_end_while_still_flying` `nu:boven het veld, nog in de lucht, staat er al 0.0 nm: de aanvliegroute telt niet mee (de reparatie zit niet in deze versie)` |
| S-VLUCHTBALK-19 | Een stuiter bij de landing wisselt de balken niet. | changelog 1.2.6 | `eigen:check_vluchtbalk.py::test_a_bounce_on_landing_does_not_switch_the_bars` |
| S-VLUCHTBALK-20 | De vluchtbalk staat bij de eerste start aan, net als de taxibalk. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_tarmacsync.py::test_both_bars_are_on_at_the_first_start` |

## Hangt af van

- SimBrief-plan (simbrief.md)
- Keuzelijsten (lijsten.md)
- Vliegvelddata van de bestemming
