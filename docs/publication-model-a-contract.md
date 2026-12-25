<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# Publikační model A — konkrétní kontrakt k review

Stav: **návrh PUB-A-00-01**, nikoli implementované API nebo aktivní migrace.
Rozhodnutí k přijetí: [ADR 0091](adr/0091-project-publication-model-a.md).
Referenční obsah jsou výhradně původní `proofofidea.cz`, `antoninmicka.cz`
a `tonymicka.cz`; žádná nová doména ani delegace není součástí kontraktu.

## Autority a fyzické uložení

Všechny navržené projektové záznamy jsou obyčejné artefakty v existujícím
layoutu `artifacts/<uuid>/metadata.json` + **právě jeden obsahový soubor**.
Aktuální `validate_snapshot` nepřijímá libovolné podsložky ani více obsahových
souborů pod jedním sidecarem. Návrh proto neukládá `assets/<host>/index.html`
přímo pod release artefakt a nevyžaduje změnu obecného layoutu.

Každý asset je samostatný artefakt s přesnými bajty; release manifest mapuje
jeho logickou publikační cestu na artifact ID, obsahový soubor, velikost a hash.
Privátní staging může tuto strukturu rozbalit pro generátor/provider, ale
není autoritativním úložištěm. Konfigurace, šablona, snapshot vstupů, release
manifest a approvals se zapisují výhradně přes Workspace.transact.

Projektový index zůstává projekcí commit ID. Node-local credentials, binding,
run intents, source-access evidence a receipts zůstávají ve svých lokálních
úložištích. Exportovat lze přiměřeně chráněný projektový souhrn pozorování;
souhrn není kopie provozního journalu a nedokládá neexistující externí operaci.

## Projektové entity

Následující schémata jsou uzavřené návrhy v1; neznámá pole/verze se odmítají.
JSON je UTF-8, bez duplicitních klíčů, omezený existujícími velikostními limity.
Executable validátor musí být jedinou autoritou schématu, nikoli paralelní
obecný JSON Schema framework. Přesné názvy souborů jsou rezervované pro nativní
službu; žádný generic-editor/import nesmí vyrobit účinné schválení.

| Záznam | Obsahový soubor | Povinná pole nad rámec `schema`, `id` |
| --- | --- | --- |
| `fpw-publication-site-set-v1` | `site-set.json` | `project_id`, `title`, `portal_id`, `sites`, `template`, `renderer`, `catalog_selections` |
| `fpw-publication-public-selection-v1` | `public-selection.json` | `source_project_id`, `source_artifact_id`, `source_commit`, `content_sha256`, `range`, `projection`, `recipient_project_id`, `site_set_id`, `output_proof`, `approved_by`, `approved_at`, `operation_id` |
| `fpw-publication-selection-revocation-v1` | `selection-revocation.json` | `selection_id`, `source_project_id`, `revoked_by`, `revoked_at`, `reason`, `operation_id` |
| `fpw-publication-input-v1` | `input.json` | `project_id`, `site_set_id`, `configuration_pin`, `source_pins`, `public_selection_pins`, `renderer`, `template_pin`, `routing`, `config`, `catalog_projection`, `input_digest` |
| `fpw-publication-release-v1` | `release.json` | `project_id`, `site_set_id`, `input_artifact_id`, `input_digest`, `assets`, `routing`, `release_id` |
| `fpw-publication-release-approval-v1` | `release-approval.json` | `project_id`, `site_set_id`, `release_id`, `release_artifact_id`, `input_digest`, `approved_by`, `approved_at`, `operation_id` |
| `fpw-publication-release-revocation-v1` | `release-revocation.json` | `project_id`, `approval_id`, `revoked_by`, `revoked_at`, `reason`, `operation_id` |

UUID pole mají kanonický tvar podle metadata.uuid; commit ID je plný Git object
ID, obsahový digest přesně 64 lowercase hex znaků, čas UTC RFC3339 a velikost
nezáporný integer (nikoli bool). Nativní parser nepřijme alternativní zápis
schématu nebo neznámou verzi. V této tabulce nejsou další volitelná pole;
volitelnost uvnitř převzaté sites konfigurace se řídí jejím existujícím v2
validátorem. Metadata sidecaru obsahují stejnou identitu a schema tag.

Site-set přebírá existující `sites` konfiguraci v2 beze změny významu sekcí
Profil/CV/Timeline, kontaktů, odkazů a katalogových variant. `portal_id` je v A
jen `main`. Hostnames musí být podmnožinou administrátorem schválených přesných
hostnames v node-local target bindingu. Žádné wildcard, odvozené poddomény,
DNS nebo doménové granty. `catalog_selections` je explicitní seznam ID schválení
a jejich pinů, nikoli dotaz „všechny PUBLIC položky“.

