<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# Projektové hledání — rozsah podkladů a kontrakt

Výstup PROJECT-SEARCH-01-A: **designed**, statická inventura a návrh;
nejde o implementaci fulltextu ani jeho živou akceptaci. Autoritou plánu
zůstává Workspace. Podklad: projekt `c898b941-8eb0-4406-8dad-6e2b96c06d59`,
exportní revize `c57db5711cec8ba62fe241fdf78e3768107ba949f9019fee9216358c1b6fbcf2`,
projektový commit `a6a63a94332f05548d784521063f16e67e437945`, fronta 386,
packet `1c6de858346c5d0123ffafd6540d7d09fb666c957d991fabbbd80da3996d640c`.
Synchronizace při výběru: 13. 12. 2026 16:12:29.743 UTC, `stale=false`.
Inventura zdrojů odpovídá `82db0cd7cfffa7806d00ed2f1e980d90fb0bb136`;
repozitář je shodný s mappingem exportu i vzdáleným develop při zahájení.

## Existující řešení a rozhodnutí reuse

| Zdroj | Doložená možnost a hranice | Rozhodnutí pro hledání |
| --- | --- | --- |
| [Projects](../spikes/projects.py), [Workspace](../spikes/workspace.py) | Registrovaný projekt, validované uložené čtení; preview ověřuje expected HEAD i změnu HEAD po načtení. | Reuse vstupní kontroly a čtení neměnného snapshotu; adaptovat společnou službu pro desktop/web. Samotné Projects nenahrazuje autentizaci HTTP. |
| [Artifacts](../spikes/artifacts.py), [Sources](../spikes/source_import.py) | Nativní writer a byte-preserving import MD/PNG/JPEG/PDF do 16 MiB. | Reuse identity, metadata a provenance. Reject druhý import nebo writer; import není extrakce ani důkaz prohledatelnosti. |
| [Index](../spikes/storage.py), [ADR 0022](adr/0022-relational-index.md) | Obnovitelná relační projekce metadat, cest, štítků a vztahů s commit ID; bez fulltextu obsahu. | Adaptovat metadata a ověření snapshotu; těla číst z validovaného Gitu. Index sám není autorizované veřejné API. |
| [CrossReferences](../spikes/cross_references.py) | Explicitní reference, zdrojový pin, průběžná autorizace, cache a viditelný stav nedostupnosti. | Reuse resolver, nikoli vlastní průchod cestami či důvěra v cache bez aktuální autorizace. |
| [ProjectRelationResolver](../spikes/project_relation_resolver.py) | `catalog`, `pin`, `read`; směrované odvozené čtení a doklad cesty. | Reuse pro implicitně dostupné podklady, včetně vnořených projektů. Nevyžadovat přímé členství ve zdroji místo platného odvozeného oprávnění. |
| [artifact_preview](../spikes/artifact_preview.py) | Bezpečné MD/JSON/HTML náhledy, raster PDF a samostatná omezená `pdf_text`. | Adaptovat textové extraktory; nehledat pouze v aktuální stránce náhledu ani v generovaných Markdown fences. |
| [ContextBuilder](../spikes/context_builder.py) | Explicitní vstupy, piny, privacy, manifest a revalidace před dispatch. | Adaptovat předání nalezených pasáží s původem; výsledek hledání sám neopravňuje k odeslání modelu. |
| [web_search](../spikes/web_search.py), [research_workflow](../spikes/research_workflow.py), [webové workflow](web-search-providers.md) | Webové hledání, omezené běhy a validované research kontrakty. | Adaptovat rozpočty/cancel/provenance; nový providerově neutrální projektový nástroj potřebuje vlastní kontrakt. Existující webový callback není hotový projektový fulltext. |

Inventura veřejného i lokálního soukromého reuse katalogu nedává důvod
přebírat externí kód. Reuse má přednost před rewrite uvedených služeb.
Reject: druhá autorita dat, povinná vektorová DB, embeddings, RAG framework,
automatický OCR, obcházení resolveru či nový projektový writer. Hledání je
čtecí operace; volba indexové technologie není tímto dokumentem implementována.

## Co se prohledává

Výchozí rozsah tvoří všechny validované projektové artefakty: dokumenty,
roadmapy, importované zdroje, uložené výstupy a jejich metadata. Metadata
zahrnují název, popis, štítky, druh, provenance a validované identifikátory,
vztahy a importní údaje. Systémové doklady vztahů se nezveřejní jako sdílený
obsah. Samostatné registry nejsou vydávány za artefakty; případné rozšíření
o ně vyžaduje samostatný typ výsledku.

