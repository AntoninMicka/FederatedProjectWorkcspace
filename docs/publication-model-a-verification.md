<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# PUB-A — implementační předání a ověření

Stav: implementace k review v izolované větvi `feature/publication-model-a-design`;
produkční cutover a veřejný deployment nejsou provedené ani tímto předáním povolené.
Zdrojový základ implementace je `0f6ad3e`; změny hosta i modulu jsou necommitnuté.
Samostatný modulový checkout používá větev `feature/publication-model-a` z `446d980`
a verzi 0.5.0. Původní modul a jeho produkční povolení 0.4.0 zůstaly nedotčené.

Uživatel dne 25. 12. 2026 výslovně povolil pokračovat celou etapou A bez průběžných
merge. Kanonická autorita plánu: Workspace projekt
`c898b941-8eb0-4406-8dad-6e2b96c06d59`, etapa PUB-A a úkoly PUB-A-00-01 až PUB-A-06-01.
Před závěrečným předáním ověřen export revision
`4e266d255675f5c29baefc2732f2b0ff2e962d99f65e1447de482905b09302bf`,
projektový HEAD `17547e39718d7f2f448f8b1dd786d73f9c9e9895`, shodný s uloženým exportem.
Tento dokument není druhý živý plán ani automatická lidská akceptace.

## Rozsah a důkazy

| Rozsah | Implementace / ověření |
| --- | --- |
| PUB-A-00: architektura | ADR 0091 k přijetí, implementovaný kontrakt, reuse evidence |
| PUB-A-01: přesné vydání | publication_release; zmrazené vstupy, všechny assety, neměnná cache a zachycené upload bytes; test_publication_cms |
| PUB-A-02: projektová autorita | ProjectPublications + publication_schema; standardní Workspace.transact/CAS/recovery; generic writer a forged approval odmítnuté |
| PUB-A-03: katalog | Nativní output proof + explicitní projection-only public-selection, recipient/site-set scope, pinned resolver, revokace; modul 0.5.0 explicitně nečte registry |
| PUB-A-04: rozhraní | Projekt → Výstupy → Webové stránky; původní editor; oddělená konfigurace provider credentials; Chromium desktop i HTTPS včetně potvrzení proti testovacímu adaptéru |
| PUB-A-05: migrace | Preview/import/cutover-preview/cutover/rollback, privátní backup s právy; idempotence, drift, unknown a neprázdný registry fail-closed |
| PUB-A-06: bezpečnost/recovery | Role, privacy inheritance, local-only HTTP/replay, změna template privacy, revokace před dispatch, zrušení prepared bez uploadu, pět generation crash boundaries a skutečná smrt procesu po authority transition |

Přesné implementované kontrakty viz [specifikace](publication-model-a-contract.md),
uživatelský a migrační postup viz [návod](project-publication.md).

## Parita skutečné konfigurace

Na izolované kopii node-local konfigurace byl použit skutečný reviewovaný modul
0.5.0 a nový dočasný projekt. Preview porovnalo výstupy s původním `dist/sites`;
proběhl nativní import a replay stejným operation ID. Všechny soubory byly
bajtově stejné, původní konfigurace zůstala stejná, provider nebyl volán.
Nejde jen o fake-generator fixture.

| Soubor | Bajtů | SHA-256 |
| --- | ---: | --- |
| antoninmicka.cz/index.html | 5324 | `7bc4474eadd36e448fc18dfa5a58974cc3e3cc1264909cde114176511d147fee` |
| proofofidea.cz/index.html | 8329 | `0413eb4be16a5dff9d858a8c649bbd786df6bcd9937fbdb9f0e6f50c24ff5453` |
| tonymicka.cz/index.html | 5333 | `9d7042cb21f4288db3e019407e1c3ac4769b4948d40e82e34787dafff71713fd` |

Read-only HTTPS kontrola dne 25. 12. 2026 vrátila u všech tří webů 200, cache HIT
a přesně uvedené bajty. Read-only Cloudflare status potvrdil `exists=true`,
`drifted=false`, version `b81f5b22-e4d4-474c-9fdb-ff61b9e09daa`, deployment
`445aa43c-e051-4d77-9943-589850603c88` a historický release tag
`46465cf5933abe03023f228426363188e3c18a06ce9580ec28fd54db7a78564f`.
Tento tag není release vytvořený novým mechanismem. Žádné provider mutace nebyly provedeny.

## Uživatelem potvrzená původní stránka

