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