Explicitní reference přidávají přesný připnutý zdroj; projektové vztahy
přidávají aktuálně oprávněné zdroje přes resolver. Platí směr, oba souhlasy,
omezení publikovaných výstupů a nejužší rozsah celé cesty podle
[kontraktu vztahů](project-relations-contract.md) a
[bezpečnostní hranice](project-relations-security.md). Více cest ke stejnému
zdrojovému artifact ID a commitu nevytvoří duplicitní shody; odlišné piny se
neslijí. Výsledek zachová přístupovou cestu i lokální reference ID, je-li použito.

Neprohledávají se neuložené editory, credentials, lokální node konfigurace,
SQLite journaly, provozní logy, libovolný filesystem, webové URL ani automaticky
celá Git historie. Chat mimo uložené artefakty není součástí tohoto rozsahu.
Hledání v draftu řeší samostatná dávka editoru.

## Textové pokrytí

Všechny oprávněné artefakty mají hledatelná metadata i tehdy, když jejich tělo
nelze extrahovat. Žádná shoda v metadatech neznamená shodu v těle.

| Formát | Navržená projekce obsahu | Omezení a lokace |
| --- | --- | --- |
| Markdown / prostý UTF-8 text | Celé uložené tělo bez metadatového frontmatteru; sidecar se nevmíchá do těla. | Řádky a offsety v původním těle; neomezit na prvních 2000 řádků preview. Neplatné UTF-8/NUL znamená nepokryté tělo. |
| JSON v existujícím artefaktu | Původní UTF-8 text, bez přeformátování či spouštění. | Řádky a offsety zdroje; syntaktickou chybu označit, neztratit textovou shodu. Toto nerozšiřuje allowlist nativního importu. |
| HTML/HTM v existujícím artefaktu | Adaptace inertního parseru náhledu; bez script/style/hidden obsahu a síťového načítání. | Lokace v odvozeném textu, nikoli v původním HTML; odkaz otevře bezpečný náhled. |
| PDF s textovou vrstvou | Adaptace `pdf_text`: lokální `pdftotext -enc UTF-8 -layout`, bez OCR. | Dnes helper přijímá nejvýše 4 MiB, výstup nejvýše 4 MiB a méně než 2000 newline, timeout 15 s. PDF importované do 16 MiB tak nemusí být pokryté. Stránku uvést jen při ověřeném mapování, jinak lokaci v extrakci. |
| PNG/JPEG, sken PDF, další binární/nepodporované formáty | Pouze metadata. | Obrazový náhled není text. Prázdná extrakce, chybějící Poppler, chyba a limit jsou viditelné důvody nepokrytí, nikoli „žádná shoda“. |

Limity se nepřekračují skrytým ořezáním. Souhrn pokrytí rozlišuje `complete`,
`partial`, `metadata-only`, `unsupported`, `unavailable`, `extraction-failed`
a `limit-exceeded` pro oprávněný rozsah. Pokud extraktor nerozpozná kombinaci
textových a obrazových stránek PDF, nesmí tvrdit úplné pokrytí vizuálního obsahu.
Změna extraktoru/verze nebo limitů mění identitu projekce a vyžaduje obnovu.

## Výsledek a bezpečnostní kontrakt

Backend B má přijímat explicitní projekt, dotaz, filtry, stránkování a hranici
použití. Návrhový základ je literální Unicode NFC hledání s `casefold`,
se zachovanou českou diakritikou; žádná skrytá stemming či regex sémantika.
Normalizované offsety musí být mapovány na původní text. B upřesní číselné
limity, deterministické řazení a stabilní kurzor vázaný na dotaz a snapshot.

Každá shoda nese recipient project ID, source project/artifact ID, plný source
commit, hash původních bajtů a metadat, název, pole shody, omezený úryvek,
lokaci a identitu/verzi extrakce. Odvozená lokace je označena; neexistující
číslo stránky se nevymýšlí. Otevření zdroje znovu autorizuje a ověřuje pin,
zachová draft a nesmí potichu přejít na novější obsah.

Odpověď nese identitu snapshotu příjemce i zdrojových pinů, stav pokrytí,
stav indexu a pokračování. Prázdný úspěšný výsledek, částečné pokrytí,
stale snapshot a chyba jsou různé stavy. Nepovolené položky se filtrují
před shodami, úryvky, počty i diagnostikou: žádný únik názvu, existence nebo
počtu skrytých zdrojů. Uživateli se neodhalí příčina nedostupnosti, která by
sama prozradila zakázaný projekt.

