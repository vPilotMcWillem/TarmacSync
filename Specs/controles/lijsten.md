# Keuzelijsten

De lijsten die opengaan vanaf de balken: banen, stands, holding points, afritten en taxibanen.

Modules: `plugin/TarmacSync/main.py` `plugin/TarmacSync/TarmacSync_lib/choices.py` `plugin/TarmacSync/TarmacSync_lib/aptdata.py`

Testgroep: `checks/check_lijsten.py` `plugin/TarmacSync/TarmacSync_lib/tests/test_choices.py`

| ID | Regel | Bron | Controle |
|---|---|---|---|
| S-LIJSTEN-01 | Banen staan op tegenwind: de baan met de meeste tegenwind bovenaan, met ‘headwind’ of ‘tailwind’ in kt; de titel noemt de wind. | handleiding §6; changelog 1.2.12 | `eigen:check_lijsten.py::test_runways_sorted_by_headwind_and_tailwind_greyed` |
| S-LIJSTEN-02 | Een baan met rugwind is grijs, maar wel te kiezen. | changelog 1.2.12 | `eigen:check_lijsten.py::test_runways_with_tailwind_are_greyed_out` `eigen:check_lijsten.py::test_runways_sorted_by_headwind_and_tailwind_greyed` |
| S-LIJSTEN-03 | Zonder bekende wind verzint de lijst niets. | alleen uit de code | `eigen:check_lijsten.py::test_runway_list_without_wind_makes_nothing_up` |
| S-LIJSTEN-04 | Stands staan in een raster van hooguit 10 breed en 14 hoog; de rest met het muiswiel. | alleen uit de code | `eigen:check_lijsten.py::test_stand_grid_has_title_and_chosen_stand` `waarde:plugin/TarmacSync/TarmacSync_lib/choices.py::GRID_COLUMNS = 10` `waarde:plugin/TarmacSync/TarmacSync_lib/choices.py::GRID_ROWS = 14` |
| S-LIJSTEN-05 | Alleen stands die bij het vliegtuigtype passen, plus de gekozen stand. | handleiding §6 | `eigen:check_lijsten.py::test_only_stands_that_suit_the_aircraft` `eigen:check_lijsten.py::test_the_list_holds_the_suited_stands_and_the_chosen_one` |
| S-LIJSTEN-06 | Past niets, dan is de lijst toch niet leeg. | alleen uit de code | `eigen:check_lijsten.py::test_never_an_empty_list_when_nothing_suits` |
| S-LIJSTEN-07 | Een klein toestel (zoals een Cessna) gaat nooit naar een airlinegate. | changelog 1.2.12 | `eigen:check_lijsten.py::test_a_cessna_is_never_sent_to_an_airline_gate` |
| S-LIJSTEN-08 | Holding points tonen hoeveel meter baan er overblijft. | changelog 1.2.12 | `eigen:check_lijsten.py::test_holding_point_list_shows_metres_of_runway_left` |
| S-LIJSTEN-09 | Alleen holding points van deze baan en richting. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_tarmacsync.py::test_holding_points_only_those_of_this_runway_and_direction` `test:plugin/TarmacSync/TarmacSync_lib/tests/test_ownroute.py::test_the_holding_points_of_the_other_direction_never_show` |
| S-LIJSTEN-10 | Op de baan geeft de lijst alleen de afritten die nog vóór je liggen. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_ownroute.py::test_on_the_runway_the_first_box_gives_only_the_exits_ahead` |
| S-LIJSTEN-11 | Een andere taxibaan kiezen heet ‘Instead of ..’. | alleen uit de code | `eigen:check_lijsten.py::test_taxiway_list_says_instead_of` |
| S-LIJSTEN-12 | Kan het niet (vliegveld nog niet gelezen), dan staat dat er en sluit de lijst na 4 seconden. | alleen uit de code | `eigen:check_lijsten.py::test_no_airport_yet_text_disappears_after_four_seconds` `waarde:plugin/TarmacSync/main.py::PICK_TEXT_S = 4.0` |
| S-LIJSTEN-13 | Een vraag aan TarmacPilot zonder antwoord stopt na 30 seconden. | alleen uit de code | `waarde:plugin/TarmacSync/main.py::PICK_WAIT_S = 30.0` `test:plugin/TarmacSync/TarmacSync_lib/tests/test_tarmacsync.py::test_taxiway_list_closes` |
| S-LIJSTEN-14 | De lijst staat op het scherm, onder of boven de balk. | alleen uit de code | `eigen:check_lijsten.py::test_list_stays_on_screen_below_or_above_the_bar` |
| S-LIJSTEN-15 | Je kiest precies de regel waarop je klikt. | alleen uit de code | `eigen:check_lijsten.py::test_row_under_the_mouse_is_what_you_choose` |
| S-LIJSTEN-16 | Een andere vertrekstand is vanaf dan de geplande stand, niet meer die van SimBrief. | alleen uit de code | `eigen:check_lijsten.py::test_another_gate_at_the_departure_is_the_planned_one_from_then_on` |
| S-LIJSTEN-17 | De lijst van afritten toont alleen die in jouw landingsrichting. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_tarmacsync.py::test_exits_in_landing_direction_and_a_saved_choice_that_is_gone` |
| S-LIJSTEN-18 | Ook tijdens het uitrollen op de baan kun je een andere taxibaan kiezen. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_ownroute.py::test_another_taxiway_on_the_runway_counts_from_the_exit_ahead` |

## Hangt af van

- Vliegvelddata (apt.dat)
- Wind uit het weerbericht (kaart.md)
- Taxibalk en vluchtbalk
