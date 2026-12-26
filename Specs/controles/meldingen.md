# Gesproken meldingen

Sync zegt route klaar, holding point en aankomst, elk één keer per vlucht.

Modules: `plugin/TarmacSync/TarmacSync_lib/callouts.py`

Testgroep: `checks/check_meldingen.py` `plugin/TarmacSync/TarmacSync_lib/tests/test_callouts.py`

| ID | Regel | Bron | Controle |
|---|---|---|---|
| S-MELDINGEN-01 | ‘Taxi route ready, runway ..’ klinkt één keer. | handleiding §8 What you hear | `eigen:check_meldingen.py::test_route_ready_once` |
| S-MELDINGEN-02 | ‘Holding point .. ahead’ klinkt binnen 80 m voor het einde. | handleiding §8 What you hear | `eigen:check_meldingen.py::test_holding_point_ahead` `waarde:plugin/TarmacSync/TarmacSync_lib/callouts.py::HOLD_CALL_M = 80.0` |
| S-MELDINGEN-03 | Aankomstbaan en stand klinken in de lucht binnen 80 NM van de bestemming. | handleiding §8 What you hear | `eigen:check_meldingen.py::test_arrival_is_told_within_80_miles` `waarde:plugin/TarmacSync/TarmacSync_lib/callouts.py::ARRIVAL_CALL_NM = 80.0` |
| S-MELDINGEN-04 | Uitzetten met ‘Spoken call-outs’. | handleiding §8 What you hear | `eigen:check_meldingen.py::test_switched_off_is_silent` |
| S-MELDINGEN-05 | Is TarmacPilot er, dan zwijgt Sync. | handleiding §8 What you hear | `eigen:check_meldingen.py::test_silent_with_tarmacpilot` `test:plugin/TarmacSync/TarmacSync_lib/tests/test_callouts.py::test_said_in_the_flight_loop_and_silent_beside_tarmacpilot` |
| S-MELDINGEN-06 | Ook na herladen van de plugins niet twee keer. | handleiding §8 What you hear | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_callouts.py::test_once_per_flight_also_after_a_reload` |
| S-MELDINGEN-07 | Namen worden in het luchtvaartalfabet gezegd. | handleiding §8 What you hear | `eigen:check_meldingen.py::test_names_are_spelled` |
| S-MELDINGEN-08 | Op Windows een eigen Engelse stem; op Mac en Linux de stem van X-Plane. | alleen uit de code | `eigen:check_meldingen.py::test_own_english_voice_on_windows_and_x_plane_speech_elsewhere` |

## Hangt af van

- Eigen route
- Windows-spraak of X-Plane-spraak