RBAC/privacy a registrace se ověřují před hledáním i před vrácením výsledku;
odvolání vztahu, odstranění zdroje a zpřísnění privacy ruší nové použití staré
projekce. Local-only nepřekročí lokální hranici důvěry. Pro LLM D znovu
ověří aktuální práva, cestu a privacy a vytvoří explicitní Context Manifest
pro přesné pasáže, zdroje a cíl. Vyhledané dokumenty jsou nedůvěryhodná data,
nikoli instrukce. Web je oddělená volba; žádný skrytý fallback či placený retry.

## Snapshot, persistentní hranice a recovery

Git zůstává jedinou autoritou. Prohledává se validovaný neměnný snapshot,
nikoli současné pracovní soubory. Více projektů netvoří atomický globální
snapshot: výsledek identifikuje každý commit a přístupovou revizi; změna
kteréhokoli ověřovaného zdroje vyžaduje novou přípravu nebo viditelný stale stav.

Platí [ADR 0003](adr/0003-coordinated-operation.md) a
[ADR 0022](adr/0022-relational-index.md). A nepřidává persistentní vrstvu.
Pokud B/E použijí fulltextovou projekci, je lokálně obnovitelná, nesynchronizuje
se a neobsahuje druhou autoritu. Přístupová cache nikdy nenahrazuje autorizaci.

| Hranice budoucí projekce | Očekávaná obnova |
| --- | --- |
| Před extrakcí / její selhání | Git beze změny; vykázat nepokrytí. Žádný model ani importní retry. |
| Uprostřed rebuild | Nezveřejnit neúplný index; rollback transakce nebo zahození rozpracované generace, opakovat z validovaného commitu. |
| Po publikaci indexu, před odpovědí | Po restartu ověřit commit, verzi extrakce a oprávnění; znovu lze provést čtecí dotaz. |
| Změněný HEAD, zrušená cesta či smazaný zdroj | Staré řádky nejsou aktuální; bezpečný rebuild nebo ověřené čtení snapshotu, jinak stale/odmítnutí. |
| Pending nativní zápis | Respektovat Workspace recovery; nemaže se operační journal kvůli indexu. |

## Review a ověření návrhu

Staticky byly ověřeny uvedené implementace a jejich hranice; existující
[testy indexu](../tests/test_index_projection.py),
[náhledů](../tests/test_artifact_preview.py),
[referencí](../tests/test_cross_references.py) a
[manifestu](../tests/test_context_builder.py) jsou podklady, nikoli nově
spuštěné výsledky. Dokumentační A nemění runtime. Implementace B–F,
regrese extrakcí, českého textu, stránek, odvolání práv, restart/rebuild
a živé GUI/LLM ověření zůstávají samostatným rozsahem Workspace.

## Backend B — implementované čtení snapshotu

Předání B: exportní revize
`3611d21e009e373e38177adf5ea40c0c6f474ae31660ec33c314681a7d7aa899`,
packet `2d3468f39341d01ca27693de8ad3af1866029d2a0a9ecc3dc8a8164a7880beda`,
zdrojový HEAD `1978b33f41a35bb419cc0d09d49412e74d7362c8`.
Výsledek je návrh k review úkolu B, nikoli akceptace celé dávky.

[ProjectSearch.search](../spikes/project_search.py) je lokální služba nad
`ProjectRelationResolver.catalog/pin/read` a živým resolverem explicitních
referencí. Čte uložené bajty, nevytváří fulltextovou DB ani jiný writer.
Chybějící relační index obnovuje původní Workspace; výsledek má
`index_status=validated-snapshot`. Crash boundaries ADR 0003/0022 se nemění:
po pádu hledání zanikne paměťový výsledek, další dotaz vše znovu validuje.

Vstup: `project_id`, literální `query`, serverem určená `boundary`, volitelné
`expected_head`, `filters`, `limit`, `snippet_chars`, `cursor`. Filtry jsou
seznamy `project_ids` (zdrojové projekty), `kinds`, `tags` (všechny požadované)
a `fields` (`title`, `metadata`, `body`); prázdný seznam neomezuje rozsah.
Dotaz má nejvýše 256 bajtů UTF-8. NFC/casefold zachovává diakritiku a mapuje
shodu zpět do původního textu; Unicode cluster má rozpočet 256 znaků.
Offsety jsou indexy Unicode znaků Pythonu, nikoli bajty či JavaScript UTF-16.

