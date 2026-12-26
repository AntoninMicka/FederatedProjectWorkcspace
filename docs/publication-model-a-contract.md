<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# Publikační model A — implementovaný kontrakt k review

Stav: implementace ve feature větvi; lidská akceptace a produkční cutover nejsou doložené.
Rozhodnutí k přijetí: [ADR 0091](adr/0091-project-publication-model-a.md).
Rozsah zahrnuje jediný kurátorovaný projekt a původní tři weby. Model B,
DNS delegace, nové domény ani změny produkčního routování nejsou součástí.

## Autority a schémata

Projektový Git vlastní konfiguraci, šablonu, zmrazené vstupy, přesné assety,
manifesty a schválení. Zápisy používají Workspace.transact, očekávaný HEAD,
journal a CAS. Modul renderuje dodané vstupy a do projektu nezapisuje.
SQLite projektový index je obnovitelná projekce commitu. Provozní journaly,
credentials a cílový binding zůstávají na uzlu mimo synchronizovaný Git.

Každý kontrolovaný záznam používá standardní layout
`artifacts/<uuid>/metadata.json` + `publication.json`. Každý asset a šablona
jsou samostatné artefakty s jedním obsahovým souborem. Uzavřený validátor
`spikes/publication_schema.py` odmítá neznámé verze a pole. Všechna schémata
mají navíc `schema` a `id`:

| Schéma | Další pole |
| --- | --- |
| `fpw-publication-site-set-v1` | `project_id`, `title`, `portal_id`, `config`, `renderer`, `template`, `catalog`, `origin` |
| `fpw-publication-input-v1` | `project_id`, `site_set_id`, `snapshot`, `input_digest` |
| `fpw-publication-release-v1` | `project_id`, `site_set_id`, `input_id`, `input_digest`, `release_id`, `manifest`, `asset_ids` |
| `fpw-publication-build-v1` | `project_id`, `site_set_id`, `release_artifact_id`, `release_id`, `input_digest`, `generated_by`, `generated_at`, `operation_id` |
| `fpw-publication-release-approval-v1` | `project_id`, `site_set_id`, `release_artifact_id`, `release_id`, `input_digest`, `approved_by`, `approved_at`, `operation_id` |
| `fpw-publication-release-revocation-v1` | `project_id`, `approval_id`, `revoked_by`, `revoked_at`, `reason`, `operation_id` |
| `fpw-publication-public-selection-v1` | `source_project_id`, `recipient_project_id`, `site_set_id`, `source`, `range`, `projection`, `scope`, `output_proof`, `approved_by`, `approved_at`, `operation_id` |
| `fpw-publication-selection-revocation-v1` | `source_project_id`, `selection_id`, `revoked_by`, `revoked_at`, `reason`, `operation_id` |

Site-set `config` přebírá sites v2; vedle standard a legacy proof-of-idea
přijímá reviewovanou proof-of-idea-original výhradně pro proofofidea.cz/profile.
Společná připnutá šablona obsahuje generic template a přesný uživatelův originál
za pevným oddělovačem; legacy render zachovává původní výstup. Prázdný katalog
nepřidá k originálu nové bloky, explicitně vybrané veřejné položky ano.
Podrobnosti: [původní předloha](publication-reference-comparison.md).
Site-set `catalog` obsahuje explicitní source-selection
reference, autorizační piny a cílové hostnames. Renderer připíná modul, verzi
a runtime allowlist. Šablona připíná projektový artefakt, hash a velikost.
`origin` je historické pozorování původu, nikoli nově udělené oprávnění.

Generic editor/import nemůže vytvořit účinné schválení. Účinnost build,
approval a selection vyžaduje nativní receipt, shodu přesných committed bajtů
a jejich přítomnost v historii projektu. Lokálně známé nativní commity nesmí
být skryty rollbackem HEAD. Na novém uzlu samotný JSON s actor ID nezakládá
provozní důvěru; importovaný approval bez lokálního nativního důkazu nestačí.

## Čtyři identity

1. `input_digest`: kanonický snapshot konfigurace, šablony, rendereru,
   routování, explicitních veřejných projekcí a jejich provenance pinů.
2. `release_id`: hash manifestu přesných souborů včetně cest, velikostí,
   MIME typů, SHA-256 a input digestu. Neobsahuje operation ID ani čas schválení.
3. Release approval: samostatný neměnný projektový záznam přesného release;
   vyžaduje nativní build attestation. Nový build stejných vstupů může použít
   stejné assety/release, ale má samostatný záznam build operace.
4. Provider operation ID a preview hash: přesný externí plán se scopem projektu,
   platným approval, bindingem a jeho policy revizí. Schválení obsahu není
   potvrzením této externí operace.

Snapshoty release jsou atomicky materializované do content-addressed cache.
Před uploadem se kontroluje úplná sada souborů i každý bajt; transport dostává
zachycené ověřené bajty. `dist/sites` je jen kompatibilní odvozený výstup.
Cache lze obnovit z projektových assetů bez opětovného renderování.
Symlinky, další nepopsané soubory a změny hashů se odmítají.

## Veřejné zdroje a soukromí

Public metadata, čitelnost přes vztah ani účel output samy neopravňují internetové
použití. Zdrojový správce vytváří public-selection nad přesným veřejným výstupem
s nativním output proof. Scope `catalog-projection-only` schvaluje pouze explicitní
pole name, description, HTTPS url, kind a updated. Celý source range slouží
kontrole integrity zdroje; nedává licenci publikovat jeho tělo. Selection je
určena konkrétnímu recipient projektu a site-setu. Revokace je append-only.

