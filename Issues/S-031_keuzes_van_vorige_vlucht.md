# S-031 Keuzes van de vorige vlucht komen terug

**Segment:** Andere route kiezen
**Status:** NEEDS TEST: getest en gecontroleerd, staat in X-Plane; nog niet in X-Plane gezien
**Gemeld:** 28-12-2026 door de eigenaar

**Wat er gebeurt:** met hetzelfde SimBrief-plan komen baan, holding point en stand van de vorige vlucht terug (V3 van de avond ervoor).
**Hoe het hoort:** een nieuwe vlucht begint schoon, ook met hetzelfde plan.
**Oorzaak:** de keuzes worden per SimBrief-plan bewaard; alleen een nieuw plan wist ze.
**Akkoord:** eigenaar, 28-12-2026.
**Plan:** bij een nieuwe vlucht de keuzes wissen. Alleen de Python-scripts herladen tijdens een vlucht laat ze staan.

**Gezien in X-Plane, 28-12-2026 13:03:** niet goed. De eigenaar zette het toestel met een opgeslagen situatie van ToLiss terug op B24; holding point V2 van de vorige rit bleef staan. Zo'n situatie verplaatst het toestel zonder dat X-Plane een nieuw vliegveld meldt, en alleen op die melding wist Sync de keuzes.
**Aanvulling op het plan:** springt het toestel op de grond ineens naar een andere plek, dan is dat ook een nieuwe vlucht.

**Gedaan, 28-12-2026:** staat het toestel op de grond ineens meer dan 200 m verderop, dan begint Sync schoon en vult hij baan en stand uit het vluchtplan meteen weer in.