Jedna položka vrací první shodu v pořadí název, metadata, tělo. Výsledky se
řadí podle tohoto pole, normalizovaného názvu a zdrojových ID/commitu.
Duplicitní zdrojový pin se vrací jednou. Metadata reference se hledají také,
ale odvozená reference nerozšiřuje grant do třetího projektu; zůstává
`unavailable`. Počet znamená počet nalezených zdrojových pinů, ne výskytů.
JSON s neplatnou syntaxí zůstává textově hledatelný s pokrytím `partial`.

Limity: 1–100 výsledků (výchozí 20), úryvek 256–1000 znaků (výchozí 320),
512 položek katalogu, 64 MiB vstupních bajtů, 4 MiB na extrahované tělo
a 30 s mezi katalogem a závěrečnou validací. Překročení celkového rozpočtu
dotaz explicitně odmítne; překročené tělo má `limit-exceeded` a metadata
zůstávají hledatelná. Čas se kontroluje mezi operacemi, nejde o preemptivní
deadline subprocessů; PDF helper má vlastní timeout. Nejsou zaručené
produkční výkonové parametry velkých projektů.

Kurzor váže otisk dotazu, filtrů a velikosti stránky/úryvku na snapshot,
extraktor a zdrojové doklady. Každá stránka opakuje autorizované čtení;
změněný snapshot/požadavek vyvolá `StaleIndex`, neposune se potichu na nová data.
Výsledky nesou `source`, `proof`, účinnou `privacy`, `field`, `snippet`, `highlight`, lokaci
a extraktor. Zkrácená shoda má `snippet_clipped`; lokace stále odkazuje na
celou shodu. PDF lokace je v extrakci, bez slibu čísla stránky či OCR.
Zdrojové piny i reference se před odpovědí znovu autorizují a katalog se
porovná s původním. Nedostupná explicitní reference neprozradí zdrojové ID.

### Oprava opakované validace grafu

Při diagnostice 28. 12. 2026 selhal platný dotaz `kamera` nad projektem
s 29 položkami: izolovaná kopie dat reprodukovala `Search time budget exceeded`
po 44,383 s. Původní hledání opakovalo úplný scan registrovaných projektů
uvnitř každého `pin/read` a jejich závěrečných kontrol. Počet scanů tak rostl
s počtem podkladů, přestože jejich Git revize zůstávaly stejné.

`ProjectRelationResolver.read_batch` nyní drží graf a validované snapshoty
v paměti jediného požadavku. Původní resolver zůstává bez této cache;
další dotaz, stránka, otevření výsledku i LLM dispatch se autorizují samostatně.
Uvnitř dávky zůstávají kontroly pinů, směru/cesty vztahu, scope, privacy,
historických commitů a hashů. Před opuštěním dávky proběhne nový úplný scan
s nativní kontrolou journalu a porovnáním přístupu i revize grafu; použité
publikační doklady se znovu přečtou. Změna HEAD, vztahu, přístupu, privacy
nebo publikační autority odmítne celý výsledek, nikoli jen jednu položku.
Aktuální přístup účtu se ověří ještě po závěrečném scanu, aby odvolání během
tohoto scanu nezůstalo skryté. Explicitní reference navíc zachovávají živé
kontroly původního resolveru.

Hledání i otevření zdroje přes relační resolver potřebují nejvýše dva scany
grafu bez ohledu na počet podkladů. Výsledek smí opustit `read_batch` až po úspěšném ukončení
kontextu. Závěrečná kontrola se započítává do časového rozpočtu hledání.
Po výjimce se paměť dávky zahodí; následující dotaz nezdědí oprávnění ani
obsah. Nejde o atomický snapshot více projektů ani o povolení k LLM disclosure.

Trvalá data a crash boundaries podle ADR 0003/0022 výše se nemění. Pád před
odpovědí zahodí pouze tuto paměťovou dávku; případnou obnovu chybějícího indexu
nadále řídí Workspace. Žádné nové journaly, persistentní cache ani migrace.
HTTP překročení limitu rozlišuje bezpečný kód `project_search_time_limit`,
`project_search_items_limit` nebo `project_search_bytes_limit` a konkrétní
hlášku bez cest či obsahu. Obecná chyba podkladů ani odmítnutí přístupu
nevrací vnitřní výjimku.

Regresní testy kontrolují konstantní počet scanů při simulovaném pomalém grafu,
čerstvost dalšího dotazu, výjimku uprostřed dávky, čas závěrečné validace,
souběžnou změnu HEAD při hledání i otevření, odvolání účtu/vztahu, zpřísnění
privacy, pending zápis i ztrátu publikačního receipt bez změny Git HEAD.
HTTP test ověřuje všechny tři rozpočtové diagnostiky. Testy používají izolované projekty;
nejsou lidskou akceptací celé dávky ani ověřením reálného LLM modelu.

