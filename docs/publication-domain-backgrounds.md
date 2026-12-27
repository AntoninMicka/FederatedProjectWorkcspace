<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->

# Pozadí domén

Integrace dodaných `lab-bg.zip` a `archiv-bg.zip` zachovává původní skripty a obrázky. Přidává
je do projektového Gitu a přesného vydání; nejde o ruční kopii do živého webu.
Aktivace v projektu ani vytvoření vydání neznamenají veřejnou publikaci.

## Rozsah a chování

Pozadí platí pro zvolenou hlavní doménu a její podstránky. Nedědí se na jiné
domény nebo subdomény. Laboratorní varianta patří na `proofofidea.cz`,
archivní na `antoninmicka.cz`. Obě mohou být aktivní současně.
Používá existující společný layout. Hlavička, navigace, obsah a patička zůstávají
nad scénou; dekorativní vrstva nepřebírá kliknutí.

Výchozí nastavení dodaného návrhu: `scale=2`, `dim=0.72`, `parallax=0.2`.
Archivní varianta používá `dim=0.74`, ostatní hodnoty stejné.
Měřítko lze nastavit na celá čísla 1–4, ztmavení a parallax na 0–1.
Skript a všech 20 GIFů i statický PNG mají původní bajty. Ovládací vrstva
navíc poskytuje viditelné tlačítko Pozastavit/Spustit pozadí.

Při `prefers-reduced-motion: reduce` se používá statický PNG a zastaví se
také parallax. `LabBg.play()` tuto systémovou volbu neobchází. Ruční pauza
přetrvá přes změnu systémové preference v téže stránce. Po obnovení stránky
se volba znovu odvozuje od systému; nepřidává se lokální úložiště preferencí.

Bez JavaScriptu zůstává statické pozadí s odpovídajícím ztmavením. Vestavěný
editor i historický náhled vydání zůstávají inertní: statický PNG je vložený
jako data URI až při sestavení vybrané stránky. Soubory cache náhledu
používají relativní odkaz na jednu kopii PNG, aby jeho opakované base64
vložení do každé HTML stránky nevyčerpalo limit celého vydání. Skripty se
nespouštějí a sandbox/CSP se neoslabují. Animaci
lze ověřovat nad přesnými soubory místního vydání mimo tento inertní iframe.

## Projektová data a kontrola kódu

Volitelné pole `backgrounds` záznamu sdílené knihovny mapuje hostname na:

- `settings`: měřítko, ztmavení a parallax;
- `assets`: přesně dané relativní cesty a nativní připnuté reference.

`Backgrounds.import_package` přijímá omezený ZIP, kontroluje velikost,
jedinečnost cest, zákaz traversal/symlinků, úplnost matice a rozměry obrázků.
Původní JS musí odpovídat reviewovanému SHA-256
`1882f93098bd354b51ee73e1964a09a9760280b8361594815797031486e3e0c1`.
Stejný původní soubor je zachovaný v `tests/data/publication-lab-background.js`
jako přenosný testovací podklad. Změna skriptu vyžaduje novou kontrolu kódu;
nejde o obecný import libovolného spustitelného JavaScriptu.

Archivní profil má vlastní cesty `archiv-bg/archiv-bg.js`, `archiv-static.png`
a API `ArchivBg`. Jeho reviewovaný SHA-256 je
`8c95c62af2101ac37f4f7279000e3c345d7b87c5a74dd3220465c7f5a4f50abe`;
původní kód zachovává `tests/data/publication-archiv-background.js`.
Profil se odvozuje z úplné sady cest. Smíchané soubory obou variant,
neznámý kořen ZIPu nebo jiný skript se odmítají. Stávající laboratorní
konfigurace ani její výstupní cesty se nemigrují.

`Backgrounds.select` vybírá již uložené soubory a připíná jejich obsah i
metadata. Prázdný výběr deaktivuje pozadí dané domény bez smazání podkladů.
Jde o nativní servisní rozhraní; toto rozšíření nepřidává pole pro libovolný
skript do editoru Markdownu. Existující ukládání společné knihovny výběr
pozadí zachovává. Omezení soukromí podkladu zablokuje nové generování, nikoli
samotné zpřísnění soukromí nebo historii.

Generování uloží skript, `controls.js`, statický PNG a dlaždice do adresáře
příslušné varianty (`/lab-bg/` nebo `/archiv-bg/`) na cílové doméně.
Manifest nese každý soubor. Identita
vstupů zahrnuje nastavení, připnuté reference a revizi integračního rendereru.
Změna pozadí nebo kódu blokuje schválení starého návrhu; historické vydání
se stále prohlíží z vlastních bajtů. Zdrojové artefakty se při schválení
odvozeného vydání nereklasifikují na veřejné.

Starší backend, který nové volitelné pole nebo variantu nezná, může projekt odmítnout.
Po aktualizaci je nutný restart backendu s touto verzí kódu. Zpětný přechod
na starší kód vyžaduje nejprve nativně odpojit pozadí; Git historii ani
uložená vydání není třeba mazat.

## Reuse a hranice obnovy

Reuse: dodaný skript a rasterové podklady, sdílený layout a jeho renderer,
zdrojové piny, native CAS/journal, přesná vydání a scoped publikace. Adapt:
host-scoped kompozice, statický inertní náhled a ovládání pohybu. Reject:
zápis do živého webu mimo projekt, druhé CMS, vypnutí sandboxu a obecná
injekce kódu z neověřeného ZIPu. Zdrojový checkout modulu se nemění.

Platí [ADR 0091](adr/0091-project-publication-model-a.md#persistence-a-obnova).
Nevzniká nová persistentní vrstva ani nový writer:

| Hranice | Očekávaná obnova |
| --- | --- |
| Před importem | Beze změny projektu. |
| Import dokončený, pozadí nevybrané | Pouze neaktivní projektové podklady; lze pokračovat výběrem. |
| Výběr před Git CAS | Stávající journal obnovuje tutéž operaci; stale HEAD se nepřebazuje naslepo. |
| Git ref před indexem/receiptem | Replay stejného operation ID dokončí projekci/receipt. |
| Částečný build | Není vydáním; obnoví se z připnutého intentu. |
| Vydání bez approval | Lokální výsledek, bez oprávnění k veřejnému deploymentu. |

Obě obsahové transakce mají vlastní ID, nejsou jednou atomickou dávkou.
Deaktivace nemění ani nepřepisuje stará vydání. Oprávnění, veřejné schválení,
deployment a případný rollback nadále používají původní lifecycle.