Pin má `project_id`, `artifact_id`, plné `commit_id`, obsahový `path`, `size`,
`sha256` a hash metadat. Template je projektový artefakt obsahující přesné
reviewované bajty současné společné šablony. V A se nemění její veřejný vzhled
ani nezavádí editor libovolného executable template kódu. Změna aktivní šablony
vyžaduje odpovídající runtime/template review a nový náhled; nesmí obejít ADR 0027.
Renderer nese module ID/verzi, capability verzi a runtime allowlist digest.
Budoucí více rendererů je možné bez změny vlastnictví site-setu, ale není v A.
Jeho přesná pole jsou `module_id`, `module_version`, `capability_version`,
`runtime_sha256`. `routing` má `mode=exact-host-assets-v1`, unikátní seřazené
`hostnames` a `worker_script_sha256`; konfigurace skriptu musí odpovídat
tomuto seznamu. Žádné uživatelské executable pole nebo shellový příkaz.

`assets` je podle normalizované logické cesty seřazený seznam
`{path, artifact_id, content_file, size, sha256, content_type}`. Logická cesta
je relativní POSIX `<hostname>/index.html` pro nynější výstupy; nesmí mít `..`,
absolutní cestu, backslash, duplicitní či překrývající se položky. Aktivní host
router přidává providerový úvodní `/`. U každé položky se ověří skutečné bajty,
typ souboru a limity; symlink není asset. Není dovoleno přibalit další soubor,
který v manifestu není. Vedle providerových limitů platí MAX_FILE/MAX_SNAPSHOT
a maximální počet entit projektu; překročení fail-closed, ne tichý výřez.

Asset ID je deterministické UUIDv5 z namespace site-setu a dvojice logická
cesta + obsahový hash. Release a input artefakt používají obdobně svůj digest;
operace má vlastní caller UUID. Algoritmus netvoří cyklus: release_id
nezahrnuje commit obsahující sám sebe, časy schválení ani externí operation ID.

## Čtyři oddělené identity a potvrzení

Kanonický encoder je UTF-8 JSON, seřazené klíče, `ensure_ascii=False`, kompaktní
separátory, žádné implicitní floaty/časy. Každý hashovaný payload má doménu
v poli `schema`. Pro input/release se vynechá pouze vlastní digest pole.

1. **`input_digest`:** hash úplného kanonického input záznamu. Je v něm konkrétní
   konfigurace a její Git pin, všechny použité veřejné projekce a doklady,
   renderer, template bajty/pin a routing. Změna registru, dokumentu, šablony
   nebo některého významového pinu jej mění. Nepřipíná jen verzi programu.
2. **`release_id`:** hash release manifestu s input_digest, všemi cestami,
   artifact ID, velikostmi, MIME typy a obsahovými hashi a routingem. Označuje
   konkrétní release, ne claim, že byl zveřejněn. Stejné HTML s jinými vstupními
   důkazy může mít jiné release_id; souhrnný content hash lze uvést zvlášť.
3. **`approval_id`:** nativně vytvořený a neodvolaný approval artefakt pro
   konkrétní release_id a publikující project/site-set. Text `approved_by`
   v JSON není důkaz. Ověří se native request digest, přesné původní bajty,
   receipt, historie a známé revokace podobně jako u vztahových důkazů.
4. **`deployment operation_id`:** nový UUID pro konkrétní adminem potvrzený
   provider plán. Jeho request digest zahrnuje release i approval a target;
   stejné UUID s jiným plánem je konflikt. Schválení obsahu samo efekt nespouští.

Náhled se vyrenderuje z immutable input snapshotu do odděleného dočasného
adresáře. Potvrzené generování znovu zkontroluje stejné vstupní identity,
ale nečte nové živé bajty. Pokud je třeba nová revize, vzniká nový náhled.
Při recovery původní potvrzené generace se používají původní durable vstupy;
neexistující reviewovaný renderer blokuje recovery, nevyvolá fallback.
Výsledný build se podrobí manifestové kontrole a teprve poté nativně uloží
jako konkrétní projektové vydání. Samostatný krok approval následuje až po review.

Souhlas k novému dispatch se znovu ověřuje proti současným právům a revokacím.
Neměnnost dřívějšího vydání není trvalý grant k novému zveřejnění.

Konfigurace a její vstupy se připínají z výchozího commitu C0. Zápis inputu,
manifestu a nových asset artefaktů proběhne v jediné projektové transakci
expected HEAD C0 a vytvoří C1; approval je samostatná transakce C1 → C2.
Manifest proto neobsahuje svůj vlastní výsledný commit. Pozdější deployment
ověří historii C1/C2 a přesné současné bajty site-setu, šablony a používaných
zdrojů, nikoli nemožnou podmínku, že projekt zůstal na C0. Přidání samotného
approval/receipt souhrnu nemění obsahový release. Změna některého jeho obsahového
vstupu ale vyžaduje novou přípravu/souhlas pro nový efekt; původní snapshot
zůstává čitelným historickým vydáním, nikoli automaticky aktuálním kandidátem.