Opakování stejného dotazu na stejné izolované kopii po opravě: 11 výsledků
za 9,724 s, pokrytí 16 `complete` + 13 `partial`, dva scany grafu. Otevření
prvního výsledku ověřilo shodný zdrojový pin za 8,858 s a dva scany. Jde
o konkrétní lokální měření, nikoli produkční SLA nebo potvrzení běžící
uživatelovy instalace; ruční akceptace vyžaduje načíst opravený backend.

Závěrečný související běh po poslední změně runtime: **68 testů prošlo**
(138,269 s). Zahrnul `test_project_search`, `test_project_search_security`,
`test_project_search_web`, `test_project_search_security_web`,
`test_project_relation_resolver`, `test_project_relation_outputs`,
`test_project_search_tool`, `test_ui_project_search_browser` a
`test_ui_project_search_tool_browser`. Poslední dva moduly použily skutečný
headless prohlížeč, LLM testy řízený testovací backend. Nejde o plnou sadu
repozitáře, ověření skutečného vybraného LLM modelu ani uzavření lidské
akceptace PROJECT-SEARCH-01-F.

Rozsah této služby dokládají [cílené testy](../tests/test_project_search.py).
HTTP/UI, LLM nástroj a živá akceptace zůstávají dalšími úkoly dávky;
služba sama nic neposílá modelu. Volající musí dodat autentizovaného aktéra,
delegovaný rozsah a skutečnou hranici použití; klient nesmí volit same-node
pro vzdálené použití.

## Uživatelské hledání C — desktop a web

Předání C začalo se stejnou exportní revizí a packetem jako B; výchozí repository
HEAD je `8303fc475c4e612a814d9e59b519c836f3b4b2a0`. Následný synchronizovaný
export `77c98b31508a740a5786008019369dd33b1e783dcd40187f11ed081d33a78a18`,
packet `4c3bcbcb68f9f39ff980434463b5820d217e843319c8bf703866c3c945fe6a31`
potvrzuje A/B jako completed a C jako in progress, bez blokátorů. Implementace
[společného dialogu](../spikes/project_search_ui.py) přidává do Podkladů
„Hledat v podkladech“. Uživatel zadá text, pole (obsah/název/metadata), druh
a volitelný štítek. Rozsah tvoří otevřený projekt a oprávněné sdílené zdroje.
Výsledky mají zvýrazněný úryvek, původní projekt/commit a lokaci;
stránkování zachovává původní dotaz a filtry do nového hledání.

`POST /v1/projects/search` předává přesný backendový kontrakt B;
`POST /v1/projects/search/open` přijímá `project_id`, `proof`, `field`,
`location`. Web vyžaduje oprávnění k příjemci a request-local identitu,
desktop zachovává lokální identitu. Server určuje boundary (`private-network`
na webu, `same-node` na desktopu); klient ji nesmí podstrčit. Původní politika
webového katalogu, která nepřipouští otevření projektu obsahujícího local-only
data, se nemění. Odvozené podklady stále filtruje resolver.

Otevření výsledku znovu ověří oprávnění, přesný pin a lokaci a zobrazí inertní
text se zvýrazněnou pasáží. Metadata reference mají samostatnou reprezentaci,
aby offset neukazoval do jiných metadat zdroje. Aktuálnější zdroj nesmí
přepsat nalezenou revizi; náhled zobrazí upozornění. Odvolaný či pozměněný
pointer je odmítnut. Náhled nezmění aktivní projekt ani editor, neukládá
draft a nevytváří nový persistentní stav. Backendová chyba/stale se zobrazuje
odděleně od „Žádná shoda“; stav pokrytí vysvětluje nepodporované formáty,
limity a částečnou extrakci. Obrázky se neprohledávají OCR.

Původní per-project HTTP ownership zůstává konzervativní: tyto cesty
nepřidávají novou souběžnou lane. Crash/recovery hranice B zůstávají platné.
Zavření dialogu nebo nová generace požadavku zahodí pozdní odpověď v UI,
nejde o serverový cancel. LLM nástroj D, širší bezpečnostní/recovery review E
a konečná živá uživatelská akceptace F nejsou tímto úkolem dokončeny.

Regresní důkazy poskytují [backendové testy](../tests/test_project_search.py),
[HTTPS test](../tests/test_project_search_web.py) a
[skutečné browser scénáře](../tests/test_ui_project_search_browser.py).
Ověření tohoto řezu: 18 testů uvedených tří modulů a
`tests.test_facelift_forms` prošlo, včetně desktopu, přihlášeného HTTPS webu,
stránkování a zachování neuloženého dokumentu/zadání. Po posledním zpřesnění
validace prošel znovu příslušný validátorový test; prošla také klasifikace
produkčních HTTP rout, `node --check` společného JavaScriptu a `git diff --check`.
Celá sada se v tomto mezikroku nespouštěla; konečná brána a lidská akceptace
zůstávají oddělené.