Uživatel doplnil původní index.html a výslovně potvrdil přesný obsah/vzhled pro
proofofidea.cz, zatímco ostatní weby mají své sekce. Předloha má SHA-256
`2f6375548de424fd8f72fe6ced823819d9b3d4055140c387f16b7e6a8dda458c`.
Po izolované legacy migraci bylo nativně uloženo nové nastavení původní varianty
a vygenerováno nové projektové vydání. Jeho hlavní HTML je přesně shodné
s dodaným souborem; oba ostatní weby jsou stále bajtově totožné s legacy výstupy.
Přechod na tento vzhled není zaměněn za migrační paritu dřívějšího vydání.

Přesnou shodu ověřuje také modulový test s hashem uživatelovy předlohy.
Desktopový i HTTPS Chromium test ověřil tlačítko původního vzhledu, uložení,
generování, schválení, simulovaný deployment i návrat k dříve uloženému celku.
Porovnání a konkrétní pravidla: [původní předloha](publication-reference-comparison.md).

## Umístění v desktopu a instalovaný balík

Po uživatelově korekci byl původně ponechaný legacy editor z globálního nastavení
odstraněn. V HTML je fyzicky pod Výstupy projektu už před spuštěním JavaScriptu;
reset projektu ani povolení modulu jej nepřesune do nastavení. Nastavení obsahuje
pouze modul a provider connection, s odděleným stavovým prvkem. Globální stav
modulu nepřebírá ani nevykresluje obsahovou konfiguraci. Pět reálných browser testů
ověřilo toto umístění před otevřením projektu, po enable/disable, při návratu do
nastavení a ve skutečném projektovém preview/generate/approval/deployment toku.

Uživatel výslovně potvrdil spouštění lokální pracovní kopie. Hlavní checkout
zůstal na `feature/project-search-01` a publikační změny nenese; opravené UI je
v `.worktrees/publication-model-a` na `feature/publication-model-a-design`.
Po zavření běžícího okna se tato lokální kopie spustí příkazem:

```bash
/home/antonin/Projects/FederatedProjectWorkcspace/.worktrees/publication-model-a/run.sh desktop
```

Runtime této kopie byl ověřen importem Qt WebEngine, PyYAML 6.0.3 a Segno.
Existence systémového balíku `0.1.1~m0` není důkazem, že jej uživatel spouští;
původní tvrzení o běžícím systémovém desktopu nebylo doložené. Systémová instalace
se neprovádí a není podmínkou spuštění opravené lokální kopie. Připravené `.deb`
balíky a záloha systémových aplikačních souborů jsou pouze vedlejší ověřené
artefakty, nikoli provedená instalace nebo předání aktivní běžící instance.
Hlavní checkout ani původní modulový checkout nebyly změněny.

## Testovací brána

Závěrečný běh hosta probíhá přes všechny čtyři deterministické CI shardy;
jejich inventura pokrývá všech 252 top-level testovacích modulů právě jednou.
Všechny čtyři shardy prošly: celkem 2720 testů, z toho 74
přeskočených podle existujících podmínek testů. Lokální běh: Linux, Python 3.14;
vzdálená CI nebyla spuštěna. Samostatně prošlo 13 Python testů modulu a Node worker
suite (1/1). Chromium scénáře ověřují testovací
provider transport, nikoli živé nasazení. Sandbox zakazoval lokální sockety;
HTTP/HTTPS/Chromium ověření proto běží s rozšířeným oprávněním lokálního procesu.

Průběžný osmishardový běh odhalil chybějící podpůrné dokumenty v syntetické
licenční balicí fixture; fixture byla doplněna a jejích 12 testů prošlo.
Jeden existující IDE souběhový test při osmiparalelním zatížení zaznamenal timeout;
cílené opakování i finální úplný běh se čtyřmi předepsanými shardy prošly.
Timeout nebyl zvýšen a test nebyl vypnut.

## Recovery a zbývající hranice

Přechod autority je jediná SQLite transakce target záznamu. Master migration intent
předchází změně; po pádu mezi target commitem a receipt se oba publikační writery
zastaví do opakování původního cutover requestu. Počáteční target assignment sdílí také CMS writer lock, takže nemůže převzít
autoritu uprostřed prvního legacy generování. Před potvrzením nové provider
operace se pod target lockem kontrolují současné role, binding a approval.
Dispatching/unknown se automaticky neopakuje; observed content neprokazuje
účinek konkrétní ztracené operace. Úplná tabulka hranic je ve specifikaci.

Nový projekt Proof of Idea `0de0a6a4-7d61-4a1e-b192-a61618cc7d32` je založený;
produkční data do něj tímto ověřením nebyla importována a autorita nebyla převedena.
Před skutečným přechodem je nutné review kontraktů/modulu, explicitní enable 0.5.0,
preview/import do tohoto projektu a samostatná kontrola vydání. Cutover a případný
deployment potřebují samostatný souhlas uživatele. Verze 0.4.0 se nesmí tiše
považovat za povolení nového runtime.

