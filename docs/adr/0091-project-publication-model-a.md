<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# ADR 0091 — Projektová publikace modelu A a přesná vydání

Stav: **navrženo k přijetí pro PUB-A-00**. Datový kontrakt a migrační hranice
popisuje [specifikace](../publication-model-a-contract.md). Implementace je ve
feature větvi; přijetí ADR ani produkční cutover nejsou tímto dokumentem doloženy.

## Kontext a rozsah

Servisní inventura a architektonická oponentura z 25. 12. 2026 jsou zachované
v samostatné větvi `service/publication-recovery-audit`. Funkční globální CMS
0.4.0 nad třemi weby odpovídá ADR 0027, avšak nemá projektovou obsahovou
autoritu. Reprodukovaná změna registru mění HTML bez změny preview hashe;
deployment navíc čte měnitelný `dist/sites`. Tento stav nestačí pro přesné
projektové vydání a jeho obnovu.

Přímé zadání uživatele a jeho následný souhlas vedly k založení etapy `PUB-A`
v kanonickém Workspace projektu `c898b941-8eb0-4406-8dad-6e2b96c06d59`.
Zadání je zachované v projektovém artefaktu
`afd0ebc4-80ee-47fd-84e6-84cd095e1009`. Toto ADR není druhým živým plánem.
Referenční scénář je pouze model A: jeden centrálně kurátorovaný projekt,
tři původní domény, jeden existující Worker portálu `main` a jeden deployer.

Návrh konkretizuje ADR 0008/0026 a navrhuje změnu obsahové autority ADR 0027.
Zachovává providerovou hranici ADR 0028; doplňuje přesnou identitu vydání
a kontrolu souběhu. Přijetí návrhu nesmí být odvozeno ze založení tasků.
Model B, delegace, nové domény, galerie a federovaný deployment jsou mimo rozsah.

## Navržené rozhodnutí

1. Konfiguraci webového celku, kurátorovaný obsah, připnuté veřejné vstupy,
   reviewovanou šablonu a přesná schválená vydání vlastní publikační projekt.
   Jsou to standardní Git-backed artefakty, nikoli nová autoritativní CMS DB.
2. Nativní Workspace služby zajišťují všechny projektové zápisy, expected HEAD,
   CAS, validaci, journal a provenance. Modul přijímá explicitní datový snapshot
   a vrací odvozený výstup. Nečte projekty, nespravuje jejich Git ani credentials.
3. Rozlišují se čtyři věci: `input_digest` náhledu, `release_id` konkrétního
   vydání, nativní schválení vydání k veřejné publikaci a potvrzení konkrétního
   externího deploymentu. Ani jedna z nich se neodvozuje z pouhé existence druhé.
4. Projektový release obsahuje manifest všech souborů a odkazy na jejich přesné
   bajty uložené jako standardní artefakty. Node-local rozbalená kopie je pouze
   ověřitelný cache/snapshot. Upload nečte živý registr ani pracovní `dist/sites`.
5. Same-node přístup k cizím výstupům používá existující vztahový resolver nebo
   explicitní XREF a nativní důkaz `purpose=output`. Internetový souhlas je další
   konkrétní, revizí a publikujícím projektem omezený doklad zdroje. `PUBLIC`
   ani `output` jej nenahrazují. Nevzniká univerzální publikační registr.
6. Editor může připravit konfiguraci, vybrat oprávněné vstupy, vytvořit náhled
   a lokální vydání. Jeho veřejné schválení vyžaduje správu publikačního projektu;
   zveřejnění cizího výběru vyžaduje také přesný souhlas správy zdroje.
   Externí efekt navíc zachovává dosavadní uzlovou administrátorskou ochranu.
7. Node-local binding explicitně přiřadí `main` jednomu project/site-set ID,
   jednomu uzlu a administrátorem spravované množině stávajících hostnames.
   To je omezení jednoho modelu A, nikoli implementace doménových grantů B.
   Konfigurace projektu nesmí sama rozšířit tento rozsah.
