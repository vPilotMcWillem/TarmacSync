# Instellingen en installatie

**Bedoeling:** je zet TarmacSync zoals jij wilt, en het werkt op jouw computer.

Onderdelen: instellingen, installatie

Uiterlijk (kleuren, lijnen, letters): volgens `TarmacXP/brand/BRAND.md`.

Tekenen: alles wat dit onderdeel in X-Plane op het scherm zet, is getekend met OpenGL en ziet er op Mac en Windows hetzelfde uit. Nooit kale tekst of een kader van X-Plane zelf.

## Verhalen

- P1: Als gebruiker wil ik balken, tekst en eenheden zelf instellen.
- P2: Als gebruiker wil ik dat het ook op mijn computer werkt.
- P3: Als vlieger wil ik mijn SimBrief-ID maar een keer invullen.

## Situaties

### 1. Zelf instellen (P1)
- Situatie: je wilt het anders zien.
- Actie: je opent de instellingen en verandert balk, tekstgrootte of eenheid.
- Resultaat: het verandert meteen en blijft na herstarten bewaard (schuifbalken bij het loslaten, getypte velden na 1,5 s stilte of bij het verlaten).
- Eisen: E1, E3, E4, E5, E6
- Status: voorlopig
- Bron: product en code, versie 1.2.16, nagekeken 27-12-2026
- Controles: S-INSTELLINGEN-02, S-INSTELLINGEN-03, S-INSTELLINGEN-04
- Nagekeken:

### 2. Een andere computer (P2)
- Situatie: de gebruiker heeft TarmacSync op zijn eigen pc.
- Actie: de gebruiker start X-Plane.
- Resultaat: TarmacSync vindt zijn eigen map en een Python die werkt.
- Eisen: E2
- Status: vastgesteld
- Bron: besluit van de eigenaar (26-12), Issues/BESLUITEN.md
- Controles: S-INSTALLATIE-01, S-ROUTE-18
- Nagekeken: #740f6a

### 3. Je SimBrief-ID een keer invullen (P3)
- Situatie: TarmacPilot en TarmacSync staan allebei in X-Plane.
- Actie: je vult je SimBrief-ID in een van de twee in, verandert hem of wist hem.
- Resultaat: het andere product heeft meteen hetzelfde, zonder herladen.
- Eisen: E7
- Status: vastgesteld
- Bron: besluit Issues/BESLUITEN.md 27-12-2026
- Controles: 
- Nagekeken:

## Eisen

- E1: Balken, tekstgrootte en eenheden zijn in te stellen en blijven bewaard.
- E2: Werkt niet alleen op de pc van de eigenaar.
- E3: Het venster ‘TarmacSync settings’ (560 bij 620) opent via Plugins > TarmacSync > Settings... of het commando `tarmacsync/settings`, midden bovenaan; het commando `tarmacsync/fetch` haalt het plan op.
- E4: Groepen, de eerste keer alle dicht: dezelfde groepen en volgorde als in TarmacPilot (eigenaar, 29-12-2026): INTEGRATION (SimBrief, VATSIM, IVAO, Navigraph), FLIGHT PLAN (Plan and destination), SCREEN AND SOUND (Taxi bar, Flight bar, Units, Voice), ROUTE AND TRAFFIC (VISUALS) (blauwe lijn, Real traffic), CONNECTIONS (TarmacPilot, OBS); wat open staat blijft onthouden.
- E5: Standaard aan: beide balken en Real traffic; dekking 92% (10 tot 100), tekst 130% (50 tot 200), Metric. Reset zet een balk op zijn eerste plek en maat.
- E6: SimBrief Pilot ID alleen cijfers (hooguit 9), met ‘saved!’, ‘from TarmacPilot’ of ‘not set’; Fetch met het plan of ‘none’ en een statusregel. Vliegvelden typ je alleen zonder plan; VATSIM en IVAO pilot ID staan er altijd.
- E7: Je SimBrief-ID geldt voor TarmacPilot en TarmacSync samen: invullen, veranderen of wissen in de ene geldt meteen in de andere. Met maar een van de twee werkt het gewoon.
- E8: Alle vinkjes staan standaard aan; wat de gebruiker zelf uitzet blijft uit, ook na herladen en na een nieuwe start van X-Plane. (besluit eigenaar, 28-12-2026)
- E9: Alles wat TarmacSync zelf op het scherm tekent is te zien met en zonder LuminaXP (NVIDIA DLSS). Dat gaat vanzelf; er is geen instelling voor. (eigenaar, 30-12-2026: "als het auto detect kan dan is er geen instelling nodig")
- E10: Het http-adres bij OBS is te kopiëren: een klik op de knop Copy erachter zet het op het klembord. (eigenaar, 30-12-2026)

## Uiterlijk

- Titel ‘TarmacSync settings’, donkerblauw vlak; koppen als balken met een driehoekje en een pictogram, onderdelen ingesprongen.
- Vinkjes met blauwe haak, knoppen met blauwe rand, velden donker met grijze rand (blauw als je typt), schuifbalken met blauwe greep, gele ‘saved!’ achter elk veld dat je wijzigt (eigenaar, 29-12-2026). Voorlopig, eigen invulling van Claude: alleen als het echt is opgeslagen, en het blijft staan tot het venster sluit.
- Onder de inhoud de knop Close; helemaal onderaan klein de versie, copyright en licentie in `grey`.
- Past niet alles, dan een schuifbalk rechts; een lijst toont hooguit 8 regels.

## Techniek

- Bestanden: `TarmacSync_lib/settings_ui.py`, `glui.py` (`Ui`, `Window`), `icons.py`; `main.py` (`open_settings`, `settings_act`, `load_cfg`, `write_prefs`).
- Tekenen: eigen OpenGL-knoppen en eigen letters in een zwevend venster van X-Plane (verplaatsen, vergroten, uit het scherm halen).
- Het toetsenbord is alleen van het venster zolang je in een veld typt: Enter, Escape (draait terug), Tab, Ctrl+A/C/X/V/Z.
- Sluiten gebeurt in de vluchtlus, nooit tijdens het tekenen.
- Alles staat in `Output/preferences/TarmacSync.prf`; `host` en `port` zet je daar met de hand. Andere regels in dat bestand blijven staan.
- Fouten: een tekenfout geeft het toetsenbord terug en wordt na 5 s opnieuw geprobeerd.
- Verschil: alleen op Windows plak en kopieer je van en naar andere programma’s en sluit een klik buiten het venster het veld; op de Mac niet. De knop Copy achter het http-adres werkt op alle drie de systemen (Mac: pbcopy; Linux: wl-copy, xclip of xsel). Python: op Windows die van XPPython3, op de Mac een geïnstalleerde van 3.10 of nieuwer.

## Klaar als

- Na herstarten staan je instellingen er nog.
