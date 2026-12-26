# SimBrief-knop in de browser

Het script dat op dispatch.simbrief.com een echt vluchtnummer met gate invult.

Modules: `TarmacSync.user.js`

Testgroep: `checks/check_simbriefscript.py` `checks/check_simbriefscript_gedrag.py`

| ID | Regel | Bron | Controle |
|---|---|---|---|
| S-SCRIPT-01 | Het script (versie 2.6) werkt alleen op dispatch.simbrief.com. *(alleen op tekst)* | handleiding README | `tekst:TarmacSync.user.js ~ /@version +2\.6/` `tekst:TarmacSync.user.js ~ /@match +https:\/\/dispatch\.simbrief\.com\/\*/` `vast` |
| S-SCRIPT-02 | Op SimBrief komen de knoppen ‘Real Flights’ en ‘Debug’, de Mode-knop, een veld voor de maatschappij en ‘Load key’. | handleiding §2-§3 | `eigen:check_simbriefscript_gedrag.py::test_toolbar_has_real_flights_debug_mode_airline_and_load_key` |
| S-SCRIPT-03 | Vluchtgegevens komen van AirLabs; standaard de echte vluchten (‘schedules’). | handleiding §1, §3 | `eigen:check_simbriefscript_gedrag.py::test_one_click_fills_flight_airline_gates_terminal_baggage_and_status` |
| S-SCRIPT-04 | Eerst de echte vlucht, dan de omgekeerde richting, dan een eigen nummer. | handleiding README | `eigen:check_simbriefscript.py::test_order_real_flight_then_reverse_then_own_number` |
| S-SCRIPT-05 | Niets in deze richting: dan de omgekeerde richting met het nummer plus 1. | handleiding README | `eigen:check_simbriefscript.py::test_reverse_direction_gets_one_more` |
| S-SCRIPT-06 | Niets gevonden: dan een eigen nummer uit jaar, dag en maandletter. | handleiding README | `eigen:check_simbriefscript.py::test_own_number_from_year_day_and_month` |
| S-SCRIPT-07 | Bij meer vluchten kies je zelf of ‘Choose automatically’. | handleiding §3 | `eigen:check_simbriefscript.py::test_more_flights_you_choose_or_the_nearest_time` |
| S-SCRIPT-08 | Een vluchtcode wordt gesplitst in maatschappij en nummer. | alleen uit de code | `eigen:check_simbriefscript.py::test_flight_code_is_split_in_airline_and_number` |
| S-SCRIPT-09 | Uit een sleutelbestand wordt alleen de sleutel genomen. | alleen uit de code | `eigen:check_simbriefscript.py::test_key_is_taken_out_of_a_file_line` |
| S-SCRIPT-10 | Ontbreekt de aankomstgate, dan vraagt het TarmacSync in X-Plane (poort 8737), anders OpenStreetMap. | changelog script 2.4 | `eigen:check_simbriefscript_gedrag.py::test_no_gate_asks_tarmacsync_in_x_plane_first_and_marks_it` `eigen:check_simbriefscript_gedrag.py::test_without_x_plane_the_gate_comes_from_openstreetmap` |
| S-SCRIPT-11 | Zelf gekozen gates worden gemerkt (PICKED_GATES), de aankomststand staat in ARRIVAL_STAND. | changelog script 2.4 | `eigen:check_simbriefscript_gedrag.py::test_no_gate_asks_tarmacsync_in_x_plane_first_and_marks_it` |
| S-SCRIPT-12 | Je sleutel gaat alleen naar AirLabs en staat niet in het debugbestand. | handleiding README | `eigen:check_simbriefscript_gedrag.py::test_the_key_stays_in_this_browser_and_is_not_in_the_debug_file` |
| S-SCRIPT-13 | Alleen de installatiepagina van TarmacSync mag een sleutel aan het script geven. | alleen uit de code | `eigen:check_simbriefscript_gedrag.py::test_only_the_install_page_can_give_the_key` |
| S-SCRIPT-14 | De knoppen van het oude RFD-script worden verborgen, met een uitleg. | changelog script 2.4 | `eigen:check_simbriefscript_gedrag.py::test_old_rfd_buttons_are_hidden_with_a_message` |
| S-SCRIPT-15 | De Debug-knop bewaart een debug.txt. | handleiding §10 | `eigen:check_simbriefscript_gedrag.py::test_the_key_stays_in_this_browser_and_is_not_in_the_debug_file` |
| S-SCRIPT-16 | Eén klik vult vluchtnummer, maatschappij, gates, terminal, bagageband en status in. | handleiding §3 | `eigen:check_simbriefscript_gedrag.py::test_one_click_fills_flight_airline_gates_terminal_baggage_and_status` |
| S-SCRIPT-17 | De Mode-knop wisselt tussen Schedules (echte vluchten) en Routes (vaste weekdagen). | handleiding §3 Planning further ahead | `eigen:check_simbriefscript_gedrag.py::test_mode_switches_between_schedules_and_routes` |
| S-SCRIPT-18 | Cancel in de vluchtenlijst vult niets in. | handleiding §3 Choose your flight | `eigen:check_simbriefscript_gedrag.py::test_cancel_in_the_flight_list_fills_in_nothing` |
| S-SCRIPT-19 | Met een maatschappij ingevuld zie je die; vliegt ze de route niet, dan zie je de andere. | handleiding §3 Choose your flight | `eigen:check_simbriefscript_gedrag.py::test_airline_field_keeps_that_airline_and_shows_others_when_it_does_not_fly` |
| S-SCRIPT-20 | Een gate die je zelf typte blijft staan en wordt de aankomststand. | handleiding §3 Your arrival stand | `eigen:check_simbriefscript_gedrag.py::test_a_typed_gate_is_kept_and_is_the_arrival_stand` |

## Hangt af van

- Tampermonkey of vergelijkbaar
- Eigen AirLabs-sleutel
- Sync in X-Plane voor de stand (webpaginas.md)