8. Globální nastavení drží discovery, kompatibilitu, enable a provider connection.
   Obsahové CMS je v Projekt → Výstupy → Webové stránky. Přesun používá existující
   editor, ne nový UI framework. Starý globální writer se vyřadí až samostatně
   potvrzeným cutoverem; poté nesmějí být dva aktivní obsahoví writeři.

## Přesnost, autorizace a souběh

Všechny vstupní bajty, včetně registru nebo jeho explicitní veřejné projekce,
šablony a routingu, jsou zmrazené před náhledem. Jejich identita obsahuje přesné
source project/artifact/commit piny a hashe. Obsahové identity nezahrnují UUID
externí operace, její časy ani provider receipt. Změna vstupu zneplatní staré
potvrzení. Nové bajty se nikdy nevytvářejí pod identitou starého potvrzeného běhu.

Deployment plán váže release, schválení, project/site-set, uzel, aktuální práva,
celý provider binding a jeho revizi, routing a očekávaný provider version/deployment.
Po získání jednoho target locku se znovu ověří všechny lokální předpoklady.
Změna bindingu a zahájení dispatch používají tentýž lock; jiný obsahový build
nemůže změnit neměnný snapshot. Lidské potvrzení probíhá mimo zámky.
Externí souběh v provider účtu nelze vyřešit pouze lokálním lockem: drift se
ověří před mutací a po ní, zbylá mez providerového optimistic concurrency
se výslovně uvede v implementačních důkazech, nikoli zamaskuje jako globální CAS.

Při ztracené odpovědi zůstává stav unknown a nový konfliktní deployment téhož
targetu se blokuje do reconciliation. Shoda release tagu je důkazem aktivního
obsahu, ne sama důkazem, že jej nasadilo konkrétní operation ID.
Nový uzel bez nativně ověřitelného schválení nesmí importovaný JSON považovat
za grant. Tato etapa vědomě neřeší pozitivní federovanou autoritu souhlasů.

## Persistence a obnova

Projektové zápisy používají ADR 0003. Node-local generační a externí intent
zůstává journalem, nikoli projekcí indexu. Konkrétní hranice a očekávané chování:

| Hranice | Obnova |
| --- | --- |
| Před durable intentem | Žádná schválená operace; starý náhled nelze tiše převzít |
| Generování s durable snapshotem vstupů | Lze deterministicky opakovat pouze ze stejných bajtů a reviewovaného rendereru; jiný výstup je chyba |
| Částečný odvozený build | Není vydáním; nezpřístupnit provideru, zahodit a přegenerovat z připnutého intentu |
| Projektový prepared před Git CAS | Původní Workspace journal vlastní přesné změny; recovery nepřebírá nové HEAD ani nové vstupy |
| Git ref před indexem/receiptem | Dokončit stejný commit a projekci; žádné duplicitní vydání nebo schválení |
| Dokončený release bez approval | Obsah existuje, ale není oprávnění k veřejnému deploymentu |
| Approval bez deployment intentu | Nic se externě nespouští; další efekt znovu ověří práva a source souhlasy |
| Deployment prepared před dispatching | Lze pokračovat jen po kontrole původního plánu a současných práv; nelze znovu sestavit jiné vydání |
| Dispatching bez známé odpovědi | Unknown, bez automatického opakování; read-only reconciliation podle očekávaného release/targetu |
| Provider úspěch před lokálním receiptem | Journal zůstává autoritou nejistého běhu; reconciliation oddělí obsahovou shodu a prokázaný účinek operace |
| Lokální receipt před projektovým souhrnem | Souhrn pozorování se může nativně doplnit opakovatelně; jeho absence nezpůsobí nový upload |
| Pád při migraci před cutoverem | Původní globální autorita zůstává aktivní; nový projektový obsah není druhý writer |
| Pád při cutoveru | Transakční node-local authority záznam určuje jediný writer; jeho recovery je součástí migrace |

