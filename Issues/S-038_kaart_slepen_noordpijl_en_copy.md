# S-038 Kaart groter en kleiner slepen, noordpijl, en het http-adres kopiëren

- **Segment:** Kaart en Instellingen
- **Status:** getest en gecontroleerd, staat in X-Plane (30-12-2026); nog niet in X-Plane gezien door de eigenaar
- **Gemeld door:** de eigenaar, 30-12-2026
- **Gevraagd:** de kaart traploos kunnen slepen met de gele streepjes rechtsonder, net als de balk; een noordpijl met 360 op de kaart; het http-adres in de instellingen kunnen kopiëren.
- **Gedaan:** `airmap.py`, `main.py`, `glui.py`, `settings_ui.py`; spec Kaart E11 en E12, spec Instellingen E10; handleiding en changelog.
- **Blijft gelijk:** de balk zelf, en de kaart zolang niemand eraan sleept.
- **Niet getest:** Copy op een echte Mac of Linux.
- **Gemeten buiten X-Plane (kaart van EHAM, zonder de tijd van OpenGL zelf):** kaart tekenen 0,25 ms per beeld, was 0,20 ms; balk 0,05 ms; vluchtlus 0,05 ms.
- **Gezien bij de controle, bestond al:** 24 tests falen (test_night 20, test_glui 2, test_ownmarks 2), en de proefopstelling in `Specs/checks` mist `voice.tick`.
- **Bijgewerkt 30-12, na de melding van de eigenaar dat de noordpijl statisch was:** de pijl met 360 heeft nu dezelfde maat als de namen en standnummers en groeit mee bij inzoomen.
- **Bijgewerkt 30-12, na het zien in X-Plane (eigenaar: de noordpijl is goed, maar de 360 moet voor de pijl en de letters zoomen niet mee):** 360 staat voor de pijlpunt; bij slepen groeien en krimpen de letters mee met de kaart, zonder ondergrens. Getest, gecontroleerd, staat in X-Plane; nog niet gezien.
- **Bijgewerkt 30-12 (eigenaar: "waarom zoomt de map niet met de bar mee en andersom"):** kaart en balk zijn altijd even breed en schalen samen, welke je ook sleept. Staat in X-Plane, nog niet gezien.
