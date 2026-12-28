<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# Veřejný katalog reuse

PROJECT-SEARCH-01 — oprava časového limitu **adapt/reuse**: původní
`ProjectRelationResolver.catalog/pin/read` sdílí ověřený graf a neměnné
snapshoty pouze uvnitř jednoho `read_batch`. Před vydáním výsledku se čerstvě
ověří přístup, celý graf/HEAD/pending stav a použité publikační doklady.
Stejnou cestu používá otevření nalezeného místa. **Reject:** zvýšení timeoutu
jako náhrada odstranění opakovaných scanů, persistentní přístupová cache,
vynechání závěrečné autorizace nebo nový index/writer. Obnova zůstává podle
ADR 0003/0022. [Rozsah a regrese opravy](docs/project-search-contract.md#oprava-opakované-validace-grafu).

PROJECT-SEARCH-01-E **adapt/reuse**: průběžná autorizace resolverů a původní
Git/Index recovery zůstávají autoritou. TaskOutcomes/ChatService nyní kontrolují
aktuální projektový přístup a síťovou privacy i při čtení uloženého výsledku;
local-only task historie se nepřenáší do webového pokračování. **Reject:**
cache jako oprávnění, index jako journal, nové persistentní vrstvy a tiché
vracení starých výsledků po ztrátě přístupu. Důkazy a hranice:
[bezpečnost hledání E](docs/project-search-contract.md#oprávnění-privacy-a-recovery-e).

PROJECT-SEARCH-01-D **adapt/reuse**: ProjectSearch, request-local ChatService,
ContextBuilder, explicitní task plan, registr rolí, OllamaRuns a společný
stream/cancel lifecycle. Providerově neutrální deklarace `project_search`
má první podporovaný continuation adaptér pro Ollamu; ostatní kombinace se
viditelně odmítají. Žádný nový store ani provider klient. **Reject:** skryté
přepnutí na web, automatický placený retry, volba cizího project ID modelem
a použití nalezených pasáží bez nového manifestu a autorizace. Hranice:
[projektové hledání D](docs/project-search-contract.md#modelový-nástroj-d).

PROJECT-SEARCH-01-A **reuse/adapt — návrh**: validované čtení Projects/Workspace,
relační Index, Sources, CrossReferences, ProjectRelationResolver, inertní textové
projekce náhledu a PDF, ContextBuilder a rozpočty web/research workflow.
Index dnes nemá fulltext obsahu. **Reject:** druhá datová autorita, povinná
vektorová DB/embeddings, automatický OCR a obcházení autorizace resolverů.
Nový externí kód ani závislost se nepřebírá. Rozsah, pokrytí formátů a recovery:
[kontrakt projektového hledání](docs/project-search-contract.md).

PROJECT-SEARCH-01-B **adapt/reuse — implementace služby**: katalog/pin/read
ProjectRelationResolver, živé explicitní CrossReferences a původní Workspace
rebuild indexu. Hledání používá ověřený Git snapshot bez nové persistentní
projekce. Adaptuje inertní HTML a PDF extrakci; zachovává limity a viditelné
nepokrytí. Nový writer ani externí závislost nevzniká; HTTP/LLM integrace je
další samostatný rozsah stejné dávky.

PROJECT-SEARCH-01-C **adapt/reuse**: ProjectSearch a opětovná autorizace pinů,
request-local identita/scope ChatService, společný desktop/web shell a původní
HTTP admission. Samostatný čtecí dialog uchovává rozepsaný editor; zobrazení
pasáže používá inertní text a Unicode offsety, nezavádí editor ani writer.
Reject: přepnutí zdrojového projektu kvůli náhledu, klientem volená privacy
boundary a záměna chyby hledání za prázdný výsledek. Persistentní vrstvy ani
crash boundaries se nemění. Rozsah: kontrakt projektového hledání výše.
Laboratorní pozadí **reuse** dodaný reviewovaný skript a rasterové podklady,
sdílený layout, nativní piny, CAS/journal a immutable vydání. **Adapt:**
kompozice pro jednu doménu, statický náhled a ovládání pohybu. **Reject:**
obecný upload spustitelného kódu, vypnutí sandboxu a ruční druhá kopie živého
webu mimo projekt. [Kontrakt a obnova](docs/publication-domain-backgrounds.md).

Archivní varianta **adaptuje** stejnou integraci přes dvě uzavřené reviewované
sady cest, hashů a klientského API. **Reuse:** původní renderer, nativní piny,
ovládání pohybu, statický náhled a journal. **Reject:** druhý nezávislý writer,
změna stávajících laboratorních cest a přijetí libovolného JS z nového ZIPu.

Halové varianty osmi poddomén **adaptují** stejný kontrakt pozadí: uzavřené
sady hashů, rozměrů a nastavení `auto/dim/x`. **Reuse:** původní dodané
skripty a obrazy, nativní piny, společný layout, inertní náhled, CAS/journal.
Hromadný import a výběr používají stejné transakce; nevzniká druhý writer.
**Reject:** směšování profilů, doplňování chybějících vrstev podle domněnky,
volný upload spustitelného kódu a zapnutí skriptů v editoru.

Redakční přehledy **adaptují** stávající stránková metadata, routování a
sdílený layout. **Reuse:** zdrojové piny, úplná transakční validace, CAS,
journal a přesná vydání. Hromadné uložení používá shodný validátor jako
individuální editor. **Reject:** druhý katalog URL, datum buildu jako důkaz
věcného ověření a redakční stav jako oprávnění k publikaci. Privilegované
editační komponenty roadmapy se do veřejného katalogu nepřenášejí.
[Kontrakt, přístupnost a obnova](docs/publication-studies-audit.md).

Mapa Brainstormu **adaptuje** nativní stránkové záznamy, routování a sdílený
layout. **Reuse:** serializovaný CAS/journal, připnutá projekce, přesné vydání
a inertní náhled. **Reject:** druhý CMS, libovolný JS z redakčního archivu a
přenesení privilegovaného editoru roadmapy do veřejného webu. Malé SVG a
progresivní klientská vrstva mají uzavřený datový kontrakt a čitelný seznam.
[Kontrakt, přístupnost a obnova](docs/publication-brainstorm.md).

Nastavitelné velikosti **adaptují** stávající Git preflight, validaci snapshotu
a manifesty vydání. **Reuse:** shodná politika při čtení a zápisu, původní
CAS/journal a immutable identity. **Reject:** limity přebírané z projektu,
neomezené alokace a zaměnění velikosti jednoho assetu za součet vydání.
Podrobnosti a hranice obnovy: [limity prostředků](docs/resource-limits.md).

Konsolidace galerií **adaptuje** stávající generování přesného vydání:
stejná PNG z předchozích vydání téhož celku znovu používá podle hashů a přesné
shody bajtů při zachování soukromí. **Reuse:** původní odvozené assety,
manifest a native CAS/journal. **Reject:** kopie obrázků pro každou novou URL,
reuse původních zdrojů jako veřejných výstupů, mazání historie a zvyšování
limitu snapshotu. Hranice obnovy se nemění. [Kontrakt](docs/publication-page-routing.md#opětovné-použití-obrázků-při-přesunu).

Stránkové cesty, přesuny a aliasy **adaptují** stávající projektové záznamy,
`PublicationPages`, scoped publikaci a host-routed Worker. **Reuse:** nativní
CAS/journal writer, UUID/piny/historie, přesné vydání, provider reconciliation
bez redispatch a existující reviewovaný renderer přes izolovanou projekci.
**Rewrite:** malý hostitelský adaptér pro cesty a immutable mapy přesměrování.
**Reject:** změny rozpracovaného checkoutu modulu, kopie textu pro aliasy,
druhý CMS store, automatické DNS a přímé Git zápisy. Nový externí zdroj se
nepřebírá. [Kontrakt a crash boundaries](docs/publication-page-routing.md).

Nativní Cloudflare Web Analytics **adaptuje** projektový přehled návštěvnosti,
autorizaci, node-local přiřazení cíle a současný CSV/browser panel. **Reuse:**
stávající Cloudflare HTTPS transport, jeho timeout/velikost/redirect ochrany
a uzlové credentials. **Rewrite:** malý read-only GraphQL adaptér pro odlišný
envelope, scope hostnames, limity datasetu a označené top seznamy. **Reject:**
nový credential store, kopírování externího klienta, převod HTTP požadavků na
návštěvníky, automatické založení D1 nebo zapnutí sběru při otevření panelu.
Zdrojová soukromá inventura neobsahuje ověřený ekvivalent tohoto projektového
kontraktu. [Rozsah a recovery](docs/publication-analytics.md).

Hromadné publikační akce **adaptují** stávající `publication_scope`,
`PublicationWorkflow.prepare/confirm/status/cancel` a přesný release manifest.
**Reuse:** jeden CAS/journal writer, stejné schvalování, zachování baseline,
provider prepared/unknown a read-only reconciliation, současné UI admission.
**Reject:** klientská smyčka samostatných publikací, druhý deployment journal
a automatický redispatch nejasného pokusu. Read-only kontrola používá stejný
reviewovaný renderer do dočasného adresáře. Rozsah a recovery:
[hromadné akce](docs/publication-bulk-actions.md).

Návštěvnost publikovaných webů **adaptuje** ověřený vzor anonymního denního
počítadla v uživatelem poskytnutém lokálním projektu: atomický SQL UPSERT a
neodesílané denní značky v sessionStorage. **Reuse:** stávající host-routed
Worker, Cloudflare transport, node-local credentials, deployment writer,
preview/confirmation a recovery podle ADR 0091. **Rewrite:** vlastní malé
rozšíření pro izolaci projektů, více webů a Workspace přehled; původní průzkum,
kontakty ani jeho credentials se nekopírují. **Reject:** visitor ID, ukládání
IP/user-agentu a veřejné statistické API. Soukromý lokální zdroj není označen
za veřejnou externí komponentu. Kontrakt:
[návštěvnost](docs/publication-analytics.md).

Centrální aktualizace publikační knihovny **adaptuje** `SharedContent.render`,
stávající DOM loader a omezené same-origin aliasy Workeru. **Reuse:** veřejná
projekce, scoped vydání se zachováním ostatních domén, immutable manifest,
nativní journal/CAS a provider reconciliation podle ADR 0091. **Reject:**
kopie knihovny v každém webu, nový CMS store a automatické přepisování již
vydaných HTML. Důvod: společné CSS, JavaScript a mapování slotů musí jít vydat
jednou přes knihovnu. Nový externí zdroj se nepřebírá. Kontrakt:
[sdílená knihovna](docs/publication-shared-content.md).

Prodloužení IDE připojení z obou stran **adaptuje** stávající `IdeBridge`
SQLite writer, kontrolu účtu/vlastníka, signed discovery, SecretStorage a
stejný sync nad zachovanými relacemi. **Reuse:** serializovaný bridge HTTP
owner a očekávaná expirace pro bezpečné opakování. **Reject:** přeinstalace
jako obnova, automatické prodlužování a obcházení odvolání přístupu.
Nový externí zdroj se nepřebírá. Scope a recovery:
[ADR 0060](docs/adr/0060-local-file-ide-bridge.md#prodloužení-připojení-z-obou-stran-8-12-2026-rozšíření-062).

Strukturované doplnění roadmapy **adaptuje** detekci `roadmap_append_context`
pro české formulace a blokový průchod i tvorbu hlavního seznamu úkolů
ze zdroje v režimu celého dokumentu lokální Ollamy. **Reuse:** autorizovaný Markdown
Context Manifest v2, registr rolí, kanonický `markdown_patch`, validátor grafu,
náhled a potvrzený nativní writer. Aplikace serializuje typy a odsazení nových
položek z uzavřených modelových dat. **Reject:** odhadování typů v neplatném
textu, přepis původních úkolů při doplňování a automatický modelový retry.
Rozsah a recovery: [doplnění úkolů](docs/roadmap-task-additions.md).

Ochrana souborů a výslovná výjimka AI úpravy **adaptují** stávající
`Artifacts.save`, `PlanItems.save`, Julia/presentation writery a
`Workspace.transact(allow_privacy_relaxation=...)` z původního importního
průchodu. **Reuse:** stejné metadata třídy, Context Manifest, task plan digest,
potvrzení diffu, CAS a journal recovery. **Reject:** globální bypass,
automatická reklasifikace zdrojů a druhý persistentní store. Důvod a crash
boundaries: [ADR 0089](docs/adr/0089-explicit-document-privacy-review.md).

CHAT-SUBMISSION-RECOVERY-01 **adapt**: existující soukromý `TaskOutcomes`
SQLite journal doplněný o typovanou evidenci před dispatch, nikoli nový
projektový store. **Reuse:** SQLite ownership, `TaskWork` identita/přístup,
privacy gate `TaskActivities`, stávající `/v1/tasks/list` a inertní renderer.
**Reject:** automatické opakování modelu, zvýšení tokenového rozpočtu,
browser-only persistence závislá na originu, raw výjimky v logu a mazání
nového promptu pozdní odpovědí. Oprava nepřidává obecné externí čtení
projektových artefaktů. Hranice a ověření:
[obnova odeslaného zadání](docs/chat-submission-recovery.md).
Navazující konflikt privacy **adaptuje** původní pre-dispatch a potvrzovací
kontroly `task_file_edit`: typovaný důvod, společná HTTP/stream odpověď a
výslovné zúžení formuláře na cíl a zadání. **Reuse:** společný editor,
kontrola roadmapy a původní potvrzený nativní writer. **Reject:** automatické
snížení privacy, přeznačení cíle, tiché odebrání vstupů a automatický retry.

PROJECT-RELATIONS-01-A **reuse/adapt — návrh**: `Projects`,
`CrossReferences.authorize/live`, `reference_schema` (source pin, purpose output),
`ArtifactSharing`, `Administration`, Workspace/journal a Context Manifest.
Existující runtime vyžaduje oprávnění ke zdroji a explicitní per-artifact
share; nenaplňuje implicitní projektovou hierarchii. **Reject:** generování
share pro každý soubor, kopie zdrojů v indexu příjemce, vypnutí zdrojové
autorizace, neorientovaný průchod celou komponentou a druhý projektový writer.
Nový řízený registr, souhlasy obou konců a odvozená větev resolveru jsou
navrženy v [ADR 0089](docs/adr/0089-project-relations-and-derived-read-access.md),
jejich implementace zůstává B–F. Ověřená lokální inventura nedává důvod
k převzetí externí komponenty; nevzniká nová závislost.

Obnova task-work F **adaptuje** původní `TaskActivities.finish` a lokální
finalizaci `TaskRecords`; **reuse:** `Workspace.receipt`, validovaný Git
snapshot, `ChatThreads.get_turn`, capability a nativní operační zámky.
Request-local observer před `Workspace.transact` uloží pouze otisk skutečného
nativního požadavku; nezakládá druhý journal. **Reject:** opakování provideru,
úspěch podle samotného UUID, automatické potvrzení nabídky a nový projektový
commit během čtení stavu. Rozsah a hranice: [ADR 0088](docs/adr/0088-task-work-context.md).

Oprava souběhu IDE discovery **adaptuje** existující action-based HTTP/browser
admission a transport rozšíření. **Reuse:** `Projects.plan_view`, nativní
projektové/SQLite zámky, původní kontrola credentials a přesný pre-dispatch
retry. **Reject:** druhý writer, zvýšení timeoutů/workerů a automatické
opakování neurčitého zápisu. Rozsah a recovery:
[IDE discovery ownership](docs/http-concurrency-ownership.md#ide-connection-discovery-contention).

Aktuální nástroje a čtení při synchronizaci **adaptují** existující Git
snapshot, `Workspace.attach`, původní journal owner, reporting validátory,
čistou funkci `pinned`, blokový editor a poolový read-only export. **Reuse:**
nativní writer/CAS/recovery, report editions a existující bounded HTTP pool.
**Reject:** články jako Podklady, dvojí UI varianty, dlouhá validace pod
writer zámkem, per-blokové znovuotevírání Workspace a navýšení timeoutů.
Soukromá inventura nedává důvod přebírat externí implementaci. Rozsah,
crash boundaries a omezení:
[monitoring read isolation](docs/current-monitoring-read-isolation.md).


Změnové otisky automatické synchronizace **adaptují** podepsané katalogové
požadavky, TLS pinning, původní sync journal a přesný replay. **Reuse:**
normalizovaný inventář chatů, poolový portable filtr a read-only Git handle.
**Reject:** mtime jako autorita, druhý writer/journal, vypnutí sémantické
validace a potvrzování novějších dat starým ACK. Lokální inventura nedává
důvod k přenosu externího kódu. Protokol, kompatibilita a crash boundaries:
[ADR 0081](docs/adr/0081-complete-project-data-sync.md).


Příjem nové sync operace **adaptuje** původní `_apply`: po první úplné
validaci používá v témže volání privátní publikační část se stejnými bajty,
opětovnou kontrolou integrity a živých oprávnění. **Reuse:** receive zámek,
Workspace/CAS a původní journal/recovery. **Reject:** druhý průchod totožné
Git historie v jednom příjmu, cache mezi requesty a veřejný přepínač
pro vypnutí validace. Scope: [ADR 0081](docs/adr/0081-complete-project-data-sync.md).
Stejné ověřené Git bajty se mohou vrátit původnímu peeru jako odpověď pouze
v téže operaci a při shodě projektu, identit/fingerprintu, scope a všech
aktuálních ref/head pod writer zámkem. Jiný stav používá původní exportní
validaci; chaty/pooly se tímto způsobem necacheují.

Dokončený content-sync replay **adaptuje** stávající inbound journal,
přesnou shodu požadavku a oddělení validace payloadu od průchodu Git historií.
**Reuse:** podpisy a původní lokální identita, současný branch scope, mapování
chatů, pool validátor a receive zámek. **Reject:** neověřená obecná cache,
nový formát/journal, změna odpovědi pod stejným ID a automatický retry.
Oprávnění a recovery: [doplnění ADR 0081](docs/adr/0081-complete-project-data-sync.md).

HTTP oprava z 9. 11. 2026 **adaptuje** existující bounded admission,
browserové Web Locks, read-only autentizaci, katalog Git snapshotů a vzor
uzlového `flock`. **Reuse:** Workspace writer/journal/CAS, sync replay,
prezentační sessions a shutdown. **Reject:** druhý writer/job journal,
plošné odstranění zámku, navyšování timeoutů/workerů a automatické retry.
Rozsah inventury, vlastnictví a crash boundaries:
[HTTP concurrency audit](docs/http-concurrency-ownership.md).

Vestavěná diagnostika synchronizace a rezervace webového UI **adaptují**
stávající bounded HTTP pool, administrační oprávnění, read-only autentizaci,
panel sdílení a původní sync lifecycle. Pozorování používá stdlib
`ContextVar`, omezenou paměťovou mapu a bezpečný logger služby. Nový daemon,
druhý writer, diagnostická databáze a automatický retry jsou **reject**;
soukromá inventura nedává důvod přebírat externí implementaci.
Hranice a recovery: [ADR 0050](docs/adr/0050-bounded-http-monitor-concurrency.md).

`F-M5-FULL-DATA-SYNC-01` **reuse/adaptuje** nativní bundle transport,
`validate_history`, reportingové `validate_git`, původní peer/branch policy,
sync journal a Workspace CAS/Index recovery. Stejný přesný bundle se sémanticky
ověří v izolovaném object store při exportu i příjmu; nevzniká druhý writer,
DB ani payload formát. Hidden ref neznamená dostupný přenesený vstup.
Explicitní `ConflictResolution` zachovává doménové review a historii.
Nový transport, přepis konfliktu a implicitní execute grant byly **reject**.
Dosavadní veřejná/soukromá inventura nedokládá další potřebnou implementaci;
externí kód se nepřebírá. Scope/recovery:
[ADR 0081](docs/adr/0081-complete-project-data-sync.md).

Katalog verzovaný v Gitu obsahuje technologie, komponenty tohoto workspace a pouze externí zdrojové repozitáře s ověřenou veřejnou dostupností.

MON-08, samostatné bloky a pooly **adaptují** Reporting/Workspace revize,
source connector, RSS transport a HTTP validátory, izolovaný evaluator,
ContextBuilder, existující backend run journal a podepsaný federation exchange.
Nová autoritativní kolekce mimo Git synchronizuje logické množiny, nikoli SQLite
soubor či místní granty. **Reject:** nový Git writer, RSS leader, implicitní
modelový dispatch a přepis starších sledování. Hranice a recovery:
[ADR 0082](docs/adr/0082-composable-monitoring-and-message-pools.md).

MON-08-10 **reuse/adaptuje** Reporting/Workspace transakce a CAS receipts,
původní RSS a reporting journal, již existující worker locks, pool set-union
import a společný formulářový renderer. Přesný původní náhled je frozen
migration intent; podpůrné SQLite se nekopíruje. **Reject:** druhý Git writer,
přepis původní historie, odhad RSS URL z obecné stránky, zploštění reportového
řetězce bez explicitního mapování a automatická aktivace nových bloků.
Scope/recovery: [ADR 0083](docs/adr/0083-one-time-monitoring-migration.md).

## Externí zdrojové repozitáře

Zatím žádné. Před zařazením uvést veřejnou URL, ověřit přístup bez přihlášení a zaznamenat licenci, revizi a důvod reuse/adapt/reject. Samotná veřejná dostupnost neznamená oprávnění k převzetí kódu.

Soukromou lokální inventuru drží volitelný soubor `REUSE_CATALOG.private.md`, ignorovaný Gitem. Jeho absence v čerstvém klonu je očekávaná. Lokální cesty, neveřejné názvy repozitářů a podrobnosti jejich posouzení se do verzovaných dokumentů nepřenášejí.

## Technologie a závislosti

| Kandidát | Stav | Účel | Co zbývá ověřit |
| --- | --- | --- | --- |
| Git CLI | adapt (výchozí adapter, ADR 0005) | Referenční storage a Workspace; reuse wrapperu, vlastní staging a compare-and-swap podle ADR 0003 | Produkční izolace, autentizace, cílové balení |
| libgit2 / C++ | evaluate (PoC validated) | Ověřená alternativa, `spikes/libgit2/probe.cpp`, ADR 0005 | Runtime 1.9.1 dostupný; chybějící dev headers rozbaleny do /tmp. Produkční port Workspace, cílové balení a TLS/SSH neověřeny |
| Python stdlib SQLite | adapt (M0/M1 PoC) | Obnovitelný relační projektový index (`spikes/storage.py`, ADR 0022) a oddělený autoritativní lokální journal rozpracovaných operací (`spikes/journal.py`), viz ADR 0002 | Koordinace ověřena v Workspace (ADR 0003); ověření metadat/vztahů ve [WORK_LOG](WORK_LOG.md#f-m1-index-01--relační-projekce-projektového-indexu--2026-09-15), zbývá produkční integrace, výkon a paměť na Turrisu |
| PyYAML 6.0.3 | approved | Omezený frontmatter parser v M0 | Produkční release: doplnit evidence licenčních textů/notice pro všechny distribuované třetí strany; aktuálně je pro PyYAML 6.0.3 v M1 audit potvrzen jako MIT-approved (2026-09-10). |
| Segno 1.6.6 | reuse (presenter PoC) | Lokální QR kontaktů, čistý Python bez dalších runtime závislostí; [veřejný upstream](https://github.com/heuer/segno), BSD-3-Clause, dostupnost a licence ověřeny 2026-09-26 | Cílové systémové balení; knihovna se nekopíruje do zdrojů projektu |
| Qt / WebView | candidate | Desktopový obal sdíleného UI | Distribuce, IPC, paměť |

Nad rámec komponent najdeš evidenci compliance závislostí v [docs/legal/DEPENDENCIES.toml](docs/legal/DEPENDENCIES.toml).

Žádná komponenta zatím nemá schválený produkční status reuse. Licence a verze závislostí zaznamenat před zařazením do distribuované aplikace.

IDE-QUEUE-UX-01-D **adaptuje** stávající připnutý manifest ADR 0062,
`queue.scope` a bezpečný detail sidebaru. Navigace používá pouze povolený
příkaz pro otevření detailu; skripty zůstávají vypnuté. Druhý export dokumentů
ani další persistentní vrstva se nezavádí.

Plan Editor (`NEW-3FC92B851E-TASK-1`) **adaptuje** společný raw editor,
dirty guard, validovaný task graph, `ArtifactHistory` a jediný Workspace writer
podle ADR 0059. Vlastní blok vybrané položky nahrazuje přes přesné textové
hranice; nematerializuje nový task store ani obecný Markdown rewriter.

Pokročilá úprava plánu (`NEW-7FFA8A2B6F-TASK-1`) **rozšiřuje** tentýž `PlanItems`,
validovaný task graph a Workspace writer o vytvoření, závislosti a mazání. Formát
`NEW-…` přebírá z `markdown_patch` jen jako konvenci předpony. **Reject:**
`_insertion_scope` je model-facing LLM rozsah vázaný na dvojici vybraných bloků.

Hledání na žádost modelu (`NEW-FA92ACE959-TASK-3`) **znovu používá** kartu, `SearchRuns`,
budget a recovery řízeného hledání. Hledání u providera (`TASK-1`) rozšiřuje stávající
náhled a run journal. **Reject:** druhý search journal a backendové úložiště výsledků v RAM.

Hlášení Probíhá z IDE **adaptuje** existující zprávu `progress`, review,
`PlanItems.item_span` a nativní journal. Stejný transport nově podporuje
zahájení bez checklistu; řada receipts rozlišuje průběh a dokončení.
**Reject:** zápis do autoritativního plánu přímo z rozšíření a vydávání
hlášení zahájení za potvrzené dokončení. Detail IDE používá stejnou projekci
pracovního stavu jako strom a fronta.

Zahajitelnost závislých úkolů **adaptuje** stejný graf, `assess`, přesuny a
náhled odebrání referencí i `progress` review. Čistý sdílený výpočet odděluje
zahájení od potvrzení dokončení. **Reject:** vlastní pravidla jen v IDE,
automatické zaškrtávání vyřešených předpokladů a druhé úložiště stavů.

Pracovní kontext úkolu (`PLAN-TASK-WORK-01-A/B/C/D`, implementované řezy)
**reuse/adaptuje** `Projects.plan_view`, `dependency_start_blockers`, scoped
`PlanItems`, nativní Workspace journal a stejnou sémantiku progress zápisu
původně v `ide_bridge_panel._changes`. Lokální identita okna/relace je oddělená od
projektového stavu. `TaskWork` používá existující SQLite ownership helpery
a nativní transakci; `plan_progress.mark_in_progress` sdílí přesnou úpravu
bloku s IDE bridge, bez kopírování writeru či falešné IDE session.
Pravý panel B adaptuje existující `renderMarkdown`, stavové badge, guards
neuloženého editoru a lifecycle API. Výběr checklistu používá stejný lokální
CAS/replay store; nevzniká druhý writer splnění ani nový renderer.
Evidence C adaptuje tabulku operací TaskWork pomocí typovaných záznamů,
stabilních event UUID a původních nativních receiptů. Sdílený HTTP wrapper
připojuje kontext před účinkem; NDJSON zachovává jeden event pro celý běh.
Nový writer artefaktů, druhý run journal a ukládání kopií textů jsou odmítnuté.
Záznamy D adaptují tentýž lokální store, operation flock, sidecar artefakty,
`Workspace.transact` a omezený `artifact_preview`. Samostatný JSON kontrakt
používá existující snapshot/transition validaci a zachovává historii revizí.
Nový projektový writer, kopie výsledků do roadmapy a druhý task store jsou
odmítnuté. Nabídka zůstává oddělená od potvrzeného Git artefaktu i task acceptance.
Zápis do textu úkolu **adaptuje** stejný `TaskRecords.run`, scoped `item_span`
a Workspace transakci. Nové komentované záznamy včetně provenance jsou přímo
v textu; původní JSON artefakty zůstávají čitelné pro kompatibilitu.
`task_activity_text.py` adaptuje tentýž writer pro automatické činnosti,
uložené nabídky a replay receipts; SQLite je pouze outbox nedokončeného zápisu.
**Reject:** druhý writer, druhá trvalá databáze historie a kopírování obsahu výsledků.
Přesná projekce validovaného záznamu nemění pracovní signature zadání;
ručně přidaný marker tuto výjimku nezískává. Recovery popisuje ADR 0088.
Připojení existujícího artefaktu **adaptuje** validovaný projektový snapshot,
`TaskRecords.run`, stejný potvrzovací tok a `artifact_preview`. Server odvozuje
output pin z uložených bajtů; událost má vlastní druh `artifact-attach`.
**Reject:** falešná save činnost, kopie souboru a druhý writer příloh. Hranice
pádu zůstávají v původním D a jsou upřesněné v ADR 0088.
Odkazy příloh mezi projekty **reuse/adaptují** `CrossReferences.resolve_input`,
živé granty ADR 0086 a existující `openAttachDialog`. Záznam drží původní pin
místního deskriptoru; skutečný obsah a efektivní privacy určuje resolver.
Renderer přebírá source project ID. **Reject:** druhé URI schéma, prosté cizí
UUID interpretované v cílovém projektu, kopie podkladu a obcházení sdílení.
HTTP(S) odkazy používají inertní DOM a uživatelskou Qt navigační událost.
Řez E **adaptuje** scoped `TaskWork._pin`, původní checklist a explicitní
rozepsanou zprávu. Stávající Context Manifest zahrne přesné bajty jako ad-hoc
vstup s privacy; HTTP activity wrapper ověří digest a zdrojové oprávnění před
dispatchem. `ChatRecords` zůstává autoritou file/thread/turn/run/manifest
provenance. Připojení výsledku přebírá jen doložená ID z tohoto native výstupu.
**Reject:** automatické přidání celého plánu, druhý task/run store, spuštění
modelu při přípravě zadání a nový pokus po unknown. Kontrakt: ADR 0088.
Oprava restartu adaptuje existující vlastněné relace a autentizaci pomocí
readonly historie a explicitního CAS převzetí; neukládá další plaintext
credential ani nezavádí persistentní browser profil. Přímé lidské dokončení
reuse/adaptuje čistý formatter `ide_bridge_panel._changes` a stejný TaskWork
intent/native writer/recovery. Fake IDE report a automatické zaškrtnutí
checklistu jsou odmítnuté.
Roadmapa reuse/adaptuje stejný renderer potvrzených záznamů, validovaný Git
kontrakt, native receipt/diff piny a `artifact_preview`. Read-only projekce podle
projektu/tasku nevyžaduje aktivní relaci; vlastní lokální evidence zůstává
oddělená a její nedostupnost nezakrývá Git záznamy. Nové kopie souborů, task
store, zápisové API nebo automatické převzetí okna jsou odmítnuté.
Pro E/F se přebírají ContextBuilder, chat/run journal a TaskOutcomes jako
autority jednotlivých účinků. **Reject:** druhý plán/stav dokončení, falešná
IDE session pro přímý UI start, připsání pozdního výsledku aktuálně vybranému
tasku a automatické zahájení při synchronizaci. Kontrakt, hranice pádu a rozdíl
návrhu od implementace: [ADR 0088](docs/adr/0088-task-work-context.md).

Stavy plánu a SUM (`NEW-B7B56C4A0B-TASK-1`) **adaptují** `task_graph.py`,
scoped `PlanItems.save`, sdílený desktop/web shell a projekce obou front.
`plan_status_ui.py` používá stávající editor a draft, bez dalšího write
endpointu. **Reject:** druhý registr stavů, implicitní akceptace od agenta
nebo přepis checkboxů při read-only agregaci. Recovery zůstává v existující
Workspace transakci; pravidla zachycuje ADR 0067.

Oprava vnořeného náhledu roadmapy **adaptuje** existující textový
`renderMarkdown` ve sdíleném desktop/web UI. Zásobník odsazení zachovává
rodiče odrážek i přes prázdné řádky; odkazy, diff zvýraznění a inertní text
používají původní cesty. **Reject:** další Markdown knihovna, nový renderer
nebo změna plánovacích dat. Parser grafu navíc poskytuje původní odsazení
popisu jako read-only Markdown projekci; detail znovu používá tentýž renderer
a existující uzly grafu pro navigaci na podúkoly.

Manuály (`NEW-DC6B8DEEF2-TASK-1`) **reuse/adaptují** společný sidebar,
`showWorkspacePage`, ochranu `canLeaveWorkspaceEditors` a bezpečný textový
`renderMarkdown` v `spikes/desktop_ui.py`. Obsah zůstává v existujících
`docs/*.md`; explicitní katalog v `spikes/manuals.py` používají i oba balíky.
Nativní `details/summary` a seznamy poskytují rozbalovací strom okruhů bez
nové UI knihovny. **Reject:** kopie manuálů v projektových artefaktech a nový
editor či write endpoint; čtečka nepotřebuje další persistentní vrstvu.

M0-01 adaptuje existující `spikes/journal.py`, `spikes/storage.py` a jejich testy: zachovává validátor, fsync/recovery a commitovou projekci, přidává trvalý operation record a nadřazený zámek. Rewrite by opakoval ověřený PoC.

Shellový launcher adaptuje existující unittest příkaz a `spikes.check_project`; dočasné demo používá `Workspace`/`Git` přímo. Nevytváří další storage implementaci ani aplikační server.

TEST-EXECUTION-01 **reuse/adaptuje** stávající stdlib `unittest`, shellový
launcher a GitHub Actions matrix. Malý stdlib shard runner pouze projektuje
všechny top-level testovací moduly do izolovaných procesů; nemění jejich
význam ani testovací runtime. Nový framework nebo `pytest-xdist` se nepřidává,
protože souběh uvnitř společného procesu/worktree by oslabil izolaci socketů,
globálního stavu, Qt a recovery scénářů a přidal by zbytečnou závislost.

UX-BACKEND-MODEL-01 a navazující pinning `UX-BACKEND-MODEL-02` **adaptují**
provider-neutral `ModelKnowledgeStore` a
`ModelDiscoveryStore`, `BackendRegistry`/`BackendCapabilities`, stávající
binding stores, `ChatRunChoice`, jediné provider run journals a sdílený
`spikes/desktop_ui.py`, existující tabulkové/dialogové vzory federace a
provider cards/resource schémata z `backend_metrics`. Nový framework, paralelní
UI, katalog, router ani journal se nepřidává. Revizované projekce jsou
obnovitelné read modely a preference reuse mode-0600 atomický JSON vzor;
přesné reuse/reject hranice a
crash recovery určuje [ADR 0053](docs/adr/0053-chat-backend-model-selection.md).

DEV-ROADMAP-GRAPH-01 **reuse/adaptuje** sdílené HTML/CSS/JS, autentizovaný
same-origin POST kontrakt, bezpečné `textContent`/SVG DOM vykreslování a
deterministické Python stdlib JSON, SHA-256 a topologické primitivy. Nová
grafová knihovna, CDN, databáze ani druhý plánovací store se nepřidávají:
anotace drží pouze stabilní ID, milestone a explicitní hrany a názvy/stavy se
validují proti autoritativním Markdown dokumentům. Serverový SVG renderer
slouží statickému exportu připnutému na tutéž revizi. Rozhodnutí a fail-closed
hranice popisuje [ADR 0054](docs/adr/0054-read-only-roadmap-graph.md).

DOC-PATTERN-CATALOG-01 podle návrhu DOC-EDITOR-CONTRACTS-01 **reuse/adaptuje**
shared artifact editor, jeho dirty guard, `ArtifactActions`, bezpečný DOM,
existující prezentační editor a jedinou Workspace/Journal/Git/index cestu. Nový
sdílený raw widget je storage-agnostic a typové adaptéry zachovávají doménové
transakce; Julia authoring jej převezme až při obnovení `COMP-03`. Odmítá se
nový UI framework, executable template engine, univerzální save endpoint,
obecný AST rewriter a druhý task store. Soukromá inventura nedoložila
komponent s odpovídající Git autoritou, recovery a lossless round-trip
kontraktem; nepřenáší se z ní kód ani neveřejné detaily. Rozhodnutí:
[ADR 0058](docs/adr/0058-shared-raw-editor-and-pattern-catalog.md) a
[ADR 0059](docs/adr/0059-file-plan-hierarchy-and-task-editor.md).
`DOC-PATTERN-LIBRARY-01` přímo adaptuje tentýž widget, bezpečné `textContent`,
existující prezentační encoder/validator a Julia computation validátor pro
coverage i kontextový help panel; nový help framework, renderer Markdownu,
template engine ani zápisová služba nejsou potřeba.

DEV-01-E-REFINE-01 **reuse/adaptuje** Python stdlib `curses` pouze jako
jednorázovou interaktivní vrstvu nad existujícím `RoadmapRefinement`. TUI nemá
vlastní store, modelový dispatch ani writer; rozhodnutí a dvoukrokově potvrzený
apply používají tutéž projektově izolovanou node-local queue a jedinou
`Workspace.transact` hranici. Externí TUI framework se pro tento omezený
workflow nepřidává.

F-M5-CHAT-HISTORY-01 **reuse/adaptuje** přímo obousměrný podepsaný
`federation_sync` z ADR 0042, `ChatThreads` a bilaterální mapování ADR 0021.
Projektová historie je druhý bounded payload téže sync operace a po přesném
překladu vlastníka vstupuje do běžného RW chatu. Divergence používá
deterministický fork; samostatný endpoint, read-only read model, nový message
broker ani externí sync framework se odmítají. Crash boundaries a omezení drží
[ADR 0056](docs/adr/0056-project-chat-rw-sync.md).

M0-02 adaptuje omezený JSON parser a UUID/timestamp validaci z `spikes/metadata.py`; schéma konfigurace přidává v `spikes/configuration.py`. Sdílené primitivy omezují rozcházení pravidel s artefakty; další parser ani závislost nejsou potřeba.

M0-03 adaptuje existující storage/index testovací scénáře; C++ probe je nová minimální testovací vazba přímo na libgit2, nikoli kopie cizího adapteru. Důvod zachování Git CLI a náklady případného přenosu koordinace jsou v [ADR 0005](docs/adr/0005-git-adapter-comparison.md).

## Již používané vlastní komponenty

Zdrojem je tento repozitář, základ průzkumu `384370e`. Závislosti: Python 3.11+, stdlib včetně sqlite3 a Linux fcntl, Git CLI; deklarované pip závislosti jsou PyYAML 6.0.3 a Segno 1.6.6 v [requirements.txt](requirements.txt). Bash zajišťuje launcher. C++17/libgit2 je volitelný srovnávací experiment podle [ADR 0005](docs/adr/0005-git-adapter-comparison.md).

| Komponenta / zdroj | Rozhodnutí a důvod | Důkazy a omezení |
| --- | --- | --- |
| [Validace metadat](spikes/metadata.py) | **adapt**: společný omezený JSON/YAML parser, UUID a vztahy; nepřidávat další parser | [Testy](tests/test_metadata.py); V-04/V-05: kontrakt provenance a neměnnost zdrojů |
| [Journal](spikes/journal.py) a [Workspace](spikes/workspace.py) | **adapt**: zachovat společnou serializaci a obnovitelnou operaci | [ADR 0003](docs/adr/0003-coordinated-operation.md), [testy](tests/test_workspace.py); V-06/V-07: produkční ochrany a lifecycle |
| [Git a SQLite index](spikes/storage.py) | **adapt**: validovaný commit a atomický rebuild relační projekce místo druhé autority | [Testy](tests/test_storage.py), [relační testy](tests/test_index_projection.py), [ADR 0022](docs/adr/0022-relational-index.md); F-M1-INDEX-01/V-03: ověření a omezení ve [WORK_LOG](WORK_LOG.md#f-m1-index-01--relační-projekce-projektového-indexu--2026-09-15) |
| [Konfigurace](spikes/configuration.py) | **adapt**: sdílená validační primitiva, oddělený projekt a uzel | [ADR 0004](docs/adr/0004-project-node-config.md), [testy](tests/test_configuration.py); V-08: zapojení do lifecycle |
| [Launcher](run.sh), [demo](spikes/demo.py), [check_project](spikes/check_project.py), [check_config](spikes/check_config.py) | **reuse** v nynějším vývojovém workflow | Příkazy v [README](README.md), důkazy ve [WORK_LOG](WORK_LOG.md); [BACKLOG](BACKLOG.md) V-01: automatizace CLI validátoru; není to aplikační server/UI |

Stavy těchto komponent jsou implemented / PoC validated dle odkazovaných ADR a WORK_LOG. Tento dokument nezaznamenává nový běh testů ani novou volbu stacku. Navazující úkoly drží TODO/BACKLOG, výsledky ověření WORK_LOG.

M0-04 **adaptuje** omezený JSON parser z `spikes/metadata.py` a **reuse** stdlib HTTP/socketserver pro izolovaný [transportní experiment](spikes/local_api.py). Vlastní minimální handler odděluje zkoušku autentizace od aplikačního stacku; nejde o přenos cizího serveru ani produkční volbu frameworku. Rozhodnutí a limity: [ADR 0006](docs/adr/0006-local-api-transport.md).

M0-06a **adaptuje** `spikes/local_api.py` s odděleným statickým UI handlerem a **evaluate** systémový PyQt6/Qt WebEngine pro desktopový PoC. Důvodem je dostupný binding a zachování Python backendu bez portu či dalšího aplikačního procesu. Ověření a licenční/distribuční omezení: [ADR 0007](docs/adr/0007-desktop-poc.md); produkční Qt binding zatím není vybrán.

Ruční deploy **reuse** existující `spikes.demo` a requirements; **adapt** launcheru přidává transport omezeného archivu a oddělená vydání bez nové storage implementace. Aktualizace current nastává až po úspěšném demu; vzdálené ověření zůstává M0-05.

M1-07 a M1-LXC-DNS-TLS-01 **adapt/reuse** Projects, Workspace, statického UI, HTTP validačního handleru, ručního deploye, TLS bootstrapu a licenčního allowlistu; síťový režim přidává kontrolu local-only nad čteným commitem a volitelnou přesnou DNS autoritu vedle IP. Nový vlastní routerový helper používá LXC CLI a registrační formát [Turris WebApps](https://gitlab.nic.cz/turris/webapps/-/blob/master/README.md), ověřený 2026-09-10. Soukromá inventura posloužila k posouzení integračních vzorů, žádný externí aplikační kód ani asset se nepřenášel. Nový framework není pro omezený LAN náhled potřebný; nejde o produkční server. Hranice, TLS a recovery: [ADR 0020](docs/adr/0020-lxc-web-viewer.md).

F-M2-CONTEXT-01 **adaptuje** existující `Workspace` writer lock, validaci
projektového snapshotu, Git commit identity a omezený `require`/UUID kontrakt.
Context Manifest a kanonický payload jsou nový malý stdlib modul; další storage,
vektorová databáze ani externí framework nejsou potřeba. Modul je read-only a
nepředstírá backend adapter, RBAC službu ani durable run recovery; ty zůstávají
navazujícími schopnostmi podle ADR 0008.

F-M2-OLLAMA-01 **adaptuje** Context Builder `Target` a validační primitiva;
endpoint parsing používá pouze Python stdlib `urllib.parse` a `ipaddress`.
PoC nezavádí discovery knihovnu ani obecný HTTP framework: číselné adresy a
explicitní TLS pin jsou záměrná ochrana před DNS rebindingem. Transport musí
zakázat redirect a ověřit skutečný socketový cíl. Adapter používá stdlib
`http.client`, `ssl` a autoritativní lokální SQLite run journal; nevytváří další
projektové úložiště ani implicitní retry/fallback vrstvu. Perzistence bindingu
adaptuje stejný bezpečný vzor node-local stavu: omezená oprávnění, bounded read,
striktní revalidace a atomické nahrazení po `fsync`; není obnovitelným projektovým
indexem ani synchronizovanou konfigurací.

F-M2-CHAT-01 **adaptuje** bezpečnostní vzor node-local SQLite run journalu,
striktní UUID/text/privacy validaci Context Builderu a jeho explicitní výběr
přesných bajtů. Thread store je samostatná autorita pro vlákna, zprávy a turny;
nesmí sdílet tabulky ani recovery s obnovitelným projektovým indexem a nesmí
předstírat atomickou transakci s backendovým run storem. Vazba přes stabilní run
ID a idempotentní reconciliation řeší crash boundary bez externí databáze či
message-queue závislosti. Implementovaný `spikes/chat_threads.py` používá stdlib
SQLite jako samostatný node-local store; UI draft se nereusuje jako persistentní
zpráva.

F-M2-CHAT-02 **reuse/adaptuje** `ChatThreads`, standardní artifact metadata,
`Artifacts` a jediný `Workspace`/Journal/Index lifecycle. Projektový full/delta
otisk je validovaný Markdown snapshot v existujícím Gitu, nikoli nová databáze
nebo content-addressed storage; editovatelný výstup zůstává běžný Markdown
document. Obecné Git utility se nepřebírají, protože nenahrazují explicitní
vlastněné cesty, expected HEAD, kandidátní validaci a recovery ADR 0003.

F-M2-CHAT-03 **reuse/adaptuje** vlastnictví a revize `ChatThreads`, explicitní
vazby `TaskOutcomes`/`ExternalDispatches` na backendové run journals a stávající
bezpečný desktop/web panel. Nový omezený `ThreadLifecycle` journal koordinuje
jen odstranění podporovaného node-local stavu a idempotentní obnovu; není
projektovým indexem ani náhradou Workspace journalu. Publikované Git snapshoty
a výstupy pouze inventarizuje a zachovává. Obecný cleanup framework, message
queue ani externí databáze se nepřebírají, protože by nepřidaly přesný ownership,
preview digest, fail-closed `unknown` hranici ani vazbu na zdejší schémata.

F-M2-SUMMARY-01 **reuse/adaptuje** Context Builder a jeho dvoufázovou
revalidaci, `OllamaBindings`/`OllamaAdapter`/`OllamaRuns`, Workspace a běžný
Markdown document lifecycle. Backendově neutrální task/preview journal adaptuje
striktní node-local SQLite vzor `ChatThreads`, ale zůstává samostatnou autoritou
a nesdílí chatové tabulky ani projektový index. Kanonická provenance obálka a
její transition ochrana adaptují `fpw-chat-output-v1`. Soukromá inventura byla
zohledněna bez přenosu názvů či cest: obecné backendové utility nemají potřebný
Context Manifest, aplikační autorizaci ani recovery a jejich licence nejsou pro
převzetí doložené. Nová vektorová DB, RAG, message queue, externí parser či
framework nejsou pro explicitní summarizer v1 potřebné.

F-M2-META-AI-01 **reuse/adaptuje** Context Builder, same-node Ollama lifecycle,
striktní JSON/metadata validaci, oddělený task/preview vzor extractoru a jediný
Workspace/Journal/Index metadata commit. Editorový `Artifacts.save` je zdroj
ověřeného metadata patch vzoru, ale nepoužije se přímo, protože vyžaduje
Markdown body a nepokrývá source artefakty ani vazbu na potvrzený AI preview.
Nová databáze, tagovací knihovna, schema framework, RAG či externí klient nejsou
pro explicitní návrh jednoho artefaktu potřeba.

F-UX-SETTINGS-01 **reuse/adaptuje** existující bezpečně vykreslovaný DOM,
autentizované same-origin API, `ChatService.configure/status` a atomicky ukládaný
node-local `OllamaBindings`. Formulář se přesune, nebude duplikován a nevznikne
druhá autorita konfigurace, projektový zápis, databáze ani UI knihovna.

F-M3-BACKEND-01-A **reuse/adaptuje** `ContextBuilder.Target` a
`DispatchHandoff`, striktní `OllamaBinding`, právě-jednou hranici
`OllamaAdapter`/`OllamaRuns` a existující role služeb. Společný kontrakt bude
malé interní Python rozhraní a registr, ne nový framework, SDK, routing service
ani storage. Soukromá inventura byla znovu posouzena: dostupné obecné backendové
abstrakce mohou posloužit jen jako srovnání tvaru capabilities; nepřebírají se,
protože nedokládají Context Manifest, aplikační privacy autorizaci, přesnou
identitu bindingu ani durable `unknown` recovery. Existující Ollama kód se
adaptuje za provider-neutral rozhraní bez kopie transportu a bez automatického
fallbacku. Rozhodnutí a kompatibilní migrace: [ADR 0008](docs/adr/0008-context-and-publication-contracts.md#provider-neutral-aplikační-kontrakt-v1).

F-M3-OLLAMA-ROBUST-01 **reuse/adaptuje** jediný `OllamaBinding`,
`OllamaAdapter`/`OllamaRuns`, provider-neutral chybové báze a centralizované
nastavení. Diagnostika rozšiřuje stávající stdlib HTTP/TLS transport a SQLite
journal; read-only `/api/tags` probe nevytváří druhého klienta ani konfiguraci.
Obecný backend pool a automatický fallback se odmítají, protože by obcházely
přesný Target, Context Manifest a privacy boundary. Soukromá inventura byla
zohledněna pouze srovnávacím posouzením; žádný kód ani její neveřejné detaily se
nepřenášejí. Provozní topologie a omezení: [Ollama v LAN](docs/ollama-lan.md).

F-M3-OLLAMA-ORCH-LAN-01 **reuse/adaptuje** tentýž potvrzený `OllamaBinding`,
TLS pinning/probe, `ChatRunChoice`, `ContextBuilder`, `OllamaRuns` a task router.
LAN orchestrace nepřidává transport, backend pool ani druhou konfiguraci: request
váže přesné binding ID a revizi a stávající privacy autorizace odmítne
`local-only`. Automatický fallback a automatický retry `unknown` se odmítají,
protože by změnily schválený target nebo zopakovaly neurčitý síťový účinek.

F-M4-OUTPUT-ROUTER-01 **adaptuje** bounded JSON parser a validační primitiva
`module_manifest`, přesné role/backend capability z ADR 0008 a explicitní
artefaktové předání F-M4-WORKFLOW-01. Output descriptor je samostatná statická
deklarace pro deterministický router, nikoli executable plugin nebo náhrada
module API manifestu. Runtime discovery, nový plugin framework a externí kód se
odmítají jako nepotřebné pro read-only katalog a plán. Kontrakt a hranice:
[ADR 0030](docs/adr/0030-output-capability-catalog.md).

F-M4-OUTPUT-ROUTER-02 **reuse/adaptuje** přesný katalog a DAG z předchozí
dávky, durable journal/approval vzor F-M4-WORKFLOW-01 a privátní atomickou
generaci ADR 0018. Projektový `Workspace` zůstává pouze autoritou případné
pozdější explicitní publikace; lokální materializaci nezapisuje do Gitu.
Publication CMS/Cloudflare adaptéry se odmítají jako renderer, protože mají
jiná oprávnění a externí účinky. Soukromá inventura nedokládá shodný execution,
manifest, approval a `unknown` recovery kontrakt, proto se z ní nepřebírá kód.
První přesný same-process renderer používá jen Python stdlib, bez plugin
frameworku, fronty nebo další persistence. Rozhodnutí: [ADR
0030](docs/adr/0030-output-capability-catalog.md#execution-persistence-a-recovery).

F-M3-EXTERNAL-01-A **adaptuje pouze ověřené koncepty**, nikoli cizí kód:
soukromá inventura obsahuje obecné backendové capability, textový a obrazový
adapter i prioritní pool, ale nedokládá licenci pro převzetí a postrádá Context
Manifest, explicitní privacy autorizaci, přesný target a durable `unknown`
recovery. Automatický výběr prvního dostupného backendu, odhad capabilities z
názvu modelu, převod chyb na prázdný výsledek a stahování libovolné URL se
odmítají. První textový adapter se napíše nad společným interním kontraktem a
aktuálním oficiálním [OpenAI Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create);
obrazová capability zůstává oddělená podle [Images API](https://developers.openai.com/api/reference/resources/images/methods/generate).
Ze soukromého adapteru se později adaptoval pouze koncept explicitního načtení
seznamu přes oficiální [Models API](https://developers.openai.com/api/reference/resources/models/methods/list):
nová implementace je bounded, fail-closed, cachovaná mimo Git a neodvozuje
capability pouze z názvu. Seznam je pomůcka UI a nemění binding bez potvrzení.
Bez doložené kompatibilní licence se ze soukromého zdroje nekopíruje žádný kód.
Rozhodnutí: [ADR 0008](docs/adr/0008-context-and-publication-contracts.md#první-externí-provider-a-řízený-návrh-volání).

F-M3-MODEL-CATALOG-01 a F-M3-ATLASCLOUD-01 **reuse/adaptují**
`OpenAIModelCatalog`, `BackendRegistry`, `BackendCapabilities`, node-local
credential store, durable backend run store a stávající Context Manifest/
privacy autorizaci. Soukromá inventura slouží pouze jako srovnání tvaru
backendových capabilities; její prioritní pool ani kód se nepřebírá, protože
automatický výběr dostupného backendu by změnil potvrzený Target. Nový katalog
oddělí znalost o modelu od providerové nabídky a bindingu, takže více nabídek
může odkazovat na jeden ručně či doloženě sjednocený model bez odhadu podle
názvu. Oficiální AtlasCloud dokumentace dokládá různé protokoly podle modelu:
[LLM protokoly a endpointy](https://www.atlascloud.ai/docs/llm-protocols) a
[OpenAI-compatible chat request](https://www.atlascloud.ai/docs/createChatCompletion).
První AtlasCloud řez proto nepřevezme MCP server ani provider SDK a nebude
předstírat univerzální OpenAI kompatibilitu; implementuje nový bounded klient
jen pro explicitně doložený textový protokol. Media, quick-generate,
automatický fallback a odhad capability z názvu se odmítají jako jiný rozsah.

F-M3-PROVIDERS-02 **reuse** `BackendRuns`, `BackendRegistry`, `RunSelection`,
provider-neutral katalog a reset journal, **adaptuje** tvar bindingu a catalog flow
z AtlasCloud do společné vrstvy `direct_provider.py` a **odmítá** provider SDK i
OpenAI-kompatibilní vrstvy pro Claude a Gemini: SDK ve výchozím stavu opakuje
požadavky, což je v rozporu s jedním účinkem běhu, a vrstva kompatibility by zakryla
důvod ukončení. Rozhodnutí: [ADR 0065](docs/adr/0065-direct-text-providers.md).

OPS-NODE-MONITOR-01 **reuse/adaptuje** jediný `OllamaBinding`, přesný
same-node/private-network Target a TLS pinning, stdlib HTTP transport,
`OllamaRuns`, node-local stavový adresář a existující panel Zdroje. Živý
lokální vzorek používá pouze bounded Linux `/proc`, `statvfs` a volitelné
`nvidia-smi`; durable runtime evidence používá oficiální read-only Ollama
`GET /api/ps` nad týmž bindingem. Nový monitoring daemon, `psutil`, druhá
databáze živých metrik, fuzzy shoda modelu, automatický restart, fallback a
retry `unknown` byly odmítnuty. Rozhodnutí a omezení:
[ADR 0049](docs/adr/0049-node-and-ollama-runtime-telemetry.md).

OPS-WEB-CONCURRENCY-01 **adaptuje** Python stdlib
`HTTPServer`/`ThreadingMixIn`, existující HTTP/1.0 vlastnictví jednoho requestu
na spojení, `NodeTelemetry` lock a autoritativní Workspace/SQLite zámky a
journally. Souběh je vyhrazen pouze přesnému read-only statusu telemetrie;
ostatní HTTP operace zůstávají v jediné bounded aplikační lince. Soukromá
inventura neposkytuje komponentu se shodnou per-route admission, request
ownership a crash-recovery hranicí, proto se z ní nepřebírá kód ani neveřejné
detaily. Neomezený `ThreadingHTTPServer`, nový async framework, job server,
druhý writer a WAL pouze kvůli monitoru byly odmítnuty. Rozhodnutí:
[ADR 0050](docs/adr/0050-bounded-http-monitor-concurrency.md).

F-M3-MEDIA-01-A **adaptuje protokol, nikoli implementaci ComfyUI**: vedle
OpenAI Images bude `generate-image` poskytovat samostatný ComfyUI adapter nad
oficiálním serverovým API. Reuse se omezuje na dokumentované request/history/
output rozhraní; workspace nepřebírá serverový kód, custom nodes, UI ani správu
modelů. Oficiální ComfyUI repozitář uvádí licenci
[GPL-3.0](https://github.com/Comfy-Org/ComfyUI/blob/master/LICENSE); protože se
implementuje nový stdlib klient pouze podle protokolu a nekopíruje se serverový
kód ani příklady, nevzniká v této dávce nová vendored/runtime závislost.
Lokálně nalezený checkout není podkladem pro kopírování. Libovolný
LLM-generovaný workflow, automatický fallback a obecné stahování URL se
odmítají; použijí se jen verzované allowlisted šablony, explicitní binding a
bounded výstupy svázané s konkrétním runem.
Rozhodnutí: [ADR 0008](docs/adr/0008-context-and-publication-contracts.md).

F-M4-PRESENTER-01-C **adaptuje existující projektový deck a sdílený bezpečný
renderer**. Šablony zůstávají součástí stejného validovaného dokumentu a
speaker, editor i audience používají `presentation_visual.py`; nevzniká druhý
renderer ani externí template engine. Volné HTML/CSS šablony byly odmítnuty,
protože by rozbily stabilní zóny a rozšířily veřejný projekční povrch. Nový
omezený kontrakt dovoluje pouze allowlisted preset, zarovnání, hustotu a barvy.

F-M4-PRESENTER-01-B **reuse/adaptuje schválený PyYAML `StrictLoader` a
`Artifacts.save`**. Čitelný formát v2 používá omezený YAML frontmatter,
allowlisted YAML metadata jednotlivých slidů a malou vlastní gramatiku Markdown
nadpisu a odrážek; nepřidává obecný Markdown/HTML renderer ani novou závislost.
Legacy JSON se čte bezzápisově a migruje se pouze explicitním uložením stejného
artefaktu přes stávající Workspace/Journal/Git/index recovery hranici.

F-M4-PRESENTER-01-D/D4 **reuse/adaptuje existující `ContextBuilder`, registr
rolí, `OllamaRuns` a task router**. Pro obecný router zůstává společné uzavřené
schema výsledků; explicitní vytvoření či aktualizace prezentace vybírá zvlášť
verzovanou roli s presentation-only JSON Schema. PDF vstup používá existující
lokální Poppler projekci v bounded režimu, ale manifest dál autorizuje a
hashuje původní artefakt. Nevznikl nový provider, druhý context mechanismus ani
automatický fallback. Modelový návrh není autoritou zdrojových ID, layoutů,
privacy, HEAD ani kanonického Markdownu; ty znovu ověřuje aplikace.

F-M4-PRESENTER-01-E **reuse/adaptuje `TaskOutcomes`, `PresentationDocuments` a
`Artifacts.save`**. Schvalovací diff se odvozuje z validovaného historického
Git snapshotu bez obnovy indexu nebo zápisu a váže se na base revision, deck
digest a approval digest. Potvrzený create/update používá jedinou existující
Workspace/Journal/Git/index hranici a stabilní operation ID; nevznikl druhý
journal ani presenterový ukládací subsystém. Volné modelové ukládání, skryté
automatické potvrzení a druhý template engine byly odmítnuty.

F-M4-PRESENTER-PDF-01 **reuse/adaptuje `PresentationDocuments`,
`Artifacts.save`, `Workspace.transact` a společný `presentation_visual.py`**.
Živá relace má malý lokální SQLite journal pouze do okamžiku, kdy se přesný
veřejný průběh materializuje jako verzovaný projektový dokument; nevzniká
druhý projektový zapisovač. Kanonický i relační PDF export používají stejný
allowlisted model slidu a Qt WebEngine, který desktop již distribuuje. Obecný
HTML/PDF template engine a nová runtime závislost byly odmítnuty. PDF se
nejprve dokončí ve stejné cílové složce a až potom se publikuje atomickým
nahrazením.

UX-FACELIFT-01-A **reuse aktuální `spikes.desktop_ui.HTML` a `CSS`** a
**adaptuje** lokální Chromium print cestu na A4 inventuru pro ruční anotaci.
Generátor nekopíruje webové formuláře do paralelní šablony a testuje úplné
pokrytí všech `<form id>`. Používané nativní PySide6 dialogy převádí pouze na
statický seznam jejich skutečných polí, protože jejich vzhled závisí na OS
tématu a displeji. Nový aplikační PDF engine ani runtime závislost byly
odmítnuty; HTML/PDF v `dist/` jsou ignorované lokální designové build artefakty.

UX-FACELIFT-01-C **reuse sdílené HTML/CSS/JS formuláře a stávající
`PresenterDisplays`**. Převod rolí displejů adaptuje původní Qt správu
obrazovek na úzký jednorázově tokenovaný most: web pouze vybírá a validuje
role, Qt nadále zjišťuje fyzické obrazovky, zobrazuje identifikátory a přesouvá
okna. Nový HTTP endpoint, persistentní nastavení rolí a další UI framework byly
odmítnuty, protože přiřazení je záměrně jen stavem aktuální presenter relace.

Stejný řez **reuse/adaptuje `git_transfer.transfer`, `transfer_outbox` a
`DeploymentTargets`** pro webovou stránku přechodového přenosu v nové desktopové
záložce Federace. Webová vrstva dostává pouze omezený katalog a potvrzený
tokenovaný výběr; SSH, Git bundle, SQLite outbox a recovery zůstávají v nativní
vrstvě. Nový HTTP writer, druhý journal a předstírání plné správy federovaných
projektů byly odmítnuty. Plnohodnotná správa je samostatný požadavek další
verze, nikoli rozšíření tohoto jednosměrného přenosu.

F-M5-PERSONAL-SYNC-01-A **reuseuje `Administration`, `MappingSignatures`,
`Projects`, `ProjectCreation`, Workspace/Journal/Index a Git CLI ochrany** a
**adaptuje `git_transfer`, `transfer_outbox`, uložené peer CA a společnou stránku
Federace**. Automatický běh nepoužije dnešní SSH/askpass, protože bez aktivního
agenta není neinteraktivní; úzký podepsaný HTTPS replica endpoint je nový na
serverovém `WebHandler` i desktopovém `NetworkBackend`. `validate_rights` se
nepovažuje za důkaz celé historie, protože projekt zatím nevytváří úplný
byte-bound manifest; osobní řez používá oboustranně podepsaný project/ref grant
a nezávislou validaci celého Git grafu na obou uzlech. Druhý Git writer, message
broker, obecný sync framework a přímé převzetí komponent ze soukromé inventury
byly odmítnuty. Rozhodnutí: [ADR 0038](docs/adr/0038-personal-project-replication.md).

Stejná dávka dále **reuse/adaptuje `NetworkBackend`, `DeploymentTargets`,
`Administration`, `federation_probe.check_peer` a `peer_diagnostics.check_both`**
pro druhou stránku desktopové záložky Federace. Webový formulář nenahrazuje
doménovou ani síťovou autoritu: nativní controller znovu validuje přesné schéma,
jednorázový token, nezměněný seznam cílů a schválený fingerprint. Generování TLS,
atomický publish lokálního nastavení, HTTPS probe a SSH zůstávají ve stávajících
službách. Nový HTTP writer, druhá konfigurace a webové nakládání se soukromými
klíči byly odmítnuty.

Klient–server enrollment **reuse/adaptuje `Administration`, federační Ed25519
identitu, existující per-peer CA v `NetworkBackend` a HTTPS `WebHandler`**.
Serverový access key slouží jen jako jednorázový bootstrap a neukládá se na
desktopu; odpověď je navíc připnutá a podepsaná node identitou. Account binding
je verzovaný v Git registru, zatímco node credential a jeho digest zůstávají v
node-local úložištích. Ruční přepnutí klient–server trustu, druhá databáze
uživatelů a ukládání serverového access key byly odmítnuty.

F-M5-PERSONAL-SYNC-01-UI4 **reuse/adaptuje Git-backed `Administration` registr,
CAS publikaci a sdílené webové/desktopové administrační UI** pro oddělení
topologie peeru od úrovně `same-team` / `same-company` / `external` a pro
matici projekt × peer. Stávající jednosměrný replikační grant ani SSH export se
nevydávají za nový obousměrný sync nebo externí datový balíček. Soukromá
inventura neposkytla komponentu, která by zachovala projektovou Git autoritu,
branch scope a export bez historie; nový transport proto nebyl v tomto řezu
zaveden. Rozhodnutí: [ADR 0040](docs/adr/0040-federation-sharing-levels-and-project-matrix.md).

F-M5-PROJECT-CATALOG-01 **reuse/adaptuje `Administration`, `Projects.catalog`,
`MappingSignatures`, uložené peer CA, bounded HTTPS endpoint a sdílené
administrační UI** pro minimální obousměrnou výměnu `{project UUID, title}`.
Přijatá data zůstávají node-local monotónní SQLite projekcí a nevytvářejí
projektový Git, registraci, index ani oprávnění. Git bundle, SSH, Workspace
journal, message broker a nový externí sync framework byly odmítnuty jako širší
autorita a přenos, než první katalogová fáze potřebuje. Soukromá inventura
nenabídla komponentu se stejnou maticí a připnutou bilaterální identitou.
Rozhodnutí: [ADR 0041](docs/adr/0041-federated-project-existence-catalog.md).

F-M5-SHARING-SYNC-01 **reuse/adaptuje Git CLI, `git_transfer.validate_history`,
`project_replication` podpis/TLS/bounded-body vzor, `Administration` schema v6,
federační katalog, Workspace writer lock, Journal/Index a `ProjectCreation`**.
Datovou jednotkou zůstává nativní `git bundle` s přesně podepsanou inventurou
`refs/heads/*`; nový kód neserializuje commity ani neskládá vlastní historii.
Node-local SQLite rozšiřuje lost-response recovery o přesný symetrický request a
response, ale není Git autoritou ani projektovým indexem. Smart HTTP server,
SSH credential, kopie `.git`, automatický merge/rebase, force update, nový Git
writer a externí sync framework byly odmítnuty. Soukromá inventura nenabídla
komponentu se shodnou branch policy, Git autoritou a crash hranicemi.
Rozhodnutí: [ADR 0042](docs/adr/0042-bidirectional-native-git-sharing-sync.md).

Výkonová oprava nečinného synchronizování **reuse/adaptuje** původní
`last_sent.refs` a podepsané `known_remote_refs`, inventuru větví a writer lock:
Git export, který by byl následně zahozen, se přesně při shodě inventáře vůbec
nevytváří. Nevzniká persistentní validační cache ani další transport.
Polling monitoringu adaptuje stávající explicitní načítání a viditelnost panelu;
automatické čtení nepřekrývá rozpracované čtení ani editaci. Uložení stále vyvolá
nové čtení, nesdílí starou odpověď před zápisem. Nový scheduler/framework není potřeba.

Otevírání projektu **reuse/adaptuje** nativní `git cat-file --batch-check` a
`git log --no-walk=unsorted -z` pro původních nejvýše 20 historických commitů.
Zůstává přesná kontrola ID, pořadí, typu objektu a limitu 64 KiB před čtením
formátovaných metadat. Stávající navigace načítá monitoring, modely, review a
chat až při jejich otevření; fronta úkolů a přehled konfliktů zůstávají oddělené.
Nevzniká cache aktuálního projektu ani alternativní historie či writer.

`F-M5-CONFLICT-RESOLUTION-01` **reuse/adaptuje** stávající
`ArtifactHistory`, bezpečný Markdown preview, Git wrapper, snapshot validaci,
Workspace/Journal/Index a nativní 3-way schopnosti Git CLI. Git určí merge base,
strom a rodiče; UI není druhou autoritou historie. Spike ověřil MIT
[`@codemirror/merge`](https://codemirror.net/docs/ref/#merge) 6.12.2: umí
dvoustranný/unified diff, changed chunks a accept/reject, nikoli hotový 3-way
resolver `lokální / výsledek / vzdálená` se skrytým merge base. Balíček se nyní **deferuje**: jeho
zdrojový mirror je archivovaný, workspace nemá npm lock/bundler/notice pipeline
a úplný tranzitivní licenční, klávesnicový a mobilní audit není doložený.
Implementace proto adaptuje stávající editor a bezpečný renderer bez nové
runtime závislosti; API dovolí pozdější výměnu editoru. Monaco, archivovaný
`diff-match-patch`, vlastní merge algoritmus a kopie cizího UI byly odmítnuty.
Bounded řádkové porovnání ve stávajícím UI je pouze prezentační zvýraznění a
nenahrazuje Git jako autoritu výsledného stromu.
Soukromá inventura neposkytla ověřenou komponentu se stejným Git, validačním a
recovery kontraktem. Rozhodnutí: [ADR 0043](docs/adr/0043-explicit-federated-conflict-resolution.md).

Criss-cross divergence **adapt/reuse** the same native `git merge-base --all`
and `git merge-tree --write-tree`, isolated object store, preview digest and
Workspace transaction/recovery. Inventory all common ancestors; let Git combine
them instead of forcing one ancestor. **Reject:** selecting one merge base for
the automatic result, rewriting live history, deleting incoming refs, a custom
recursive merge algorithm and publishing without explicit confirmation.

Doplnění necommitnutých konfliktů **reuse/adaptuje** tentýž přehled,
`Git.snapshot`, omezený filesystem snapshot Journalu a existující sync journal.
Read-only unified diff používá standardní `difflib`; stav peeru je pouze
projekce posledního hlášení. Nevzniká další conflict store, Git writer ani
automatický stash/restore. Původní writer lock a recovery zůstávají autoritou
zápisů; kontrola nečistého cíle pouze předchází nákladnému ověření historie.

`UX-WEB-NAV-01` **reuse/adaptuje sdílený shell `desktop_ui`, validovanou
projekci `PresentationDocuments` a stávající `Administration`/federační
matici**. Webový přehled Výstupů dostává pouze úzký RBAC-ověřený read-only
endpoint připnutý k očekávanému Git commitu; neinicializuje desktopový editor,
presenter, lokální PDF export ani druhého zapisovače. Kategorie Federace
zpřístupňuje existující správu sdílení pouze správci uzlu/federace a na serveru
skrývá nativní síťové a LXC akce. Nový output store, paralelní federační model a
kopie desktopových ovladačů byly odmítnuty; operace používají stávající Git a
node-local journal/recovery hranice ADR 0038–0043.

`F-M4-AUTONOMY-01` **reuse/adaptuje striktní parser a statický katalog
`output_capabilities`, vlastněný SQLite journal `RoleWorkflows`, approval
digesty a `dispatching`/`unknown` recovery existujících executorů**. Přidává
společný uzavřený action registry a node-local bounded frontu, nikoli nový
projektový writer. Agent framework, message queue, provider pool a automatické
uložení modelového výstupu se odmítají: LLM pouze navrhuje a každý lokální
uživatelský výstup čeká na samostatné potvrzení přesného cíle, typu, hashe,
privacy a provenance. Soukromá inventura nedokládá shodnou approval/recovery
hranici, proto se z ní nekopíruje kód ani názvy. Rozhodnutí:
[ADR 0044](docs/adr/0044-governed-orchestration-autonomy.md).

Poslední převod UX-FACELIFT-01-C **reuse/adaptuje `lxc_deployment.deploy`,
`DeploymentTargets` a existující deploy/recover/reset skripty** pro třetí
stránku desktopové záložky Federace. Web získá jen omezený katalog bez ID a
fingerprintů a předá potvrzené hodnoty přes jednorázový fragmentový most;
SSH session, bundle, vzdálené příkazy, host-key policy, pairing a atomické
lokální preference zůstávají nativní. Nový HTTP writer, druhý deploy engine a
přenos SSH credentials do WebEngine byly odmítnuty.

Akce **Projekt z umístění**, **Opravit umístění** a bezpečné odregistrování
reuse/adaptují existující `ProjectCreation.register`, `relocate`,
`unregister_missing`, `CreationController` a nativní `QFileDialog`. Sdílené UI
předává jen validované ID konkrétní registrace přes allowlistovaný fragmentový
most; pouze doslova chybějící kořen dostane opravné akce a destruktivní varianta
má vlastní webové potvrzení. Původní Qt výběr projektu a rozhodovací dialog byly
odmítnuty jako duplicitní. Nový HTTP writer ani druhý registrační workflow
nevznikají.

Návrh `UX-PROJECT-REPAIR-01` **reuse/adaptuje `Projects.catalog`, validační
primitiva konfigurace a metadat, `Git`, `Workspace`/`Journal` recovery,
`Index.rebuild` a existující uzlové lifecycle operace**. Read-only kontrola je
nová společná orchestrační vrstva, protože nesmí inicializovat dnešní
`Workspace`, `Journal` ani `Index`. `check_project` zůstává dílčím CLI
validátorem artefaktové projekce; rozšířit jej na skrytě mutující univerzální
opravář bylo odmítnuto. Nový framework ani externí komponenta nejsou potřeba;
kontrakt, recovery hranice a odmítnuté varianty drží
[ADR 0035](docs/adr/0035-project-check-and-repair.md).

Redukovaný hlavní panel **reuse/adaptuje stejný sdílený sidebar, tabpanely a
položková menu**; nevytváří druhou navigaci ani desktopovou kopii. V úzkém
desktopovém/webovém režimu se existující panel vybrané sekce pouze zobrazí jako
ukotvené menu vedle pásu ikon. Volba platí pro aktuální stránku a kvůli
prezentaci nevzniká nový serverový zápis ani použití webového úložiště. Mobilní
drawer zůstává samostatným responzivním stavem. Stav a opakování
`CreationController` byly přesunuté z poslední Qt toolbar do panelu Projekty,
zatímco journal a automatická startup recovery se nemění.

Nastavení dostupnosti aplikace **reuse/adaptuje existující před-TLS kontrolu
klienta ve `WebServer.get_request`, privátní síť z `--lan` a node-local SQLite
vzor nastavení**. Výchozí režim proto zachovává dosavadní localhost + jednu
konfigurovanou privátní síť. Allowlist přijímá pouze validované číselné IP/CIDR
hodnoty a změna prochází přesným náhledem svázaným s revizí a adresou
klienta. TLS a autentizace se žádným režimem nevypínají. Automatická změna
listeneru, firewallu, routingu a vzdálené zpřístupnění desktopu byly odmítnuty:
desktop zůstává pevně na localhostu a skutečný dosah serveru může být užší
než zvolená aplikační politika. Samostatný federation probe si zachovává
vlastní pevný privátní LAN kontrakt.

M3-UB-01-A **reuse/adaptuje** durable response evidence v `OpenAIRuns` a
`OllamaRuns`, existující write-only credential store a bezpečný bounded HTTPS
transport. Run usage se normalizuje z providerem vrácené odpovědi; nevznikne
druhý run journal. Account usage/costs jsou samostatné read-only OpenAI Admin
API adaptéry s odděleným credentialem a cache. Soukromá inventura nedokládá
hotovou usage/billing implementaci ani licenci k převzetí, proto z ní nebude
kopírován kód a obecný backend pool se odmítá: účetní oprávnění ani dostupnost
se nesmí odvozovat z routingu. Ollama account billing a odhad ceny podle názvu
modelu jsou bez podporovaného zdroje `unsupported`. Rozhodnutí:
[ADR 0008](docs/adr/0008-context-and-publication-contracts.md#usage-a-billing-kontrakt-v1).

F-M3-CHAT-DIRECT-01-A **adaptuje** existující `OpenAIAdapter`, `OpenAIRuns`,
Context Manifest, mode policy a vlastnictví chatového vlákna. Nevytváří druhý
provider adapter ani druhý run journal. Pro streamovaný transport používá
stdlib HTTPS a bounded parser server-sent events podle aktuálního oficiálního
[OpenAI streaming guide](https://developers.openai.com/api/docs/guides/streaming-responses);
SDK ani obecný SSE/websocket framework není pro první PoC potřeba. Dosavadní
external preview store zůstává pouze pro task workflow a historické záznamy;
neadaptuje se jako skryté potvrzení přímého brainstormingu. Soukromá inventura
nedokládá kompatibilní streaming/recovery kontrakt ani licenci k převzetí, proto
se z ní nekopíruje kód. Rozhodnutí:
[ADR 0008](docs/adr/0008-context-and-publication-contracts.md#přímý-brainstorming-request-record-a-streaming--f-m3-chat-direct-01).

F-M3-OLLAMA-STREAM-01 **reuse/adaptuje** `OllamaAdapter`, jediný
`OllamaRuns` journal, přímý brainstormingový Context Manifest a existující
workspace NDJSON kanál do UI. Providerový transport zůstává samostatný:
Ollama `/api/generate` používá řádkové JSON rámce, nikoli OpenAI SSE, takže se
SSE parser ani externí request store nekopírují. Nová závislost ani druhý run
journal nevzniká; standardní knihovna zajišťuje HTTP/TLS a fragmentaci čtení,
aplikace doplňuje vlastní limity, finální validaci a `unknown` hranici podle
[ADR 0008](docs/adr/0008-context-and-publication-contracts.md#ollama-ndjson-streaming--f-m3-ollama-stream-01).

F-M2-CHAT-LANGUAGE-01 **reuse/adaptuje** atomický node-local settings vzor,
`ChatThreads`, `ContextBuilder` a existující Ollama/OpenAI adaptery i run
journaly. Přidává pouze provider-neutral BCP 47 policy a její explicitní
materializaci; nepřebírá překladač, heuristickou detekci jazyka ani nový
provider framework. Soukromá inventura nedokládá komponentu se shodnou
precedence a provenance smlouvou, proto se z ní nekopíruje kód ani neveřejné
detaily. Rozhodnutí: [ADR 0036](docs/adr/0036-response-language-policy.md).

F-M3-SEARCH-01 **reuse/adaptuje** uzavřený `AITaskOutcome`, task router,
`ContextBuilder`, `TaskOutcomes`, jediný `OllamaAdapter`/`OllamaRuns` journal,
atomický node-local binding vzor a společné desktop/web UI. Skutečný dostupný
SearXNG JSON endpoint byl read-only ověřen pro pole `query` a `results` s
`title`, `url` a `content`; nepřebírá se správa kontejneru, Open WebUI
tool-calling ani jeho síťová konfigurace. Nový malý stdlib klient a samostatný
search journal jsou nutné, protože search GET je jiný síťový účinek než LLM
run. Obecný crawler, RAG/embedding databáze, stahovač stránek, provider SDK a
automatický fallback se odmítají. Soukromá inventura neobsahuje komponentu se
shodným preview/privacy/`unknown`/Context Manifest kontraktem; žádný její kód
ani neveřejné detaily se nepřenášejí. Rozhodnutí:
[ADR 0008](docs/adr/0008-context-and-publication-contracts.md#řízené-webové-hledání-přes-searxng--f-m3-search-01).

F-M3-EXPLICIT-TASK-ROUTING-01 **reuse/adaptuje** `ChatRunChoice`,
`ContextBuilder`, `TaskOutcomes`, existující lokální/externí backend journaly,
external approval, řízené hledání, Public Source Reader a prezentační
validátor. Přidává malý uzavřený `ExplicitTaskPlan` a tři output role; nepřidává
nový adapter, context mechanismus ani workflow framework. Modelový výběr
outcome druhu, heuristická oprava, automatický web fetch, externí předání
interních artefaktů a automatický provider fallback se odmítají, protože by
měnily explicitní plán nebo obcházely privacy/recovery hranici. Rozhodnutí:
[ADR 0034](docs/adr/0034-explicit-task-routing.md).

F-M3-SEARCH-02 **reuse/adaptuje** existující `SearchRuns`, `OllamaRuns`,
`ContextBuilder`, `TaskOutcomes`, thread deletion recovery a bezpečné společné
desktop/web vykreslování. Workflow a kola jsou nové tabulky ve stejném search
journalu; search ani modelový účinek nedostává druhou autoritu. Stabilní source
ID se odvozuje z již validované URL a evaluator je uzavřený JSON kontrakt.
Agent framework, crawler, RAG, skrytý tool call i automatické odesílání dotazů
se odmítají: pro bounded ruční iteraci nepřinášejí potřebný recovery kontrakt a
automatika má vlastní navazující dávku. Soukromá inventura neposkytuje shodnou
implementaci s preview/privacy/`unknown` hranicí; žádný její kód ani neveřejné
detaily se nepřenášejí. Rozhodnutí:
[ADR 0008](docs/adr/0008-context-and-publication-contracts.md#bounded-iterativní-hledání--f-m3-search-02).

F-M3-SEARCH-03 **reuse/adaptuje** `SearchRuns`/`SearXNGAdapter` jako jedinou
autoritu search síťového účinku, `OllamaRuns` a `TaskOutcomes` pro recovery a
obecnou `AutonomyQueue`, action registry, approval digest, UI lease a durable
countdown pro orchestrace. Nové jsou pouze reviewovaná akce
`search.iterative-query`, striktní bounded continuation envelope a explicitní
reconciliation mezi existujícími journaly. `query.external` se odmítá, protože
je svázaný s jiným providerovým approval journalem. Agent framework, obecný
worker/message queue, druhý search journal, skrytý tool call a automatická
publikace se nezavádějí. Soukromá inventura nedokládá shodnou dvojici autorit
a crash kontrakt; nepřebírá se z ní kód ani neveřejné detaily. Rozhodnutí:
[ADR 0045](docs/adr/0045-governed-automatic-search-dispatch.md).

`F-M4-DYNAMIC-WORKFLOW-01` **reuse/adaptuje `ActionRegistry`,
`AutonomyQueue`, activation/approval digesty, SQLite `BEGIN IMMEDIATE`, UI
lease/countdown, audit `step_revisions`, search continuation a explicitní
doménovou reconciliation**. Typované vstupy/výstupy, obecné návaznosti a
append-only revize plánu jsou rozšíření téže node-local autority, nikoli nový
planner writer. Agent framework, message queue, mutable přepis plánu,
automatické zvýšení limitu, retry `unknown` a druhý doménový writer se
odmítají. Soukromá inventura nedokládá shodný approval/privacy/recovery
kontrakt; nepřebírá se z ní kód ani neveřejné detaily. Rozhodnutí:
[ADR 0047](docs/adr/0047-dynamic-workflow-plan-revisions.md).

`F-M4-RESEARCH-WORKFLOW-01` **reuse/adaptuje obecné append-only revize,
`SearchRuns`, search candidate builder, `PublicSourceRuns`, strukturovanou
projekci, `ContextBuilder`, `OllamaRuns`, `TaskOutcomes` a samostatnou
publikaci draftu**. Reader dostane čistý candidate builder obdobný search
builderu, ale search, fetch ani providerový účinek nedostanou druhého writera.
Nové jsou uzavřené výzkumné akce, profilová policy, bounded source ledger a
planner krok, jehož validovaný výstup může idempotentně navrhnout nejvýše jednu
revizi. Pevná pipeline, nový research journal, agent framework, skrytý tool
loop, crawler, automatické zvýšení limitu, retry `unknown` a automatická
publikace se odmítají. Soukromá inventura nedokládá komponentu se shodným
kontraktem autorit, privacy a recovery; nepřebírá se z ní kód ani neveřejné
detaily. Rozhodnutí:
[ADR 0048](docs/adr/0048-dynamic-research-workflow.md).

F-M3-PUBLIC-SOURCE-READER-01 **reuse/adaptuje** stavový a no-retry recovery
vzor `SearchRuns`, standardní knihovnu pro HTTP/TLS, `ContextBuilder` a bezpečné
textové vykreslení společného desktop/web UI. Používá však samostatný
`PublicSourceRuns` journal a run-scoped fsync staging, protože fetch dokumentu
má jiné requesty, bajty, výsledky a recovery než search snippet. Nové jsou
SSRF-safe DNS validace a connect pinning, sekvenční robots preflight a bounded
`static-html-v1` projekce. Obecný crawler, headless browser, cookies/login,
automatické redirecty, MIME sniffing a automatická projektová publikace se
odmítají. Rozhodnutí: [ADR 0033](docs/adr/0033-public-source-retrieval.md).

F-M3-PUBLIC-SOURCE-READER-02 **reuse/adaptuje** stávající stdlib `HTMLParser`,
`PublicSourceRuns`, kanonickou JSON serializaci, Context Manifest a inertní
sdílené desktop/web UI. Uzavřená bounded projekce přidává typy bloků,
nadpisovou cestu, stabilní anchory a tabulkové řádky bez druhého fetch
journalu. Readability/BeautifulSoup, headless browser, heuristické
přeskupování článku a nový parserový runtime se odmítají, protože by pro tento
řez rozšířily závislosti nebo recovery/síťovou hranici. Soukromá inventura
neposkytuje shodnou komponentu; žádný její kód ani neveřejné detaily se
nepřenášejí. Rozhodnutí:
[ADR 0046](docs/adr/0046-structured-public-source-projection.md).

F-M4-WORKFLOW-01-A **reuse/adaptuje** `ContextBuilder`/`PreparedContext`,
provider-neutral `RoleRegistry` a backend adapter/run journals, durable
prepare/bind/result/publish vzor `SummaryTasks`, Workspace recovery a bezpečný
textový preview/RBAC desktopu i webu. `SummaryTasks` zůstává autoritou jediného
tasku/runu; nekopíruje se na dvoukrokový workflow bez nového striktního schématu.
`ChatThreads` se odmítá jako workflow autorita, protože opponent nesmí dostat
implicitní creator konverzaci. Nový malý node-local workflow journal bude
autoritou pouze workflow/step/approval/handoff evidence; backend run store a
Workspace journal si zachovají své oddělené účinky a recovery. Soukromá
inventura neobsahuje komponentu s doloženým Context Manifest, aplikačním RBAC,
trojím potvrzením, durable `unknown` a Workspace recovery; nepřebírá se z ní
kód ani názvy. Agent framework, message queue, provider pool, vektorová DB a
druhý Git writer se pro v1 odmítají. Rozhodnutí:
[ADR 0008](docs/adr/0008-context-and-publication-contracts.md#artifact-based-creatoropponent-handoff--f-m4-workflow-01-a).

IMP-02 **reuse/adaptuje** `ProjectCreation`, validaci snapshotu,
Workspace/Journal/Index, standardní immutable source/snapshot artefakty a
existující desktop/web autorizační hranice. `ProjectCreation` přijímá předem
validovaný počáteční snapshot, uloží jej do vlastního durable stagingu a vytvoří
jediný počáteční commit; nevzniká druhý Git writer ani importní databáze. Nový
společný UI adaptér reuseuje stejnou službu a `ProjectCreation` journal; pouze
rozlišuje server-local cestu od přesné desktopové in-process capability.
Nevzniká druhý importér ani persistentní autorita. Nový
stdlib parser je omezený na doložený osobní NotebookLM Google Takeout formát a
HTML ukládá jako data; společný artifact preview z něj stdlib parserem odvozuje
jen bounded Markdown a klient jej vykresluje vlastními DOM uzly přes
`textContent`. Enterprise
API, session cookies, scraping,
spojování podle názvu, automatické rozbalování nested archivů a obecný ETL
framework byly odmítnuty. Soukromá inventura neposkytla komponentu se stejným
formátem, provenance a recovery kontraktem; nebyl z ní převzat kód ani názvy.
Rozhodnutí: [ADR 0029](docs/adr/0029-notebooklm-takeout-project-import.md).

MOD-01 **reuse/adaptuje** bounded striktní JSON parser, fail-closed validaci a
verzované capability hranice tohoto repozitáře. Pro read-only load-time kontrolu
používá Python stdlib HTTP bez nové runtime závislosti; redirect a nelokální
endpoint odmítá. První externí modul používá Python stdlib a standardní
Cloudflare Worker API, ale nepřebírá cizí kód ani provider SDK. Soukromá
inventura byla použita jen ke kontrole, že obecné backendové a lokální API
komponenty neřeší tento manifest/kompatibilitní kontrakt; jejich převzetí bylo
odmítnuto kvůli odlišné autoritě, recovery a licenčnímu kontextu. Rozhodnutí:
[ADR 0026](docs/adr/0026-module-unified-api.md).

MOD-01-UI **reuse/adaptuje** existující same-origin autentizované UI/API,
node-local atomické bindingy, SQLite run journal a explicitní preview/confirm
tok externích operací. Generátor ani jeho doménový model se nekopírují do hosta:
Workspace automaticky zjistí přítomnost modulu, ale spustí jeho pevný entrypoint
až po explicitním povolení a kontrole verze manifestu, přesné deklarace a
reviewovaných SHA-256 runtime souborů. Git commit není runtime kontraktem.
Obecný plugin loader, shell příkaz z konfigurace a přímý zápis do projektového
Gitu byly odmítnuty.
Rozhodnutí: [ADR 0027](docs/adr/0027-pinned-publication-cms-invocation.md).

Publikační model A, etapa PUB-A, **reuse/adaptuje** `Workspace.transact`,
existující artifact layout, snapshot/transition validaci, nativní receipts,
`CrossReferences`, projektový vztahový resolver, `project_output_publication`,
stávající CMS editor a generátor a Cloudflare transport. `output_execution`
poskytuje použitelný vzor atomické materializace a manifestové kontroly, jeho
provozní store se však nestává projektovou CMS databází. Soukromá inventura byla
zohledněna bez přebírání kódu či detailů. Per-project kopie globální DB, zápisy
modulem přímo do Gitu, živý `dist/sites` jako autorita vydání a univerzální
publikační registry jsou **reject**. Implementace adaptuje modul 0.5.0 pro
explicitní katalogovou projekci a zachovává samostatný verzovaný checkout;
neprovádí nové licenční ověření externího zdroje. Kontrakty k review:
[ADR 0091](docs/adr/0091-project-publication-model-a.md).

PUB-CONTENT-01 **reuse/adaptuje** `Sources.import_sources` pro verzované
redakční podklady, `Workspace.transact` a existující native journal/receipts pro
kurátorované stránky a modulový sitegen/šablonu pro datově řízený graf webů.
ZIP adaptér pouze vytváří normalizovaný importní plán; není druhý CMS ani
publikační oprávnění. Soukromý hlavní intent koordinuje nativní dávky po dvaceti
zdrojích a stránkové operace s deterministickými ID. Existující web-static
renderer vrací escaped pre, proto byl pro galerie a společnou navigaci
**reject**; jeho oddělené schopnosti zůstávají zachované. Bez převzetí externího
kódu. DNS rozšíření adaptuje stejný privátní provider store a writer lock s oddělenou
tabulkou intentů, pevné Cloudflare API a samostatný preview/confirm. Nezavádí
druhý credential store ani klientská oprávnění z pouhé deklarace domény.
Podrobnosti a recovery:
[projektové stránky a soukromý náhled](docs/publication-portfolio-preview.md).

M0-06b **reuse** stávající launcher a desktopový kód ve zdrojovém archivu. Samostatný allowlist zdrojové distribuce zahrnuje testy a veřejné dokumenty; užší allowlist Omnia deploye zůstává oddělený, protože nepřenáší celý vývojový balíček. Nezavádí se bundler ani kopie Qt runtime.

M0-07 **adaptuje** existující storage scénáře a fixtures, **reuse** Git/Index/validate_snapshot. Nové případy ověřují konflikt páru obsah/sidecar a sémantickou validaci bez dalšího Git adapteru nebo kopírování cizí synchronizační vrstvy.

M0-06c **adapt**: doporučení zachovat Python/Git/SQLite a Qt UI, ověřit PySide6 místo portu jádra. **Evaluate** systémové závislosti a .deb; runtime bundler odložen do doložené potřeby. Důvody, oficiální licenční podklady a neověřené části jsou v [ADR 0009](docs/adr/0009-desktop-distribution-assessment.md).

M0-06d **adaptuje** stávající Qt obal na PySide6 a shiboken6; sdílené UI/API beze změny. Použity distribuční binding moduly rozbalené do /tmp, bez převzetí cizího aplikačního kódu. Ověření a měření: [ADR 0010](docs/adr/0010-pyside-desktop-validation.md).

Instalační .deb **reuse** stávající spikes a systémové dpkg-deb; **adapt** vzoru úplného dočasného artefaktu s hardlink publikací. Balík má užší runtime allowlist než zdrojový archiv; neobsahuje další kopii Qt ani instalační framework. Viz [ADR 0011](docs/adr/0011-debian-package.md).

Offline test **reuse** .deb builder a existující WebEngine smoke, **adapt** Linux unshare/setpriv/ip pro oddělenou síť s lokálním X11 socketem. Nezavádí druhý desktop ani produkční sandbox; hranice v ADR 0011.

M0-06 uzavírá **adapt/reuse** Python/Git CLI/SQLite a PySide6 pro M1 dle [ADR 0013](docs/adr/0013-m1-stack.md). C++ port ani hybrid se bez doloženého problému nezahajují. Produkční status reuse tím není přiznán.

Cílový probe **adaptuje** scénář z `tests/test_workspace.py` a dvojici obsah/sidecar z testových fixtures; **reuse** Workspace, Git a snapshot. Samostatný modul ve spikes lze přenést stávajícím deploy allowlistem bez rozšíření přístupu na jiná data nebo přidání nové storage vrstvy. Měření rozlišuje čas celé pomocné operace a apply/recover; Python RSS není součet všech procesů.

M1-01 **adaptuje** konfiguraci v1, Workspace/Index a autentizovaný lokální handler. Služba Projects pouze propojuje existující validaci a koordinované čtení; nepřebírá cizí storage/API framework. UI používá stávající PySide obal a bezpečné textové vykreslení. Soukromá inventura nepřidává pro tento omezený krok potřebnou komponentu; žádný externí kód nebyl kopírován. Kontrakt: [ADR 0014](docs/adr/0014-project-read.md).

M1-02 **adaptuje** Git, Workspace, konfigurační validátory a fsync/flock vzor journalu. Nový uzlový journal řídí inicializaci a registraci (odlišný lifecycle od změn artefaktů); neslouží jako druhý projektový index. Dávka UX-UNIFIED-01 znovu používá tuto doménovou službu a její receipt/recovery ve společném preview/confirm adaptéru; Qt zůstává pouze systémovým pickerem, který vydá přesnou operation-scoped capability. Přenos cizího frameworku ani komponenty z lokální inventury není pro tento kontrakt potřebný. [ADR 0015](docs/adr/0015-project-creation.md).

F-M1-PROJECT-LOCATION-01 **reuse/adaptuje** `ProjectCreation.register`, jeho
uzlový operation journal, validaci `Projects` a immutable `Sources` →
`Workspace` import. Oprava cesty přidává recovery mezi ownerem existujícího
projektového journalu a atomickou node registrací; nekopíruje Git data ani stav
mezi filesystemy. Odebrání doslova chybějícího rootu reuse stejný uzlový
journal a mění pouze registraci; stav ani data nemaže a nenahrazuje pozdější
bezpečné odstranění projektu. Webový upload je jediný bounded endpoint nad
stejným importním kontraktem, ne obecný filesystemový most, nová databáze nebo
další framework.

F-M1-PROJECT-DELETE-01 **reuse/adaptuje** jediný node writer lock a atomickou
publikaci `ProjectCreation`, Workspace/Journal pending kontrolu, Git/Index a
existující preview/confirm UI. Nová tabulka ve stejném node-local operation
journalu koordinuje pouze odstranění, koš, obnovu a purge; není projektovým
indexem ani druhým Git writerem. Node-local chat/AI/transfer/administration
autority se inventarizují a aktivní nebo `unknown` účinky blokují operaci;
dokončené záznamy se nemažou napříč databázemi. Obecný cleanup framework a
nová storage závislost byly odmítnuty, protože by nezajistily přesné ownership,
inode-bound recovery a fail-closed hranici. Rozhodnutí: [ADR 0031](docs/adr/0031-recoverable-project-removal.md).

M1-03/UX-UNIFIED-01-E **adaptuje** Workspace transakce o stabilní ID/digest požadavku, Projects o sdílený autorizovaný přístup a editor existujícího dokumentu o společnou stránku a úzce typované HTTP adaptéry. **Reuse** Artifacts save/delete, Git/Index, journal/receipt, metadatové validátory a lokálního autora z ProjectCreation; potvrzené smazání přidává pouze preview digest, ne nový zápisový mechanismus. Hlavní TODO používá rezervované UUIDv5 uvnitř existujícího schématu; nová storage ani cizí editor nejsou potřeba. Vytvoření dokumentu/TODO zůstává do úplné parity nativní. [ADR 0016](docs/adr/0016-markdown-editor.md).

M1-03a **reuse/adapt**: společné čisté Markdown funkce z editoru přesunuty do `spikes/markdown_documents.py`, čtení TODO rozšiřuje existující Workspace snapshot a autentizovaný projektový přehled. HTML details/summary poskytují sbalitelné větve bez nové knihovny, parseru nebo mutujícího endpointu. [Kontrakt](docs/adr/0016-markdown-editor.md).

M1-04/UX-UNIFIED-01-E **reuse/adapt**: ArtifactHistory používá autorizovaný Workspace, Git wrapper, validaci snapshotu a sdílený Markdown document reader. Společná read-only stránka a dva úzce typované endpointy nahradily Qt viewer; síťový adaptér přidal fail-closed `local-only` kontrolu. Git diff pracuje jen s adresářem vybraného UUID bez externích driverů; historické project.json používá stejný validátor se samostatným ověřením dnešní konfigurace. Žádná další storage/framework ani externí komponenta není potřebná. [ADR 0017](docs/adr/0017-artifact-history.md).

M1-03b **reuse/adapt**: záložky levého panelu používají stejný `result.artifacts` a `main_todo` ze stávajícího projektového čtení. DOM textContent zachovává bezpečné vykreslení názvů/ID, ARIA záložky doplňují klávesnicové přepínání. Bez další knihovny, API, parseru nebo zápisové cesty.

F-M1-DELETE-01/M1-08 **reuse/adapt** existujícího odstranění v Artifacts, Workspace/Journal/Index a nativního potvrzení Qt. Samostatné [akceptační testy](tests/test_artifact_deletion.py) rozšiřují ověření o odstranění sidecar/frontmatter a procesní recovery bez nové storage nebo knihovny. Kontrakt ADR 0003/0016 se nemění; výsledky drží [WORK_LOG](WORK_LOG.md#f-m1-delete-01--ověření-bezpečného-odstranění-dokumentu--2026-09-15).

F-M1-META-01/V-04 **reuse/adapt** současného striktního validátoru metadat, importního request digestu, Git blobů a Workspace/Journal/Index recovery. Designed výstup [ADR 0023](docs/adr/0023-metadata-and-import-provenance.md) nepřidává parser, storage ani externí závislost; zachovává v1 a vyhrazuje novou verzi pro podrobnou importní provenance. Implementace v2 a migrace jsou samostatná navazující feature.

F-M1-SOURCE-01/V-05 **reuse/adapt** nativního importu, validátoru metadat, Git historie, Workspace/Journal/Index a relačních vztahů. [ADR 0024](docs/adr/0024-source-immutability-and-versioning.md) definuje neměnné bajty pod jedním UUID, novou verzi jako nový artefakt a transition validaci bez nové databáze nebo content-addressed storage. Implementace vynucení a UI zůstává navazující feature.

IMP-01 **reuse/adaptuje** `Sources`, Workspace journal/receipt, Git/Index,
striktní metadata v2, same-origin API, RBAC a sdílené desktop/web UI. Nový
node-local journal řeší pouze OAuth selection, bounded download a staging před
jedinou Workspace publikací; není projektovým indexem ani sync databází.
Systémový prohlížeč a oficiální Google REST kontrakty nahrazují provider SDK,
široký cloud file manager i login ve WebEngine. Soukromá inventura nenabídla
komponentu se stejným per-file OAuth, provenance a recovery kontraktem; nebyl
převzat cizí kód ani neveřejné názvy. Rozhodnutí: [ADR 0032](docs/adr/0032-google-drive-import.md).

F-M3-PUBLIC-SOURCES-01 **reuse/adaptuje návrhové vzory**, nikoli jednu
existující implementaci: durable stavový automat `SearchRuns`, stdlib HTTP/TLS
validaci backendů, Context Manifest, immutable `Sources` a jedinou
Workspace/Journal/Git/index publikační hranici. Search run ani LLM run se
nerozšíří o jiný síťový účinek; bounded získání zdroje potřebuje vlastní
`PublicSourceRuns` autoritu. Oficiální CKAN/DCAT, MediaWiki, Crossref a Atom
kontrakty byly posouzeny jako budoucí malé adaptéry. První doporučená vertikála
je explicitní statická HTTPS stránka bez redirectů, credentials, JavaScriptu,
assetů a link traversal. Obecný crawler, browser automation, provider SDK pool,
RAG/vector DB, MIME sniffing a automatická publikace byly odmítnuty. Soukromá
inventura neposkytla shodnou preview/privacy/SSRF/recovery/provenance
komponentu; žádný kód ani neveřejné detaily se nepřenášejí. Rozhodnutí:
[ADR 0033](docs/adr/0033-public-source-retrieval.md), podklady:
[průzkum zdrojů](docs/public-sources-research.md).

PLAN-TASK-GRAPH-01 **reuse/adaptuje** validovaný read-only DAG, deterministické
SVG a bezpečné DOM vykreslení z `DEV-ROADMAP-GRAPH-01`, ale odděluje obecný
projektový plán od vývojové roadmapy tohoto repozitáře. Autoritou zůstává
existující hlavní TODO v Git snapshotu a podgrafy pouze vybírají stabilní ID;
nevzniká další databáze, writer ani závislost na externí grafové knihovně.
Rozhodnutí: [ADR 0055](docs/adr/0055-project-task-plan.md).

COMP-01 **reuse/adaptuje** validovaný Git snapshot a artifact hash kontroly,
Context Manifest/approval/`unknown` hranice z ADR 0008, atomické materializace
z ADR 0018, typed output receipts z ADR 0030 a jediný Workspace writer. Julia
run vyžaduje samostatný node-local journal, protože LLM run ani Workspace
journal nemají stejný lokální procesní účinek. Oficiální Julia runtime je
**evaluate**, nikoli nová závislost této návrhové dávky: první implementační
kandidát je připnutá node-managed Julia 1.10.12 LTS na Linux glibc x86-64 a
ARMv8, s exact Project/Manifest a předpřipraveným offline depotem. Julia má MIT
licenci, ale runtime, balíčky a artifacts vyžadují samostatný third-party
inventář před distribucí. Distro balík, pohyblivý Juliaup channel, shell command,
uživatelský depot/startup, `Pkg.instantiate` během runu, obecný job server a
cache v projektovém Gitu jsou **reject**. Soukromá inventura neobsahuje shodný
Julia/recovery kontrakt a nepřebírá se z ní kód ani neveřejné detaily.
Rozhodnutí a primární zdroje: [ADR 0057](docs/adr/0057-julia-computation-contract.md).

COMP-02 toto rozhodnutí implementuje bez převzetí cizího kódu. **Reuse** tvoří
existující `MaterializationCache`, validace Git snapshotu a jediný Workspace
writer; **adapt** je samostatný Julia SQLite journal a schema-v4 computation
provenance. Pro OS hranici se používá externí systémový `bubblewrap`; runtime
je externí node-managed oficiální Julia 1.10.12, nikoli distribuovaný obsah.
Fyzicky ověřen je pouze Linux glibc aarch64 profil. Obecný job server,
automatické runtime aktualizace, runtime/depot v Gitu a LLM run store zůstávají
**reject**. Provozní evidence: [Julia runner](docs/julia-runner.md).

COMP-03 **reuse** používá `JuliaExecutor`, jeho SQLite journal,
`MaterializationCache` a jediný Workspace writer beze změny autority. **Adapt**
je pouze shared projektová projekce validních definic, request-local identita a
RBAC/privacy kontrola, background dispatch mimo omezené HTTP workery a bezpečné
DOM UI se dvěma oddělenými potvrzeními. Doplněný editor **adaptuje** existující
Workspace transakci, validátory snapshotu a bezpečné textové editory: atomicky
spravuje čtyři `document` artefakty, zatímco imported immutable `source`
artefakty záměrně odmítá. Externí IDE/editor framework ani syntax-highlighting
knihovna nejsou pro bounded šablony potřeba. Druhý runner, nový job store, kopie
recovery logiky, automatický retry po restartu a přímý zápis výsledku do Gitu
jsou **reject**.

Rozšířená evidence modelů dále **reuse/adaptuje** stejnou validovanou projekci,
bezpečný DOM a Workspace writer. Import `.jl` zůstává před uložením pouze v
lokálním editorovém draftu; nevzniká druhý importní store. Odstranění adaptuje
exact-preview a idempotentní Workspace transakci na celý čtyřartefaktový
balíček a odmítá cizí vztahy. Obecný filesystem picker backend, automatická
konverze MATLABu a samostatný katalog modelů mimo Git jsou **reject** pro tuto
dávku.

DEV-IDE-TODO-01 **reuse/adaptuje** Projects/ArtifactActions, validovaný plán
ADR 0055/0059, stdlib SQLite, existující Host/Origin/JSON HTTP kontrakt,
sdílený web/desktop UI a nativní capability. Nové malé Code/VSCodium rozšíření
používá Node filesystem/HTTP, Git CLI a stabilní Extension API; nevytváří
projektový writer. Soukromá inventura neposkytla ekvivalent se stejnou
autoritou a recovery, žádný externí kód není přenesen. FUSE,
FileSystemProvider, povinné MCP a message broker jsou **reject** pro tuto
dávku. Kontrakt a primární zdroje: [ADR 0060](docs/adr/0060-local-file-ide-bridge.md).

Upřesnění DEV-IDE-TODO-01 **adaptuje** existující settings sidebar, plné
settings panely a tabulky; parent connection a projektová mapování zůstávají
v témže node-local SQLite journalu. Reuse původních sessions/messages
zachovává receipts a schema-v1 kompatibilitu. Nepřidává se další server,
framework ani projektový writer; změnu scope a atomické recovery drží ADR 0060.

DEV-01-E-RECONCILE-REVIEW **reuse/adaptuje** existující projektový sidebar
Nástroje, hlavní tabpanely, bezpečné DOM vykreslení a RBAC hranice sdíleného
desktop/web UI. Data i rozhodnutí zůstávají v jediné existující node-local
roadmap refinement SQLite queue; detail používá exact proposal HEAD a bulk
accept/reject jednu SQLite transakci nad explicitními pending ID. Nový UI store,
projektový writer, framework nebo kopie proposal stavu jsou **reject**.
Reconciliation rozšíření **adaptuje** stejný `task_graph` parser/validátor a
jediný `Workspace.transact` writer: accepted návrhy skládá do exact kandidáta,
po každé typované změně znovu validuje celý graf a potvrzení váže na preview
SHA-256. Vlastní obecný Markdown framework, druhý projektový store a zápis mimo
journal/Git/index recovery hranici jsou **reject**.

DEV-01-E-REBUILD-01 **reuse/adaptuje** commit-pinned `roadmap_migration`
inventuru a `PinnedRepository`, validovaný same-node `OllamaBinding`, existující
`OllamaAdapter`/`OllamaRuns` exactly-once journal a stdlib JSON/SHA/atomický
rename. Starý mapping builder, refinement proposal queue a importovaný cíl jsou
pro novou source-first transformaci **reject**, protože by znovu zavedly
chybnou cílovou autoritu a lokální clusterovou korekci. Nový LLM framework,
vektorová DB, RAG, druhý projektový writer a přímé modelové editace Markdownu
se nepřidávají; kandidát vzniká deterministicky z validovaného mezimodelu.


DEV-IDE-RECONNECT-01 **adaptuje** existující IdeBridge SQLite credentialy,
privátní ordinary-file publikaci a desktop running_api. Rozšíření zachovává
SecretStorage a mapování, přidává ověření podepsané lokální adresy před HTTP
požadavkem. Obecný VSIX reuse stávajícího balení umožňuje update bez párování.
Pevný společný port byl odmítnut kvůli kolizím více lokálních uzlů; externí
komponenta se nepřebírá. Recovery: [ADR 0060](docs/adr/0060-local-file-ide-bridge.md).


OPS-BACKEND-AVAILABILITY-01 **reuse/adaptuje** `BoundedHTTPServer`, stdlib
`Thread`/`Condition`, immutable `OllamaBinding`, původní TLS-pinned
`OllamaAdapter.probe` a read-only administrační autentizaci. Automatické sondy
mají vlastní jediný procesní worker bez fronty a cache osmi přesných bindingů;
HTTP handler vlastní jen krátkou odpověď. Stávající monitor UI načítá vzorek
místo blokujícího ručního testu. Nová databáze, externí framework, obecný pool,
provider fallback a paralelní projektové zápisy se odmítají. Soukromá inventura
nepřináší komponentu se stejným lifecycle a request ownership kontraktem;
žádný externí kód ani neveřejný detail se nepřebírá. Rozhodnutí a recovery:
[ADR 0050](docs/adr/0050-bounded-http-monitor-concurrency.md#rozšíření-2026-10-30--automatická-dostupnost-backendu).

## DEV-03 — sidebar Workspace (2026-10-31)

**Reuse/adapt:** `IdeBridge`, parent connection/map/bind a ordinary-file mailbox;
`Projects`, task graph validátor, `Workspace.transact` a native journal pro
explicitní lidské review; společné desktop/web UI; nativní TreeView/Webview
API editoru. Nové scoped panel/document akce, review intent/outcome a
content-addressed manifest doplňují existující kontrakt, nový runtime ani
závislost nejsou nutné. **Reject:** FUSE/FileSystemProvider a přímý Git writer
v rozšíření — pro lokální export nejsou potřebné a zavedly by další správu
recovery/plánovací autority. Žádný externí kód se nekopíroval.
Viz [ADR 0060](docs/adr/0060-local-file-ide-bridge.md) a
[kontrakt panelu](docs/ide-workspace-sidebar.md).

## Dependency-only scan roadmapy (2026-10-31)

Řez `PLAN-SEMANTIC-AUDIT-01` **reuse/adaptuje** stávající
`RoadmapRefinement` queue/reconciliation, task graph, ContextBuilder,
OllamaAdapter/OllamaRuns, webové review, TUI a Workspace.transact.
Zaměření a evidence se izolují v `roadmap_dependencies`; další plánovací
databáze, broker ani alternativní projektový writer nejsou potřeba.
Viz [ADR 0061](docs/adr/0061-focused-roadmap-dependency-review.md).

PLAN-QUEUE-01 **reuse/adaptuje** `Projects.open`, `project_task_graph`,
`Journal.lock`, `private_directory`, `sync_dir` a privátní souborovou publikaci
podle ADR 0060. Fronta je lokální uspořádaný výběr task ID mimo Git, nikoli další
plán nebo index. Vlastní malá služba doplňuje kontrolu revize a kaskádové odebrání;
nová databáze či broker by duplikovaly existující hranice. Recovery a omezení:
[fronta úkolů](docs/task-queue.md).

Globální fronta podle přímého zadání 21. 11. 2026 **reuse/adaptuje**
`TaskQueue`, jeho atomic replace/fsync a owner lock, `queue_faults`, projektové
výřezy a `IdeBridge` lifecycle. `OwnerTaskQueue` doplňuje oprávněný pohled napříč
projekty a přesun dvojice project/task ID; samostatná sekce sdíleného UI
používá HTML drag/drop a přístupné šipky. Projektový výřez i globální pořadí
jsou v jednom owner JSON; samostatné autoritativní fronty, druhý writer/journal,
DB nebo přiřazování jiným uživatelům jsou mimo tento řez. Migrace a recovery:
[ADR 0087](docs/adr/0087-owner-task-queue.md).

PLAN-QUEUE-03 **adaptuje** stejný `TaskQueue.execute`, `assess` a atomický
JSON writer se zámkem fronty i projektu; přidává revizně kontrolovaný přesun
jediného ID a ovladače ve stávající stránce fronty. Reuse `IdeBridge` idle
refresh zachovává staré balíčky a lidské receipts. Nový writer, databáze,
journal ani samostatný frontend by duplikovaly existující hranice. Recovery
a akceptaci doplňuje [fronta úkolů](docs/task-queue.md).

Hotfix opravy fronty v MON-08 **reuse/adaptuje** TaskQueue `assess`,
`dependency_start_blockers`, stávající owner/project lock a atomický JSON
writer. Přidává explicitní repair-preview/repair a jednotlivé vyřazení
odkazu; zachovává příznaky, audit a neměnné IDE balíčky/receipts. Ruční
přesun v neplatné frontě nesmí přidat novou chybu. Druhý writer/journal,
vyprázdnění celé fronty, tiché mazání chyb a bypass IDE publication/review
guardů jsou **reject**. Veřejná i dosavadní soukromá inventura nepřináší
další potřebnou komponentu; externí kód se nepřebírá. Scope a recovery:
[fronta úkolů](docs/task-queue.md).

PLAN-QUEUE-02 **reuse/adaptuje** `TaskQueue`, `IdeBridge`, jeho scoped
messages/receipts/review, `Workspace.transact`, metadata a task graph,
content-addressed export a nativní sidebar. Nový modul izoluje immutable packet,
řetězec přijatých receipts a omezený průchod odkazy; nový běhový framework,
agent runner ani projektový writer nejsou potřebné. Frontové flags se odvozují
z existujícího review journalu, nepřidává se druhý completion writer.
Hardlinky/symlinky míří pouze do exportní cache, nikdy do kanonického Gitu.
Recovery: [ADR 0062](docs/adr/0062-pinned-queue-handoff.md).

Oprava cyklu review/refresh **adaptuje** tentýž packet, `status(check_queue=False)`,
review intent a nativní HEAD/CAS writer. Již doručený report lze posoudit i po
změně pracovní fronty; nové reporty nadále vyžadují aktuální výběr. Dokončené
odkazy mohou zůstat jako historie bez předstírání přijatého reportu. Druhý
writer, automatické zamítání zpráv a mazání fronty jsou **reject**.

Obnova zastaralého IDE inboxu (0.5.9) **adaptuje** `bridge.sync`, atomický
souborový writer a serverový UUID/digest replay. Jednotlivě potvrzené stale
odmítnutí má lokální marker s důvodem; původní zpráva zůstává zachovaná.
Nový broker, falešné receipts, přeznačení reportu a retry neznámých účinků
jsou **reject**. Recovery rozšiřuje [ADR 0060](docs/adr/0060-local-file-ide-bridge.md).

AI-FILE-EDIT-01 **reuse/adaptuje** `ExplicitTaskPlan`, Context Manifest,
`TaskOutcomes`, sdílený raw editor, `Artifacts.save` a `Workspace.transact`.
Nový modul váže přesný diff na původní ID/revizi a ukládá schválený požadavek
ve stávajícím result slotu úlohy. Nevzniká další writer, schema databáze ani
plánovací úložiště. Samostatný editor nebo přímý zápis modelu by obcházely
stávající ochranu změn a native recovery. Rozsah a obnova:
[úprava vybraného dokumentu](docs/ai-file-edit.md).

Doplnění AI-FILE-EDIT-01: **reuse/adapt** existujícího Ollama NDJSON parseru,
run journalu, task routeru, streamované HTTP projekce a společného chat progress
UI. `task_stream` přidává pouze volatile owner-scoped deadline a rozhodnutí
uživatele; hard limit přeruší původní socket. Nevzniká druhý provider client,
durable writer, scheduler ani retry mechanismus. Viz
[časové limity](docs/ai-file-edit.md#průběžný-přenos-a-časové-limity).

AI-FILE-EDIT-01 patch doplnění **reuse/adaptuje** uzavřený AI outcome, role a
Context Manifest, sdílený editor, task graph validátor, TaskOutcomes a původní
native writer. Malá pure funkce sestavuje přesné neprotínající se změnové bloky
proti původnímu tělu; nejde o nový merge algoritmus ani obecný patch executor.
Fuzzy aplikace, shell/`git apply` nad modelovým vstupem a další závislost byly
odmítnuty: model nesmí vybírat cesty ani přepisovat nejbližší podobný úsek.
Schválení nadále váže výsledné tělo, takže recovery nepřidává druhou aplikaci
patche. [Kontrakt](docs/ai-file-edit.md#patch-namísto-celého-dokumentu).

AI-FILE-EDIT-01 blokové editace **reuse/adaptují** Context Manifest a jeho
projekce, Ollama Structured Outputs, AITaskOutcome, společný editor/diff,
TaskOutcomes a native writer s obnovou dle ADR 0003. Nový omezený scanner
určuje rozsahy nadpisů, odstavců, seznamů a fences bez serializace celého AST.
Přesun kopíruje původní text. Textové kotvy neposkytují identitu bloků;
obecný AST serializer, fuzzy aplikace, nový journal a další transakční
engine byly odmítnuty. Bez nové závislosti či převzetí externího kódu.
[Rozhodnutí a limity](docs/adr/0064-markdown-block-patch-engine.md).

Revize blokové role v2 **adaptuje** existující Ollama JSON schéma a připnutou
projekci Context Manifestu pro výčet povolených ID a dokumentového hashe.
Nepřidává další výběr cíle, journal, provider ani opravování výstupu modelu;
autorizace a sémantická validace zůstávají v původním aplikátoru. Role v1
zachovává původní schéma pro dřívější běhy.

Izolované self-ladění **reuse/adaptuje** ProjectCreation/Artifacts pro
syntetické fixtures, ContextBuilder, OllamaAdapter/OllamaRuns, registrované
role, RunDeadline a původní validaci bloků i celého grafu. Přenosné části
dočasných ručních smoke skriptů byly nahrazeny omezenou opakovatelnou kampaní.
Model navrhuje pouze patch či omezený profil; deterministická kritéria,
autorizační rozsah, source kód a produkční nastavení nemění. Bez přenosu
cizího kódu, dalšího providera, writeru či modelového soudce. Reuse katalog
nepřinesl důvod nahrazovat existující execution/recovery mechanismy.
[Kontrakt a příkaz](docs/markdown-self-tuning.md).

Oprava velkého finálního Ollama rámce **adaptuje** stávající bounded NDJSON
reader a normalizaci výsledku. Běžný limit rámce se nemění; výjimka pro
ověřené finální context tokeny sdílí dosavadní celkový limit přenosu a tokeny
se nezachovávají. Bez nového transportu, závislosti, opakování modelu nebo
persistentní vrstvy. [Kontrakt](docs/ai-file-edit.md#velikost-providerových-rámců).

MON-01 **reuse/adaptuje** Artifacts.workspace, registraci a local_author,
Workspace.transact, writer lock, journal, Git CAS/receipts a původní Index.
Metadata validátory zahrnují uzavřené reportingové revize a jejich neměnnost;
čistý doménový validátor ověřuje reference před stejným writerem. Nový writer,
druhá DB, provider ani frontend nejsou potřeba. Soukromá inventura nepřinesla
důvod nahrazovat místní engine; externí kód se nepřenášel. Ruční jednofázový
intent používá původní Workspace journal, nikoli scheduled ReportRun.
Recovery: [ADR 0068](docs/adr/0068-manual-reporting-transactions.md).

MON-02 **reuse/adaptuje** PublicSourceBinding/Request/Runs a StaticHTMLAdapter,
bounded textovou projekci, místní autora, reportingové schéma/PinnedRef a
Workspace.transact s původním writerem, journalem, Git CAS a indexem. Úzký
textový adaptér zpřísňuje robots/MIME/storage pravidla; přidává se připnutá
collector policy a origin backoff ve stejném fetch journalu. Druhý fetch engine,
projektový writer, parser, browser, SDK či LLM by hranice duplikovaly. Soukromá
inventura nepřinesla důvod nahrazovat místní komponenty a kód se nepřenášel.
Rozhodnutí/recovery: [ADR 0069](docs/adr/0069-reporting-source-collector.md).

XREF-01 **reuse/adaptuje** Artifacts/Projects a registraci projektů,
Administration, ContextBuilder/ChatService, inertní artifact_preview,
metadata/index a Workspace.transact s původním journalem, Git CAS a receipts.
Nové jsou uzavřený referenční formát a soukromá obnovitelná per-user cache;
druhý writer, autoritativní DB ani kopie cizích bajtů v indexu nejsou potřeba.
Veřejná i soukromá inventura nepřinesly důvod nahrazovat existující komponenty;
externí kód se nepřenášel. Rozhodnutí/recovery:
[ADR 0070](docs/adr/0070-local-artifact-references.md).

MON-03 **reuse/adaptuje** ContextBuilder, Authority/Target, registry rolí,
backendové prepare/dispatch/BackendRuns, reportingová schémata a původní
Reporting/Workspace.transact s writer lockem, journalem, Git CAS a receipts.
Nový je uzavřený návrh a explicitní lidské review s auditovanou projekcí
kontextu. Druhý writer, run DB, provider SDK, implicitní fallback a automatický
modelový soudce byly odmítnuty jako duplicita nebo překročení scope.
Veřejná i dostupná soukromá inventura nepřinesly potřebu přenosu externího
kódu. Hranice/recovery: [ADR 0071](docs/adr/0071-reporting-proposals-and-review.md).

MON-04 **reuse/adaptuje** Reporting/Workspace.transact a jeho společný
candidate builder, sémantický validátor, writer/journal/receipts,
Period schéma a SourceCollector.resolve. Node-local autorita běhů adaptuje
SQLite/permissions vzory RoleWorkflows/PublicSourceRuns a Journal.sync_dir;
AutonomyService má odlišné doménové klíče a není náhradou periodové rezervace.
Nová run DB je požadovaná autorita podle ADR 0063, nikoli projektový index nebo
druhý writer. Další provider, knihovna scheduleru, implicitní retry/approval a
přenos externího kódu nejsou potřeba. Veřejná i dostupná soukromá inventura
byly zkontrolovány. Recovery: [ADR 0072](docs/adr/0072-reporting-scheduler-and-run-recovery.md).

MON-05 **reuse/adaptuje** ReportingScheduler včetně run/lease/candidate recovery,
SourceCollector, ContextBuilder/OllamaAdapter a BackendRuns, Reporting a
Workspace.transact s původními receipts. UI rozšiřuje sdílený desktop/web a
Administration RBAC; prezentace jsou existující PresentationDocuments. Nová
je deklarace sledování, privátní souhlas s jejím hashem a periodově odlišná
syntéza. Druhý writer, paralelní journal běhů, provider SDK a automatické
schvalování byly odmítnuty. Veřejná i dostupná soukromá inventura neposkytly
důvod kopírovat externí komponenty. Hranice/recovery:
[ADR 0073](docs/adr/0073-monitoring-ui-and-period-synthesis.md).

Izolovaný přímý RSS/Atom pilot **reuse/adaptuje** PublicSourceBinding,
StaticHTMLAdapter transport (veřejné DNS/IP, TLS, timeout a byte limit),
robots kontrolu a TextAdapter dekódování úplného gzip streamu. Nový úzký
parser používá stdlib ElementTree a vrací pouze JSON pozorování s historií
oprav; druhý projektový writer, scheduler, DB a externí reader SDK byly pro
tento experiment **reject** jako nepotřebné. Veřejná i dostupná soukromá
inventura byly zkontrolovány; externí kód se nepřenášel. Nejde o dokončený
konektor nebo integraci do monitoringu. Scope a recovery:
[RSS pilot](docs/rss-pilot.md).

Sekce **Zdroje** nad RSS pilotem **reuse/adaptuje** společnou desktop/web
navigaci, HTTP autentizaci a Administration RBAC. Reader je přesunutý do
`spikes.rss_reader`, CLI zůstává tenký kompatibilní vstup. Nová je paměťová
cache veřejných kanálů a přehled s jednotlivými/agregovanými záložkami.
Další persistentní writer, automatický worker a závislost UI na vývojových
skriptech byly **reject**; projektová data a recovery se nemění. Podrobnosti:
[Zdroje v aplikaci](docs/rss-pilot.md#sekce-zdroje-v-aplikaci).

MON-08-01 **reuse/adaptuje** Reporting record/revision/PinnedRef a jeho
společnou validaci kandidáta v původním Workspace writeru, Monitoring
materializační receipts a EvaluationScale, ReportingScheduler a HTTP/RBAC.
Nový je uzavřený WatchDefinition a DAG vstupů nad stabilními identitami;
kalendář doplňuje skutečný lokální den včetně DST. Příprava běhu připíná
vlastní i upstream definice do existujících rules/task/run struktur.
Druhý konfigurační writer, run journal, provider SDK a automatická migrace
byly **reject**. Veřejná i dostupná soukromá inventura byly zkontrolovány;
externí kód se nepřenášel. Recovery a hranice:
[ADR 0074](docs/adr/0074-independent-monitoring-definitions.md).

MON-08-02 **reuse/adaptuje** RSS parser/transport a cache, bounded
`project_document`, tvar SearXNGResult a Projects/Reporting/PinnedRef s
`SourceCollector.resolve`. Nový je společný descriptor/read/normalize
kontrakt, inertní SourceItem/SourceBatch a přehled dostupnosti ve Zdroje.
Jiný writer, crawler, scheduler, fetch journal, credential store a provider
SDK byly **reject**. Veřejná i dostupná soukromá inventura byly zkontrolovány;
externí kód se nepřenášel. Žádný provider nebyl připojený jen na základě
přijetí konfiguračních metadat. Scope/recovery:
[ADR 0075](docs/adr/0075-source-connector-contract.md).

MON-08-07, fáze **designed**, navrhuje **reuse/adapt** Administration
trust/mapping/CAS a podpisových primitives, ReportingScheduler rezervací a
fencingu, RSS/backend effect journalů, ContextBuilder a Workspace receipts.
Existující obousměrný Git sync zůstává datovým transportem; není execution
autorita. Deployment preference nejsou ověření živého uzlu ani grant.
Druhý projektový writer, sdílená SQLite DB, automatická volba koordinátora
a převzetí unknown jiným uzlem jsou **reject**. Soukromá inventura nedokládá
shodný execution/reconciliation kontrakt; kód ani neveřejné detaily se
nepřenášejí. První interní implementace adaptuje původní ReportingScheduler
FULL journal (migrace v4) pro unikátní logical effect reservation, immutable
intent, begin/result přechody a fencing převzetí před begin. Nová DB ani
writer nevznikají. Signed agreement, autentizovaný dispatch, import a fyzický
PoC zbývají; journal sám není execution oprávnění:
[ADR 0080](docs/adr/0080-monitoring-execution-placement.md).

MON-08 closure verification **reuse/adapt** native signed project/pool sync,
the existing model Context Manifest/run journal and published-output snapshot
projection. Calendar processing extends the original block scheduler and its
stable operation IDs with ZoneInfo boundaries; no second writer, job authority
or model fallback is introduced. The X connector review retains the common
source contract as the candidate, without copying external code or enabling a
provider. See [calendar](docs/monitoring-processing-calendar.md) and
[X review](docs/x-connector-review.md).

The explicit 12 November GUI correction **reuse/adapts** native block catalogs,
usage/dependency closure, sidebar navigation and the original save/CAS/receipt
path. Entity forms have separate DOM owners; complex tasks aggregate the
entity tables and store references. **Reject:** copying shared definitions,
a separate complex-task entity editor or another persistence owner. Recovery:
[entity workspaces](docs/monitoring-entity-workspaces.md).

Concrete report presentations **reuse/adapt** `published_outputs`, PinnedRef,
the existing deck encoder and `Artifacts.save` CAS/journal/receipt. One Git
transaction stores deck and source metadata; native signed sync carries both.
**Reject:** new research/model dispatch, copying an operational journal, a
second writer or overwriting an older derived deck after source correction.
Recovery and evidence: [report presentations](docs/report-output-presentations.md).

MON-08-09, první UI řez, **reuse/adaptuje** nezávislé WatchDefinition,
Reporting.apply atomic batch/receipts/graph validation, schválený Administration
peer inventář, RSS binding/filter pipeline a explicitní WatchSynthesis.
Nový společný editor ukládá RSS těžbu a navazující zpracování v jednom
původním zápisu, s odděleným placement a deklarativním manual/scheduled
požadavkem. Vlastní plánovací DB, druhý writer, implicitní execute grant,
remote fallback a přepis staršího společného formátu byly **reject**.
Nový externí zdroj se nepřebírá; dosavadní inventura zůstává podkladem reuse.
Synchronizace a vzdálený dispatch se tím neimplementují. Scope/recovery:
[nezávislé sledování — UI](docs/independent-monitoring.md#ui-těžba-a-zpracování-na-samostatných-uzlech-mon-08-09).

Oprava identity vykonavatele **reuse/adaptuje** `configuration.parse_node`,
původní WatchDefinition placement, Reporting writer a RSS/synthesis preflight.
Vlastní uzel používá stejné veřejné UUID jako peer. Relativní local při importu
se nepřekládá; automatické převzetí nebo implicitní grant byly **reject**.
Nový externí kód ani persistentní vrstva nevznikají. Navazující
[oddělení RSS/poolu/zpráv](docs/monitoring-pipeline-separation.md) je návrh;
dočasné úložiště a fyzické odstranění odmítnutého textu ještě nejsou implementované.

MON-08-06 **reuse/adaptuje** Reporting records/canonical_events, zmrazené
WatchSynthesis manifesty, Workspace receipts, původní scheduler FULL journal,
ContextBuilder/RoleRegistry a provider adapter/run journals. Nové jsou bounded
analytický ledger, renderer a JSON role; node-local PreparedContext rozšiřuje
stejný run JSON. Parsování souhrnné prózy jako potvrzené skutečnosti, druhý
writer/journal, automatické hledání a model fallback jsou odmítnuté.
Soukromá inventura nedokládá shodný evidence/recovery kontrakt; žádný její
kód ani neveřejné detaily se nepřenášejí. Rozhodnutí:
[ADR 0079](docs/adr/0079-longitudinal-synthesis-analysis.md).

MON-08-05 **reuse/adaptuje** Reporting/Workspace a jeho immutable receipts,
ReportingScheduler reservation/lease/review/publication, WatchDefinition DAG,
source capture/import piny a společné review UI. Nový selektor zmrazí
projektový input manifest před materializací intentu; nevzniká nová DB,
writer ani síťový účinek. Automatické hledání, druhý journal a přepis vydání
jsou odmítnuté. Soukromá inventura nedokládá shodný kontrakt; žádný její kód
ani neveřejné detaily se nepřenášejí. Rozhodnutí:
[ADR 0078](docs/adr/0078-frozen-watch-synthesis-inputs.md).

MON-08-04 **reuse/adaptuje** WatchDefinition piny/revize, SourceItem, RSS
publication plan, Reporting assistance audit, ContextBuilder, RoleRegistry
a existující backend run journal. Přidává malý uzavřený vyhodnocovač a
izolovaný stdlib regex podproces s časovým/CPU/paměťovým limitem; vlákno s
nezrušitelným regexem a nový workflow/provider framework jsou odmítnuté.
Soukromá inventura nedokládá shodnou implementaci; žádný její kód ani
neveřejné detaily se nepřenášejí. Rozhodnutí:
[ADR 0077](docs/adr/0077-monitoring-filter-pipelines.md).

MON-08-03 **reuse/adaptuje** Reporting/Workspace writer, sémantickou validaci,
raw source metadata a receipts, původní ReportingScheduler DB/owner/grants,
SourceCollector origin backoff, RSS observe aliases a společný SourceItem.
Conditional GET rozšiřuje existující bounded DNS/IP/TLS transport pouze
o dvě validované hlavičky. Nové jsou SourceFinding a schema-3 tabulky
rss_bindings/rss_polls v původním journalu; druhá DB, writer, daemon,
provider SDK a automatická lidská akceptace byly **reject**. Veřejná i
dostupná soukromá inventura byly zkontrolovány; externí kód se nepřenášel.
Recovery a hranice: [ADR 0076](docs/adr/0076-recurring-rss-findings.md).

Náhled nevalidního plánu **adaptuje** původní TASK/DESCRIPTION gramatiku,
Markdown renderer a strukturovaný editor. Rozpoznané fyzické bloky mají pouze
zobrazovací klíč podle řádku; duplicitní stabilní ID je neslučují. Validovaný
graf nadále vrací `status=invalid`, prázdné execution uzly a zakázané fronty.
**Reject:** automatické přejmenování ID, domýšlení autoritativního typu,
druhý plánovací registr nebo obejití validace při zápisu.

Lokální náhled ručně rozepsané roadmapy **adaptuje** Projects/ArtifactActions,
validovanou cestu hlavního dokumentu, snapshoty, limity Markdown dokumentů
a existující read-only outline. Nový je ohraničený čtecí adaptér pracovní
kopie s otevřením přes directory FD bez symlinků a kontrolou změny souboru.
**Reject:** automatický import/commit, nový writer, index neověřených bajtů,
implicitní změna API připnutého náhledu nebo přenos pracovní kopie po síti.
Žádná další persistentní vrstva ani nové crash/recovery účinky nevznikají.

Náhled a rozložení editoru plánu **adaptují** sdílené `mountWorkspacePage`,
PAGE_LAYOUT_CSS, původní raw widget a inertní `renderMarkdown`. Režimy
zachovávají jediný textový buffer; nápověda i vzory zůstávají v původním
widgetu, pouze v rozbalovacích nástrojích. **Reject:** další editor, kopie
draftu, nový parser nebo zapisovací endpoint kvůli přepnutí režimu.

Navigace tlačítkem v detailu dávky na její úkoly **reuse/adaptuje** `openTaskPlan`,
`renderProfiledTaskLevel` a existující rodičovské vazby ověřeného grafu.
Karta otevírá pouze detail včetně úpravy závislostí; dvojklik graf nepřepíná.
Detail milníku/dávky nabízí stejný vstup před dlouhým popisem. **Reject:**
nový parser, duplikovaný graf či přepis uživatelova zadání kvůli navigaci.
Změna pouze zobrazuje data; nepřidává zápisy ani recovery hranice.

Návrat z editoru a rodičovská navigace **reuse/adaptují** `openTaskPlan`,
`openPlanItemEditor`, existující raw editor a `parent_id` validovaného grafu.
Pozice pohledu je pouze dočasný projektově vázaný UI stav; zápisy nadále
obsluhuje původní transakce. Počítadlo N/M a stručný přehled podúkolů používají stejné uzly,
`checked`, `appendPlanChildren`, detail položky a efektivní `planStatus`
jako velké karty. N/M se počítá nad všemi přímými podúkoly, bez filtru;
nepoužívá rozpracovaný ani pouze vyřešený stav jako potvrzené splnění. Panel Úkoly znovu používá
`openMainTodoPreview`. **Reject:** druhý plán, přepis uložených stavů kvůli
barevnosti, nový writer či persistentní ukládání scroll pozic. Nové crash
boundaries ani recovery zápisů nevznikají.

Indikace hlavní roadmapy **reuse/adaptují** `blocked`, `critical` a `ready`
z existujícího projektového grafu; nepřepočítávají stav nezávisle podle
nastavení roadmapy. Stejné symboly s popisky platí pro milníky, dávky i úkoly.
Zoom používá jednu škálu celého vykresleného grafu a původní posuvníky;
vrací se jako součást existujícího UI snapshotu editoru. **Reject:** nový
plánovací algoritmus, změny uložených stavů nebo druhý exportní formát.
Jde pouze o UI stav bez nových persistentních zápisů a recovery hranic.

Vzhled indikací **reuse/adaptuje** původní silný/přerušovaný rámeček
alternativní roadmapy. Blokování používá samostatnou fialovou výplň
v UI i existujícím SVG exportu, bez změny stavu či výpočtu závislostí.
Odstraněna je duplicitní obrazovka Nastavení a její klientský loader;
doménové API a historická data zůstávají zachované. **Reject:** druhý
plán, nové stavové pole nebo mazání historických plánovacích podkladů.

Důvody zákazu přidání do fronty **reuse/adaptují** současný výsledek
`TaskQueue.status` (`stale`, `valid`, `issues`, `following`) a připravenost
uzlu z validovaného grafu. Obnovení fronty současně aktualizuje tlačítko
v otevřeném detailu. **Reject:** obcházení vlastních předpokladů položky, automatické mazání
fronty nebo další perzistentní stav. Chybová odpověď zůstává viditelná.

Přidání do neplatné pracovní fronty **adaptuje** původní `assess`, kontrolu
HEAD/revize, zámek a atomický writer `TaskQueue._write`. Ověřuje vlastní
předpoklady přidávaného uzlu; existující chyby zůstanou v `issues` a dál
blokují publikaci balíčku. Nezavádí jiný writer ani automatickou akceptaci.
Crash boundaries se nemění; upřesnění viz ADR 0062.

Řešení místních změn blokujících synchronizaci adaptuje existující náhled
konfliktů, ArtifactGit Stage/Commit a Workspace journal. Obnova souboru z HEAD
uchovává původní obsah v privátním journalu; nevytváří druhý writer ani
automaticky nerozhoduje o uživatelských změnách (ADR 0043).
Otevírání projektů adaptuje existující validaci a obnovitelný index přidáním
omezené procesní cache přesného HEAD (ADR 0022), odloženého načítání skrytých
panelů a standardní HTTP komprese. Samostatná persistentní cache je odmítnuta.

Projektové HTTP vlastnictví adaptuje existující přesnou admission tabulku,
BoundedHTTPServer, ContextVar a autoritativní Journal flock. Stejné pole rozsahu
používá browser i server; procesní mapa zahazuje neaktivní projekty. Reuse nativní
Stage/Commit, Workspace CAS a synchronizačního replaye zachovává recovery.
Odmítnuty jsou druhý persistentní writer, zvýšení worker poolu, automatický
retry a označení inicializačních čtení za read-only. Viz dodatek ADR 0050.

Audit blokujících míst adaptuje existující request-local ownership kontext
pro zbývající file flocks, včetně read-only autentizace. Odchozí sync zachovává
nativní uzlovou kapacitu i durable envelope; při kolizi neřadí neomezeně další
vlákna. Stream používá existující NDJSON terminální chybu i po odeslání hlaviček.
Odmítnuty jsou automatické retry, druhá HTTP odpověď a plošné snížení SQLite či
provider timeoutů bez auditu jejich recovery. Viz docs/http-blocking-audit.md.
Konfigurace ChatService adaptuje původní RLock přes stejný bounded ownership
kontext; zachovává reentranci a existující credential/reset journal. Nezavádí
nový konfigurační writer ani současný reset během chráněné konfigurace.

Providerová HTTP skupina adaptuje původní bounded server a přesnou společnou
server/browser admission tabulku. Zachovává společné pořadí streamů,
konfigurace, recovery a souvisejících lifecycle operací; vlastníky Git/SQLite
nenahrazuje. Administrace `list` používá vlastní agregující linku nad původním
registry flockem a sync stores. Startup ověřuje úplnost klasifikace registrovaných
rout. Odmítnuto je odebrání pouze tří stream zámků při ponechání jejich
konkurujících mutací bez společného vlastníka, nový executor a navýšení workerů.
Sdílené registry snapshoty adaptují existující `Administration.read_locked`
a read-only autentizaci. Podpisová identita používá původní atomický bootstrap
s explicitně neinicializujícím čtením; žádná rotace či jiný credential store.
Revalidace účtu probíhá před doménovým dispatch po admission.

Browser admission adaptuje stávající přesnou tabulku, Web Locks, AbortController
a Response EOF drainer. Promise-tail frontu nahrazuje odstranitelné FIFO se
stejnou celkovou kapacitou 64 a pětisekundovým pre-dispatch budgetem. Zachovává
body/ID, rozlišuje not-started od unknown a nepřebírá backend recovery. Odmítnuty
jsou timeout aktivního provideru v admission vrstvě, automatický resend a
uvolnění aktivního vlastníka pouze podle zrušení calleru.

Federační HTTPS deadline adaptuje stdlib `http.client`, ověřený `ssl` transport
a nativní socketové `makefile` s časovým rozpočtem při každém raw čtení.
Existující číselné IPv4 endpointy nepotřebují DNS; původní podpisy, TLS policy,
journal, receipt a replay zůstávají autoritou. Samostatný HTTP klient, watchdog
vlákna a automatické opakování byly odmítnuty: nepřidávají potřebnou garanci a
mohly by oddělit životnost transportu od původní operace.

SQLite HTTP ownership **adaptuje** existující stdlib transakce a request-local
`bounded_project_requests`: projektový journal/index a read-only stav konfliktů
při obsazení nečekají a používají stávající `ProjectBusy`/HTTP 503 kontrakt.
Nativní timeouty, explicitní commity, journal a Git CAS zůstávají zachované.
Samostatný writer, connection pool, WAL migrace a automatické opakování byly
odmítnuty jako nepotřebné pro odstranění čekání na těchto zámcích. Recovery
používá původní Workspace operaci podle ADR 0003.

Inicializované projektové čtení **adaptuje** existující `Workspace.attach` a
`Journal.attach` s kontrolou vlastníka pod původním zámkem. `Index.attach`
přebírá aktuální projekci; starší verze používají původní validaci a rebuild.
Chybějící stav používá původní bootstrap, chyby nejsou důvodem k resetu.
Git čtení desktopového HTTP používá stávající monotónní deadline wrapperu Git.
Druhý read store, nová cache a automatická recovery pending operací byly
odmítnuty: existující HEAD/index validace a journal zůstávají autoritou.

Git validační rozpočet **adaptuje** existující wrapper `Git.run`, jeho 30s limit
podprocesu a nativní `validate_history`. ContextVar přenáší dřívější deadline do
vnořených kontrol a nových Git wrapperů; nepřidává Git writer ani cache validace.
Původní HTTP 503, outbox, journal a receipt recovery zachovávají request/operation
ID při nedokončeném ověření. Vypnutí sémantické validace, nový timeout pro každou
větev a automatické opakování byly odmítnuty. Dlouhé joby zůstávají samostatným
protokolovým krokem, nikoli skrytou změnou tohoto transportu.

Julia HTTP doména **adaptuje** stávající přesnou route tabulku, HTTP/Web Locks
admission, `bounded_process_lock`, SQLite ownership a Julia run journal.
Všech 12 Julia rout zůstává společně serializovaných; projektová publikace
používá původní Workspace writer. Stav/approval/run ID ani recovery se nemění.
Volné read-only zařazení status/cancel/reconcile, druhý writer a nové pooly byly
odmítnuty: tyto operace sdílejí run lifecycle a status může inicializovat journal.

Monitoring/RSS HTTP ownership **adaptuje** přesnou route tabulku, browser FIFO/
Web Locks, bounded process/SQLite helpers a původní collector flock. Reporting
leases, RSS poll journal, pool transakce, migration intents a Workspace writer
zůstávají autoritou. Oddělená paměťová RSS cache má vlastní doménu; projektový
monitoring jednu společnou doménu a jednorázové vytváření svých lazy služeb.
Volné read-only zařazení statusu, per-projektový souběh bez auditu, nový writer,
mazání obsazených journalů a automatický retry unknown operací byly odmítnuty.

IDE/queue HTTP ownership **adaptuje** společnou přesnou route tabulku, browser
FIFO/Web Locks, SQLite ownership a původní projektový/account queue flock.
Bridge SQLite, neměnné packety, revize fronty a lidské review intenty zůstávají
původní autoritou; projektový účinek používá Workspace writer/receipt recovery.
Credential se znovu ověří po čekání na HTTP vlastníka. Read-only zařazení pollu,
nový queue writer, automatická akceptace či resend a smazání busy stavů byly
odmítnuty: status/refresh mohou obnovovat existující nativní operace.

Google Drive connection lifetime **adaptuje** existující stdlib `closing` kolem
původního SQLite transakčního kontextu. Commit/rollback a pak close proběhnou před
uvolněním stávajícího flocku i při chybě inicializace či commitu. Nový writer,
connection pool, změna schématu nebo timeoutů nejsou pro doložený leak potřebné;
importní intent a Workspace recovery zůstávají podle ADR 0032/0003.

Planning/document HTTP ownership **adaptuje** původní projektové lanes, review
store, bounded SQLite/flock a společnou browser route tabulku. Dokumentové
prezentace používají stejný projektový writer jako artefakty; presenter selection
zůstává v samostatné procesní doméně. Šest review rout sdílí jeden vlastník,
stateless katalog/graf zdrojů vlastní referenční linku. Nový plan store, automatické
review, read-only výjimka pro recovery open a přepínání vybraného decku při save
byly odmítnuty. Git/journal/CAS, frozen apply intent a receipt recovery se zachovají.

### HTTP admission completion and provider deadlines

**Reuse/adapt:** existing exact `http_admission_policy` domains, per-project
admission, `sqlite_connection`, raw-read `http_deadline` and task `RunDeadline`.
Provider/probe/enrollment HTTP keeps stdlib parsing and existing TLS policy;
only deadline enforcement and response ownership are adapted. A small isolated
stdlib resolver bounds hostname DNS without retaining blocked resolver threads.
No external implementation or new persistent scheduler/writer is introduced.
The native journal/CAS recovery remains authoritative.

Startup-capacity regression: **adapt/reuse** native scoped project views,
committed TODO projection, catalog-request invalidation and typed bounded
ownership. Dashboard reuses the existing project route/owner and native
journal/index/privacy checks. **Reject:** more HTTP workers, automatic replay,
full-history reads for every startup card and a second persistent cache/writer.

Manual sync batches: **adapt/reuse** existing `ManualSyncTasks`,
`ContentSyncControl`, node outbound flock, cancellation events, runtime rows and
exact native transfer recovery. A bounded volatile FIFO aligns manual admission
with existing node capacity one; the scheduler yields to it. **Reject:** a
second persistent writer/job journal, transport retries, deleting pending
payloads on cancellation and sharing the outbound lock with inbound responses.

Native export ownership: **adapt/reuse** initialized Workspace read attachment,
native journal/index validation, frozen commit IDs, the existing isolated bare
export pattern from `git_transfer.export_bundle`, exact-graph validation and
Git phase budgets. Content sync retains original ref names; initial/replica
transfer retains normalized main. **Reject:** copying live working files,
exporting moving refs without final ownership checks, holding the journal over
all history/pack work, weakening privacy/history validation or adding a cache
that acts as a second authority.

Busy diagnostics: **adapt/reuse** native `ProjectBusy`, bounded flock/SQLite
translation, existing sync observations and the existing 503 response. Preserve
separate inbound/outbound observations and forward only allowlisted resource
and phase codes. **Reject:** guessing the owner from elapsed time, exposing
exception text or paths, replacing native recovery, and retrying mutations
based on diagnostic hints.

Monitoring visibility after sync: **adapt/reuse** the existing completion event,
visible-panel refresh and signed pool exchange. Verify the receiver's actual
block catalog and pool contents, not only matching Git heads. **Reject:** copying
remote block jobs or grants, activating intake on reception, refreshing hidden
panels, and discarding unsaved block/composition edits. No persistent layer or
crash boundary changes; native sync recovery remains unchanged.

Independent channel polling: **adapt/reuse** `ComposableMonitoring.tick`, its
stable-block local activation, HTTP validators, frozen filter references and the
existing FULL intake/pool transaction. Selection changes invalidate cached HTTP
validators at the next due poll instead of blocking source intake. **Reject:**
requiring filter/pool reapproval to poll an unchanged source, persisting rejected
feed text, a second scheduler or journal migration. Recovery remains ADR 0082.
Activation follows the stable source/processing ID across definition revisions;
reuse binding CAS and calendar run IDs to preserve pauses and prevent duplicate
dispatch. Reject revision-only reactivation gates and activation of new blocks
on sync reception (user clarification, 13 November 2026).

Source-calibrated monitoring design: **adapt/reuse** the existing composition
intent/manifest/model journal, bounded RSS reader, public-source DNS/TLS/robots
transport and static projection, closed block validation and pure filter preview.
**Reject:** filtering samples through the old rule before design, assuming that
all channels of one publisher have identical fields, interpreting a current feed
as a full archive, silently using article bodies/categories as runtime fields,
or adding a crawler, pool ingestion or automatic activation to design.
Scope, limits and recovery: [design calibration](docs/monitoring-design-calibration.md).

RSS reader subscriptions: **adapt/reuse** `RSSSources`, bounded public HTTPS
transport, `BoundedTree`, `sidebarItemMenu`, SQLite ownership and the
`GamepadSettings` atomic node-preference pattern. OPML/JSON import is a bounded
preview followed by one revision-checked transaction; it never imports a remote
runtime journal or activates project monitoring. **Reject:** a second project
writer, generic JSON backup guessing, XML entities, fetching during preview,
and parallel or hidden reader refresh. Scope/recovery:
[reader subscriptions](docs/rss-sources-reader.md).

RSS reader peer sharing: **adapt/reuse** the existing subscriptions SQLite
transaction, channel validator, RSS cache locks, Ed25519 envelopes, current
peer registry/CA, deadline HTTPS connection and catalog scheduler. Causal
revisions and the channel projection commit in the same existing DB; no
project writer or second sync database is added. **Reject:** implicit permission
from project sharing, copying SQLite/cache/credentials, last-writer-wins on
concurrent edits, reviving deleted feeds on replay, hidden article fetching,
and blocking reader views during the network wait. Scope/recovery:
[ADR 0084](docs/adr/0084-rss-reader-subscription-sync.md).

Unified tools and deletion: **adapt/reuse** `sidebarItemMenu`, original Julia
preview/delete, monitoring block editors, composition and leave guards. Reuse
Reporting revisions, native effect ownership and Workspace journal/CAS for an
explicit deleted revision, preserving pool provenance and historical inputs.
**Reject:** copying editors, a second deletion journal, physical removal of
pinned definitions, implicit cascading deletion and deletion through LLM/save.
Scope and recovery: [Tools](docs/tools-sidebar.md), [ADR 0082](docs/adr/0082-composable-monitoring-and-message-pools.md).

Legacy task removal: **adapt/reuse** immutable Reporting refs, migration effect
lock order, its task-specific `_pending` audit, and `retired_ids` execution
guards. Keep old documents, definition revisions, published reports and native
journals; one signed `MonitoringDeletion` receipt removes current execution and
catalog eligibility. **Reject:** deleting historical pins, changing remote/local
runtime outcomes, resurrecting a deleted definition and cascading removal of
unreviewed dependents. Recovery and compatibility are part of ADR 0082.

Unclipped list menus: **adapt/reuse** `sidebarItemMenu`, static details menus,
existing handlers and native HTML Popover top layer. A shared event adapter
positions one menu within the viewport and preserves action ownership; the
fallback temporarily portals the original content, restoring it before actions.
**Reject:** overflow-visible lists, z-index-only fixes, cloned action controls,
a separate menu implementation per feature and orphaned overlays after rerender.
Verification/reuse details: [Tools menus](docs/tools-sidebar.md#menu-mimo-rámeček-seznamu).

Concrete report editions: **adapt/reuse** validated Git snapshots, existing
ReportSnapshot/Markdown artifacts, scheduler candidate/result storage, native
publication receipts, Reporting metadata and shared item menus. Titles freeze
at assembly; Git-backed summaries and a head-bound lazy reader work without
copying operational jobs. **Reject:** task shortcuts in place of editions,
fetching every report body for the list, a second writer/index, re-timestamping
retries, modifying approved Markdown and guessing missing historical build times.
Scope/recovery: [Report outputs](docs/report-outputs.md).

History validation isolation: **adapt/reuse** native Git bundle verification,
semantic snapshot/transition validators, the existing Git deadline, subprocess
process groups, bounded admission and exact journal replay. Keep a two-entry
per-call cache of validated snapshots; validate the exported graph once. A
disposable lower-priority process isolates CPU/GIL; volatile per-target pacing
slows existing automatic retries without replacing operation authority.
**Reject:** a persistent validation cache, skipping history/privacy checks, a
second writer/journal, changing the wire protocol, extending deadlines and
queueing unbounded validators. Recovery and evidence:
[History validator](docs/history-validation-worker.md).

Immutable history reuse: **adapt/reuse** `Git.snapshot` batch preflight,
content-addressed blobs, metadata/record validators and the reporting resolver.
Reuse exact object bytes and only intrinsic validation results within one
bounded walk (16 MiB blobs, 8 MiB metadata/records); rerun layout, integrity,
identity, envelope, graph/privacy and live-authority checks in their context.
**Reject:** cross-transfer validation results, treating captured JSON as claims,
trusting HEAD alone for historical project identity and extending the timeout.
Target-hardware candidate evidence: [History validator](docs/history-validation-worker.md).

### Bounded IDE HTTP waiting

**Adapt/reuse:** existing `BoundedHTTPServer`, exact IDE route ownership,
`request_ownership` and the configured HTTP lane budget. Replace only the
IDE queue's ephemeral lock with one owner plus one waiting slot; retain native
SQLite, queue flock, journal and receipt recovery. Shutdown cancels admission
of the waiter. **Reject:** increasing worker counts, unbounded worker waiting,
parallel bridge writers and automatic replay after dispatch. No external
component is introduced. Recovery and verification:
[HTTP ownership](docs/http-concurrency-ownership.md#bounded-ide-http-waiting).

Queue status isolation **adapts** the existing action-specific HTTP/browser
table and request-local `TaskQueue.execute` projection. Only exact `status`
uses a separate owner; mutations keep the bridge/review/publication lane.
Native project/index/journal, queue flock and SQLite remain authoritative.
Queue/journal owners are released before building display rows from captured
request-local data, after the existing write and final HEAD checks.
**Reject:** another wait-budget increase, parallel queue mutations, a cached
acceptance result or another persistent writer. Diagnostic actions use literal
allowlists. Audit and recovery:
[Queue status isolation](docs/http-concurrency-ownership.md#task-queue-status-isolation).

IDE catalog readers **reuse/adapt** `Projects.workspace(for_snapshot=True)`,
`Workspace.committed_snapshot` and the existing journal flock. Short initialized
snapshot checkpoints now use shared read ownership on that same lock file;
initialization, recovery, index rebuild and project writes remain exclusive.
Only audited connection discovery uses the ordinary worker budget minus one
for HTTP reader capacity, without queued waiters. The remaining ordinary slot
prevents catalog traffic alone from consuming all general API capacity; the
diagnostic reservation is separate. **Reject:** parallel
index rebuild, cached account authority, increased workers/timeouts/retries,
or a second lock file/writer. Audit:
[Concurrent catalog reads](docs/http-concurrency-ownership.md#concurrent-ide-catalog-reads).

P1 remediation A01–A06 **reuse/adapt** the existing HTTP route inventory,
native binding/manifest guards, scheduler leases, Workspace snapshot/index
checks, journal locks and Julia operation receipts. SQLite readers adapt the
existing `MessagePools.read_db` read-only pattern and retain their own schema
validation without writer bootstrap. A bounded selector
prefix adapter feeds the existing HTTP parser; shared filesystem execution
slots point to the original Julia journal. **Reject:** a second writer/job
authority, automatic unknown-outcome replay, more application workers or
longer wait budgets. No external implementation is imported. Boundaries and
recovery: [P1 remediation](docs/concurrency-p1-remediation.md).

### External response diagnostics and rejected stream text

**Reuse/adapt:** existing backend run journals, fail-closed response validators,
NDJSON terminal errors and the chat stream surface. Public diagnostics use an
allowlist rather than exposing arbitrary provider exception text. Rejected text
is displayed as an untrusted, downloadable UI notice, separate from accepted
chat history and edit proposals. No persistent writer or recovery boundary is
added. **Reject:** accepting truncated responses, automatic paid retries and
silently increasing configured token budgets.

Ochrana zpráv před pozdními vstupy **reuse/adaptuje** `block_jobs`,
obsahové reference message pools, původní ContextBuilder/modelový journal,
periodová ID a Workspace publication receipts. Odděluje effect flock sběru
a zpracování, zachovává krátké serializované SQLite transakce. **Reject:**
další runtime DB/writer, opakované generování při každém článku a automatický
retry nejistého modelového volání. Scope/recovery:
[ochranné období zpráv](docs/report-protection.md).

Ruční opětovné zpracování zprávy **reuse/adaptuje** blokový processor,
`block_jobs`, Git audit publikovaných zpráv, stávající modelový journal,
HTTP/RBAC execution lane a původní publication writer. Zachovává periodu,
obsahovou identitu definice a samostatná vydání; **reject** přepis původního
výstupu, obnovení expirovaného textu z reportu a automatický retry unknown.
Scope/recovery: [ruční zpracování](docs/report-protection.md#ruční-opětovné-zpracování).

Sdílená aktivace a výsledky MON-08-07 **reuse/adaptují** existující pool
set-union, FULL SQLite transakce, signed native exchange, synchronizační
fingerprint, blokový processor, ContextBuilder a Workspace receipts.
Přidávají validované logické druhy activation/report-outcome. **Reject:**
kopie provozních databází, přenos credentials/leases/manifestů, časové
last-wins přepisování pauzy, nový transport a automatické převzetí běhu.
Scope/recovery: [sdílený stav monitoringu](docs/monitoring-shared-state.md).

MON-08-08 kontrola neúplných vstupů **reuse/adaptuje** autentizovaný native
sync intent, pool sidecar, místní `block_jobs` receipt a sdílené chybové výsledky.
`pool_input_guard.py` přidává pouze manifest referencí a kontrolu relevantního
období; žádný nový transport, databáze ani kopírování worker journalu.
Import a potvrzení receipt používají jednu existující pool transakci.

MON-08-09 facelift **reuse/adaptuje** účelové katalogové tabulky, vlastní
editory částí, dependency closure a Reporting/Workspace CAS s receipts.
Komplexní úloha připojuje existující ID akcemi nad tabulkami, bez vlastního
editoru; žádné kopírování definic ani nový writer. Dva zápisy při vytvoření
a připojení popisuje [obnova GUI](docs/monitoring-entity-workspaces.md).

MON-08-09 stav zpracování **reuse/adaptuje** stávající omezený katalog
místních a sdílených běhů i jejich chyb a ochranného intervalu. Jedno UI
vysvětlení slouží tabulce, detailu bloku a konkrétní zprávě. Odděluje
aktivaci rozvrhu, plánovaný uzel a skutečného vykonavatele; nepřidává nový
monitor dostupnosti, persistentní stav ani synchronizační pole.

MON-08-09 evidence vstupů **reuse/adaptuje** immutable audit vydání,
Reporting snapshot, retained pool references, sdílené výsledky a původní
kalendář. `monitoring_evidence.py` přidává pouze čtecí projekci. Souhrny
rozhodnutí se ukládají v původní transakci sběru bez odmítnutých textů;
nová vydání zachovávají doplňkové reference provenience. **Reject:** druhý
processing ledger, obnovení expirovaných textů a automatické přegenerování
při otevření zprávy. Viz [evidence a obnova](docs/monitoring-input-evidence.md).

MON-08-09 řetězení přes ID zpracování **reuse/adaptuje** Reporting/PinnedRef,
audit vydání, zmrazení vstupů WatchSynthesis, ContextBuilder, kalendář workeru,
signed pool sidecar a původní journal/receipt recovery. Nový výběr v
`monitoring_report_inputs.py` používá vydání podle stabilního block ID,
nikoliv paralelní workflow či kopii databáze. **Reject:** výběr podle názvu,
automatické nahrazování návrhem, časový vítěz konkurenčních oprav a opakování
nejistého modelového efektu. Viz [kontrakt a obnova](docs/monitoring-report-chains.md).

MON-08-11 X/Twitter PoC **reuse/adaptuje** SourceConnector/SourceContext,
společné inertní položky, levné filtry, MessagePools, vlastnictví souborů,
fsync a SQLite ownership wrapper. SearXNG poskytuje vzor explicitního
no-retry efektu a místní konfigurace; jeho binding/result schema není
zaměnitelné s placeným paginovaným X readem. Proto vzniká vlastní místní
účtovací journal, nikoliv paralelní projektová sync databáze. Žádný externí
kód se nekopíroval. **Reject:** scraping/fallback, full archive, automatický
placený scheduler, user lookup a token v projektových definicích. Scope,
retenci a crash boundaries popisuje [neověřený PoC](docs/x-connector-poc.md).

Neúplné období řetězených zpráv **reuse/adaptuje** existující výběr vydání,
zmrazený intent, schvalovací otisk, signed report-outcome, evidenci a ochranu.
Přidává metadata mezer a aplikační upozornění do částečné syntézy; nový
writer, úložiště ani automatický modelový retry nevzniká. Neověřené piny
a konfliktní opravy se nadále odmítají. Viz [kontrakt](docs/monitoring-report-chains.md).

PROJECT-RELATIONS-01-B **reuse/adapt — nativní lifecycle**: `Projects`,
`CrossReferences` (registrace a request scope), `Administration`, původní
Workspace CAS/journal/receipts a snapshot validace. Přidává typovaný řízený
sidecar, dva nezávislé souhlasy a auditované odvolání; **reject:** druhý
writer, distribuovaný commit, JSON author jako grant a automatické per-artifact
shares. Místní receipt dokládá nativní souhlas; synchronizovaný JSON bez
ověřené autority nezískává práva. Externí komponenta se nepřebírala.
Hranice a API: [nativní lifecycle](docs/project-relations-lifecycle.md).

PROJECT-RELATIONS-01-C **reuse/adapt — čtecí hierarchie**: místní aktivní
projekce a souhlasy B, `CrossReferences.authorize`, validované Workspace/Git
snapshoty, metadata a jejich registry i původní source pin/digest encoder.
Přidává společný read-only katalog a přesný pin cesty; **reject:** kopie
zdrojových bajtů v rodiči, individuální share pro každý podklad, rozšíření
členství a automatické procházení cizí reference. Není třeba externí
komponenta ani nové úložiště. Scope a recovery:
[čtecí hierarchie](docs/project-relations-hierarchy.md).

PROJECT-RELATIONS-01-D **reuse/adapt — publikované výstupy**: společný resolver
C a důkazy B, `reference_schema.shares`, původní potvrzený
`CrossReferences.share_write`, Workspace receipts a původní request digest.
Rozšiřuje typovaný průchod o outputs a pin konkrétní publikace. **Reject:**
titulek/tag či dokončený model jako publikace, obecný import JSON jako souhlas,
rozšíření outputs přes hierarchii, automatická náhrada připnutého důvodu
a druhý publikační writer. Externí komponenta ani nové úložiště nejsou třeba.
Scope a recovery: [výstupový pohled](docs/project-relations-outputs.md).


PROJECT-RELATIONS-01-E **reuse/adapt — UI a výslovné vstupy**: společné
webové/desktopové UI, lifecycle B, resolver C/D, původní markdown preview,
ContextBuilder, task route a jeho modelová/privátní omezení. Přidává fasádu,
read-only náhled s odkazy a explicitní pin do manifestu, nikoli druhý writer.
**Reject:** rozšiřování členství zdroje, kopie zdrojů do příjemce, implicitní
vkládání celého projektu do promptu a nový fulltext místo plánovaného
PROJECT-SEARCH-01. Pro tento budoucí nástroj poskytuje stejný autorizovaný
catalog/pin/read kontrakt. Externí komponenta se nepřebírala. Použití,
persistence a recovery: [UI vztahů](docs/project-relations-ui.md).

Graf projektových vztahů (rozšíření UI E) **reuse/adapt**: nativní projekce
B/C/D a autorizace panelu, společný `mountWorkspacePage`/navigační guard,
SVG helper `roadmapElement` a vzor zoomu 50–200 %. Samostatný čtecí endpoint
vrací pouze dostupnou topologii. **Reject:** nový graph engine či databáze,
kopie roadmapového task modelu a další editor vztahů. Graf odkazuje na
stávající správu a podklady. Externí inventura se beze změny zdrojů neopakuje.
Použití a hranice: [graf vztahů](docs/project-relations-ui.md#graf-v-levé-záložce-projekty).

PROJECT-RELATIONS-01-F **reuse/adapt — přístup, odvolání a recovery**:
`Administration`/`CrossReferences` pro živou roli a request scope, resolver
C/D a ContextBuilder pro cestu/publikaci/privacy, původní Workspace intent a
receipts pro obnovu. Hotové nativní receipts navíc chrání před návratem HEAD před známé
odvolání. Přehled a graf nově dokončují autorizaci celé odpovědi;
UI po neplatném obnovení zahodí staré řádky. **Reject:** import journalu jako
grantu, záměna podpisu sync bundle za projektový souhlas, automatické
přepnutí odvolané cesty a druhá obsahová cache. Externí komponenta ani nová
persistentní vrstva není třeba. Hranice a důkazy:
[bezpečnost vztahů](docs/project-relations-security.md).

Ruční synchronizace versus automatické ověření: **adapt/reuse** existující
runtime řádky, `sync_fingerprint` observations, `ProjectBusy`, allowlist
prostředků a původní retry pacing. Čtecí kolize před přenosem je `deferred`,
dokončený ruční výsledek zůstává v UI oddělený od aktuálnosti kontroly.
**Reject:** nový journal/stavová databáze, přeznačení neověřeného obsahu na
aktuální, uvolnění zámků či timeoutů a opakování skutečného přenosu kvůli
kolizi jeho předběžné kontroly. Hranice: doplnění ADR 0042 z 2026-11-27.

Zobrazení dvou dokumentů a další aplikační okno **adaptují** společné
`desktop_ui.py`, autorizovaný `/v1/artifacts/preview`, bezpečný Markdown renderer
a stávající Qt profil/interceptor. Druhý panel má vlastní výběr a stránkování,
nové okno vlastní projekt a editor. **Reject:** druhý backend, kopie editoru
nebo nový způsob ukládání; souběžné zápisy nadále ověřují očekávaný HEAD.

Publikování jedním potvrzením (`spikes/publication_workflow.py`): **adapt/reuse**
`ProjectPublications.generate/approve`, nativní Workspace journal a přesné
release assets; `PublicationMigration._lock/_backup` pro zálohu a jediného
writera; `PublicationDeployment` pro přesný provider plán, dispatch a unknown
reconciliation. Nový je pouze privátní koordinující intent se stabilními child
operation IDs. Důvod: ruční skládání těchto kroků v editoru bránilo použití;
nevzniká alternativní generátor, Git writer ani transport.

## Sdílená knihovna publikačních prvků

**Reuse/adapt:** `ProjectPublications._write/_replay`, Workspace CAS/journal,
uzavřený publication schema validator, redakční PNG zdroje a jejich limity,
`PublicationWorkflow`, scope jednoho hostname a zachování aktivního vydání,
Worker Static Assets routing a projektový doménový editor. Nové sdílené záznamy
zůstávají projektovými artefakty; veřejný JSON vzniká až v přesném vydání.
**Reject:** paralelní CMS DB, živé veřejné čtení privátního Workspace, kopírování
textů mezi weby a vykonávání libovolného HTML/JS uloženého v prvku. Soukromá
inventura byla zkontrolována; externí kód ani assety se nepřenášely.
Rozsah a recovery: [sdílený obsah](docs/publication-shared-content.md).


Doplnění generického layoutu a automatických položek **adaptuje** stejný
`SharedContent` snapshot, nativní `shared/configure`, metadata redakčních
stránek a již bezpečně vyrenderovaný `<main>` z reviewovaného publikačního
modulu. Společný CSS a odvozené JSON vstupují do existujícího přesného vydání.
**Reject:** nový CMS store, druhý Markdown parser, čtení DNS jako zdroje
obsahových popisů a automatické přepsání stávajících prezentačních webů.
Dědění a recovery: [knihovna](docs/publication-shared-content.md).


Konverze hlavních webů **adaptuje** stávající redakční page artefakty a mapování
v knihovně. Přesný obsah článku extrahuje standardní `HTMLParser` z výstupu
reviewovaného modulu, včetně vnořených karet; nevzniká další Markdown renderer.
Původní šablona a zdroje zůstávají v projektu a historii. Nativní Workspace
transakce zajišťuje atomický zápis souvisejících redakčních změn i jejich replay.

Oprava veřejného načítání **adaptuje** host-based Worker a jeho asset binding:
relativní veřejné cesty mapuje na přesné soubory společné knihovny ve stejném
vydání. Zachovává nativní scoped publish, ověřený baseline manifest a unknown
recovery. **Reject:** kopírování knihovny do jednotlivých stránek, veřejná proxy
do Workspace, nové DNS operace a neomezené přesměrování libovolných www hostů.

Pomalé publikování a `server busy`: **adapt/reuse** nativních publikačních
receipts, Git tree/blob čtení a stávající ochrany historie. Historický důkaz
ověřuje přesný jediný blob místo plných kopií obrazových snapshotů. Frontend
adaptuje stávající omezený pre-dispatch retry vzor IDE bridge, ale pouze pro
publikační facade, s přesně stejným tělem a operation ID. **Reject:** cache
oprávnění mezi požadavky, vypnutí validace, zvýšení worker limitu, uvolnění
application lane bez auditu a retry nejasného externího výsledku.
[Měření a kontrakt](docs/publication-model-a-verification.md#oprava-pomalé-publikace-a-přechodného-server-busy).

Vzhled sdíleného layoutu **adaptuje** barvy, pozadí a typografii stávající
publikační šablony `modules.local/publication-experiment-registry/templates/site.html`.
Společný renderer zachovává jednoduché redakční texty a dynamické artefakty;
úplný adresář webů zpřístupňuje přes nativní `details`/`summary`. **Reject:**
kopie stylů do jednotlivých redakčních stránek a rozbalený adresář před hlavním
obsahem. Nový externí zdroj ani persistentní vrstva se nepřebírá.

Nesoulad nového HTML a starého CSS při scoped publish **adaptuje** existující
immutable manifest a zachování baseline. Jedinou novou závislostí mimo vybranou
doménu je přesný obsahově adresovaný stylesheet z rendereru; starší styly se
zachovávají. **Reject:** přepis živé knihovny při publikování stránky, kontrola
pouhé existence `layout.css`, cache-busting query nad starými bajty a samostatný
upload mimo schválené vydání. Viz doplnění ADR 0091.

Strom webů **adaptuje** plochou veřejnou projekci a stávající statický renderer
i DOM loader. Nejbližší uvedený rodič se určuje podle celého hostname a hranice
doménové části; běžné seznamy mimo navigaci zůstávají ploché. **Reject:** odhad
registrovatelné domény z posledních dvou částí, externí DNS/PSL závislost a druhý
ručně udržovaný seznam. Nový writer ani datové schéma nejsou potřeba.

Obnova výsledku po změně draftu **adaptuje** stávající provider reconciliation,
nativní build receipt a přesnou identitu vydání. Read-only status ověřuje
aktuální práva, cíl a původní nativní důkaz bez renderování dnešního draftu.
**Reject:** redispatch nejasného účinku, zrušení unknown z pouhé neshody aktivní
verze, změna bezpečnostních kontrol před deployem a reset publikačního journalu.

Výslovné ruční uzavření **adaptuje** stejný deployment journal, scope kontrolu,
digest preview a nativní workflow receipt. Stav `closed-unverified` uchovává
unknown outcome a audit; nedeklaruje úspěch a není automatickým retry.
**Reject:** odstranění původního requestu/erroru, uzavírání aktivního dispatch,
nepotvrzený přechod z unknown a společné potvrzení uzavření s novým deployem.
Crash boundary: SQLite receipt před workflow intentem, idempotentní status/replay.

Validační projekty **reuse** nativní stránky, kolekce, mapu a journalovaný
import. **Adapt:** nový veřejný stav marketingového průzkumu oddělený od PoC,
a boční viditelnost hal při zachování čitelnosti. Statické návrhy místností
adaptují reviewovaný halový skript bez GIF vrstev. **Reject:** přepis cizího
kampaňového webu, veřejná interní rozhodovací data a nový publikační writer.
[Kontrakt](docs/publication-validation-projects.md).

Konsolidované tematické skupiny a architektonické články **reuse** nativní
kolekce, rodiče, piny a atomický redakční writer. **Adapt:** HTML details pro
zvětšení připnutých PNG a společné ovládání popředí u všech typů pozadí.
**Reject:** nový CMS, obecný SVG/script upload, zveřejnění interních podkladů,
uložená preference šoupátka a změny původních adres.
[Kontrakt a obnova](docs/publication-architecture-pages.md).