Scénář je záměrně same-node. Přenesený JSON approval bez lokálního nativního receipt
není důvěryhodný grant; federovaný důkaz autority a převod deployera zůstávají
budoucí prací. Mezi zdrojovými projekty není globální distribuovaný CAS; piny,
aktuální oprávnění a source HEAD se opakovaně kontrolují. Model B, doménové granty,
DNS, nové Workery, failover a další veřejné weby se neimplementují.

Podklady pro pozdější B: owner prezentace je oddělený od node-local provozovatele;
site-set a exact release nejsou spojeny s credentials. Budoucí delegace musí
samostatně doložit authority doménového prostoru, revokace a scope grantů.
Existující target s přesnými hostnames není DNS delegace ani tento budoucí grant.

## Následné lokální nasazení na výslovný pokyn uživatele

Po požadavku „ne, nasaď to!“ byly otestované změny přeneseny do hlavní lokální
kopie `/home/antonin/Projects/FederatedProjectWorkcspace`. Ta je nyní na větvi
`feature/publication-model-a-design`; lokální modul na `feature/publication-model-a`.
Původní větve vyhledávání a modulu zůstaly zachované. Původní worktrees jsou
ponechané odpojené na stejných HEAD s kompletními změnami jako recovery kopie.
Přenos má uložený intent, patche a kontrolní hashe mimo zdrojový Git.

V rámci požadovaného lokálního nasazení byla povolena a ověřena reviewovaná
verze modulu 0.5.0. Konfigurace webů a provider binding mají shodné bajty před
nasazením i po něm. Autorita produkční publikace nebyla přepnuta a neproběhla
žádná mutace Cloudflare ani instalace systémového balíku. Nebyl vytvořen zdrojový
commit, stash nebo reset.

Přímo přes běžné `./run.sh test` hlavní kopie prošlo všech pět publikačních
browser scénářů za 29.254 s. Kód odpovídá dříve ověřené kompletní čtyřshardové
sadě; mění se umístění pracovní kopie, nikoli implementace. Staré běžící Qt okno
má kód v paměti, takže UI změna vyžaduje zavření a nové `./run.sh desktop`.

## Oprava pomalé publikace a přechodného server busy

Na projektu Proof of Idea, HEAD
`31d073c77338ca120de0d59a36bf0246bf430714`, se 19 vydáními trvalo nativní čtení
stavu 4,892 s. Profil identifikoval 42 úplných Git snapshotů: každé ověření
historického nativního důkazu znovu načítalo i nesouvisející obrazové assety.
Stejný dotaz nad stejným HEAD po opravě trval 0,758 s, přibližně 6,5× méně.
Byla porovnána celá odpověď, nejen počet vydání; zůstala shodná. Jde o lokální
měření nového procesu, nikoli tvrzení o celkovém čase provider deploymentu.

`ProjectPublications` dál validuje celý aktuální snapshot a všechny známé
nativní publikační commity proti aktuálnímu HEAD. Pro jednotlivý důkaz čte
pouze příslušný historický `publication.json`: ověří cestu v native receiptu,
pravidelný blob, velikost a přesnou shodu bajtů. Mapa ověřených operations
existuje jen uvnitř jedné zamčené kontroly s připnutým HEAD; není perzistentní
cache a nenahrazuje journal, privacy, RBAC ani ochranu před rollbackem.
Regresní test vyžaduje, aby historické asset snapshoty nebyly načítány,
a ověřuje odmítnutí podvrženého obsahu i rollbacku nativní historie.

Frontend nejvýše třikrát opakuje pouze přesné odmítnutí HTTP 503 s
`code=server_busy`, textem `server busy` a bez nejasného outcome. Prodlevy jsou
250/500/1000 ms, tělo včetně operation ID je stejné, celkový deadline se
neprodlužuje a před opakováním se kontroluje původní projekt/celek/doména.
Timeout, transportní chyba, resource busy s unknown outcome ani jiná odpověď
se automaticky neopakuje. HTTP application lane, worker limit a nativní writer
zůstávají beze změny. Vyčerpaný retry popisuje jen nespouštěný požadavek,
nikoli celkový stav předchozího publikování.

Zápisové a crash boundaries se přebírají z ADR 0091: tato změna optimalizuje
čtení důkazů a obsluhu odmítnutí před dispatch, nevytváří další persistentní
vrstvu ani opakování externího účinku. Běžící desktopový proces načte backend
a nové UI po restartu; samotný refresh stránky starý Python proces neaktualizuje.

