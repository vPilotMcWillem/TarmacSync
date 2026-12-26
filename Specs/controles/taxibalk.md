# Taxibalk

De balk in X-Plane voor het taxiën: route, afstand, tijden en keuzes.

Modules: `plugin/TarmacSync/main.py` `plugin/TarmacSync/TarmacSync_lib/barcanvas.py` `plugin/TarmacSync/TarmacSync_lib/letters.py` `plugin/TarmacSync/TarmacSync_lib/units.py`

Testgroep: `checks/check_taxibalk.py` `plugin/TarmacSync/TarmacSync_lib/tests/test_tarmacsync.py` `plugin/TarmacSync/TarmacSync_lib/tests/test_pick_opacity.py`

| ID | Regel | Bron | Controle |
|---|---|---|---|
| S-TAXIBALK-01 | Bij vertrek staat er TAXI OUT met het vliegveld, LIVE, de gereden en de nog te rijden afstand, de snelheid in kt, de stand, de baan, de taxibanen en de tijden CHRONO, TO GO en ARRIVAL. | handleiding plugin-README, Reading the bar | `eigen:check_taxibalk.py::test_row_texts_on_departure` |
| S-TAXIBALK-02 | Na de landing staat er TAXI IN, met de landingsbaan links en de aankomststand rechts. | handleiding §2 stap 6 | `eigen:check_taxibalk.py::test_head_on_arrival` |
| S-TAXIBALK-03 | De eenheden zijn metrisch (m, km) of imperiaal (ft, mi, NM), naar de instelling. | handleiding §8 Units; changelog 1.2.12 | `eigen:check_taxibalk.py::test_units_metric_and_imperial` |
| S-TAXIBALK-04 | Gereden afstand en snelheid lopen mee tijdens het rijden. | alleen uit de code | `eigen:check_taxibalk.py::test_speed_and_taxied_grow_while_rolling` |
| S-TAXIBALK-05 | Is de baan niet bekend, dan staat er ‘Choose a runway’ en opent die regel de lijst met banen. | handleiding §10 | `eigen:check_taxibalk.py::test_waiting_line_without_runway` |
| S-TAXIBALK-06 | Bij het holding point staat er ‘At the holding point of RWY ..’. | alleen uit de code | `eigen:check_taxibalk.py::test_waiting_line_at_holding_point` |
| S-TAXIBALK-07 | Zonder vluchtplan of zonder vliegveld staat er een regel die zegt wat ontbreekt; de balk blijft staan. | changelog 1.2.12 | `eigen:check_taxibalk.py::test_waiting_line_without_any_plan` `eigen:check_taxibalk.py::test_waiting_line_away_from_airport` |
| S-TAXIBALK-08 | Sta je op een andere stand dan in SimBrief, dan waarschuwt de balk. | handleiding §4 Are you on the right stand | `eigen:check_taxibalk.py::test_wrong_stand_warning_on_the_bar` |
| S-TAXIBALK-09 | Klik op het blauwe bord van de baan: de lijst gaat open; een keuze wordt bewaard en de lijst sluit. | handleiding §6 | `eigen:check_taxibalk.py::test_runway_list_opens_chooses_and_closes` |
| S-TAXIBALK-10 | Klik op het bord van de stand: een raster met stands gaat open; na de keuze sluit het. | handleiding §6 | `eigen:check_taxibalk.py::test_stand_list_opens_chooses_and_closes` |
| S-TAXIBALK-11 | Klik op het laatste vakje: de andere holding points van de baan; na de keuze sluit de lijst. | handleiding §6; changelog 1.2.12 | `eigen:check_taxibalk.py::test_holding_point_list_opens_chooses_and_closes` |
| S-TAXIBALK-12 | Klik op een taxibaan waar je nog anders kunt: de andere wegen; na de keuze sluit de lijst. | handleiding §6 | `eigen:check_taxibalk.py::test_taxiway_list_opens_chooses_and_closes` |
| S-TAXIBALK-13 | Een tweede klik op hetzelfde bord sluit de lijst. | alleen uit de code | `eigen:check_taxibalk.py::test_second_click_closes_the_list` |
| S-TAXIBALK-14 | Een klik elders op de balk sluit de lijst. | alleen uit de code | `eigen:check_taxibalk.py::test_click_elsewhere_on_the_bar_closes_the_list` |
| S-TAXIBALK-15 | De lijst blijft open als de muis weggaat. | alleen uit de code | `eigen:check_taxibalk.py::test_list_stays_open_when_the_mouse_leaves` |
| S-TAXIBALK-16 | Kleiner maken van de balk sluit de lijst. | alleen uit de code | `eigen:check_taxibalk.py::test_minimising_the_bar_closes_the_list` |
| S-TAXIBALK-17 | De lijsten zijn even doorzichtig als de balk. | besluit van de eigenaar (26-12) | `eigen:check_taxibalk.py::test_lists_have_the_opacity_of_the_bar` `test:plugin/TarmacSync/TarmacSync_lib/tests/test_pick_opacity.py::test_both_lists_and_the_bar_have_the_same_background` |
| S-TAXIBALK-18 | De doorzichtigheid is standaard 92% en blijft tussen 10 en 100%. | alleen uit de code | `waarde:plugin/TarmacSync/main.py::BAR_OPACITY = 92` `eigen:check_taxibalk.py::test_opacity_stays_between_10_and_100` |
| S-TAXIBALK-19 | De eerste keer staat de balk in het midden bovenaan, 36 pixels van de rand, half zo breed als het scherm. | changelog 1.2.12 | `eigen:check_taxibalk.py::test_first_place_on_screen` |
| S-TAXIBALK-20 | Verslepen verplaatst de balk en de plek wordt onthouden. | handleiding §4 Make it fit your screen | `eigen:check_taxibalk.py::test_drag_moves_and_is_remembered` |
| S-TAXIBALK-21 | Trekken aan de gele strepen rechtsonder maakt de balk groter of kleiner; minstens 100 pixels breed. | handleiding §4 Make it fit your screen | `eigen:check_taxibalk.py::test_resize_at_the_bottom_right_corner` `waarde:plugin/TarmacSync/main.py::BAR_MIN_W = 100` |
| S-TAXIBALK-22 | Een klik op het pictogram maakt er een vierkantje van 60 pixels van; een klik daarop maakt hem weer open op de oude maat. | handleiding §4 Make it fit your screen | `eigen:check_taxibalk.py::test_minimise_and_open_again` `waarde:plugin/TarmacSync/main.py::BAR_TILE = 60` |
| S-TAXIBALK-23 | Het kruisje sluit de balk; aanzetten kan in de instellingen. | handleiding §4 Make it fit your screen | `eigen:check_taxibalk.py::test_close_button_and_reopen_in_settings` |
| S-TAXIBALK-24 | Aanzetten via het instellingenbestand (ook door TarmacPilot) werkt direct, zonder herstart. | changelog 1.2.5 | `eigen:check_taxibalk.py::test_switched_on_again_from_the_settings_file` |
| S-TAXIBALK-25 | Stond de balk buiten het scherm, dan komt hij op de eerste plek. | alleen uit de code | `eigen:check_taxibalk.py::test_bar_dragged_off_screen_opens_at_its_first_place` |
| S-TAXIBALK-26 | Reset zet de balk terug op zijn eerste plek en maat. | handleiding §10 | `eigen:check_taxibalk.py::test_reset_puts_the_bar_back` |
| S-TAXIBALK-27 | Op de grond zie je de taxibalk, in de lucht de vluchtbalk; de wissel telt pas na 3 seconden. | changelog 1.2.6 | `eigen:check_taxibalk.py::test_taxi_bar_on_the_ground_flight_bar_in_the_air` `waarde:plugin/TarmacSync/main.py::PythonInterface.PHASE_S = 3.0` |
| S-TAXIBALK-28 | Voorbij het holding point van de vertrekbaan neemt de vluchtbalk het over. | changelog 1.2.12 | `eigen:check_taxibalk.py::test_past_the_holding_point_the_flight_bar_takes_over` |
| S-TAXIBALK-29 | Staat de vluchtbalk uit, dan blijft de taxibalk staan. | changelog 1.2.12 | `eigen:check_taxibalk.py::test_past_the_holding_point_without_flight_bar_the_taxi_bar_stays` |
| S-TAXIBALK-30 | Vraagt TarmacPilot om klaring en komt die in zijn bestand, dan staat er een knop CLEARANCE; die geeft alleen de opdracht van TarmacPilot. Daarna staat er CLEARED. | changelog 1.2.12 | `eigen:check_taxibalk.py::test_clearance_asked_then_given` |
| S-TAXIBALK-31 | Wacht TarmacPilot zonder route en heeft Sync zelf niets te tonen, dan is er een kale balk met CLEARANCE. | alleen uit de code | `eigen:check_taxibalk.py::test_clearance_without_any_route_gives_a_bare_bar` |
| S-TAXIBALK-32 | Een bestand van TarmacPilot ouder dan 5 seconden telt niet. | alleen uit de code | `eigen:check_taxibalk.py::test_old_clearance_file_is_ignored` `waarde:plugin/TarmacSync/main.py::TAXI_FRESH_S = 5.0` |
| S-TAXIBALK-33 | Zonder TarmacPilot maakt Sync zelf de route en is er geen klaringsknop. | changelog 1.2.12 | `eigen:check_taxibalk.py::test_without_tarmacpilot_own_route_and_no_clearance` |
| S-TAXIBALK-34 | Ook met TarmacPilot erbij blijven stand en baan te kiezen: TarmacPilot stuurt nu geen route naar de balk. | besluit van de eigenaar (25-12) | `samen:check_samen_taxibalk.py::test_pilot_with_taxi_bar_on_writes_no_route_so_signs_stay_clickable` `samen:check_samen_taxibalk.py::test_pilot_with_broken_squares_still_never_locks` |
| S-TAXIBALK-35 | Stand en baan blijven te kiezen, ook als TarmacPilot een route naar de balk stuurt. | besluit van de eigenaar (25-12) | `eigen:check_taxibalk.py::test_stand_and_runway_stay_choosable_also_with_a_route_of_pilot` `nu:stuurt TarmacPilot een route met lengte, dan zijn de borden van stand en baan niet aan te klikken` |
| S-TAXIBALK-36 | Een tekenfout laat de balk nooit verdwijnen en komt één keer in het logboek. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_tarmacsync.py::test_opengl_is_left_as_it_was_and_a_failure_never_loses_the_bar` |
| S-TAXIBALK-37 | De waarschuwing voor een andere stand verdwijnt als je gaat taxiën. | handleiding §4 Are you on the right stand | `eigen:check_taxibalk.py::test_the_warning_goes_away_when_you_start_taxiing` |
| S-TAXIBALK-38 | Geen waarschuwing voor een gate die het SimBrief-script zelf koos. | changelog 1.2.11 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_tarmacsync.py::test_picked_gates_give_no_warning` |
| S-TAXIBALK-39 | Blauw is wat je nog moet, geel gestreept wat je al reed. | handleiding plugin-README, Reading the bar | `eigen:check_taxibalk.py::test_blue_is_still_to_go_and_yellow_dashes_are_taxied` |
| S-TAXIBALK-40 | Het gele bord is de taxibaan waar je nu op staat, op balk en kaart. | handleiding §2 stap 3 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_the_yellow_sign_is_the_yellow_taxiway_of_the_bar_and_moves_on` |
| S-TAXIBALK-41 | Het bord van het holding point staat aan de baankant; de grijze HOLD-tekst vervalt als dat bord hetzelfde zegt. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_tarmacsync.py::test_the_sign_of_the_holding_point_stands_at_the_runway` `test:plugin/TarmacSync/TarmacSync_lib/tests/test_tarmacsync.py::test_the_hold_text_under_the_runway_goes_when_the_last_sign_says_the_same` |
| S-TAXIBALK-42 | Zonder route opent een klik op de wachtregel de instellingen. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_traffic.py::test_a_click_on_the_line_opens_the_settings_and_on_the_aircraft_the_map` |
| S-TAXIBALK-43 | Verandert de schermgrootte tijdens het laden, dan blijft de balk op zijn plek bovenaan. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_tarmacsync.py::test_a_bar_goes_to_its_place_again_when_the_screen_changes` |
| S-TAXIBALK-44 | De balk toont geen tweede knop CLEARANCE of START: die staan in de vierkantjes van TarmacPilot. | besluit van de eigenaar (25-12); handleiding §11 | `samen:check_samen_taxibalk.py::test_no_second_clearance_button_with_the_current_pilot` |

## Hangt af van

- SimBrief-plan voor stand en baan (simbrief.md)
- Eigen route (liveroute.md)
- TarmacPilot voor CLEARANCE (samenwerking.md)
- Vliegvelddata van X-Plane (apt.dat)