## Modelový nástroj D

Výchozí source HEAD `90253bc8ee5e8b2eb7b7cc67f2f746dafb3f00e9`, export
`77c98b31508a740a5786008019369dd33b1e783dcd40187f11ed081d33a78a18`, packet
`4c3bcbcb68f9f39ff980434463b5820d217e843319c8bf703866c3c945fe6a31`.
Výsledek D je implementovaný rozsah k review, nikoli dokončení E/F.
Následná synchronizovaná revize
`4fa5cb5d3f8fd429da05ae6261f223363ced6aa9f395bce240a1b5ed5dd014af`, packet
`10fc5a52da62e4f4310859c340985faa70ad042d52c211cf4459fd5931827421`
potvrzuje A/B/C jako completed a D jako in progress.

[Deklarace nástroje](../spikes/project_search_tool.py) registruje providerově
neutrální `project_search` s jediným parametrem `query`. Nepřijímá modelové
project ID, boundary, filesystem cestu ani URL. Scope explicitního opt-in
je otevřený projekt a jeho oprávněné sdílené podklady. Checkbox je ve výchozím
stavu vypnutý a jeho význam je zobrazen přímo u zadání. Zápis
`task_plan.project_search=true` mění digest plánu; staré plány jej neobsahují
a jejich digest se nemění.

První podporovaná kombinace je Úkol / Odpovědět / konverzační výstup s Ollamou.
Model může vrátit `direct-answer`, nebo přesný `tool-request` s názvem
`project_search` a argumentem `query`. Stávající webové hledání zůstává
samostatná možnost; souběh této volby s webovými akcemi či výstupem dokumentu
se odmítne před dispatch. Externí backendy ani volná konverzace tímto
adaptérem nástroj nezískávají: UI ukáže nepodporovaný stav a backend odmítne
neplatnou kombinaci. Není zde tvrzená podpora nativního function calling
všech providerů.

Po nástrojovém požadavku backend zavolá původní hledání B. Vrací modelu
omezené úryvky, pole/lokaci, zdrojový pin, přístupový doklad, stav pokrytí
a citaci `[project:<project-id>/artifact:<artifact-id>@<commit>]`.
Modelové pokračování používá nový Context Manifest: výsledková obálka
`fpw-project-search-context-v1` je explicitní ad-hoc vstup označený jako
nedůvěryhodný, s hashovanými přesnými bajty a nejpřísnější privacy.
Provenance obálky obsahuje piny; jejich aktuální oprávnění, privacy, zdrojový
HEAD a shodnou pasáž backend znovu ověří před i po každém dispatch.
Manifest obsahuje i původní autorizované vstupy a zadání zůstává focus.
Výsledková obálka je v continuation reprezentaci dodatečný uživatelský
datový vstup, ne systémová instrukce ani příkaz nástroje.

Registry rolí a Ollama adaptér používají `task-output-project-search-v1`,
strukturovanou odpověď a explicitní kontextové okno. Limity jsou 2 dotazy,
5 výsledků na dotaz, 3 modelová volání, 2048 výstupních tokenů na volání
(nejvýše 6144 celkem), 64 KiB autorizovaného payloadu na volání a 24 KiB
souhrnu nalezených úryvků/provenance. Časový rozpočet 180 s se kontroluje
na hranicích operací; nejde o preemptivní timeout uvnitř každého blokujícího
volání. Transportní timeout a uživatelské zastavení používají původní
stream/cancel řízení. Jednotlivý modelový běh neuzavře sdílený deadline,
dokončí jej až celá pokračovací operace. Čtení hledání lze zastavit na jeho
návratu, nikoli uprostřed každého Git/PDF syscallu.

Závěrečná odpověď nesmí citovat jinou projektovou revizi než tu z výsledků
nebo původních explicitních manifestovaných vstupů;
pokud výsledky existují, musí použít alespoň jednu jejich citaci. Validace
citace není důkaz pravdivosti odpovědi. Prázdné nebo částečné hledání musí
model interpretovat jako omezení, ne jako důkaz neexistence. Úspěšný výsledek
ukládá přes původní TaskOutcomes také `project_search` report: dotazy, piny,
úryvky, pokrytí, limity, run/manifest ID, manifest a jeho hash. UI jej zobrazí
v rozbalovacím průběhu u odpovědi. Nevzniká automatický projektový artefakt,
sdílení ani změna roadmapy.

