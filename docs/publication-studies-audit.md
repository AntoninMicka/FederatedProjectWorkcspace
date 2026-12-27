<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->

# Redakční metadata a přehled studií

Nativní stránka může obsahovat volitelný objekt `editorial`. Stávající
`status` zůstává lidsky čitelným veřejným stavem. Redakční údaj není
oprávněním zveřejnit stránku: veřejný přechod nadále řídí existující
nativní schválení přesného vydání.

Objekt má pole `stage` (`draft`, `review`, `approved`), `idea_state`
(prázdný nebo stav z mapy), `origin` (doložený měsíc `YYYY-MM` nebo null),
`updated`, `verified` (kalendářní datum nebo null), `parent` (slug nebo null),
`cards` (nejvýše 32 jedinečných slugů) a `directory` (boolean).
Volitelné `comparison` obsahuje `caption`, `headers` a `rows`, nejvýše osm
sloupců a 32 řádků. Text je escapovaný; struktura nepřijímá HTML ani skripty.

Datum vzniku nápadu není datem importu nebo sestavení. Aktualizace textu
není věcným ověřením návrhu. Neznámé údaje zůstávají null. Věcné ověření
se neodvozuje od úspěšného browser testu. Běžné uložení stránky pole
zachová; explicitní `editorial: null` ho odstraní. Formulář této dávky
nepřidává nový editor redakčních JSON polí; plný kontrakt poskytuje nativní
`PublicationPages.save` a `save_many`.

## Projekce a zobrazení

Karty, úplný kompaktní katalog a metadata vycházejí ze stejných nativních
kandidátních stránek jako navigace. Rodič ani karta nesmí odkazovat na
chybějící či hold stránku nebo na sebe. Zpřísnění soukromí zůstává možné;
projekce chráněný cíl odmítne. Kanonické adresy se odvozují z routování,
nikoli z druhého katalogu URL.

Samostatné studie mají perex, měsíc vzniku a poctivé označení nedoloženého
věcného ověření. `stage` se zobrazuje pouze v editorovém náhledu, nevkládá
se do veřejného HTML ani filtrovacích atributů. Metadata popisu a Open Graph
používají perex a připnutou obsahovou ilustraci, pokud existuje. Převzaté
obrázky mají rozměry a alternativní popisky. Karty odkazují na jedinou
kopii ilustrace na kanonické stránce; neduplikují ji do každého přehledu.

Veřejná progresivní vrstva `/study-browser.js` filtruje pouze DOM: text,
stav nápadu a doložený rok. Nevyhledává v soukromých datech, nepoužívá síť,
analytiku ani úložiště preferencí. Bez JS zůstávají všechny odkazy a karty
viditelné. Inertní náhled zůstává bez skriptů a zamrazuje i náhledové PNG
jiných stránek téhož vydání do data URI; nic externě nenačítá.

Cache portfoliového náhledu neopakuje úplný navigační strom v každém HTML.
Inertní náhled zvolené stránky jej doplní z připnutého sdíleného JSON stejného
vydání. Tím se omezuje velikost cache bez dalšího zmenšování ilustrací.

Čtecí plochy používají tmavý podklad s alfa 0,96. Kontrast se ověřuje i
pro nejjasnější možný podklad pod touto vrstvou, nikoli odhadem jediného
snímku animace. Tabulky mají pojmenovanou horizontálně posuvnou oblast;
filtry se zalamují i při 200% zvětšení textu. To není WCAG certifikace.

Sitemap/robots a veřejné pořadí publikací se nepovažují za automaticky
schválené jen přidáním draftů. Kontrola vydání má zaznamenat skutečnou
přítomnost či nepřítomnost těchto souborů a oddělit ji od požadavků auditu.

## Atomický zápis a obnova

`PublicationPages.save_many` / `pages/save-many` přijímá společný
`project_id`, `site_set_id`, `expected_head`, `operation_id` a seznam `pages`.
Jednotlivé položky mají stejné obsahové pole jako `save`, bez opakovaného
kontextu. Limit je 64 různých page ID a 2 MiB requestu. Používají shodnou
validaci obsahu, pinů, adres a soukromí jako individuální zápis. Finální
validace celé transakce zachytí i vazby mezi nově přidanými stránkami.

Reuse: stávající nativní záznamy, routování, piny, shared layout, index,
journal a immutable vydání. Adapt: odvozené redakční komponenty, metadata
popisu a bezpečné zamrazení náhledů karet. Nevzniká druhý CMS, writer ani
publikační autorita.

Platí [ADR 0091](adr/0091-project-publication-model-a.md#persistence-a-obnova).
Před commitem obnovuje journal; po commitu lze znovu sestavit index z HEAD.
Chyba jedné položky brání uložení celé dávky. Opakování používá stejný
request a operation ID; stale očekávaný HEAD se automaticky nepřebazuje.
Historické vydání se čte z uložených bajtů. Po aktualizaci je nutný restart
backendu. Starší backend nová volitelná metadata nezná; před návratem je
odpojit nativním zápisem, bez mazání historie.