Resolver kontroluje aktuální cestu oprávnění, aktuální metadata a nezměněný pin
před čtením i před dalším použitím. Katalog kandidátů nevrací soukromá těla.
Generátor 0.5.0 dostává explicitní projekce a v tomto režimu vůbec nenačítá
legacy registry. Legacy režim zůstává kompatibilní.

Odvozené input/release/build/asset artefakty dědí nejsilnější privacy konfigurace
a šablony. HTTP nezpřístupní local-only ani při replay receipt. Public approval
může výslovně uvolnit projektové renderované assety; confidential/local-only
vstupy vyžadují předchozí samostatné privacy review. Neuvolňuje raw zdroje.

## Provozní autorita a recovery

Node-local `publication-deployments.sqlite` je autoritativní provozní journal,
nikoli projektový index. Tabulka `publication_target` vlastní jediný target
portálu main: project/site-set, přesné allowed hostnames, deployer node,
binding hash, policy revision a mode legacy/project. Změna obsahu a správa
provider credentials mají oddělená oprávnění. Připojení nedává DNS práva.

| Hranice pádu | Obnova |
| --- | --- |
| Zmrazené vstupy před renderem | Stejný operation ID obnoví přesný snapshot |
| Asset cache před projektovým commitem | Cache není autorita; opakovat native zápis přes journal |
| Ref commitnut, index nedokončen | Native recovery obnoví index z committed HEAD a receipt |
| Provider prepared, dosud neodesláno | Ověřit scope/role/approval/binding znovu; pokračovat původním ID nebo explicitně zrušit |
| Provider dispatching/unknown | Žádný automatický retry ani nové ID; reconcile pozorovaný stav |
| Výslovně uzavřený unknown | `closed-unverified`, zachovaný původní request/error a unknown outcome; nový preview a samostatné potvrzení deploye |
| Target commitnut, migration receipt chybí | Legacy i project deployment čekají na dokončení migration recovery |

Reconciliation rozlišuje `content_observed_current` od `operation_effect_proven`.
Shodný pozorovaný obsah není důkaz příčiny konkrétního dřívějšího requestu.
Target i externí operace používají společný lock; neúplná operace blokuje změnu
bindingu. Chybějící provozní DB při existujícím bindingu je chyba obnovy.

## Migrace a rozhraní

[Provozní návod](project-publication.md) popisuje oddělený preview/import,
public approval, cutover-preview/cutover a rollback. Žádný migrační endpoint
nedeployuje. Backup konzistentně kopíruje SQLite a zachovává práva souborů;
credentials zůstávají jen v privátní node-local záloze. Import vyžaduje přesnou
bajtovou paritu. Neprázdný legacy katalog se automaticky nepovýší na nový grant.

Request-scoped API má prefix `/v1/project-publication/`; endpointy:
status, save, preview, release-preview, generate, approve, revoke,
public-selection, candidates, target/configure, deployment/{status,preview,
confirm,cancel}, migration/{preview,import,cutover-preview,cutover,rollback}.
Project čtení/zápis, manage oprávnění a node-admin se vyhodnocují odděleně.
Externí potvrzení znovu ověřuje aktuální scope těsně před dispatch.

Dne 25. 12. 2026 uživatel výslovně povolil pokračovat celou etapou A v jediné
feature větvi bez průběžných merge. Kanonický plán zůstává ve Workspace pod
PUB-A. Toto není souhlas s produkčním cutoverem, deploymentem, commitem nebo merge.

## Navazující rozšíření PUB-CONTENT-01

Projektový site-set nyní může deklarovat také další návrhové domény, nejen
původní tři adresy modulu. Deklarace nedává oprávnění měnit DNS nebo aktivní
routing; explicitní node-admin target a přesné schválení vydání zůstávají
samostatné. [Editor a správa domén](publication-domain-management.md) přidávají
strom v hlavním sidebaru, strukturované položky a deklarativní dynamické seznamy.
Candidate stránky a seznamy vstupují do stejného nativního preview/generate/
approve/deploy jako kořenové prezentace. Input snapshot obsahuje jejich projekci,
metadata hashe a obrazové piny, nikoli base64 kopie originálů. Routing obsahuje
přesný seznam kořenových a candidate adres. Hold je samostatný lokální náhled,
ne veřejný release. Po změně stránek, seznamů, obrazu či privacy je nutné nové
sestavení a kontrola před schválením. Schválení zveřejňuje pouze přesné odvozené
assets; produkční cutover a DNS operace se potvrzují odděleně.

## Dynamická knihovna sdílených prvků

[Hlavičky, zápatí, loga a seznamy](publication-shared-content.md) mají stabilní
identity a vlastní obsahovou doménu. Stránky načítají aktuální zveřejněnou
projekci za běhu. Na stránkách s novým runtime změna sdíleného obsahu, vzhledu,
chování i přiřazení vyžaduje publikovat jen knihovnu. Změna vlastního obsahu
a jednorázový přechod na nový layout/runtime vyžadují publikovat danou stránku. Manifest vydání popisuje přesné soubory včetně
loaderu a JSON, nikoli neměnný budoucí vzhled stránky s dynamickými referencemi.
Historie prvku je volitelná a není veřejným endpointem. Aktualizace knihovny
zachová ostatní publikované domény ze stávajícího přesného vydání.