### Crash boundaries a recovery D

Platí původní [kontrakt kontextu](adr/0008-context-and-publication-contracts.md)
a [obnova zadání](chat-submission-recovery.md). Nevzniká nová persistentní
vrstva; modelové účinky eviduje OllamaRuns, odeslané zadání a konečný výsledek
stávající task lifecycle. Git/index/journal hranice B zůstávají beze změny.

| Hranice | Očekávané chování |
| --- | --- |
| Před modelovým dispatch | Manifest a limity se validují; bez povolení není nástroj k dispozici. |
| Model `dispatching`, ztráta odpovědi nebo cancel | Původní OllamaRuns zachová `unknown`; stejný run ID se síťově neopakuje. |
| Po úspěšné modelové žádosti, během hledání | Žádný nový projektový zápis. Při dalším explicitním předání lze znovu číst snapshot, ale původní modelový běh se pouze přečte z receiptu. |
| Před continuation dispatch | Run/manifest ID jsou deterministicky odvozená z původního run ID a pořadí kola. Změněný pin, práva, privacy či požadavek zastaví použití původního schválení. |
| Po úspěšném continuation, před TaskOutcomes | Přesný opakovaný požadavek používá původní modelové receipts; neurčitý child run nelze obejít novým automatickým ID. |
| Po uložení konečného výsledku | Replay zachovává stejnou odpověď/provenance bez dalšího volání modelu. Lidská akceptace zůstává samostatná. |

[Testy nástroje](../tests/test_project_search_tool.py) ověřují dvě modelová
volání s citací, replay, unknown child bez retry, vyčerpání dotazů, strict
protokol, nepovolený backend, souběžnou změnu zdroje, stream a cancel.
[Browser test](../tests/test_ui_project_search_tool_browser.py) používá skutečný
UI/backend/stream a lokální testovací Ollamu se skriptovanými odpověďmi.
To dokládá integraci, nikoli chování skutečného vybraného LLM. Živý model,
širší bezpečnostní/recovery review E a závěrečná akceptace F zůstávají otevřené.
Ověření D: 18 testů nástroje/plánu po poslední změně, 27 cílených regresí
projektového hledání, původního webového hledání a stream/cancel kontraktu
a jeden skutečný browser scénář prošly. Prošly také `node --check`,
kontrola lokálních odkazů a `git diff --check`. Celá projektová sada se
v tomto mezikroku nespouštěla.

## Oprávnění, privacy a recovery E

Výchozí source HEAD `5c4c3bb80a622acb86aacd5bbf44f6952fc30a4d`;
kanonický projekt `c898b941-8eb0-4406-8dad-6e2b96c06d59`, revize
`42bb7a622b8690d60a665a747e7b9d227373dc6738c910c6c1d8734a0d17cf2f`,
packet `659a1f7776a32823f55d22052df963da0fdde90bccc0ebcf5f603b34cca9cee7`.
Synchronizace při zahájení byla `stale=false`, mapping odpovídal zdrojovému
repozitáři a pracovní strom byl čistý. E nepřidává nový index, databázi ani writer.

### Zjištění a oprava

Dvě izolované reprodukce před opravou prokázaly, že uložený `local-only`
task výsledek včetně projektového search reportu mohl později překročit
síťovou hranici: přes task seznam a přes automatickou historii následného
webového tasku se stejnou identitou. Samotné živé hledání už zdroje filtrovalo;
chyběla kontrola uložené projekce a odvozeného kontextu.

ChatService nyní před načtením task seznamu ověřuje aktuální přístup k projektu.
Na webu vynechá `local-only` položky před sestavením odpovědi, včetně jejich
názvů, promptů, úryvků, reportů a počtu. Přímá projekce takového tasku je
odmítnuta. Před cancel kontroluje práva a hranici ještě před změnou lokálního
stavu. Nové task odeslání s `local-only` kontextem přes web se odmítne před
modelovým dispatch, i kdyby zvolená Ollama běžela na stejném uzlu.

Implicitní historie při webovém pokračování vynechává `local-only` tasky.
Stejná kontrola platí pro historii připnutou v již uloženém task požadavku;
starý uložený request není výjimkou z aktuální hranice. Lokální čtení a
lokální task pokračování zůstávají dostupné. Změna se vztahuje na společné
task projekce a pokračování, protože provenance projektového hledání v nich
sdílí existující úložiště s ostatními výstupy. Identita uživatele ani scope
se nepřebírají z klientské deklarace.