Pending zdroj, ztracená práva, neověřitelný souhlas a neznámé schéma blokují
novou přípravu/dispatch. Recovery již připraveného projektového intentu
neznamená souhlas k novému externímu efektu. Odvolání souhlasu nemůže vzít zpět
již veřejně předané bajty; další publikace se zablokuje, případné stažení
zůstává samostatnou externí operací mimo tuto etapu, pokud nejde o nápravu
nedokončeného stávajícího deploymentu.

## Migrace a kompatibilita

Uživatel výslovně schválil nový projekt Proof of Idea. Byl založen standardním
ProjectCreation lifecycle; jeho ID je `0de0a6a4-7d61-4a1e-b192-a61618cc7d32`.
Jde zatím pouze o nový projekt, nikoli o převedenou produkční autoritu.

Migrace nejprve vytvoří privátní konzistentní zálohu původních souborů/DB
s původními právy a sestaví importní preview z kopie. Nativní projektový zápis
uloží původ dat a nový release bez vymyšlených historických approvals/receipts.
Bajtová shoda starého a nového buildu je nezávislý důkaz parity. Původní release
tag na Cloudflare je označen jako historicky pozorovaný/obsahově ekvivalentní,
nikoli jako deployment nového mechanismu.

Potvrzení importu, přepnutí autority a potvrzení externího deploymentu jsou
tři nezávislé operace. Poslední dvě tento návrh ani souhlas se založením
projektu neopravňují provést. Před cutoverem musí být doloženo bezpečné
opakování, rollback a nulové nedokončené operace v původním stavu.

Implementace používá modul 0.5.0 s explicitní katalogovou projekcí; v tomto
režimu generátor nečte legacy registry. Legacy invocation zůstává kompatibilní.
Změna modulu znamená novou verzi,
kontrakty, runtime review a allowlist a vyžaduje nové explicitní enable;
starý binding se pro novou neověřenou verzi automaticky nepoužije.

## Reuse a zamítnuté varianty

Reuse: Workspace.transact, metadata/transition validátory, native receipts,
Artifacts/ProjectCreation, CrossReferences/ProjectRelationResolver,
project_output_publication, současný generátor a editor, Cloudflare transport
a unknown/reconciliation. Materializace v output_execution nabízí ověřené
atomické file/cache postupy, ale její execution autorita se nepřejmenuje na
nový projektový CMS store. Soukromá inventura byla zkontrolována bez přebírání
kódu či neveřejných detailů do návrhu.

Odmítnuto: per-project kopie globální DB; Git zápisy modulem; kompletní CMS
adresář v synchronizaci; automatické použití všeho dostupného přes vztahy;
značka PUBLIC jako internetový souhlas; souběžné write autority; upload živého
dist; univerzální registr všech entit; nový plugin framework; implementace B.

## Akceptace návrhu a následné implementace

Předmětem PUB-A-00 je konkrétní návrh k review a předání rozsahu, ne implementace
celé etapy. Následné dávky a jejich skutečné stavy drží výhradně Workspace.
Při implementaci musí testy doložit změny všech vstupů i assetů, generic-editor
injekci approval, revokace/rollback, souběh bindingu/build/dispatch, pádové hranice,
paritu tří webů a browser průchody desktopu i webu. Celá současná sada je až
závěrečná implementační brána podle AGENTS, nikoli náhrada parity a lidské review.

## Upřesnění původní předlohy uživatelem

Během implementace uživatel poskytl původní index.html a potvrdil přesný obsah
a vzhled pro proofofidea.cz; ostatní dva weby mají své sekce. Rozlišuje se proto
bajtově kompatibilní import současného nasazení od následného nového vydání
původní prezentace. Reviewovaná varianta proof-of-idea-original vrací přesný
původní dokument ze společné projektově připnuté šablony. Při prázdném katalogu
nic nepřidává; explicitní výběr schválených položek představuje další obsahovou
změnu. Legacy renderer zůstává reprodukovatelný. Toto upřesnění neautorizuje
produkční přepnutí nebo deployment. Podrobnosti:
[původní předloha](../publication-reference-comparison.md).

