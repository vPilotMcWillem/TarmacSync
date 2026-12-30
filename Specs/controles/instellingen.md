# Instellingenvenster

Alle schakelaars van Sync, via Plugins > TarmacSync > Settings.

Modules: `plugin/TarmacSync/main.py` `plugin/TarmacSync/TarmacSync_lib/settings_ui.py` `plugin/TarmacSync/TarmacSync_lib/glui.py` `plugin/TarmacSync/TarmacSync_lib/icons.py` `plugin/TarmacSync/TarmacSync_lib/letters.py` `plugin/TarmacSync/TarmacSync_lib/units.py`

Testgroep: `checks/check_instellingen.py` `plugin/TarmacSync/TarmacSync_lib/tests/test_glui.py`

| ID | Regel | Bron | Controle |
|---|---|---|---|
| S-INSTELLINGEN-01 | Het venster is 560 bij 620 en opent vanuit het menu; het menu heeft alleen ‘Settings...’. | alleen uit de code | `eigen:check_instellingen.py::test_window_size_and_opening_from_the_menu` `test:plugin/TarmacSync/TarmacSync_lib/tests/test_tarmacsync.py::test_the_menu_has_only_settings` |
| S-INSTELLINGEN-02 | Taxibalk, vluchtbalk en meldingen aan of uit, en dat blijft bewaard. | handleiding §8 | `eigen:check_instellingen.py::test_switches_are_saved` |
| S-INSTELLINGEN-03 | Doorzichtigheid 10 tot 100%, tekstgrootte 50 tot 200%, per balk. | changelog 1.2.0 | `eigen:check_instellingen.py::test_sliders_go_from_low_to_high` |
| S-INSTELLINGEN-04 | Eenheden: Metric of Imperial. | handleiding §8 | `eigen:check_instellingen.py::test_units_list` |
| S-INSTELLINGEN-05 | Zonder TarmacPilot staat er ‘not installed’. | alleen uit de code | `eigen:check_instellingen.py::test_without_tarmacpilot_it_says_not_installed` |
| S-INSTELLINGEN-06 | Met TarmacPilot kun je de koppeling uitzetten. | handleiding §8 | `eigen:check_instellingen.py::test_with_tarmacpilot_the_switch_works` |
| S-INSTELLINGEN-07 | Baan en stand kies je niet hier maar op de balken. | changelog 1.2.12 | `eigen:check_instellingen.py::test_no_runway_or_stand_choice_in_the_settings` |
| S-INSTELLINGEN-08 | Fetch haalt het plan; een nieuw Pilot ID ook. | handleiding §10 | `eigen:check_instellingen.py::test_fetch_button_and_pilot_id_field` |
| S-INSTELLINGEN-09 | Close sluit het venster vanuit de vluchtlus, niet tijdens het tekenen. | alleen uit de code | `eigen:check_instellingen.py::test_close_button_closes_in_the_loop` `test:plugin/TarmacSync/TarmacSync_lib/tests/test_tarmacsync.py::test_close_never_deletes_the_window_while_it_is_drawn` |
| S-INSTELLINGEN-10 | De eerste keer zijn alle onderdelen dicht; wat je opent wordt onthouden. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_glui.py::test_the_first_time_everything_is_closed` `test:plugin/TarmacSync/TarmacSync_lib/tests/test_glui.py::test_open_sections_are_kept_for_the_next_time` |
| S-INSTELLINGEN-11 | Vliegvelden typ je alleen zonder vluchtplan. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_glui.py::test_airports_are_typed_only_without_a_flight_plan` |
| S-INSTELLINGEN-12 | Het toetsenbord is alleen van het venster als je in een veld typt. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_glui.py::test_the_keyboard_is_x_planes_until_a_field_is_active` `test:plugin/TarmacSync/TarmacSync_lib/tests/test_glui.py::test_leaving_the_field_any_way_saves_it_and_gives_the_keyboard_back` |
| S-INSTELLINGEN-13 | Escape draait het typen terug. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_glui.py::test_escape_takes_the_typing_back_also_after_it_was_saved` |
| S-INSTELLINGEN-14 | Een tekenfout geeft het toetsenbord terug en houdt de instellingen. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_glui.py::test_a_drawing_failure_gives_the_keyboard_back_logs_once_and_keeps_the_settings` |
| S-INSTELLINGEN-15 | Vier groepen: Flight, Progress bars, Route and traffic, Connections. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_glui.py::test_the_window_is_x_planes_own_and_shows_every_section` |
| S-INSTELLINGEN-16 | Onderaan staan klein de versie, het copyright en de licentie. | changelog 1.2.16 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_glui.py::test_the_footer_is_small_and_at_the_bottom_of_the_window` |
| S-INSTELLINGEN-17 | Het venster toont het ene webadres voor OBS en tablet. | handleiding §8 Connections, OBS | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_lineup.py::test_the_settings_show_that_one_address` |
| S-INSTELLINGEN-18 | De knop Copy achter het webadres zet het adres op het klembord. | eigenaar 30-12-2026 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_glui.py::test_copy_puts_the_web_address_on_the_clipboard` |

## Hangt af van

- Instellingenbestand in Output/preferences