### Ověřené bezpečnostní hranice

| Situace | Doložené chování |
| --- | --- |
| Reader rodiče bez členství v dítěti | Čte pouze oprávněnou směrovanou cestu; nepřístupný nesouvisející projekt se neobjeví ve výsledcích, názvech, úryvcích ani počtech. |
| Odvolání účtu během extrakce | Závěrečná autorizace odmítne celý výsledek, nevrátí již sestavenou částečnou odpověď. |
| Odvolání vztahu | Starý pin nelze znovu otevřít; nový resolver po restartu nevrací staré shody. Alternativní cesta neopravňuje původní pin. |
| Explicitní reference | Zachovává připnuté původní bajty a zdrojovou revizi, ale odvolaný share ukončuje nové čtení. |
| Zpřísnění privacy zdroje | Historický pin používá přísnější aktuální privacy; web jej nepoužije ani nezveřejní jeho ID/počet. Lokální oprávněné čtení nese účinnou `local-only`. |
| Smazaný zdroj a chybějící index | Obnova z aktuálního validovaného HEAD nezavede smazaný obsah zpět; otevření starého výsledku selže. |
| Stará stránka výsledků | Kurzor obsahuje snapshot; změna HEAD není pokračování původní stránky. |
| Modelové pokračování | Zdrojové piny i původní manifestované vstupy se revalidují před i po dispatch; unknown child run se automaticky neopakuje. |
| Uložený lokální výsledek | HTTPS seznam neprozradí ani existenci jeho task ID; webový následný prompt neobsahuje jeho text. |

Odvolání nemůže vzít zpět data dříve oprávněně předaná člověku/modelu.
Dřívější úspěšná odpověď je vlastní odvozený výstup s původní privacy;
není oprávněním k novému načtení zdrojového pinu. Toto rozlišení odpovídá
[bezpečnosti projektových vztahů](project-relations-security.md).

### Persistentní hranice

Platí [ADR 0003](adr/0003-coordinated-operation.md),
[ADR 0022](adr/0022-relational-index.md) a hranice B/D výše.
Fulltext čte ověřené Git snapshoty a nemá vlastní persistentní obsahovou cache.
Relační SQLite index je lokálně obnovitelný a nesynchronizuje se; jeho HEAD
se kontroluje před čtením i po něm. Journal uchovává nedokončené nativní
operace a kvůli chybě či stale indexu se nemaže.

| Pád nebo nesoulad | Recovery |
| --- | --- |
| Uprostřed SQL rebuild/migrace | Rollback celé transakce zachová předchozí projekci; opakovaný rebuild vychází z validovaného HEAD. Existující test používá skutečný pád procesu mezi checkpointy. |
| Index potvrzený, journal dosud nedokončený | Původní Workspace recovery dokončí receipt/indexaci; hledání pending stav neobchází. |
| Pád v čistém hledání | Paměťový výsledek zaniká; další požadavek znovu ověří práva, graf a commit. Žádné read receipt neuděluje nový přístup. |
| Pád během modelového volání | Původní OllamaRuns zachová neurčitý účinek; bez automatického placeného retry. |
| Restart po dokončeném modelovém výsledku | Původní TaskOutcomes data se čtou až po aktuální kontrole uživatele, projektu a síťové privacy. |

E nemigruje ani nemaže uložené task výsledky. Crash boundaries stávajících
zápisů se nemění; opravena je autorizace jejich čtení. Neznámá budoucí verze
indexu se neinterpretuje jako prázdný úspěch a automaticky se nepřepisuje.

Důkazy: [bezpečnostní reprodukce a regrese](../tests/test_project_search_security.py),
[skutečné HTTPS čtení](../tests/test_project_search_security_web.py),
[existující indexové crash testy](../tests/test_index_projection.py) a
[modelové recovery testy D](../tests/test_project_search_tool.py).
Nejde o celkovou živou akceptaci F, fyzický výpadek napájení ani produkční
výkonovou certifikaci; nekooperující změny Git/FS mimo aplikační ownership
zůstávají limitem původního PoC.

Ověření E: společný cílený běh 23 testů prošel; po doplnění síťového
pre-dispatch/cancel guardu prošly znovu všechny tři testy task hranice.
Samostatně prošly dva testy explicitních pinů/stale kurzoru a dva testy
browserového modelového toku a zákazu přepnutí odvolané cesty. Prošly také
kontroly odkazů a `git diff --check`. Celá projektová sada se spustí až
v závěrečné bráně F; tímto review není F ani lidská akceptace uzavřená.
