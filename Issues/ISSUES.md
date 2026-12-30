# Issues TarmacSync

Alles wat niet aan de spec voldoet of nog beslist moet worden, staat hier. Eén bestand per issue.

**Een issue is een melding, geen toestemming.** Er verandert pas iets na akkoord van de eigenaar op het plan.

**Status:** TO DO = nog niet begonnen of wacht op een besluit; IN PROGRESS = in aanbouw of niet door de controle; NEEDS TEST = gebouwd, de eigenaar moet het nog zien; APPROVED = goedgekeurd door de eigenaar.

| Status | Betekent |
|---|---|
| nieuw | Gemeld, nog niet uitgezocht |
| plan klaar | Oorzaak aangetoond, plan wacht op akkoord |
| akkoord | De eigenaar heeft ja gezegd, wordt gemaakt |
| opgelost | Voldoet aan de spec en is getest |

## Overzicht

| Issue | Segment | Kort | Status |
|---|---|---|---|
| [S-001](S-001_vluchtbalk_te_vroeg_aan_het_einde.md) | Vluchtbalk | Vliegtuigje staat vóór de STAR al aan het einde | NEEDS TEST: reparatie ligt klaar, niet geinstalleerd; wacht op ja |
| [S-002](S-002_taxibalk_stand_en_baan_op_slot.md) | Taxibalk | Stand en baan op slot als TarmacPilot een route naar de balk stuurt | TO DO: plan klaar |
| [S-004](S-004_kiezen_in_bijzondere_gevallen.md) | Andere route kiezen | Kiezen in drie bijzondere gevallen is nog niet beslist | TO DO: plan klaar |
| [S-005](S-005_webpagina_volgt_balk_niet.md) | Tablet en OBS | De webpagina volgt de balken in X-Plane niet helemaal | TO DO: plan klaar |
| [S-006](S-006_kaart_elk_vliegveld_gelijk.md) | Kaart | Niets test dat de kaart op elk vliegveld hetzelfde is | TO DO: nieuw |
| [S-020](S-020_testen_in_xplane.md) | nog bepalen | Instellingen, taxien, andere afrit, meldingen, lijsten | TO DO: nieuw |
| [S-021](S-021_kruisje_zet_balk_blijvend_uit.md) | Taxibalk | Voorstel: alleen voor nu sluiten | NEEDS TEST: getest en gecontroleerd, staat in X-Plane; kruisje sluit alleen, kaart verborgen bij elke start |
| [S-022](S-022_lijn_stopt_voor_de_stand.md) | Taxibalk | 105 tot 303 m te kort op 7 velden | TO DO: nieuw |
| [S-023](S-023_nakijken_op_de_mac.md) | nog bepalen | Versie, routeplanner, snelheid, rand om het logo | TO DO: nieuw |
| [S-024](S-024_volgende_release.md) | nog bepalen | Werk van 26-12 staat op develop, niet uitgebracht | TO DO: nieuw |
| [S-026](S-026_product_wijkt_af_van_spec.md) | Meerdere | Afwijkingen gevonden bij het nalopen van de code | TO DO: nieuw |
| [S-027](S-027_simbrief_id_een_keer.md) | Instellingen | SimBrief-ID een keer invullen voor alle producten | NEEDS TEST: gebouwd en getest, nog niet uitgebracht |
| [S-028](S-028_holding_points_en_xrwy.md) | Taxibalk en kaart | Holding point direct voor een baan geel, gekruiste baan als xRWY | IN PROGRESS: uiterlijk van de taxibalk met xRWY goedgekeurd door de eigenaar 28-12; controle op andere vliegvelden niet geslaagd; herstel wacht op ja |
| [S-029](S-029_ander_holding_point_balk_begint_opnieuw.md) | Taxibalk | Ander holding point tijdens het taxien: de balk begint opnieuw | NEEDS TEST: in X-Plane op de test-Mac; B24 naar 36L klopt in de proef; controle niet geslaagd in 3 van 50 ritten; eigenaar moet het nog zien |
| [S-030](S-030_balk_toont_v4_pilot_rijdt_v3.md) | Taxibalk | De balk toont V4, TarmacPilot rijdt naar V3 | TO DO: Claude zoekt de oorzaak |
| [S-031](S-031_keuzes_van_vorige_vlucht.md) | Andere route kiezen | Keuzes van de vorige vlucht komen terug bij hetzelfde SimBrief-plan | NEEDS TEST: getest en gecontroleerd, staat in X-Plane; nog niet in X-Plane gezien |
| [S-032](S-032_baan_te_groot_in_de_balk.md) | Taxibalk | De gekruiste baan is te groot getekend | NEEDS TEST: getest en gecontroleerd, staat in X-Plane; nog niet in X-Plane gezien |
| [S-033](S-033_lijsten_midden_binnen_balk.md) | Andere route kiezen | Lijsten van stand en baan vanuit het midden, binnen de breedte van de balk | NEEDS TEST: getest en gecontroleerd, staat in X-Plane; nog niet in X-Plane gezien |
| [S-034](S-034_punt_tussen_taxibanen.md) | Taxibalk | Streepjes tussen taxibanen lijken op holding points: worden punten | NEEDS TEST: getest, staat in X-Plane; uitleg, infographic en gids zijn bijgewerkt; nog niet in X-Plane gezien |
| [S-035](S-035_alle_labels_in_de_taxibalk.md) | Taxibalk | Niet alle labels van de route staan in de taxibalk | NEEDS TEST: getest en gecontroleerd, staat in X-Plane; na herladen te zien |
| [S-036](S-036_route_begint_naast_het_toestel.md) | Route | De route begint naast het toestel na een pushback | NEEDS TEST: getest, staat in X-Plane (28-12-2026 17:42); na herladen te zien |
| [S-037](S-037_route_doorgeven.md) | Route | TarmacSync geeft zijn route door | NEEDS TEST |
| [S-038](S-038_kaart_slepen_noordpijl_en_copy.md) | Kaart en Instellingen | Kaart slepen met de gele streepjes, noordpijl met 360, http-adres kopiëren | NEEDS TEST: getest en gecontroleerd, staat in X-Plane; nog niet in X-Plane gezien |