## Explicitní katalog a veřejný rozsah

V A jsou podporované pouze same-node zdroje s ověřitelnou nativní autoritou.
Přístup používá existující explicitní XREF nebo aktivní typed-path vztah;
nevzniká nová hrana grafu, nové sdílení všech projektů ani nový universal registry.

Postup pro cizí položku:

1. Čtenář publikačního projektu vybere konkrétní dostupný `purpose=output`
   artefakt a revizi přes existující resolver. Output proof zachová původní
   nativní publikaci a její současnou platnost; nepřijatý modelový draft nevyhoví.
2. Správce zdroje samostatně schválí přesný internetový rozsah. Minimální A
   podporuje celý konkrétní veřejný artefakt, `range={start:0,end:size}`;
   žádné implicitní přeznačení confidential/local-only podkladu na public.
   Metadata i schvalovaná projekce musí být explicitně veřejné. Reklasifikace
   případného soukromého podkladu je samostatný existující privacy workflow.
3. Katalogová projekce obsahuje jen veřejně schválené `title`, `description`,
   `url`, `kind` a `updated` a váže jejich přesný hash na uvedený zdrojový pin.
   Veřejnou URL zadává/ověřuje schvalovatel; existence odkazu netvrdí, že cíl
   nasadil Workspace. Stávající sandbox/realized pravidla generátoru se adaptují
   na tento explicitní výběr, ne na automatické rozšíření přes DNS suffix.
4. Publikační projekt uloží vybranou veřejnou projekci a piny jako kurátorovaný
   vstup. Generátor z nich automaticky sestaví katalog; text není ručně veden
   podruhé v CMS. Zdroje zůstávají autoritou vlastních artefaktů.
5. Nová revize zdroje či změněná projekce vyžaduje nové veřejné schválení/výběr
   a nový input_digest; staré označení output nebo PUBLIC se nerecykluje.

Živá kontrola před novým použitím ověřuje přístupovou cestu, veřejnou privacy,
konkrétní selection a revokace. Odvolaná původní cesta se v již připnutém
manifestu nepřepne automaticky na alternativní. Nový výběr může použít jinou
platnou cestu. Již kurátorovaná kopie není tichým novým oprávněním k deploymentu.
Při offline/pending zdroji se nová operace odmítne s rozlišeným stavem.

Experiment registry může dál poskytovat model experimentu, ale přestává být
autorou kurátorovaného katalogu webů v checkoutu modulu. Nepřesouvá se celý
registr bez rozlišení: přebírají se pouze konkrétní schválené projekce.
Původní prázdný registr z migračního scénáře je zaznamenaný jako zdroj importu,
nikoli jako projektové schválení neexistujících výstupů.

## Ochrana zápisů a autorizace

Nové typed recordy se registrují do existujícího snapshot a transition
validátoru. `publication_schema.protect` kontroluje append-only approvals,
revokace a neměnné release assety přes nativní capability token předávaný jen
aplikační službou, obdobně jako `project_relation_schema._WRITE`. Token není
serializované JSON pole. Generic editor/import/merge nesmí z neověřeného
záznamu vyrobit účinný souhlas. Stará větev nesmí skrýt známou revokaci.

| Akce | Minimální účinné oprávnění |
| --- | --- |
| Čtení konfigurace/projektových důkazů | Čtení publikačního projektu v aktuálním request scope |
| Editace, výběr, náhled, generování | Zápis publikačního projektu a samostatná dostupnost každého zdroje |
| Veřejné schválení cizího rozsahu | Správa zdrojového projektu, přesný public pin a nativní souhlas |
| Schválení/revokace vydání | Správa publikačního projektu, přesný release digest |
| Module enable/provider connection | Dosavadní globální administrátorské oprávnění |
| Externí deployment | Navíc dosavadní uzlový admin, schválené vydání a shoda node-local target policy |

Nevzniká nová uživatelská role. Node admin/lokální vlastník používá existující
výslovné pravomoci; projektový editor se nestává provider administrátorem.
Účinná práva se ověřují v backendu, ne podle viditelnosti tlačítek v UI.
Konkrétní source authority se nesmí ztotožnit s Git email ani libovolným UUID.

## Cloudflare plán a target lock

Node-local binding pro A rozšíří logickou vazbu o `project_id`, `site_set_id`,
`deployer_node_id`, přesné `allowed_hostnames` a monotónní revizi konfigurace.
Účet, Worker a credential revision zůstávají lokální. Přechod vyžaduje explicitní
admin potvrzení; dosavadní binding se potichu nepřevede. Omezení platí na celý
jeden target `main` a nezavádí rozdělení mezi více vydavatelů.