## Rozšíření návrhu: jedno potvrzení publikování (PUB-CONTENT-01-04)

Přímá oprava zadání uživatele z 25. 12. 2026 nahrazuje požadavek na několik
ručních potvrzení jedním potvrzením celé konkrétní publikační operace. Nadále
existují oddělené interní doklady buildu, veřejného schválení a providerového
plánu; jejich samostatné obrazovky nejsou podmínkou publikování. Přijetí tohoto
rozšíření ani produkční nasazení nelze odvodit z implementace.

Příprava uloží nativní přesné vydání bez veřejného schválení, načte aktuální
provider plán a sváže je s uživatelem, projektem, celkem, cílovým účtem/Workerem,
konkrétními hostnames, původní konfigurací a autoritou. Potvrzení tohoto rozsahu
opravňuje nativní veřejné schválení přesných souborů, případný první převod
obsahové autority a dispatch přesného provider plánu. Žádné cizí zdrojové
souhlasy nevznikají implicitně. Změna vstupů, práv nebo provideru blokuje dispatch.

U již nativně připraveného projektu není podmínkou opakovat historický import
původního PoC ani schvalovat jeho nyní zastaralé vydání. První publikování může
převzít tentýž portál s konzistentní privátní zálohou původního stavu. Musí
zachovat původní hostnames a nesmí přebrat cílový portál jiného projektu.
Rozšíření množiny domén je součástí konkrétního administrátorského potvrzení;
nejde o oprávnění měnit DNS ani o delegace modelu B. DNS zůstává samostatné.

Hranice obnovy nad ADR 0003 a původním deployment journalem:

| Hranice | Obnova |
| --- | --- |
| Příprava před nativním buildem | Privátní intent obsahuje stabilní child operation ID a původní expected HEAD; replay nevytvoří jiný build |
| Připravené vydání před potvrzením | Bez veřejného approval, přepnutí autority či externí mutace |
| Potvrzení před nativním approval | Durable workflow intent uchová přesný souhlas a stabilní approval request; nativní journal obnoví Git/index |
| Záloha před přepnutím autority | Původní writer zůstává jediným aktivním; neúplná záloha se dokončí před přepnutím |
| Intent cílové autority před SQLite commitem | Replay rozliší původní a přesně očekávaný cílový marker; jinou autoritu nepřepíše |
| SQLite commit před receiptem | Přesný marker určuje projektového writera; replay neopakuje přechod ani nezapne legacy writer |
| Approval/aktivace před dispatch | Provider znovu ověří původní plán, práva, nativní approval a aktuálnost přesných bajtů |
| Dispatching/unknown | Původní deployment journal; pouze read-only reconciliation, žádné automatické nové UUID nebo nový upload |
| Provider receipt před workflow receiptem | Stejné operation ID vrátí původní receipt; nový upload nevznikne |

Po obnovení editor vyhledá nedokončené potvrzené publikování v node-local
intentech. Neprokazatelný výsledek se nevydává za chybu dovolující nový upload.
Přepnutí autority je lokální krok, nikoli důkaz úspěšného nasazení obsahu.

Následné upřesnění téhož zadání omezuje běžné **Publikovat** na právě vybranou
doménu, bez jejích poddomén. Protože sdílí jeden Worker, technické vydání nadále
obsahuje i ostatní již publikované domény. Jejich bajty se přebírají z přesně
identifikovaného aktivního vydání, nikoli z ostatních rozpracovaných stránek.
Input snapshot připíná vybranou doménu a manifest výchozího vydání; nativní
validace porovnává všechny nevybrané soubory s tímto manifestem. Neexistující
výchozí vydání je přípustné jen u Workeru bez aktivní publikované verze.