## Vizuální regrese při převodu na sdílený layout

Na uživatelském screenshotu se CSS i artefakty načítaly, ale společný layout
ztratil tmavý vzhled původní šablony a osm velkých karet adresáře vytlačilo
úvodní text. Úspěšný HTTP status proto nebyl přijetím vzhledu.

Sdílený `LAYOUT_CSS` přebírá paletu, pozadí a typografický směr existující
publikační šablony. Navigace generického layoutu používá zavřené nativní
`details` se `summary`; po rozbalení zůstává dostupný celý dynamický adresář.
Preview i publikovaný HTML používají stejný obal a styly. Runtime nadále
aktualizuje vnitřní navigaci, takže nezavírá uživatelem otevřený rozcestník.
Původní režim `existing` nový obal nepřidává.

Browser regrese kontroluje šířky 390 a 1440 px, dostupnost všech osmi odkazů
po rozbalení, tmavé pozadí, polohu hlavního obsahu a absenci vodorovného
přetečení. Lokální náhled nad současnými veřejnými texty je samostatný důkaz;
není to nové veřejné nasazení. Zápisové a recovery hranice se nemění.

## Scoped vydání musí obsahovat styly svého HTML

Další uživatelský screenshot a živé čtení potvrdily `shared-directory` v HTML,
ale `color-scheme:light` v publikovaném `/layout.css`. Předchozí vizuální test
pokrýval plný renderer, nikoli spojení nové stránky se starou knihovnou při
scoped publikaci. Proto nedokládal správnost tohoto veřejného výsledku.

Nový regresní scénář sestaví světlou baseline a poté publikuje pouze jednu
stránku s aktuálním rendererem. Ověřuje novou CSS závislost pod přesným hashem,
shodu odkazu z HTML, zachování všech starých souborů ostatních domén a odmítnutí
změněné manifestové velikosti CSS. Další library-only vydání musí zachovat
starší hashované styly i HTML ostatních webů. Browser test Workeru kontroluje
mapování hashovaného CSS přes hostname stránky. To nahrazuje předpoklad, že
libovolný existující `layout.css` je kompatibilní s novým HTML.

Podrobnosti výjimky pro jedinou immutable závislost a nezměněných crash/recovery
hranic uvádí ADR 0091. Samotná oprava zdrojů nemění již publikovaný Worker;
vyžaduje nový běh aplikace a nové potvrzené vydání stránky.

Po poslední změně prošlo všech 51 testů modulů `test_publication_shared`,
`test_publication_pages`, `test_publication_workflow`,
`test_publication_process_recovery` a `test_ui_publication_shared_browser`
za 96,304 s. `git diff --check` prošel. Plná projektová sada ani nové veřejné
nasazení tímto během provedeny nebyly.

## Obnova nejasného výsledku po změně redakčního obsahu

Živá diagnostika ukázala čekající publikační běh pro `proofofidea.cz` ve stavu
unknown. Jeho původní vydání již neodpovídalo redakčnímu draftu po doplnění
e-paper stránky. Starý status volal kontrolu aktuálnosti draftu před čtením
provideru a vracel obecnou chybu místo použitelného pozorování.

Oprava používá pro status původní release hash doložený nativním build
receiptem; nepoužívá dnes rozpracovaný obsah a nezískává oprávnění k novému
deployi. Před čtením se znovu ověří práva, cíl a binding. Native evidence a
manifest dále validuje projektový snapshot. Nejasný HTTP výsledek má typovanou
odpověď 409 s `outcome=unknown`, `retry=refresh-state` a bezpečným českým textem;
interní provider výjimka se nevrací klientovi.

Regrese pokrývá pozorovanou shodu po změně draftu bez druhého dispatch a bez
čtení assetů, zachování unknown při nepozorované shodě, odmítnutí změněné release
identity a HTTP kontrakt. Nejde o nový souhlas s nasazením ani o reset journalu.

Při read-only kontrole skutečného cíle zůstala aktivní předchozí verze;
čekající nové vydání nebylo potvrzeno. Původní nejasný pokus proto zůstává
otevřený. Samotná oprava kódu ani tento záznam jej neoznačují za dokončený.

Po poslední relevantní změně prošlo všech 25 testů `test_publication_workflow`,
`test_publication_process_recovery` a `test_ui_site_graph_browser` za 66,873 s.
Kontrola `git diff --check` prošla. Plná projektová sada nebyla spouštěna.

## Ruční uzavření unknown a příprava nového náhledu

