# Testen van TarmacSync

Dit is de testversie van de tak `develop`, niet de release.

## Testversie halen
1. Open de repo op GitHub, kies linksboven **develop**, klik op **Code** en dan **Download ZIP**. Met de schijf erbij: gebruik de map zelf.
2. Sluit X-Plane en bewaar een kopie van je huidige map `TarmacSync` uit X-Plane.
3. Kopieer `plugin/PI_TarmacSync.py` en de map `plugin/TarmacSync` naar `X-Plane 12/Resources/plugins/PythonPlugins`.
   Overschrijf bestaande bestanden en gooi niets weg: je instellingen blijven dan staan.
4. Start X-Plane.

## Wat testen
- [ ] Flight bar en taxi bar in OpenGL (TODO 1).
- [ ] Instellingenvenster en keuzelijstjes: typen in een veld, plakken, schuiven (TODO 2).
- [ ] Taxi bar tijdens het taxien en na de landing, andere afrit kiezen (TODO 3, 17).
- [ ] SimBrief-script (nu versie 2.6) op SimBrief zelf.
- [ ] Kaart sinds 1.2.14: grijs asfalt, gele lijnen, banen met witte rand, route stopt voor de baan.
- [ ] Keuzelijsten even doorzichtig als hun eigen balk.
- [ ] Gesproken meldingen: route klaar, holding point nadert, aankomst; stil als TarmacPilot er is; schakelaar Progress bars > Taxi bar > Spoken call-outs.

## Uitslag
Schrijf erbij: goed of niet goed, vliegveld, vliegtuig en tijd. Niet goed? Zeg het tegen Claude, dan wordt het een issue in `Issues`.
