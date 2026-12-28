<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# Projektové webové stránky

Publikační model A spravuje prezentaci v jednom publikačním projektu. V projektu
otevřete Výstupy → Webové stránky. Konfigurace, šablona, vydání a schválení patří
projektu; připojení poskytovatele spravuje administrátor uzlu v Nastavení.
Modul Publication & Experiment Registry 0.5.0 musí být samostatně reviewovaný
a explicitně povolený. Staré povolení 0.4.0 novou verzi automaticky nepovoluje.

Uložte celek, zkontrolujte náhled a potvrďte generování jeho přesných vstupů.
Vygenerování není zveřejnění. Vyberte uložené vydání a prohlédněte jeho přesný
obsah; správce projektu je může samostatně schválit pro internet. Správce uzlu
přiřazuje celek stávajícímu portálu main, ověří provozní stav, připraví externí
plán a samostatným potvrzením spustí jeho nasazení. Kontrolujte ID vydání,
hostnames i binding v plánu. Žádné tlačítko generování nemění DNS.

Zdrojový projekt musí mít skutečně veřejný výstup s output proof a explicitně
schválit konkrétní katalogová pole pro tento projekt/celek. Pouhá čitelnost nebo
metadata public nestačí. Katalog neodvozuje oprávnění z přípony domény.
Odvolání schválení blokuje další použití; již veřejný obsah samo neodstraňuje.

## Původní vzhled proofofidea.cz

Nový projektový celek předvybírá pro hlavní doménu přesnou původní uživatelem
dodanou stránku. U existujícího celku použijte „Použít původní obsah a vzhled pro
proofofidea.cz“, uložte změnu a vytvořte nové vydání. Tato varianta zachovává
pevný původní text, hlavičku, pořadí sekcí, identity domén i footer. Ostatní weby
používají své vlastní sekce. Samotné zvolení předlohy nic nenasazuje.

Bez vybraných veřejných položek je hlavní HTML bajtově stejné jako předloha.
Explicitní výběr schválených položek přidá katalog; jde o nové vydání s přidaným
obsahem. Obecná pole profilu nepřepisují pevný obsah původní varianty.
Podrobnosti a identita předlohy: [porovnání](publication-reference-comparison.md).

## Přechod ze sdíleného CMS

Před produkčním přechodem dokončete review a samostatně potvrďte cutover.
Nástroj nepřepíná autoritu během importu a žádnou akcí nedeployuje. Proveďte
nejdříve celý postup na izolované kopii projektu a node-local CMS stavu.
Nezaměňujte node-local SQLite journal za obnovitelný projektový index a nekopírujte
credentials do projektového Gitu. Zálohy obsahující credentials chraňte jako původní stav.

CLI: `python3 -m spikes.publication_migration --help`. Všechny akce vyžadují
`--node <node.json> --state <cms-state> --project <UUID> --site-set <UUID>`.
Používejte stejný náhodný site-set UUID po celý import a uchovejte requests/receipts.

1. `--action preview --expected-head <HEAD> --reference-output <legacy-dist/sites>`:
   ověřte zdroj, hostnames a bajtovou paritu. Uložte `migration_sha256`.
2. `--action import --expected-head <stejný-HEAD> --operation-id <UUID>
   --digest <migration_sha256> --confirm`: uloží nativní projektové artefakty,
   privátní zálohu a origin. Nepotvrzuje veřejnost ani deployment.
3. V projektu prohlédněte přesné importované vydání a samostatně je schvalte.
4. `--action cutover-preview --migration-operation-id <import-UUID>`:
   zkontrolujte nový plán a uložte jeho `cutover_sha256`.
5. Pouze po explicitním souhlasu s přepnutím použijte `--action cutover
   --migration-operation-id <import-UUID> --digest <cutover_sha256> --confirm`.
   Transakce převede jediného lokálního writera na projekt. Cloudflare se nezmění.
6. Případné nasazení potvrďte samostatným externím plánem v projektovém panelu.

Neprázdný legacy katalog vyžaduje ruční převod zdrojů přes nativní public-selection;
import jej nesmí automaticky prohlásit za schválený pro internet.

## Obnova a rollback

Po pádu opakujte původní request se stejným operation ID a původním digestem.
Neměňte jeho tělo a nevytvářejte nové ID jako obcházení nedokončené operace.
Projektové zápisy obnovuje standardní Workspace journal. Již committed release
se nerenderuje z nových vstupů. Stav authority přechodu je v provozní DB a intent
v `publication-migrations/<operation-id>/intent.json`; neodstraňujte je ručně.
Nedokončený přechod blokuje další writer do dokončení recovery.

`--action rollback --migration-operation-id <import-UUID> --confirm` je samostatně
potvrzený návrat lokální autority ke stále zachovanému legacy stavu. Nástroj
ověřuje zálohu, nezměněný legacy zdroj, projekt a vlastnictví přechodu. Při driftu
zastaví a vyžádá ruční review. Rollback nikdy nevrací veřejný obsah u poskytovatele.

Prepared provider operaci lze po novém ověření dokončit původním ID nebo explicitně
zrušit, pokud nebyla odeslána. Dispatching/unknown vyžaduje reconciliation; neopakujte
upload automaticky. Pozorovaný shodný obsah není důkaz, že konkrétní request uspěl.
Při ztrátě journalu/credentials obnovte konzistentní privátní node-local zálohu;
projektový Git tuto provozní autoritu nenahrazuje.

Technické hranice a důkazy viz [kontrakt](publication-model-a-contract.md)
a [ADR 0091](adr/0091-project-publication-model-a.md).


## Hromadná správa

Záložka **Hromadné akce** nabízí výběr více webů a knihovny, kontrolu proti
aktivnímu vydání a společnou aktualizaci s jedním potvrzením. Nevybrané weby
převezme ze současné publikace. Postup a stav ověření:
[hromadná kontrola a aktualizace](publication-bulk-actions.md).