Po výslovném souhlasu uživatele přibyla samostatná akce „Uzavřít neověřený
pokus“. Preview této akce čte provider bez uploadu. Potvrzení vyžaduje digest
aktuálního scope, původního requestu, cíle, bindingu a pozorované aktivní verze
spolu s výslovným `acknowledge_unknown=true`. Pouhá neshoda aktivního vydání
nadále nic neuzavírá.

Receipt `closed-unverified` zachovává unknown outcome, původní error i request,
aktéra, čas a pozorování. Staré ID nelze znovu odeslat. SQLite commit předchází
zrcadlení receiptu do workflow; status a replay obnovují tento bod bez nového
účinku. Stav má samostatné rozpoznání mezi terminálními lokálními stavy, aby
neblokoval přípravu nového schválení cíle. Nové nasazení má vlastní potvrzení.

Testy pokrývají ruční souhlas a jeho odmítnutí v prohlížeči, změněnou verzi
provideru mezi preview a potvrzením, nedostupný provider, neshodný scope,
pozorovaný úspěch původního vydání, pád po SQL commitu, opakování stejného
uzavření a samostatné potvrzení následného deploymentu. Route ownership
zůstává v serializované application lane.

Závěrečný cílený běh: 52 testů za 93,190 s, 50 úspěšných a 2 přeskočené.
Zahrnul workflow, process recovery, browser ovládání, site graph a HTTP UI
admission. Plná projektová sada nebyla spouštěna; `git diff --check` prošel.

Schválený skutečný čekající pokus byl uzavřen jako `closed-unverified`, přičemž
outcome zůstal unknown a původní error i request zůstaly uložené. V deployment
journalu následně nebyla žádná pending operace. Nový preview byl připraven
pro `epaper.proofofidea.cz` s devíti soubory této stránky; workflow není potvrzen
k deploymentu. Diagnostický proces dovoloval jen HTTP GET a nasazení měl
výslovně zablokované; provedl 12 čtení provideru a žádnou externí mutaci.
Přesný náhled načetl všech osm obrázků při 1440 × 1100 i 390 × 900 bez přetečení.
Veřejný Worker, jeho domény a DNS zůstaly bez nového deploymentu.

## Centrální vydání vzhledu, runtime a mapování prvků

Nové stránky odkazují na společný runtime a generický layout na aktuální CSS.
Konfigurace knihovny obnovuje přiřazení prvků, takže změna společného seznamu,
volby výchozího prvku i jeho potlačení nevyžaduje měnit HTML stránek.
Jednorázový přechod starších HTML popisuje
[kontrakt knihovny](publication-shared-content.md).

Backend regrese vytvoří dvě stránky, změní hlavičku, potlačí navigaci a vydá
pouze knihovnu s novým CSS a runtime. Porovnává všechny zachované soubory webů
bajt po bajtu a ověřuje také zmrazený náhled nového mapování. Browser regrese
obslouží dvě nezměněná HTML skutečným lokálním HTTP serverem, vymění pouze
soubory knihovny a ověří nový seznam, CSS a JavaScript. Otevřená stránka přejde
na nový runtime při návratu z browser cache; jiná načte nové závislosti po
otevření. Neplatné mapování zachová dosavadní prvky a zobrazí upozornění;
opravou konfigurace upozornění zmizí a prázdná navigace odstraní seznam.
Worker regrese ověřuje `no-store` i omezené same-origin aliasy nových souborů.

Tyto testy dokládají lokální implementaci, nikoli nové veřejné vydání či původ
dříve pozorované chyby na živém webu. Příčina původního neaktualizovaného seznamu
zůstává neověřená. Změny nepřidávají persistentní writer ani provider retry;
crash boundaries se přebírají z rozšíření ADR 0091.

Ověření této změny: cílená publikační/recovery sada 64 testů za 122,358 s
prošla; po posledních úpravách náhledů prošel navazující výběr 11 testů za
25,971 s včetně všech browser testů knihovny. Závěrečný
`python3 -m unittest discover -s tests -v` dokončil 2 806 testů za 2 681,366 s:
2 731 úspěšných, 74 přeskočených a jedno selhání. Selhal
`test_task_recovery.TaskRecoveryTests.test_lost_save_stays_with_original_task_after_switch_and_concurrent_refresh`
na očekávání dalšího Git commitu historie (`tests/test_task_recovery.py:40`,
HEAD se nezměnil). Samostatný opakovaný běh tohoto testu prošel za 2,817 s.
Příčina selhání celého běhu není potvrzená a celá sada není označena za úspěšnou.
Tato oprava nemění obnovu úkolů; návrh PR zůstává odložený. Kontrola místních
odkazů a `git diff --check` prošla. Nový veřejný deployment nebyl proveden.
