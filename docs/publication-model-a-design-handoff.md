<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# PUB-A-00 — návrhové předání

Stav: **kontrakty připravené k review; etapa A není implementovaná**.
Předmětem tohoto diffu je [navržené ADR 0091](adr/0091-project-publication-model-a.md),
[konkrétní datový a provozní kontrakt](publication-model-a-contract.md)
a reuse evidence. Nejde o přijetí ADR nebo dokončení autoritativního úkolu.

## Zadání a izolace práce

Přímé zadání uživatele: „Architektonická náprava publikačního subsystému – etapa A“.
Uživatel dále schválil založení nového Workspace úkolu a výslovně zvolil
založení nového publikačního projektu Proof of Idea. Požadavek na model A je
omezením proti dřívějšímu širšímu doporučení oponentury; model B se nenavrhuje
k implementaci v této etapě.

Zdrojová větev `feature/publication-model-a-design` je v samostatném worktree
`.worktrees/publication-model-a` z develop `82db0cd`. Větev vyhledávání
`feature/project-search-01` na `6b34a79` ani servisní worktree s inventurou
a oponenturou nebyly upraveny. Zdrojový modul zůstává na `446d980`, 0.4.0,
bez změn manifestu, runtime nebo jeho povolení.

## Skutečně provedené projektové operace

V kanonickém Workspace projektu `c898b941-8eb0-4406-8dad-6e2b96c06d59`
bylo přes `Artifacts.save` uloženo celé původní zadání do artefaktu
`afd0ebc4-80ee-47fd-84e6-84cd095e1009`. Přes `PlanItems.create` vznikla etapa
`PUB-A`, její návrhová a navazující reviewovatelné dávky s úkoly, celkem
15 nových uzlů. Jejich rozsahy, závislosti a aktuální stavy jsou pouze v tomto
kanonickém projektu. Návrhový úkol má ID `PUB-A-00-01`.

Po založení měla čerstvá exportní projekce revizi
`19011b2daa5297eda4a48a81d03733805d65c240614be0c4fbbf5e6ce340c309`
a projektový HEAD `5e811bfedb1c3a990bd92aca39fcdc99ef9a4db0`.
Jde o konkrétní vzorek po založení, nikoli tvrzení, že po dalších změnách
zůstává export aktuální. Nové tasky zůstaly neakceptované a nedokončené.

Přes standardní `ProjectCreation.create` byl založen nový prázdný projekt:

- název: Proof of Idea;
- project ID: `0de0a6a4-7d61-4a1e-b192-a61618cc7d32`;
- root: `~/Projekty/proof-of-idea`;
- počáteční commit: `936a42a93a33b412a78d0eb87b7e092ad43f3f38`;
- creation operation: `63d26ee3-8336-46e4-8c3f-1ff7feb79847`.

Založení není migrace obsahu nebo cutover. Výchozí domény, jejich node-local
konfigurace, povolení modulu a provider binding byly ponechány beze změny.
Neproběhl Cloudflare deploy ani změna DNS/Custom Domains.

## Ověření a recovery

Read-only inventura před změnou ověřila správné project/repository mapování,
shodu původního exportního commitu s živým projektovým HEAD a `stale=false`.
Nativní operace pak použily očekávaný HEAD, Workspace journal a CAS; zdrojový
Git nebyl přímým editorem projektových dat.

Celá posloupnost založení zadání, plánovacích uzlů i projektu byla zopakována
se stejnými uloženými requests a operation IDs. Exportní revize a HEAD plánu
i creation receipt zůstaly stejné: replay nevytvořil další commity či projekt.
Před prvním založením prázdného projektu byl odmítnut request s ručně zvoleným
project ID, které API dovoluje jen seeded snapshotu; k zápisu tehdy nedošlo.
Opravený běh nechal identitu bezpečně vytvořit standardním lifecycle.

Bylo porovnáno všech 867 předchozích plánovacích uzlů podle ID, názvu, rodiče,
typu, závislostí, popisu a checked stavu: zachovány. Všech 15 nových uzlů bylo
ověřeno jako nepřijaté/nedokončené. Oba dotčené projektové Gity jsou čisté,
snapshoty validní a jejich nativní journaly mají nula unfinished operations.
Prázdný Proof of Idea projekt zatím neobsahuje artefakty; není dokladem parity.

Byly zkontrolovány cíle lokálních odkazů, konzistence s implementací a diff
včetně nových dokumentů, `git diff --check`. Celá testovací sada nebyla pro
čistě návrhové dokumenty znovu spuštěna. Nebyly testovány dosud neimplementované
nové API/schema, P1 oprava, migrační nástroj ani runtime cutover.

## Další hranice

Návrh veřejného source-selection a release-approval nepřijímá hotový nový
autorizační mechanismus jen tím, že uvádí jeho pole. Jejich native writer,
ochrana generic editor/importu, anti-rollback a negativní testy jsou povinné
implementační podmínky. Prověřená funkčnost starého CMS je nenahrazuje.

Přijetí návrhu a review návrhové dávky se eviduje odděleně od doručení zdrojů.
Následně uživatel dne 25. 12. 2026 výslovně povolil pokračovat celou etapou A
v jediné feature větvi bez průběžných merge. Původní návrhový stav výše je
historický; aktuální implementační kontrakt je v propojeném dokumentu.
Modul 0.5.0 se vyvíjí v izolovaném checkoutu; produkční enable nebyl změněn.
K přepnutí produkční autority a ke skutečnému deploymentu je nadále nutné
samostatné potvrzení uživatele.