Starý PoC používal jako provider tag identitu preview, nikoli manifest vydání.
Kompatibilní převzetí proto nevydává tento tag za novou identitu. Ověří Custom
Domains daného Workeru a porovná živé HTTPS bajty všech souborů kandidátního
neměnného lokálního vydání. Provider version/deployment/tag musí zůstat stejné
před i po čtení a také při následném preview/dispatch. Bez přesné bajtové shody
se žádný web nepřepíše. Providerový souběh po posledním ověření zůstává stejným
omezením jako u původního adaptéru; nejde o globální provider CAS.

## Rozšíření: dynamicky sdílené prvky

Přímé zadání uživatele doplňuje knihovnu hlaviček, zápatí, log a seznamů na
samostatné obsahové doméně. Stránky načítají nejnovější zveřejněnou projekci
přes stabilní identitu prvku; nové vydání každé používající stránky není při
změně obsahu potřeba. Uchovávání verzí je vlastnost prvku, nikoli povinnost;
interní Git historie zůstává zachovaná i u neverzovaných prvků.

Tím se výslovně rozšiřuje kontrakt přesného vydání: manifest stále určuje
přesné nasazované bajty, zatímco běhový vzhled stránky smí záviset na explicitně
vybraných měnitelných veřejných referencích. Aktualizace knihovny má vlastní
schválení a potvrzení deploymentu a zachovává bajty ostatních domén z aktivního
vydání. Změna přiřazení prvku vyžaduje nové vydání používající stránky.
Není přidána přímá veřejná cesta do projektového Gitu nebo privátního backendu.

[Kontrakt knihovny](../publication-shared-content.md) popisuje uzavřená schémata,
cache, interval načítání, historii, práva a neatomické první propojení webů.
Projektové CAS/journal a existující provider recovery zůstávají beze změny;
připravený build navíc kontroluje revizi hostitelského sdíleného rendereru.
Implementace ve větvi není důkaz živého DNS, deploymentu ani lidské akceptace.


### Automatický seznam a společný layout

Následné přímé zadání rozšiřuje knihovnu o automaticky odvozený seznam názvů,
HTTPS adres a popisů deklarovaných webů/poddomén a generované výchozí hlavičky
a zápatí. Generované položky mají stabilní ID, nejsou další autoritou a jejich
čtení nezapisuje do projektu. Soukromé/hold stránky se nezveřejňují.

Volitelný generický layout používá společnou strukturu a CSS z obsahové domény.
Projektové `defaults` definují společné sloty, jednotlivé `bindings` je mohou
nahradit nebo potlačit. Vlastní stránka může zůstat názvem, krátkým popisem a
textem; stávající modul dál odpovídá za Markdown, obrázky a datové seznamy.
Původní prezentace se nepřepínají automaticky. První změna struktury vyžaduje
publikovat dotčenou doménu; další změny sdíleného obsahu jen knihovnu.

