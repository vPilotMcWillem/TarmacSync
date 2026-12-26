# Installatie en updates

Waar Sync staat, hoe hij start, stopt en bijgewerkt wordt.

Modules: `plugin/PI_TarmacSync.py` `plugin/TarmacSync/main.py`

Testgroep: `checks/check_installatie.py`

| ID | Regel | Bron | Controle |
|---|---|---|---|
| S-INSTALLATIE-01 | Het laadbestand vindt de map TarmacSync ernaast of in Resources/plugins. | alleen uit de code | `eigen:check_installatie.py::test_loader_finds_the_folder` |
| S-INSTALLATIE-02 | Uitzetten sluit alle vensters en de webserver. | alleen uit de code | `eigen:check_installatie.py::test_disable_closes_windows_and_web_server` |
| S-INSTALLATIE-03 | Deze versie is 1.2.16. | changelog 1.2.16 | `waarde:plugin/TarmacSync/main.py::VERSION = "1.2.16"` `tekst:plugin/TarmacSync/skunkcrafts_updater.cfg ~ /version\|1\.2\.16/` `vast` |
| S-INSTALLATIE-04 | SkunkCrafts werkt bij vanaf de map depot-tarmacsync op GitHub. *(alleen op tekst)* | handleiding INSTALL, Updates | `tekst:plugin/TarmacSync/skunkcrafts_updater.cfg ~ /module\\|https:\/\/raw\.githubusercontent\.com\/vPilotMcWillem\/TarmacSync\/main\/depot-tarmacsync/` `vast` |
| S-INSTALLATIE-05 | Testbestanden en tijdelijke Python-bestanden worden niet bijgewerkt. *(alleen op tekst)* | alleen uit de code | `tekst:plugin/TarmacSync/skunkcrafts_updater_ignorelist.txt ~ /__pycache__/` `tekst:plugin/TarmacSync/skunkcrafts_updater_ignorelist.txt ~ /TarmacSync_lib\/tests/` `vast` |

## Hangt af van

- X-Plane 12 met XPPython3
- SkunkCrafts Updater (niet verplicht)
