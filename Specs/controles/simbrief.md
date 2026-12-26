# SimBrief-plan

Sync haalt je vluchtplan bij SimBrief op en vult baan en stand in.

Modules: `plugin/TarmacSync/main.py`

Testgroep: `checks/check_simbrief.py`

| ID | Regel | Bron | Controle |
|---|---|---|---|
| S-SIMBRIEF-01 | Met je Pilot ID wordt het nieuwste plan opgehaald (wachttijd 20 s) en bewaard. | alleen uit de code | `eigen:check_simbrief.py::test_download_is_saved_and_used` |
| S-SIMBRIEF-02 | Mislukt het, dan nog één keer na 5 seconden; daarna telt het plan op schijf. | alleen uit de code | `eigen:check_simbrief.py::test_broken_download_is_tried_once_more_then_the_disk_counts` `waarde:plugin/TarmacSync/main.py::RETRY_S = 5.0` |
| S-SIMBRIEF-03 | Een foutmelding van SimBrief staat in de instellingen. | alleen uit de code | `eigen:check_simbrief.py::test_simbrief_error_message_is_shown` |
| S-SIMBRIEF-04 | Zonder Pilot ID wordt niets opgevraagd en telt geen oud plan op schijf. | changelog 1.2.13 | `eigen:check_simbrief.py::test_without_a_pilot_id_nothing_is_asked` `eigen:check_simbrief.py::test_newest_file_in_fms_plans_counts` |
| S-SIMBRIEF-05 | Het nieuwste bestand (eigen download of Output/FMS plans) telt. | alleen uit de code | `eigen:check_simbrief.py::test_newest_file_in_fms_plans_counts` |
| S-SIMBRIEF-06 | Heb je zelf geen ID en staat TarmacPilot aan, dan wordt zijn ID gebruikt. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_tarmacsync.py::test_simbrief_id_of_tarmacpilot_only_when_tarmacpilot_is_on` |
| S-SIMBRIEF-07 | Baan en vertrekstand uit het plan staan op de balk. | changelog 1.2.12 | `eigen:check_simbrief.py::test_runway_stand_and_gates_from_the_plan` |
| S-SIMBRIEF-08 | Op de grond wordt elke 10 minuten gekeken, geparkeerd op een stand elke 2 minuten. | changelog 1.2.11 | `eigen:check_simbrief.py::test_fetched_again_on_the_ground` `waarde:plugin/TarmacSync/main.py::REFETCH_S = 600.0` `waarde:plugin/TarmacSync/main.py::REFETCH_STAND_S = 120.0` |
| S-SIMBRIEF-09 | Bij een ander vliegveld of vliegtuig wordt het plan opnieuw gelezen, niet vaker dan eens per 10 seconden. | changelog 1.2.11 | `eigen:check_simbrief.py::test_plan_read_again_on_airport_and_aircraft_load` |

## Hangt af van

- Internet en een SimBrief-account
