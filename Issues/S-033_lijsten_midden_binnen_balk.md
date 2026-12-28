# S-033 Lijsten van stand en baan: vanuit het midden, binnen de balk

- **Segment:** Andere route kiezen
- **Status:** getest en gecontroleerd, staat in X-Plane (28-12-2026); nog niet in X-Plane gezien
- **Gevraagd:** de lijsten van stand en baan staan in het midden, groeien van daaruit naar buiten en blijven binnen de breedte van hun balk.
- **Nu:** de lijst staat onder het bord waarop je klikt en blijft alleen binnen het scherm (`pick_geo` in `main.py`); hij kan dus naast de balk uitsteken.
- **Ook in deze wijziging (opdracht eigenaar, 28-12-2026):** alle vinkjes staan standaard aan; wat de gebruiker zelf uitzet blijft uit, ook na herladen en na een nieuwe start.
- **Bekend:** hangt een balk deels buiten het scherm, dan blijft de lijst op het scherm en kan hij naast de balk uitsteken.
- **Plan:** TarmacSync zelf aanpassen, alleen de plek en de breedte van deze lijsten, bij de taxibalk en de vluchtbalk. Doorzichtigheid, inhoud en kiezen blijven gelijk.
