# Vliegveldkaart

De kaart onder de taxibalk, met je route.

Modules: `plugin/TarmacSync/TarmacSync_lib/airmap.py` `plugin/TarmacSync/TarmacSync_lib/weather.py` `plugin/TarmacSync/TarmacSync_lib/letters.py` `plugin/TarmacSync/TarmacSync_lib/units.py`

Testgroep: `checks/check_kaart.py` `plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py` `plugin/TarmacSync/TarmacSync_lib/tests/test_weather.py` `plugin/TarmacSync/TarmacSync_lib/tests/test_ownmap.py`

| ID | Regel | Bron | Controle |
|---|---|---|---|
| S-KAART-01 | Klik op het vliegtuigje van de taxibalk: de kaart gaat open, even breed als de balk; nog een klik sluit hem. | handleiding §5 | `eigen:check_kaart.py::test_click_on_the_aircraft_opens_and_closes` |
| S-KAART-02 | Er is ruimte onder de balk, anders staat de kaart erboven. | alleen uit de code | `eigen:check_kaart.py::test_room_below_or_above` |
| S-KAART-03 | Zoomen met [+], [-] of het muiswiel; de stand wordt onthouden. | handleiding §5 | `eigen:check_kaart.py::test_zoom_with_buttons_and_wheel_is_remembered` |
| S-KAART-04 | De zoom gaat van 20 m tot 12000 m (halve korte zijde). | alleen uit de code | `eigen:check_kaart.py::test_zoom_stays_between_20_m_and_12000_m` |
| S-KAART-05 | Slepen verschuift de kaart; een klik zet het vliegtuig weer in het midden. | handleiding §5 | `eigen:check_kaart.py::test_drag_moves_and_click_centres_again` |
| S-KAART-06 | De kaart is even doorzichtig als de taxibalk. | alleen uit de code | `eigen:check_kaart.py::test_map_is_as_opaque_as_the_bar` |
| S-KAART-07 | Onderaan staan wind, temperatuur en QNH van het vliegveld. | handleiding §5 | `eigen:check_kaart.py::test_weather_of_the_airport_on_the_map` |
| S-KAART-08 | Een weerbericht ouder dan 2 uur wordt niet gebruikt. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_weather.py::test_older_than_two_hours_is_not_used` `waarde:plugin/TarmacSync/TarmacSync_lib/weather.py::MAX_AGE_S = 7200.0` |
| S-KAART-09 | Balk klein maken sluit de kaart; openen van de balk opent de kaart niet. | changelog 1.2.12 | `eigen:check_kaart.py::test_minimise_closes_and_reopening_the_bar_keeps_the_map_closed` `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_the_icon_opens_only_the_bar_and_the_aircraft_the_map` |
| S-KAART-10 | In de lucht is er geen kaart. | alleen uit de code | `eigen:check_kaart.py::test_no_map_in_the_air` |
| S-KAART-11 | De kaart hangt aan de balk bij slepen en sluit mee. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_the_map_hangs_on_the_bar_and_closes_with_it` |
| S-KAART-12 | Alleen de lijn van de route op de balk wordt getekend. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_only_the_line_of_the_route_on_the_bar` |
| S-KAART-13 | Alle lagen worden getekend: vliegveld, lijnen, banen, namen. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_drawing_uses_every_layer` |
| S-KAART-14 | Namen bedekken elkaar en het vliegtuig niet. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_names_never_cover_each_other_or_the_aircraft` |
| S-KAART-15 | Alleen namen van de route, de zijwegen en de baan. | changelog 1.2.9 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_names_only_of_the_route_its_side_roads_and_its_runway` |
| S-KAART-16 | Alleen echte vliegvelddata, niets verzonnen. | alleen uit de code | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_only_real_airport_data` |
| S-KAART-17 | De kaart draait mee met je neus. | handleiding §5 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_the_map_turns_with_the_nose_and_follows_the_mouse` |
| S-KAART-18 | De letters op de kaart groeien mee met de balk, de tekstgrootte en inzoomen. | changelog 1.2.10 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_the_letters_grow_with_the_bar_its_text_setting_and_zooming_in` |
| S-KAART-19 | Het vliegtuigje op de kaart is dat van de balk. | changelog 1.2.10 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_the_aircraft_on_the_map_is_the_one_of_the_bar` |
| S-KAART-20 | Standnummers alleen van de terminal waar je bent. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_only_the_stands_of_the_terminal_the_aircraft_is_at` |
| S-KAART-21 | Holding points van je baan hebben twee rode streepjes met hun naam. | handleiding §5 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_the_name_of_a_holding_point_stands_at_its_stripes_near_the_runway` |
| S-KAART-22 | De baan is een blauw bord met gele letters en blijft in beeld. | changelog 1.2.12 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_the_runway_sign_stays_on_the_map_and_is_yellow_on_blue` |
| S-KAART-23 | Heeft een scenery geen gele lijnen, dan komen die van het X-Plane-vliegveld. | changelog 1.2.14 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_ownmap.py::test_the_lines_of_x_plane_are_on_the_map_of_an_add_on` |
| S-KAART-24 | Een baan heeft zijn echte breedte en verdwijnt nooit bij uitzoomen. | changelog 1.2.14 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_ownmap.py::test_a_runway_has_its_own_width_and_never_disappears` |
| S-KAART-25 | Slepen aan de gele streepjes rechtsonder maakt de kaart traploos groter en kleiner; de maat wordt onthouden. | eigenaar 30-12-2026 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_the_yellow_stripes_resize_the_map_and_the_size_is_kept` |
| S-KAART-26 | De noordpijl met 360 staat op de rand van de kaart aan de kant van het noorden, wijst ernaar en draait mee; de graden onderaan tellen vanaf de pijl. | eigenaar 30-12-2026 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_360_stands_on_the_edge_at_the_north_and_turns_with_the_map` |
| S-KAART-27 | Bij slepen aan de gele streepjes groeien en krimpen de letters op de kaart mee. | eigenaar 30-12-2026 | `test:plugin/TarmacSync/TarmacSync_lib/tests/test_airmap.py::test_the_letters_grow_with_dragging_as_on_the_bar` |

## Hangt af van

- Taxibalk
- Vliegvelddata (apt.dat en add-onscenery)
- Weerbericht van X-Plane
