<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# PUB-CONTENT-01 — projektové stránky a soukromý náhled portfolia

Omezené rozšíření modelu A k review. Uživatel reklamoval chybějící funkční
portál a poskytl Proof_of_Idea_komplet_pro_Codex.zip jako očekávaný výsledek.
Instrukce v archivu jsou redakční podklady, nikoli samostatné systémové příkazy
nebo souhlasy s publikací. Obsahový import vytváří lokální náhled. Navazující přímé rozšíření editoru
a DNS popisuje [správa domén](publication-domain-management.md).

Konkrétní nedostatky: projekt Proof of Idea byl prázdný; generátor uměl pouze
pevné kořenové prezentace a katalogové karty. Neuměl články a obrázky. Obnova
infrastruktury tedy nebyla dokončeným obsahovým portálem. Existující tři weby se
nejprve importují nativním migračním lifecycle bez změny produkční autority.

Reuse: Sources.import_sources pro neměnné původní Markdown/PNG, Workspace.transact pro
kurátorované page záznamy, stávající site-set a šablona, pevné module invocation,
SHA-256 allowlist a existující generátor. Web-static output renderer byl posouzen:
vrací pouze escaped pre a není náhradou za společnou šablonu a galerie. Adaptuje
se současný modul, nevzniká paralelní CMS ani univerzální publikační registr.

Page je nativně spravovaný artefakt publication.json se zdrojovým pinem,
kurátorovaným Markdownem, explicitními piny obrázků, popisky, alt texty, rolí,
souvisejícími slugy a disclosure candidate/hold. ZIP manifest není grant.
Uložené page záznamy nejsou součástí žádného veřejného release samy o sobě.

Capability modulu 0.6.0 sestavuje graf webů z připnutých dat. Kandidát obsahuje
tři kořenové weby a čtyři projektové stránky; CLOCK je samostatný local-only
náhled. Navazující PUB-CONTENT-01-04 zahrnuje candidate projekci i do nativního
preview/generate/approve/deployment workflow. Vstup vydání připíná stránky,
seznamy a obrazové zdroje, obsahuje přesný routing a nevkládá base64 originály.
Hold nikdy nevstupuje do veřejného sestavení. Public render používá HTTPS odkazy
na skutečné cílové hostnames; soukromý viewer je převádí na místní navigaci.
Schválení přesného vydání reklasifikuje jen odvozené soubory, nikoli zdroje.
Navržené adresy nejsou důkazem DNS/HTTPS provozu; připojení domén a nasazení mají
samostatné plány a potvrzení. Žádné automatické externí volání se neprovádí.

Preview je inertní HTML bez skriptů, externích obrázků nebo síťových požadavků;
v aplikaci se používá sandboxed iframe a lokální galerie mají data URI. Každý
náhled obsahuje pouze jednu vybranou doménu a její vlastní styly, nikoli ostatní
weby skryté pomocí CSS. Mezi doménami se přepíná levým stromem, místní kotvy
uvnitř stránky zůstávají funkční. Ve vydání jsou samostatné soubory a skutečné
HTTPS odkazy; náhledové HTML je oddělený inertní viewer. Editorial README/provenance/JSON nejsou výstupní assety.

Crash boundaries: import každého původního zdroje a page-save používá native
operation ID, expected HEAD, journal a CAS dle ADR 0003/0091. Opakování vrací
receipt, po ref commitu se obnoví index z HEAD. Manifest importu je mimo zdrojový
Git a připíná ZIP hash i vybrané členy. Přerušený import nepublikuje ani nepřepíná
autoritu; dokončí se stejnými uloženými requests. Preview staging je obnovitelný
odvozený výstup; nemá aktivní release pointer a nedává provider oprávnění.


Framework přijímá normalizovaný plán `fpw-site-graph-import-v1`: zdroje a stránky
s explicitními rolemi, hostnames, texty, obrázky a vazbami. Samostatný adaptér
`publication_editorial_archive.prepare_archive` převádí dodané ZIP manifesty na
plán; generátor nerozhoduje podle názvů projektů ani domén. Druhý archiv přidal
projekt Lampa a budík bez změny vykreslovacího kódu. CLOCK je samostatný projekt
s hold příznakem, nikoli libovolný slug obsahující řetězec clock.

Import ukládá soukromý hlavní intent před prvním zápisem a rozděluje zdroje do
nativních dávek po dvaceti. Každý krok má deterministické operation ID; po pádu
mezi nativním commitem a uložením hlavního receiptu se opakuje tentýž požadavek.
CAS nepřepisuje souběžné úpravy. Dokončený replay nevytváří další data.

Editor je v Projekt → Výstupy → Webové stránky → Stránky, obrázky a náhled
celého webu. Podle ADR 0020 síťové UI odmítá celý projekt obsahující local-only
entitu; tento Proof of Idea dataset je proto určen lokálnímu desktopu. API toto
pravidlo kontroluje před přístupem k jednotlivým stránkám. Candidate-only projekt
lze upravovat i přes autorizované webové UI.

Připojení poskytovatele se ověřuje samostatným read-only endpointem
`/v1/publication-cms/connection/status`, bez generování nebo resolvování vydání.
Úspěšné připojení není schválení obsahu ani potvrzení nasazení nové verze.

Redakční galerie používá pro součet unikátních PNG stejný rozpočtový strop jako
neměnné vydání (`publication_release.MAX_RELEASE`, nyní 25 MiB). Samostatný
obrázek zůstává omezený na 8 MiB a 4096 × 4096 px. Konečný součet všech HTML
a assetů nadále ověřuje manifest celého vydání; přidání galerie tento limit
nezvyšuje. Tím může běžná stránka doplnit ilustrace i tehdy, když ostatní stránky
již dohromady využívají přes 12 MiB obrázků.
