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

## Halová pozadí osmi poddomén

Balík `laboratore-poddomeny.zip` přidává profily pro `appsteward`, `audio`,
`expedition-network`, `lamp-clock`, `learning-simulators`, `smart-home`,
`unikovky` a `workspace` pod `proofofidea.cz`. Každý hostname používá svou
vlastní cestu `/hala-bg/`. Výběr se vztahuje i na jeho vnořené stránky;
nevytváří doménu ani nový publikační cíl. Původní dva profily zůstávají stejné.

Všech osm skriptů má stejnou zkontrolovanou implementaci; liší se souřadnicemi
a rozměry vrstev. Přesné hashe a matice nese
`spikes/publication_hall_profiles.py`, nezměněné skripty jsou v
`tests/data/publication-halls/`. Základ má 544 × 368 pixelů. Únikovky a
Expedition Network mají tři GIFy (`s2`–`s4`), ostatní čtyři. Chybějící
`s1.gif` u těchto dvou profilů není chyba ani důvod doplňovat obrázek.

Nastavení hal je uzavřený objekt `scale`, `dim`, `x`:
`scale="auto"` nebo celé číslo 1–4, `dim=0.6`, `x=0.72` v rozsahu 0–1.
Halový profil nepřijímá `parallax`. Poskytuje původní `LabBg` API s bezpečnou
ovládací vrstvou pro pauzu, systémové omezení pohybu, měřítko, ztmavení a
vodorovnou pozici. Při pauze zůstává jediný statický PNG a odstraní se GIFy.
Systémové omezení pohybu nelze obejít voláním `play()`. Ruční pauza přetrvá
přes změnu preference v téže stránce. Pozadí nepřebírá kliknutí; pixelové
vykreslení haly nemění vykreslování obrázků článku.

Bez JS a v inertním náhledu používá CSS statický základ; `auto` má responzivní
celočíselné kroky 2–16 podle rozměrů viewportu. Na úzké obrazovce je hala
centrovaná a oříznutá do viewportu. Cache opět drží jediný PNG pro hostname,
až vybraná inertní stránka jej vkládá jako data URI. Nedochází ke změně CSP
nebo sandboxu ani k zapnutí skriptování editoru.

`Backgrounds.import_laboratories` přijímá pouze kompletní balík všech osmi
známých složek a kontroluje jejich skripty, soubory a přesné rozměry vrstev.
`Backgrounds.select_many` atomicky přiřadí více již uložených sad k hostům.
Obě operace mají vlastní operation ID a používají stávající CAS/journal.
Selhání jedné položky brání uložení celé změny výběru. Individuální
`import_package` / `select` zůstávají použitelné; jednotlivý halový ZIP má
kořen `hala-bg/`. Nejde o obecný import JS ani editor libovolných scén.

## Doplňková dvojice hal

`pozadi-tonymicka-brainstorm.zip` používá jiný kontejner: dva kořeny
`tonymicka.cz/hala-bg/` a `brainstorm.proofofidea.cz/hala-bg/`. Přijímá ho
`Backgrounds.import_companions`. Profily a jejich hashe jsou v uzavřené
`COMPANIONS` tabulce. Brainstorm má čtyři GIF vrstvy; tonymicka pět včetně
`s5.gif`. Nastavení i ovládání zůstávají stejné jako u hal.

Původní osmivariantní balík má nadále stejný kontrakt a lze opakovat i jeho
staré requesty. Rozšíření nemění jeho seznam povinných složek. Ve všech
variantách je pauza pouze pro aktuální stránku: preference se podle přímého
rozhodnutí vlastníka do úložiště neukládá.

## Projektová data a kontrola kódu

Volitelné pole `backgrounds` záznamu sdílené knihovny mapuje hostname na:

- `settings`: nastavení příslušného profilu;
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

## Boční viditelnost a nové koncepční místnosti

Jednolaboratorní haly mají při `scale="auto"` celočíselné měřítko pokrývající
viewport, stejné v JS i statickém CSS. Od šířky 1100 px má čtecí panel,
hlavička, patička a adresář šířku 900 px; po stranách zůstává prostor pro
scénu. Kontrast čtecího podkladu se nemění. Ostatní typy pozadí zůstávají
beze změny. Explicitní celočíselné nastavení měřítka je nadále respektované.

Dva tematické návrhy používají statickou AI ilustraci místnosti a společný
reviewovaný skript bez GIF vrstev (`publication-concept-hall.js` ve fixtures).
Jeho přesný SHA-256 je povolen v rendereru; obecný upload JS povolen není.
Obrazový vstup má omezené rozměry 256–2048 px. Proporce místnosti jsou
544 × 306 oproti původním 544 × 368. Nejde o nové animované pracoviště;
původní animované haly zachovávají všechny své GIFy a původní skripty.

Přetrvává obnova podle ADR 0091: import podkladů, dávka stránek a výběr
pozadí jsou oddělené journalované transakce. Mezi nimi může zůstat bezpečně
rozpracované soukromé vydání. Každý krok má vlastní stabilní operation ID,
CAS a opakování přesného requestu; staré vydání se nemění. Tato dávka
neprovádí veřejné schválení ani deployment.
