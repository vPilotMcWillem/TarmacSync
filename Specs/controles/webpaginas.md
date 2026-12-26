# Webpagina’s voor OBS, tablet en AviTab

Sync zet de balken en de kaart op een webpagina op deze computer.

Modules: `plugin/TarmacSync/main.py` `plugin/TarmacSync/TarmacSync_lib/webmap.py` `plugin/TarmacSync/TarmacSync_web/bar.html` `plugin/TarmacSync/TarmacSync_web/route.html` `plugin/TarmacSync/TarmacSync_web/flight.html` `plugin/TarmacSync/TarmacSync_web/index.html` `plugin/TarmacSync/TarmacSync_web/common.js` `plugin/TarmacSync/TarmacSync_web/barmap.js`

Testgroep: `checks/check_webpaginas.py` `plugin/TarmacSync/TarmacSync_lib/tests/test_webmap.py` `checks/check_web_gedrag.py`

| ID | Regel | Bron | Controle |
|---|---|---|---|
| S-WEB-01 | Pagina’s: /bar, /taxi (ook /route), /flight en de startpagina; zonder opslag in de browser. | handleiding §9; changelog 1.2.12 | `eigen:check_webpaginas.py::test_pages` |
| S-WEB-02 | Standaard op poort 8737 en alleen voor deze computer. | handleiding §9 On another device | `eigen:check_webpaginas.py::test_only_this_computer_unless_set` `waarde:plugin/TarmacSync/main.py::PORT = 8737` `waarde:plugin/TarmacSync/main.py::HOST = "127.0.0.1"` |
| S-WEB-03 | /state.json geeft plan, positie, route en welke balk getoond wordt. | alleen uit de code | `eigen:check_webpaginas.py::test_state_has_the_plan_and_the_route` |
| S-WEB-04 | Een route ouder dan 5 seconden wordt niet gegeven. | alleen uit de code | `eigen:check_webpaginas.py::test_old_route_is_not_given` |
| S-WEB-05 | /stand.json geeft een passende stand voor het SimBrief-script. | changelog 1.2.11 | `eigen:check_webpaginas.py::test_stand_for_the_simbrief_script` |
| S-WEB-06 | Alleen de webbestanden zijn op te vragen. | alleen uit de code | `eigen:check_webpaginas.py::test_only_the_web_files` |
| S-WEB-07 | De kaart wordt alleen gemaakt zolang een pagina erom vraagt (5 s). | alleen uit de code | `eigen:check_webpaginas.py::test_map_only_while_asked` `test:plugin/TarmacSync/TarmacSync_lib/tests/test_webmap.py::test_no_work_without_a_request` `waarde:plugin/TarmacSync/TarmacSync_lib/webmap.py::WANTED_S = 5.0` |
| S-WEB-08 | De kaart werkt ook zonder balk of kaart in X-Plane. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_webmap.py::test_the_map_comes_without_a_window_in_x_plane` |
| S-WEB-09 | In de lucht of zonder vliegveld is er geen kaart. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_webmap.py::test_without_an_airport_or_in_the_air_there_is_no_map` |
| S-WEB-10 | Een fout in de kaart laat de balken staan. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_webmap.py::test_a_fault_in_the_map_leaves_the_bar` |
| S-WEB-11 | /bar toont de vluchtbalk als X-Plane die toont, anders de taxibalk. | handleiding §9; changelog 1.2.12 | `eigen:check_web_gedrag.py::test_bar_page_shows_the_flight_bar_when_x_plane_does` |
| S-WEB-12 | /bar staat standaard bovenaan, 100 pixels van de rand; in OBS zonder kaart en logo, met ?map=1 met kaart. | changelog 1.2.12 | `eigen:check_web_gedrag.py::test_bar_page_stands_at_the_top_100_pixels_down` `eigen:check_web_gedrag.py::test_in_obs_the_page_has_no_logo_and_asks_no_map` |
| S-WEB-13 | De pagina’s verversen elke seconde. | alleen uit de code | `eigen:check_web_gedrag.py::test_pages_ask_again_every_second` |
| S-WEB-14 | Gegevens ouder dan 3 seconden tellen als verouderd. | alleen uit de code | `eigen:check_web_gedrag.py::test_values_older_than_three_seconds_are_not_shown` |
| S-WEB-15 | De webpagina toont de taxibalk als er een route is. | alleen uit de code | `eigen:check_web_gedrag.py::test_taxi_bar_page_only_with_a_route` `beslissen:Moet de webpagina zonder route ook de wachtregel en de knop CLEARANCE tonen, net als in X-Plane?` |
| S-WEB-16 | De taxibalk op de webpagina is 170 pixels hoog (aanpasbaar met ?h). | alleen uit de code | `eigen:check_web_gedrag.py::test_taxi_bar_page_is_92_percent_and_170_pixels_high` |
| S-WEB-17 | De vluchtbalk op de webpagina verschijnt alleen met een vluchtplan. | alleen uit de code | `eigen:check_web_gedrag.py::test_flight_bar_page_only_with_a_flight_plan` |
| S-WEB-18 | De kaart op de webpagina zoomt met [+] en [-]. | changelog 1.2.12 | `eigen:check_web_gedrag.py::test_plus_and_minus_zoom_the_map_on_the_page` |
| S-WEB-19 | Eén adres (/bar) wisselt vanzelf tussen taxibalk en vluchtbalk; /taxi en /flight blijven werken. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_lineup.py::test_one_address_for_both_bars` |
| S-WEB-20 | De taxibalk op de webpagina is vast 92% dekkend. | alleen uit de code | `eigen:check_web_gedrag.py::test_taxi_bar_page_is_92_percent_and_170_pixels_high` `beslissen:Moet de balk op de webpagina de doorzichtigheid uit de instellingen volgen?` |
| S-WEB-21 | De vluchtbalk op de webpagina toont de gates uit SimBrief, niet de gekozen stand. | alleen uit de code | `eigen:check_web_gedrag.py::test_flight_bar_page_only_with_a_flight_plan` `beslissen:Moet de vluchtbalk op de webpagina de gekozen aankomststand tonen, net als in X-Plane?` |

## Hangt af van

- Vrije poort 8737
- OBS, tablet of AviTab met browser
