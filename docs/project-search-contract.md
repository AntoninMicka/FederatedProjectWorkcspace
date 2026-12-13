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
