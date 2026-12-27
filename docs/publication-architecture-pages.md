<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->

# Konsolidované skupiny a architektonické články

Skupiny používají stávající nativní stránky, kolekce a redakční rodiče.
AppSteward zachovává vlastní adresu; společný přehled popisuje role AppStewardu
a správce infrastrukturních služeb bez sloučení jejich implementací. Mentoring
a Základy programování patří do vzdělávacího přehledu, simulátor rádiové sítě
pod expediční síť. Nevzniká druhý katalog ani přesměrování původních stránek.

Token-Aware EZS se představuje pouze obecným autorským medailonkem, bez
publikace interní technické či patentové dokumentace. Obytný most je
koncepční studie s doloženým měsícem obrazových podkladů; přesné datum jejich
archivace není novým potvrzením vzniku celého návrhu nebo jeho proveditelnosti.
Původní fotomontáže a mapa s nevyjasněným původem zůstávají `local-only`.
Do vydání vstupuje nová koncepční ilustrace a čtyři dodané diagramy.

Volitelné redakční `expand_images` je přísný boolean. Přidává k připnutým
obsahovým PNG nativní HTML `details` s obrázkem v jeho skutečném rozlišení.
Posuvná oblast má popisek a vstup z klávesnice; nevyžaduje JS. Nezavádí
SVG upload, nové obrazové zdroje, lightbox závislost ani vlastní writer.
Inertní náhled nadále zamrazuje všechny kopie stejného PNG do data URI.
Odkaz `[popisek](#editorial-image-N)` míří na N-tý připnutý obrázek.
Převod se týká pouze textu v hlavním obsahu a existujících indexů, nikoli
atributů nebo libovolných fragmentů mimo obrazový seznam.
Portfoliová cache neopakuje sdílené bloky ani společné CSS v každé HTML stránce. Vybraný
inertní detail je doplní z připnutého JSON a CSS stejného vydání; veřejné HTML
ani jeho chování se touto úsporou nemění.

## Ovládání popředí

Vedle pauzy všech reviewovaných typů pozadí je nativní šoupátko 0–100 %.
Plynule mění viditelnost popředí, včetně textu a jeho podkladu. Ovládací panel
a pozadí zůstávají viditelné. Při nule mají skryté bloky `inert`; návrat
obnoví jejich původní stav. Sledování změn kořenových bloků zahrnuje i
dodatečně načtené sdílené hlavičky a seznamy. Výchozí krytí popředí je 75 %. Pauza a systémové
omezení pohybu fungují nezávisle. Hodnota se neposílá na server ani neukládá;
nové načtení obnoví výchozích 75 %. Inertní náhled bez skriptů šoupátko nemá.

## Obnova

Import zdrojů, atomická dávka stránek a sestavení vydání jsou samostatné
transakce se stabilními requesty, CAS a journalem podle
[ADR 0091](adr/0091-project-publication-model-a.md#persistence-a-obnova).
Před commitem obnovuje journal, po commitu lze znovu vytvořit index z HEAD.
Mezi kroky může zůstat bezpečně rozpracovaný soukromý obsah. Stale HEAD se
nerebasuje; historické vydání zůstává neměnné. Samotné UI šoupátka mění pouze
DOM, takže při přerušení stačí nové načtení stránky. Veřejné schválení,
deployment a DNS zůstávají samostatné operace.