Plán obsahuje project/site-set, release_id, approval pin, manifest digest,
binding digest/revision, credential revision, hostname set, hash Worker scriptu,
compatibility date, očekávaný version/deployment ID a `dns/custom_domains=unchanged`.
Preview nic nemění. Confirmation endpoint přijímá pouze přesný plán/digest,
UUID operace a explicitní potvrzení, nikoli cestu k souborům nebo shell příkaz.

Po target locku se znovu autorizuje actor, načte stejný binding/approval, ověří
úplný immutable asset snapshot a provider precondition. Změna kteréhokoli pole
vyžaduje nový preview. Už potvrzený request se nesmí pod zámkem přepnout na
právě načtený jiný binding. Tentýž target lock chrání configure a převzetí
dispatch; lock se nedrží přes lidské potvrzování. Network dispatch je jeden
serializovaný run, pending/unknown blokuje další konfliktní run.

Snapshot se materializuje do mode-0700 adresáře, každý soubor se vytvoří bez
symlinků, ověří proti manifestu a fsyncne; atomický rename + fsync publikuje
kompletní adresář. Read-only práva jsou pomocná ochrana: upload ověřuje bajty
a předává transportu již ověřený immutable asset map, ne znovu čtený mutable path.
Stejný OS uživatel není izolovaný nedůvěryhodný bezpečnostní principal.

Provozní stavy odlišují asset integritu, release approval, aktivní provider tag,
veřejnou HTTPS dostupnost a historické/legacy pozorování. Shoda tagu ani migration
marker se nesmí vydávat za nový provider receipt. Reconciliation může uvést
`content-observed-current` bez tvrzení, že konkrétní run vytvořil aktivní verzi.

## UI a migrační rozhraní

Projektový panel znovu využije doménový selector, sekce a formuláře současného
CMS. Vlastní `project_id`, `site_set_id`, očekávané HEAD a rozepsaný draft;
přepnutí projektu nesmí přenést draft/souhlas nebo hash do druhého projektu.
Oddělené akce: Uložit konfiguraci, Náhled, Vygenerovat vydání, Schválit vydání,
Načíst stav, Připravit deployment a admin Potvrdit deployment. I po neviditelnosti
admin tlačítka se neautorizovaný HTTP request odmítá backendem.

Migrátor má oddělené preview/import/status/cutover rozhraní. Preview nese
přesný source digest, config a file modes, expected HEAD cílového projektu,
snapshot registru/šablony, původní receipt identity a očekávané obsahové hashe.
Import používá stabilní migration operation ID; stejné ID s jiným source
digestem je konflikt. Stávající provozní journal/credentials se nekopírují do Gitu.

Po izolovaném importu musí všechny tři HTML přesně odpovídat referenčnímu buildu,
nebo existovat explicitně vysvětlený a schválený diff. Nový release_id se může
lišit od původního provider tagu i při identických souborech. Historické receipts
jsou zdrojové provenance, nikoli zpětně vytvořený nový approval nebo deploy.

Cutover může proběhnout až po samostatném uživatelském potvrzení, s privátní
zálohou a ověřeným rollbackem. Node-local durable authority marker má módy
`legacy` a `project` a přesný migration intent. Uplatní se pod jedním migration/
target lockem až po dokončeném importu a bez nedokončených původních operací.
V módu project všechny staré globální content-write endpointy fail-closed.
Při chybě markeru nelze povolit oba writery. Návrat po následných projektových
úpravách nesmí tiše obnovit starší obsah; vyžaduje nové porovnání a explicitní plán.

## Vazba na realizaci a ověření

Rozpad do reviewovatelných dávek je uložen výhradně v kanonickém Workspace
pod PUB-A, nikoli jako checkbox roadmapa v tomto repozitáři. První návrhová
dávka má ID PUB-A-00 a úkol PUB-A-00-01. Navazující implementační dávky zachovají
jednu feature větev a jeden PR do develop podle AGENTS; zdrojový commit/push/PR
se neprovádí bez samostatného požadavku. Dokončení návrhu neodemyká jejich
automatické lidské přijetí ani přeskočení merge závislosti.

Testovací matice následné implementace musí odlišit: původní reprodukovanou
změnu registru; změny dokumentu/šablony/assets; source a release revokace;
injekci přes generic import; binding změnu mezi preview/lock/dispatch; souběžný
build; procesové pády před/po každé durable hranici; replay téhož UUID a odmítnutí
jiného payloadu; stale HEAD/ACL; cross-project záměnu UI; bajtovou paritu a
idempotentní migraci. Deterministický provider transport není živé nasazení.

V této návrhové dávce nevzniká implementace schémat/API ani změna modulu.
Nebyla provedena produkční migrace, cutover nebo Cloudflare deploy. Stav této
etapy se nesmí označit za dokončený pouze na základě předložených kontraktů.
