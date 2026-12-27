# Tablet en OBS

**Bedoeling:** je ziet de balken ook op een tablet of in je uitzending.

Onderdelen: webpaginas

Uiterlijk (kleuren, lijnen, letters): volgens `TarmacXP/brand/BRAND.md`.

Tekenen: alles wat dit onderdeel in X-Plane op het scherm zet, is getekend met OpenGL en ziet er op Mac en Windows hetzelfde uit. Nooit kale tekst of een kader van X-Plane zelf.

## Verhalen

- P1: Als vlieger wil ik de balken en de kaart op een tablet of in OBS.
- P2: Als vlieger wil ik dat niet iedereen op het netwerk kan meekijken.

## Situaties

### 1. Eén adres (P1)
- Situatie: X-Plane draait.
- Actie: je opent het adres op een tablet of in OBS.
- Resultaat: je ziet de taxibalk (als er een route is) en in de lucht vanzelf de vluchtbalk (als er een plan is); ze verversen elke seconde en verdwijnen als X-Plane stopt.
- Eisen: E1, E4, E5
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-WEB-01, S-WEB-11, S-WEB-19
- Nagekeken:

### 2. Kaart op de tablet (P1)
- Situatie: de kaart staat onder de balk.
- Actie: je tikt op [+] of [-].
- Resultaat: de kaart staat onder de taxibalk en zoomt met [+], [-] of het muiswiel.
- Eisen: E2, E6
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-WEB-18
- Nagekeken:

### 3. Alleen deze computer (P2)
- Situatie: je hebt niets veranderd.
- Actie: iemand anders probeert het adres.
- Resultaat: het adres (poort 8737) werkt alleen op de computer met X-Plane, tot je zelf een ander adres in het instellingenbestand zet.
- Eisen: E3
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-WEB-02
- Nagekeken:

## Eisen

- E1: Eén adres toont de juiste balk.
- E2: De kaart is te zoomen.
- E3: Standaard alleen op de eigen computer.
- E4: /bar staat standaard bovenaan, 100 pixels van de rand; ?pos=top of bottom, ?y, ?h en ?p (pictogram van de vluchtbalk) passen dat aan; /taxi en /flight werken los.
- E5: In een browser is de achtergrond donkerblauw met het TarmacXP-logo; in OBS is alles behalve de balk doorzichtig, zonder logo en zonder kaart (met ?map=1 wel kaart).
- E6: De kaart is dezelfde als in X-Plane (kleuren, dekking, eenheden) en is met ?map=0 uit te zetten; in de lucht is er geen kaart.

## Uiterlijk

- Taxibalk: als in X-Plane: donkerblauw vlak, 170 pixels hoog, TarmacSync-pictogram links en TarmacXP-pictogram rechts, TAXI OUT of TAXI IN, LIVE, TAXIED en TO GO, tijden in het midden, lijn met borden, taxibanen en vliegtuigje.
- Vluchtbalk: kaart van 96 pixels hoog midden in beeld, pictogram links, vakjes ROUTE, DEP GATE, ARR GATE, AIRCRAFT, CALLSIGN, ALT, GS, TO GO, een gele streep rechts; lege waarden ‘—’.
- Kaart: afgeronde hoeken met rand, grote knoppen + en − van 52 pixels rechtsboven.
- Startpagina: de naam TarmacSync, de link /bar en de stand van zaken uit X-Plane.

## Techniek

- Bestanden: `TarmacSync_web/` (`bar.html`, `route.html`, `flight.html`, `index.html`, `common.js`, `barmap.js`), `TarmacSync_lib/webmap.py`; `main.py` (`Handler`, `State`, `web_map_tick`).
- Tekenen: de pagina’s tekenen zelf (SVG, HTML en canvas), los van de OpenGL in X-Plane.
- Webserver in een eigen draad; adressen `/state.json`, `/map.json` en `/stand.json`. De kaart wordt alleen gemaakt zolang een pagina erom vraagt.
- Lukt het eigen adres niet, dan alleen op deze computer; lukt de poort niet, dan staat dat in het logboek.
- Mac en Windows: hetzelfde.

## Klaar als

- Op één adres staan taxibalk en vluchtbalk, en ze wisselen vanzelf.