Persistence/recovery hranice se nemění. Záznam knihovny má zpětně kompatibilní
volitelná pole `layout` a `defaults`, stránka volitelný krátký `description`.
Podrobnosti včetně veřejnosti návrhových adres a cache zachycuje
[kontrakt knihovny](../publication-shared-content.md#automatické-prvky-dědění-a-generický-layout).


Při výslovném převodu původního obsahu může generická knihovna navíc vybrat
`content_pages`, tedy jediný redakční článek jako hlavní obsah každého
kořenového webu. Vstupní snapshot připíná tento výběr a obsah stránky stejně
jako ostatní redakční data. Původní template a source artefakty se nemění;
vybraná redakční projekce nahrazuje jejich původní pevné sekce ve výsledném
webu. Validace odmítá hold, cizí celek, nesprávný hostname i negenerický layout.
[Konverzní kontrakt](../publication-shared-content.md#převod-původních-hlavních-prezentací-na-textové-stránky)
nezakládá souhlas s veřejným deploymentem ani automatickou akceptaci úkolu.

### Oprava www a závislosti na DNS obsahové poddomény

Živá kontrola po převodu reprodukovala `404 Unknown host` na třech již
připojených www aliasech a chybějící styly/společné prvky při negativní DNS cache
obsahové poddomény. Oprava přidává omezené kanonické přesměrování těchto aliasů
a relativní cesty `/_shared/<content-host>/...` uvnitř stejného Worker asset
bindingu. Schválený obsah knihovny se nekopíruje a nečte se privátní backend.

Input a release manifest nadále připínají přesný Worker script hash i soubory.
Při publikování závislé stránky musí být požadovaný CSS/JSON již v aktivním
výchozím vydání; změna struktury odkazů vyžaduje nové vydání dané stránky.
DNS operace ani rozšíření množiny publikovaných hostnames nejsou součástí opravy.
Nativní journal, CAS a prepared/unknown recovery zůstávají beze změny.
Podrobnosti: [kontrakt sdíleného načítání](../publication-shared-content.md#načítání-knihovny-přes-hostname-stránky).

### Oprava nesouladu HTML a CSS při publikování jedné domény

Veřejný screenshot a kontrola aktivních souborů doložily nové HTML se
sbalitelnou navigací vedle původního světlého `/layout.css`. Pouhá přítomnost
CSS v baseline tedy nestačí. Výše uvedený požadavek přítomnosti CSS se mění:
nové generické HTML připíná `styles/<sha256>.css` a scoped vydání smí přidat
právě tento přesný rendererem vytvořený soubor do existující knihovny.
Schvalování připouští pouze jeho konkrétní cestu, velikost, hash a MIME typ;
všechny existující soubory mimo vybranou doménu zůstávají přesně z baseline.
Pozdější publikování knihovny zachovává starší obsahově adresované styly,
které stále mohou používat ostatní weby. JSON artefakty zůstávají dynamické.

Tato změna nepřidává nový writer ani persistentní vrstvu. CSS vzniká před
zmrazením manifestu ve stejném dočasném sestavení jako HTML. Pád před nativním
commitem se obnovuje stávajícím build journalem, po něm je celý asset součástí
ověřeného immutable vydání; provider prepared/unknown recovery a CAS se nemění.
Neprovádí se samostatný upload CSS mimo potvrzené vydání.

### Centrální aktualizace vzhledu, chování a přiřazení

Přímé upřesnění uživatele: aktualizace společné knihovny má změnit také vzhled,
chování a seznamy bez ručního vydání každé používající stránky. Předchozí
připnutí CSS a inline loaderu tento cíl nesplňovalo. Nová HTML proto načítají
společný `/runtime.js` a generické stránky navíc aktuální `/layout.css` za
původním hashovaným záložním stylem. `/bindings.json` obsahuje veřejné mapování
slotů a revize runtime/CSS; runtime obnovuje obsah, mapování i změněné závislosti
při návratu na stránku a po 60 sekundách viditelnosti. Worker pro všechny tyto
měnitelné adresy posílá `no-store`; interní aliasy mají stejná omezení hostnames.
Změna přiřazení se na nových stránkách vydává publikací knihovny. Změna vlastního
obsahu nebo přechod na generickou strukturu dál vyžaduje publikovat stránku.

Tím se mění předchozí pravidlo o neměnném vzhledu nových HTML: knihovna má
samostatné schválení pro veřejné změny vzhledu a chování. Přesný manifest stále
určuje všechny nasazované bajty, soukromé náhledy zůstávají zmrazené. Publikace
knihovny zachovává přesné soubory ostatních webů; první publikace nového HTML
vyžaduje již vydanou konfiguraci/runtime. Staré stránky mají jednorázový přechod.

Crash boundaries beze změny: odvozené soubory vznikají před materializací vydání,
Git zápis nadále řídí existující journal/CAS; po commitu se obnoví index/receipt.
Provider prepared/unknown reconciliation neměníme a nepřidáváme samostatný
upload. Aktualizace konfigurace, JSON, CSS a JavaScriptu v již otevřeném browseru
není atomická. Neúspěšné ověření konfigurace je viditelné a zachová dosavadní
mapování, obsah se dál pokusí obnovit; neúspěšná výměna skriptu ponechá původní
runtime. Konkrétní chování a omezení popisuje [knihovna](../publication-shared-content.md).

### Pozorování staršího deploymentu po změně draftu

Read-only reconciliation původního `dispatching/unknown` běhu nesmí vyžadovat
shodu se současným redakčním draftem. Jinak změna stránky znemožní zjistit
výsledek již odeslaného immutable vydání. Kontrola zachovává aktuální oprávnění
správce projektu, přiřazení cíle a bindingu, historii a přesný release hash
doložený nativním build receiptem. Čte pouze identitu a hostname manifestu;
neprovádí nové materializování, render ani grant pro externí dispatch.

Změna draftu, revokace a nové runtime vstupy nadále blokují nový deploy podle
původních kontrol. Pokud provider potvrdí původní release tag, stávající
journal uloží pozorovanou shodu se zvláštním `operation_effect_proven=false`.
Při neshodě zůstává unknown; z neshody se neodvozuje bezpečné zrušení ani nový
upload. Crash boundaries se nemění: provider receipt je nejprve uložen v
deployment journalu a pak do workflow intentu; přerušení mezi nimi lze obnovit
opakovaným status bez externího účinku. Nevzniká nová persistentní vrstva.

### Výslovné ruční uzavření neověřeného běhu

Na základě souhlasu uživatele lze `unknown` ručně uzavřít jako
`closed-unverified`. Jde o ukončení čekání, nikoli důkaz úspěchu či neúspěchu.
Samotné pozorování jiné aktivní verze tento přechod nespouští. `dispatching`
nelze takto uzavřít; běžné zrušení neodeslané operace se nemění.

`publish/close-preview` připne původní scope a request, aktuální cílový binding
a stabilní čtení Cloudflare. `publish/close-confirm` vyžaduje digest této volby
a `acknowledge_unknown=true`, aktuální oprávnění a nové shodné čtení provideru.
Při pozorování původního vydání má standardní reconciliation přednost a vrací
completed; při změně či nedostupnosti provideru se uzavření neprovede.

Původní request a error zůstávají v journalu. Receipt obsahuje původní unknown,
neověřený outcome, aktéra, čas, pozorování a potvrzený digest. SQLite commit
stavu/receiptu předchází zrcadlení do workflow intentu. Pád mezi nimi opraví
status nebo replay stejného uzavření bez dalšího účinku. Takto explicitně
uzavřený běh neblokuje nový preview ani následný samostatně potvrzený deploy;
opakované odeslání původního ID zůstává zakázané. Veřejný stav ani DNS se při
uzavření nemění. Rozhraní vyžaduje oddělené potvrzení nového nasazení.


### Anonymní provozní návštěvnost

Přímé zadání uživatele doplňuje anonymní počítadlo a detailní souhrny ve
Workspace. Opt-in collector se připojuje při veřejné obsluze HTML Workerem,
nezávisle na sdílené knihovně a bez úprav jednotlivých zdrojových stránek.
Provozní agregace jsou v oddělené D1 tabulce s klíčem projekt + celek + hostname
+ den + cesta. Neukládají identitu návštěvníků, IP ani user-agent. D1 není Git
ani projektový index/journal. Místní konfigurace patří uzlu vedle provider
credentials; samotné statistické čtení má projektové oprávnění a pevný scope.

Databáze/schéma se zřizují výslovně provozně; otevření přehledu ani konfigurace
Workspace je nevytvářejí. Místní konfigurace a receipt jsou atomická transakce
současného deployment SQLite store pod jeho writerem. Pád po commitu obnoví
replay původního ID. Rozpracovaný deployment blokuje změnu připojení měření.
Deployment plan připíná i D1 binding a výběr domén, jejich změna ruší staré
potvrzení. Běžná další publikace binding zachová. Provider unknown/reconciliation
se nemění; rollback skriptu nevrací zpět provozní D1 data.

Veřejné čítače jedné události používají atomický D1 batch. Síťová ztráta odpovědi
může vést k duplicitě při pozdějším novém otevření; nejde o exactly-once ani
unikátní osoby. Nedostupnost statistik není nula a místní nastavení není důkaz
veřejného zapnutí. Rozsah, zřízení, privacy, cache a ověření popisuje
[návštěvnost](../publication-analytics.md).


### Hromadné akce nad jedním přesným vydáním

Přímé zadání uživatele doplňuje hromadnou kontrolu a aktualizaci webů. Nová
varianta `publication_scope.hostnames` připíná explicitní neprázdný výběr
nejvýše 32 veřejných domén a stejný baseline manifest; původní varianta
`hostname` zůstává podporovaná. Jedna dávka se sestaví a schválí jako jeden
release s jedním deploymentem, nikoli jako sekvence měnících se baseline.
Stránky a společnou knihovnu lze sestavit současně. Nevybrané soubory se
ověřují proti baseline se stejnou úzkou CSS výjimkou jako u jediné domény.

Kontrola pouze čte provider, renderuje do dočasného adresáře a porovnává
soubory. Neshoda zdroje/provideru během kontroly nedává current výsledek.
Revize čtené inventury neobchází CAS starého rozpracovaného editoru.

Crash boundaries beze změny: společná příprava má stejný Git journal, build
receipt a úplný manifest. Recovery opakuje původní operation ID a přesný
výběr; nejasný provider dispatch se nereplikovává. Čtení status může uložit
pozorovanou shodu do existujícího deployment journalu, nikoli spustit upload.
Rozsah a lokální důkazy: [hromadné akce](../publication-bulk-actions.md).

### Nativní čtení Cloudflare Web Analytics (26. 12. 2026)

Na přímé zadání uživatele přehled návštěvnosti rozlišuje nativní Web Analytics
od dosavadního D1 sběru. Výchozí nativní zdroj pouze čte GraphQL dataset;
využívá existující provider credentials, projektovou autorizaci a přiřazený
publikační cíl. Filtr je průnik projektových a přiřazených hostnames.
Změna připojení/rozsahu během dotazu zneplatní výsledek. Nezakládá se nová
persistentní vrstva, collector ani veřejné oprávnění; crash/recovery hranice
publikace a D1 konfigurace zůstávají beze změny. UTC, možné vzorkování,
provider limity a zkrácené top seznamy jsou explicitní metadata přehledu.
Podrobnosti: [návštěvnost](../publication-analytics.md).

## Stránky pod cestami a aliasy — 26. 12. 2026

Uživatel schválil oddělení identity stránky od její hlavní adresy, strom
webů a cest, potvrzené přesuny se zachováním historie a další adresy jako
přímá přesměrování. Konkrétní potřeba: sjednotit projekty Smart Home pod
jednou doménou. [Kontrakt a obnova](../publication-page-routing.md) rozšiřují
projektový draft i přesné vydání; nepřidávají novou obsahovou autoritu.

Přesun a aliasy jsou jeden nativní CAS/journal zápis. Routing je hashovaný
release asset, který používá stávající Worker. Publikace uzavře rozsah na
staré a nové domény stránky a při změně adres zahrne společný rozcestník.
Potvrzuje se skutečný rozsah; nesouvisející domény zůstanou v baseline.
DNS a připojení alias hostname se tím automaticky nemění. Toto doplnění
nemění historický stav přijetí celého ADR ani nedokládá živou migraci.
