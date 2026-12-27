<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->

# Brainstorm a mapa vztahů

Mapa doplňuje existující strom domén a cest. Nezakládá druhý katalog ani CMS.
Stránka má volitelné pole `idea_map` v nativním záznamu `fpw-publication-page-v1`.
Jeho změna je součástí stejného serializovaného zápisu jako text stránky.
Běžná editace, která pole neposílá, jej zachovává. Explicitní
`idea_map: null` v `PublicationPages.save` mapu odpojí bez změny historie.

## Data a zveřejnění

`idea_map` obsahuje uzavřené seznamy `nodes` a `edges`:

- Uzel: `id`, `title`, `idea_state`, `page_slug` (nebo `null` bez stránky).
- Vazba: `source`, `target`, `type`, `confirmed` (boolean).

Renderer redakčního celku přijímá nejvýše 128 stránek. Tento limit není
počet domén: vydání nadále přijímá nejvýše 32 skutečných hostname; stagingové
hosty vnitřního rendereru se nepublikují. Hodnota 128 je shodná v runtime
modulu a jeho vstupním schématu. Reviewovaný hash runtime je připnutý
v `modules/publication-experiment-registry.source.json`.

Limit mapy je 64 uzlů a 128 vazeb. ID jsou jedinečná, konce vazeb musí existovat,
self-vazby a duplicitní vazby se odmítají. Stav nápadu je jeden z `idea`,
`concept`, `critique`, `experiment`, `proof`, `deferred`, `rejected`.
Není totožný s publikačním stavem stránky. Typ vazby je `spawned`,
`influenced`, `shares-technology` nebo `thematic`. Nepotvrzená vazba se
zobrazuje přerušovaně a s označením návrhu; podobnost není důkaz integrace.

Uzel přijímá pouze slug stránky ve stejném celku. URL odvozuje renderer ze
skutečné kanonické adresy. Odkaz na chybějící či `hold` stránku se odmítá.
Omezení soukromí metadat zůstává možné; projekce poté odmítne chráněný cíl.
Bez samostatné stránky uzel nemá falešný odkaz. Arbitrární HTML ani JS v mapě
nejsou podporované. Vygenerovaný text a atributy jsou escapované.

Mapu lze připravit nativním `PublicationPages.save` s volitelným polem
`idea_map`; tato dávka nepřidává nový formulář pro editování vztahů. Vyžaduje
existující sdílený layout. Záznam stránky i revize rendereru mapy vstupují do
identity snapshotu. Historické vydání používá vlastní uložené bajty.

## Prohlížení

Ve vydání se přidává lokální `/idea-map.js` pouze na domény s mapou. Nečte
externí data, nesbírá analytiku a neukládá uživatelské preference. Bez JS je
čitelná tabulka témat s kanonickými odkazy a seznam všech vazeb. Vestavěný
editor i historický náhled zůstávají inertní; jejich CSP/sandbox se nemění.

V interaktivním vydání jsou filtry stavu a typu vazby, výběr uzlu, tlačítka
měřítka, reset a posun šipkami při zaměření mapy. Myš umožňuje tažení pozadí.
Uzly lze vybrat pomocí Enter/mezerníku, výsledek má živý přístupný popisek.
Tabulka a odkazy zůstávají pod mapou. Na mobilu se grafická plocha a zoom
skryjí; stejné filtry pracují nad seznamem. Mapa nepoužívá animace.

## Reuse a obnova

Reuse: nativní stránkové záznamy, kanonické routování, sdílený layout,
projekce snapshotu, přesné vydání a statický náhled. Adapt: malé vlastní
SVG z omezených dat a klientská progresivní vrstva; ne obecná grafová
knihovna nebo import spustitelných souborů z redakčního balíku.
Existující editor roadmapy není publikační komponenta; jeho privilegované
editační akce ani závislosti se do veřejné mapy nepřenášejí.

Platí [ADR 0091](adr/0091-project-publication-model-a.md#persistence-a-obnova):
před commitem obnovuje nedokončený zápis nativní journal, po commitu lze
index znovu sestavit z HEAD. Import zdrojů, editace stránek a generování
jsou oddělené operace se stabilními operation ID. Při přerušení se opakuje
stejný request; stale expected HEAD se automaticky nepřebazuje. Ztracenou
cache vydání lze znovu materializovat z přesných projektových assetů.
Nevzniká nový writer ani persistentní vrstva.

Backend po aktualizaci potřebuje restart. Starší verze pole `idea_map`
nezná a může projekt odmítnout; návrat vyžaduje nejprve nativně odebrat
mapu z aktuálního záznamu. Historii ani vydání není třeba mazat. Samotné
vytvoření mapy a kandidátního vydání není veřejným schválením ani deployem.
