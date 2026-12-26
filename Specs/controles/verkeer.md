# Online en echt verkeer

Verkeer op de grond bepaalt mee welke weg Sync kiest.

Modules: `plugin/TarmacSync/TarmacSync_lib/traffic.py` `plugin/TarmacSync/TarmacSync_lib/route/ivao.py` `plugin/TarmacSync/TarmacSync_lib/route/livemap.py` `plugin/TarmacSync/TarmacSync_lib/route/localtraffic.py` `plugin/TarmacSync/TarmacSync_lib/route/ltapi.py` `plugin/TarmacSync/TarmacSync_lib/route/netcache.py` `plugin/TarmacSync/TarmacSync_lib/route/opensky.py` `plugin/TarmacSync/TarmacSync_lib/route/presence.py` `plugin/TarmacSync/TarmacSync_lib/route/trafficsource.py` `plugin/TarmacSync/TarmacSync_lib/route/vatsim.py`

Testgroep: `checks/check_verkeer.py` `plugin/TarmacSync/TarmacSync_lib/tests/test_traffic.py`

| ID | Regel | Bron | Controle |
|---|---|---|---|
| S-VERKEER-01 | ‘Real traffic’ staat standaard aan; uitzetten verbergt de pilot-nummers. | changelog 1.2.12 | `eigen:check_verkeer.py::test_switch_and_ids_in_the_settings_window` `test:plugin/TarmacSync/TarmacSync_lib/tests/test_traffic.py::test_on_by_default_and_ids_are_digits_only` |
| S-VERKEER-02 | Een pilot-nummer bestaat alleen uit cijfers. | alleen uit de code | `eigen:check_verkeer.py::test_only_digits_in_a_pilot_id` |
| S-VERKEER-03 | Uit: alleen vliegvelddata, er wordt niets opgevraagd. | handleiding §8 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_traffic.py::test_switched_off_only_the_airport_data_and_nothing_is_asked` |
| S-VERKEER-04 | Eerst het netwerk waarop je vliegt (VATSIM vóór IVAO). | handleiding §7 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_traffic.py::test_the_network_you_fly_on_goes_first` |
| S-VERKEER-05 | Met xPilot verbonden is VATSIM genoeg, zonder nummer. | handleiding §7 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_traffic.py::test_xpilot_connected_is_vatsim_without_an_id` |
| S-VERKEER-06 | Anders het echte verkeer van nu; lukt dat niet, dan LiveTraffic. | handleiding §7 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_traffic.py::test_without_the_live_map_livetraffic_is_used` `test:plugin/TarmacSync/TarmacSync_lib/tests/test_traffic.py::test_the_real_traffic_of_now_changes_the_route_while_standing` |
| S-VERKEER-07 | Zonder verkeer beslist de vliegvelddata. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_traffic.py::test_without_traffic_the_airport_data_decides` |
| S-VERKEER-08 | Verkeer verandert de route alleen als je stilstaat (onder 1 kt). | handleiding §7 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_traffic.py::test_traffic_never_replaces_the_route_while_rolling` `waarde:plugin/TarmacSync/TarmacSync_lib/ownroute.py::STILL_KT = 1.0` |
| S-VERKEER-09 | Je eigen keuze van taxibaan of holding point gaat voor. | handleiding §7 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_traffic.py::test_the_pilots_own_way_is_never_overruled_by_traffic` `test:plugin/TarmacSync/TarmacSync_lib/tests/test_traffic.py::test_a_taxiway_chosen_by_hand_stays` |
| S-VERKEER-10 | Leidt TarmacPilot, dan vraagt Sync zelf geen verkeer op. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_traffic.py::test_tarmacpilot_leading_means_no_traffic_of_our_own` |
| S-VERKEER-11 | Aanvragen gaan met een neutrale naam en alleen de plaats. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_traffic.py::test_requests_carry_a_neutral_name_and_only_the_place` |

## Hangt af van

- Internet
- LiveTraffic of xPilot (niet verplicht)
- Eigen route (liveroute.md)
