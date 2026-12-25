<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# Původní vizuální předloha publikační prezentace

Uživatel dne 25. 12. 2026 doplnil původní `index.html` se sdělením „tak to mělo
vypadat“. SHA-256 dodaného souboru:
`2f6375548de424fd8f72fe6ced823819d9b3d4055140c387f16b7e6a8dda458c`.
Soubor má 10 229 bajtů, neobsahuje skripty ani externí styly/obrázky.
Titulek: „Antonín Mička — Idea Maker / Proof of Idea“.

Lokální vykreslení v Chromium při 1440 × 1000 potvrdilo shodný základ již
převzaté šablony: paletu, typografii, šířku 1080 px, dvousloupcový hero,
velký nadpis „Nápad nestačí. Ověřme ho.“, panel pěti kroků, karty, citaci
a mobilní breakpoint 820 px. CSS není doslovně stejné; aktuální šablona je
zhuštěná a doplněná pro CV, timeline a katalog.

| Prvek | Dodaná předloha | Současný generátor |
| --- | --- | --- |
| Brand v hlavičce | Antonín Mička + tlumené „— Idea Maker“ | Celý site title, bez tlumeného span |
| Navigace | Proof of Idea, Proces, Výstupy, Domény | Proof of Idea, Proces, Výstupy, Kontakt, Odkazy, Projekty |
| Hlavní tlačítko | Proof of Idea → proofofidea.cz | Projekty a experimenty → katalog |
| Sekce identity | Tři domény, tři role, explicitní popisy | Chybí jako samostatný blok |
| Kontakty a odkazy | Nejsou samostatné prázdné sekce | Generují se i s prázdnými daty |
| Katalog | V této předloze není | Povinný původní funkční rozsah CMS |
| Footer | Antonín Mička · Proof of Idea · Independent Idea Maker | Antonín Mička · aktuální hostname |

Bajtová parita popsaná v implementačním předání se vztahuje k současně nasazenému
vydání, nikoli k tomuto původnímu návrhu. Shoda s produkčním HTML sama nedokládá
shodu se zamýšleným designem. Případná náprava rozdílů vytváří nové vydání a nesmí
být tiše označena za bajtově totožnou migraci. Produkční obsah nebyl tímto
porovnáním změněn.

Uživatel následně výslovně zvolil přesný obsah a vzhled pro proofofidea.cz;
ostatní weby mají své sekce. Implementována je pevně reviewovaná varianta
`proof-of-idea-original`, omezená na proofofidea.cz a sekci profile. Společný
projektový template artefakt obsahuje beze změny původní dokument za oddělovačem
`FPW-PROOF-OF-IDEA-ORIGINAL-V1`; render původní varianty vrací tyto přesné bajty.
Nové projektové celky ji pro hlavní web předvybírají. Existující celek ji může
vybrat tlačítkem „Použít původní obsah a vzhled pro proofofidea.cz“ a samostatným
uložením/generováním. Ostatní weby a původní legacy varianta se nemění.

Prázdný katalog k původní stránce nepřidává nový blok. Teprve explicitní přidání
schválených výstupů přidá katalog a jeho navigaci; to je další obsahová změna.
Přesná původní varianta má vlastní pevný obsah, včetně původních metadat;
obecná pole profilu mění standardní varianty, nepřepisují tuto předlohu.
Původní požadavky na vlastní CV/timeline ostatních webů a explicitně schválený
katalog zůstávají platné.
