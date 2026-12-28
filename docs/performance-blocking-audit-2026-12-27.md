<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# Audit blokování, odezvy a spolupráce uzlů — 27. 12. 2026

Kopie nálezů uložených jako dávky AUDIT-B8 až AUDIT-B13 pod milníkem AUDIT-M1
v kanonickém projektu Workspace `c898b941-8eb0-4406-8dad-6e2b96c06d59`.
**Aktuální stav a rozsah úkolů určuje Workspace.** Tento soubor zachycuje audit
k uvedenému datu a není druhým plánem.

Auditovaný zdroj: `feature/publication-architecture-consolidation`, HEAD `3fac908`.
Audit nezměnil implementaci ani data projektů.

## Závěr

Hlavní příčinou není počet zámků, ale opakovaná práce pod nimi. Program stále
dokola ověřuje neměnné Git commity, drží u toho zámky a ostatní požadavky po
100 ms odmítá. Předchozí nápravy rozdělovaly zámky, ale cenu práce pod nimi nesnížily.

Samostatná závada: RSS příjem projektu `pokus` od 14. 11. 2026 tiše stojí, i když
se zobrazuje jako zapnutý (AUDIT-B8-T7).

## Jak se měřilo

- Běžící desktop se pozoroval jen přes `/proc` a dvanácti požadavky GET na
  neexistující adresu.
- Cena operací se měřila na dočasných kopiích projektů `proof-of-idea`
  (2528 souborů, 214 MB) a `pokus` (160 souborů, 2,2 MB). Kopie jsou smazané.
- Kolize linek se ověřily skutečnou vstupní vrstvou HTTP s uměle zdrženou obsluhou.
- Chování opakovaných pokusů federace se ověřilo izolovaným testem s náhradní chybou.
- Vlákna patří k publikaci, monitoringu a IDE podle jména, periody a sledu volání
  Gitu. Profiler se k běžícímu procesu nepřipojoval.

| Měření | Hodnota |
|---|---|
| CPU desktopu během publikační práce | asi 85 % jádra |
| Paměť desktopu | až 3,2 GB |
| CPU v klidnější chvíli | zhruba 45 % jádra |
| Podprocesy | 2914 za 60 s |
| Plné načtení publikačního stavu `proof-of-idea` | asi 5,8 s (součet částí) |
| Otevření projektu `proof-of-idea` bez cache / z cache | 2,96 s / 0,04 s |
| `validate_git` projektu `pokus` | 1,36 s, 121 volání Gitu |
| Odpověď živého serveru na neexistující adresu | 1 až 15 ms |

Rozklad publikačního načtení:

| Část | Čas | Volání Gitu |
|---|---:|---:|
| Načtení souborů | 0,69 s | 2 |
| `validate_snapshot` | 1,89 s | 0 |
| `publication_schema.records` | 1,77 s | 0 |
| `_known` | 0,92 s | 275 |
| `_trusted` | 0,51 s | 294 |

Kolize linek (držená operace, souběžný požadavek jiného projektu):

| Držená operace | 503 | 200 |
|---|---|---|
| `project-publication/status` | sdílení, vztahy, `publish/status`, `publish/cancel` | otevření projektu, diagnostika |
| `administration` | založení projektu, vyhledávání, autonomie, koš | `chat/status` |
| `monitoring/save` | `monitoring/view`, `monitoring/blocks` | — |
| `ide-bridge/connections` | `ide-bridge/status` po 2 s | `ide-queue/publish` po 0,8 s |
| čtyři dlouhé operace | otevření projektu, telemetrie, `content-state`, `content-sync` | diagnostika |

## Nálezy a úkoly

Pořadí odpovídá doporučenému postupu.


### AUDIT-B8 — Levné opakované čtení neměnných commitů

- **Závisí na:** AUDIT-B7
- **Priorita:** P0; začít touto dávkou, přináší největší úlevu bez změny formátu dat.
- **Problém:** Program stále dokola načítá a ověřuje stejné neměnné commity, často pod zámkem. Dosavadní nápravy zámky dělily, ale cenu práce pod nimi nesnížily.
- **Naměřeno:** Desktop během publikační práce asi 85 % jádra, paměť až 3,2 GB a asi 50 podprocesů za sekundu (2914 za 60 s). V klidnější chvíli zhruba 45 % jádra.
- **Rozsah:** Společná cache ověřených commitů, publikační snapshot, monitoring naprázdno, dotaz IDE a výkonnostní regrese. Jedna feature větev z aktuálního `develop`, jeden PR.

#### AUDIT-B8-T1 — Společná paměťová cache ověřených commitů

- **Problém:** Každý spotřebitel znovu volá `Git.snapshot`, `validate_snapshot` a `reporting_schema.validate_git`, i když se HEAD nezměnil.
- **Důkaz:** Projekt `proof-of-idea` (2528 souborů, 214 MB) stojí 0,69 s načtení a 1,89 s validace. Otevření z existující cache pohledu trvá 0,04 s proti 2,96 s bez ní.
- **Náprava:** Omezená cache klíčovaná repozitářem, commitem a verzí validátorů. Souběžné dotazy na stejný commit čekají na jediný výpočet.
- **Meze:** Ukládat odvozené entity a záznamy, ne trvale všechny bajty souborů; pevný strop paměti. Neukládat neúspěch ani výsledek autorizace.
- **Zachovat:** Oprávnění, privacy, HEAD, větev a pending operace ověřovat živě před použitím i po něm. Cache není autorita a po restartu se staví znovu z Gitu.
- **Reuse:** Vzor `_project_view_get` a `_project_view_put` a `snapshot_checkpoint` v `spikes/workspace.py`.
- **Akceptace:** Druhé čtení téhož commitu nespustí plnou validaci; změna HEAD nikdy nevrátí starý stav jako aktuální; dva souběžní čtenáři způsobí jeden výpočet.

#### AUDIT-B8-T2 — Zlevnit publikační snapshot a neopakovat ho v jedné fázi

- **Závisí na:** AUDIT-B8-T1
- **Problém:** `ProjectPublications._snapshot` drží sdílený zámek journalu přes načtení celého stromu, validaci i kontrolu historie, takže po tu dobu blokuje zápisy.
- **Důkaz:** Součet částí je asi 5,8 s, z toho načtení 0,69 s, validace 1,89 s, záznamy 1,77 s, `_known` 0,92 s s 275 voláními `merge-base` a `_trusted` 0,51 s s 294 voláními Gitu.
- **Důkaz opakování:** Sonda druhého auditu napočítala 7 plných snapshotů při přípravě a 28 při potvrzení. `_result` navíc volá `validate_snapshot` dvakrát nad stejnými soubory.
- **Důkaz duplicity:** `publication_schema.records` znovu počítá otisky, které už spočítala validace; `build_manifest` stojí v každém průchodu asi 1,35 s v profilu.
- **Náprava Git volání:** Předky ověřit jedním `rev-list` (0,92 s na 0,005 s) a důkazy jedním `cat-file --batch` (0,54 s na 0,04 s, shodný výsledek u všech 147 záznamů).
- **Náprava rozsahu:** Pod zámkem připnout HEAD a důkazy z journalu, těžkou práci dělat mimo něj a na konci zopakovat kontrolu oprávnění, HEAD a pending. Jeden ověřený kontext na fázi a commit.
- **Zachovat:** Přesné bajty, attested path, vazbu operace na commit a odmítnutí při chybějící historii. Po vlastním zápisu nebo změně oprávnění, bindingu či rendereru načíst kontext znovu.
- **Zdroje:** `spikes/project_publication.py` (`_known`, `_trusted`, `_snapshot`, `_result`, `_inputs`), `spikes/publication_workflow.py`, `spikes/publication_bulk.py`.
- **Akceptace:** Zápis do projektu projde během publikačního čtení; počet volání Gitu neroste s počtem záznamů; negativní testy důvěry a historie dál procházejí.

#### AUDIT-B8-T3 — Monitoring nesmí v klidu znovu ověřovat historii

- **Závisí na:** AUDIT-B8-T1
- **Problém:** Vlákna `workspace-monitoring` a `workspace-rss-intake` se probouzejí každých 10 s a `_tick` volá `blocks.read`, tedy úplné ověření historie, i když se nic nezměnilo.
- **Důkaz:** Každé vlákno trvale bere asi 10 % jádra. U projektu `pokus` stojí jedno `validate_git` 1,36 s a 121 volání Gitu.
- **Příčina:** Zpracovací vazby nemají `consent`, takže podmínka v `_tick` jejich termín vůbec nekontroluje. Příjmové vlákno zatěžuje RSS vazba trvale po termínu, viz AUDIT-B8-T7.
- **Náprava:** Nejdřív levně z uložených vazeb a HEAD zjistit, zda nastal termín nebo změna. Další termín zpracování si pamatovat a definice číst z cache podle commitu.
- **Zachovat:** Před síťovým účinkem znovu ověřit aktuální definici, souhlas a oprávnění k zápisu. Leases, neznámý výsledek a místní aktivace se nemění.
- **Zdroje:** `spikes/composable_monitoring.py` (`tick`, `_tick`), `spikes/monitoring.py` (`tick_blocks`, `start`), `spikes/reporting.py` (`read_snapshot`).
- **Akceptace:** Beze změny a bez termínu tick nespustí žádnou validaci historie; změna definice nebo příchod termínu se projeví nejpozději při dalším ticku.

#### AUDIT-B8-T4 — Pravidelný dotaz IDE nesmí ověřovat všechny projekty

- **Závisí na:** AUDIT-B8-T1
- **Problém:** Rozšíření se ptá každých 10 s a `eligible_projects` pokaždé ověří všechny registrované projekty. Most používá `Projects(network=True)`, takže validuje už `catalog` a podruhé `committed_snapshot`.
- **Důkaz:** Opakující se požadavky procházejí Git většiny z 13 projektů a stojí asi 2,4 s CPU každý. Přiřazení k IDE plyne ze shody periody a sledu volání s kódem.
- **Náprava:** Odstranit dvojí validaci, použít cache podle commitu a při nezměněných HEAD, oprávněních a mapování vracet odpověď „beze změny“.
- **Zachovat:** Role, členství, pravidlo local-only a odvolání připojení kontrolovat při každém dotazu.
- **Kompatibilita:** Starší rozšíření musí dál dostat plnou odpověď; změnu protokolu verzovat podle kontraktu z AUDIT-B3.
- **Zdroje:** `spikes/ide_bridge.py` (`eligible_projects`, `connection_exchange`), `spikes/projects.py` (`catalog`), `extensions/workspace-bridge/extension.js`.
- **Akceptace:** Klidový dotaz nespustí plnou validaci žádného projektu; odebrání role se projeví při nejbližším dotazu.

#### AUDIT-B8-T5 — Výkonnostní regrese na velkém projektu

- **Závisí na:** AUDIT-B8-T2, AUDIT-B8-T3, AUDIT-B8-T4
- **Problém:** 81 cílených testů souběhu prošlo (2 přeskočené), ale neměří cenu operací na velkém projektu, takže nálezy této dávky nezachytí.
- **Výstup:** Generovaný anonymní projekt s asi 2500 soubory, 200 MB, 300 publikačními záznamy a delší historií. Měřit čas, CPU, paměť, počet volání Gitu a počet snapshotů.
- **Navržené cíle:** Klid pod 3 % jádra a opakované čtení pod 100 ms. Cíle potvrdit při review podle skutečného baseline.
- **Meze:** V CI hlídat hlavně počty volání a validací, protože čas závisí na stroji. Časy evidovat jako měření.
- **Akceptace:** Test selže při návratu opakované validace nebo volání Gitu na každý záznam. Součástí předání je srovnání před a po na stejných datech.

#### AUDIT-B8-T6 — Publikační obrazovka nesmí násobit drahá čtení

- **Závisí na:** AUDIT-B8-T2
- **Problém:** Jedno otevření nebo kliknutí spustí několik samostatných drahých čtení téhož stavu.
- **Důkaz:** `bulkLoad` volá `publish/pending` a hned potom `bulk/list`, které stejný údaj vrací také. Seznam domén staví přes `_scope` úplné vstupy pro vykreslení.
- **Důkaz limitu:** `publicationRequest` má 120 s na jedno volání, ne na celou akci. Postup o několika voláních proto nemá společný termín.
- **Náprava:** Levný společný přehled s jednou revizí, bez duplicitních čtení. Jeden časový rozpočet na celou akci a viditelná fáze.
- **Zachovat:** Kontrolu projektu, celku a vybrané domény po každé odpovědi; úplné vstupy načítat před vykreslením a účinkem.
- **Zdroje:** `spikes/publication_bulk_ui.py`, `spikes/publication_workspace_ui.py`, `spikes/project_publication_ui.py`, `spikes/publication_bulk.py` (`_scope`, `list`).
- **Akceptace:** Seznam domén nepřipravuje vstupy pro vykreslení; jeden údaj se při otevření čte jednou; vyčerpaný rozpočet akce ukáže, co proběhlo a co ne.

#### AUDIT-B8-T7 — Zastavený RSS příjem nesmí vypadat jako zapnutý

- **Závisí na:** AUDIT-B8-T3
- **Priorita:** P1; sběr dat tiše stojí. Řeší se spolu s AUDIT-B8-T3, protože jde o stejný kód.
- **Problém:** Po jednom příjmu s neznámým výsledkem se zdroj už nikdy sám nezkontroluje. Vazba přitom zůstává zapnutá a bez chyby.
- **Důkaz:** V projektu `pokus` je poslední úspěšný příjem ze 14. 11. 2026. Běh spuštěný týž den ve 20:55 zůstal `unknown` a do 27. 12. 2026 žádný další příjem neproběhl.
- **Příčina:** `_tick` při nalezeném `unknown` běhu pokračuje dalším zdrojem, ale neposune `next_due` ani nezapíše chybu. Vazba je trvale po termínu, a tak se každých 10 s znovu ověřuje celá historie.
- **Uživatel:** Uvolnění existuje jen jako tlačítko „Uzavřít neznámý příjem a povolit další kontrolu“ u konkrétního běhu. Zdroj dál ukazuje zapnutý sběr.
- **Náprava:** U zdroje zobrazit pozastavení, důvod, čas a přímou akci. Pozastavenou vazbu nevyhodnocovat jako běh po termínu.
- **K rozhodnutí:** Zda čtení RSS po určité době samo povolit znovu. GET nemá placený účinek, ale dnešní pravidlo ADR 0076 vyžaduje výslovné uvolnění.
- **Zachovat:** Původní běh zůstává neznámý; placené zdroje a modelové běhy se nikdy samy neopakují.
- **Zdroje:** `spikes/composable_monitoring.py` (`_tick`, `release_unknown`), `spikes/monitoring_blocks_ui.py`.
- **Akceptace:** Pád během příjmu vede k viditelnému pozastavení u zdroje; pozastavená vazba nespouští ověřování historie; po uvolnění proběhne právě jeden další příjem.

### AUDIT-B11 — Federace bez nekonečného opakování trvalých chyb

- **Závisí na:** AUDIT-B8
- **Priorita:** P1; malá dávka, provést před AUDIT-B9.
- **Problém:** Trvalé chyby se automaticky zkoušejí znovu bez odstupu a uživatel nedostane jasný další krok.
- **Stav:** 11 z 13 projektů bylo při auditu synchronizovaných, `proof-of-idea` měl chybu velikosti a `db791604` odmítnutí protistranou.

#### AUDIT-B11-T1 — Odstup a zastavení pro všechny druhy chyb synchronizace

- **Problém:** `run_automatic` volá `automatic_retry.failed` jen při zaneprázdnění a timeoutu. Obecná větev výjimek žádný odstup nenastaví.
- **Důkaz:** V izolovaném testu se odmítnutí, chyba velikosti i odmítnuté spojení odeslaly v 5 z 5 kol. Zaneprázdnění se odeslalo jednou a dostalo odstup 60 s.
- **Omezení důkazu:** Na živém uzlu se opakování v minutových oknech měření neobjevilo; jde o doložené chování kódu.
- **Cena:** Příliš velký projekt před odmítnutím nejdřív přenese objekty a sestaví celý bundle; samotné sestavení trvalo 4,3 s a 121 MiB.
- **Náprava:** Přechodné chyby odkládat s rostoucím odstupem. Trvalé chyby zastavit do změny HEAD, politiky, limitu nebo do ručního pokusu.
- **UI:** Ukázat důvod, čas dalšího pokusu a možnost zkusit znovu.
- **Zachovat:** Uloženou odchozí operaci a její ID; odstup je jen v paměti a není autoritou obnovy.
- **Zdroje:** `spikes/federation_sync.py` (`run_automatic`), `spikes/sync_retry.py`.
- **Akceptace:** Každá třída chyby má test odstupu nebo zastavení; změna projektu zastavení uvolní; chyba jednoho projektu nebrzdí ostatní.

#### AUDIT-B11-T2 — Zjistit a vyřešit odmítnutí projektu db791604

- **Stav:** Lokálně je uloženo „Peer rejected content sync“ a jedna čekající odchozí operace s 12 562 bajty.
- **Neznámé:** Důvod je jen na Omnii, kterou audit neprověřoval. Příčinu zatím nelze tvrdit.
- **Postup:** Číst diagnostiku protistrany, porovnat verze, členství, politiku sdílení a registraci projektu. Zásah na vzdáleném uzlu vyžaduje samostatný souhlas.
- **Náprava:** Podle zjištění opravit příčinu a doplnit typovaný důvod odmítnutí, který neprozradí neveřejné údaje.
- **Zachovat:** Čekající operaci nemazat bez rozhodnutí uživatele.
- **Akceptace:** Příčina je doložená; projekt se synchronizuje, nebo má uživatel srozumitelný trvalý stav.

### AUDIT-B9 — HTTP vlastnictví, fronta a dosažitelné zrušení

- **Závisí na:** AUDIT-B8, AUDIT-B11
- **Priorita:** P1.
- **Problém:** Nesouvisející operace sdílejí jednu linku, po 100 ms se odmítají a zrušení čeká na práci, kterou má zastavit.
- **Rozsah:** Rozdělení linek, krátké publikační zámky a omezená fronta. Změna vyžaduje doplnit ADR 0050; zápisy zůstávají serializované podle ADR 0003.

#### AUDIT-B9-T1 — Rozdělit linky application a provider podle skutečného vlastníka

- **Problém:** Linka `application` má 67 cest, z toho 45 publikačních, a `provider` 112 cest. Linky nerozlišují projekt.
- **Důkaz application:** Při držené publikaci projektu A vrátily pro projekt B 503 sdílení, vztahy, stav publikace i `publish/cancel`. Otevření projektu a diagnostika vrátily 200.
- **Důkaz provider:** Při držené správě uzlu vrátily 503 založení projektu, stav vyhledávání, stav autonomie a koš. Při `monitoring/save` vrátily 503 `monitoring/view` a `monitoring/blocks`.
- **Důkaz příjmu těla:** `_admitted_POST` bere u cest `application` linku ještě před autentizací a načtením těla. Neúplné tělo tak podle sondy druhého auditu zablokuje celou doménu.
- **Náprava:** U každé cesty doložit chráněný stav. Zápisy vlastnit podle projektu, u operací nad dvěma projekty brát vlastníky v pevném pořadí. Čtení, stav a rušení mít zvlášť.
- **Pořadí:** Linku získat až po autentizaci a načtení celého těla, se zachováním limitů spojení a původního časového rozpočtu.
- **Klient:** Stejné rozdělení musí použít i fronta v prohlížeči, jinak bude požadavky dál řadit za sebe.
- **Zdroje:** `spikes/http_admission_policy.py`, `spikes/local_api.py`, `spikes/request_ownership.py`, `spikes/http_ui_admission.py`.
- **Akceptace:** Publikace projektu A neblokuje čtení ani zápis projektu B; žádná cesta nezůstane bez zařazení; souběžné zápisy téhož projektu se stále serializují.

#### AUDIT-B9-T2 — Publikační stav a zrušení nesmí čekat na síť a vykreslování

- **Závisí na:** AUDIT-B9-T1
- **Problém:** `prepare`, `confirm`, `status` i `cancel` berou tentýž výhradní souborový zámek migrace. Samotná oddělená linka pro zrušení proto nestačí.
- **Důkaz:** Zámek se drží přes validaci, vykreslení a volání Cloudflare s limitem 30 s na spojení. Také dotaz na stav dělá síťové volání pod zámkem.
- **Náprava:** Zámek držet jen při zápisu záměru, claimu a výsledku. Síť a vykreslení dělat mimo něj a před účinkem znovu ověřit HEAD, binding, oprávnění a původní operation ID.
- **Zrušení:** Uložit trvalý požadavek na zrušení, který běžící operace kontroluje na bezpečných hranicích.
- **Stav:** Vrátit poslední doloženou fázi s časem; čerstvé ověření u poskytovatele je samostatná akce.
- **Crash boundaries:** Před odesláním lze zrušit. Po odeslání bez odpovědi zůstává výsledek neznámý, jen se pozoruje původní operace a nic se neopakuje automaticky.
- **Zdroje:** `spikes/publication_workflow.py`, `spikes/publication_migration.py` (`_lock`), `spikes/publication_cloudflare.py` (`_writer`), `spikes/publication_cms.py`.
- **Akceptace:** Zrušení odpoví do 200 ms i při pozastaveném poskytovateli; dvě potvrzení téže operace způsobí jediný účinek; testy pádu v každé trvalé fázi.

#### AUDIT-B9-T3 — Omezená serverová fronta místo odmítnutí po 100 ms

- **Závisí na:** AUDIT-B9-T1
- **Problém:** Souběžný požadavek se po 100 ms odmítne, i když běžná operace trvá déle. Chyba je proto systematická, ne výjimečná.
- **Důkaz:** Kolizní požadavky v testu vracely 503 po 101 až 102 ms. Linka IDE s jedním čekajícím odmítla po 2 s.
- **Nekonzistence:** Commit `3fac908` prodloužil čekání v prohlížeči na 120 s jen publikaci. Sdílení a vztahy ve stejné frontě to vzdají po 5 s.
- **Náprava:** Omezená fronta podle vlastníka, která při čekání neobsazuje pracovní vlákno. Klient dostane pozici nebo důvod čekání a jeden celkový termín.
- **Zachovat:** Pořadí zápisů, pevný strop fronty a rozlišení mezi nespuštěným požadavkem a neznámým výsledkem. Neopakovat automaticky po odeslání.
- **Zdroje:** `spikes/local_api.py` (`_in_request_lane`), `spikes/request_ownership.py`, `spikes/http_ui_admission.py`, `extensions/workspace-bridge/bridge.js`.
- **Akceptace:** Dvě běžné souběžné operace skončí obě úspěšně; přeplnění vrátí jasné odmítnutí před spuštěním; čekající požadavky nevyčerpají pracovní vlákna.

#### AUDIT-B9-T4 — Diagnostika musí ukazovat skutečnou fázi požadavku

- **Závisí na:** AUDIT-B9-T1
- **Problém:** Dlouho běžící práce se v diagnostice hlásí jako čtení těla požadavku, takže nelze poznat, kdo koho blokuje.
- **Příčina:** `_in_request_lane` nastaví `processing`, ale `_do_POST` potom zapíše `request-body` a `reading`. U cest linky `application` se stav před spuštěním operace nevrátí.
- **Důkaz:** Chování je vidět v kódu a potvrdily ho testy kolizí v obou auditech.
- **Náprava:** Po načtení těla nastavit skutečnou fázi. Uvádět vlastníka, dobu čekání, dobu držení a operation ID, pokud existuje.
- **Zachovat:** Do diagnostiky nepatří těla požadavků, přihlašovací údaje, neznámé adresy ani neveřejné texty.
- **Zdroje:** `spikes/local_api.py` (`_in_request_lane`, `_do_POST`, `_dispatch_request`).
- **Akceptace:** Test drží operaci každé linky a ověří správnou fázi i vlastníka; čekající požadavek ukáže, na co čeká.

### AUDIT-B10 — Dlouhé operace mimo HTTP vlákna

- **Závisí na:** AUDIT-B9
- **Priorita:** P1, samostatná dávka s popsanou obnovou po pádu.
- **Problém:** Server má 4 běžná pracovní vlákna a jedno rezervované. Čtyři dlouhé operace proto odstaví skoro celé API.
- **Důkaz:** Při držené publikaci, chatu, monitoringu a publikaci Julia vrátily 503 otevření projektu, telemetrie, `content-state` i `content-sync`. Fungovala jen diagnostika.
- **Rozsah:** Spuštění vrátí operation ID a výsledek se čte zvlášť. Použít existující záměry a journaly, nezavádět druhý trvalý systém úloh; pouhé přidání vláken problém neřeší.

#### AUDIT-B10-T1 — Publikaci spouštět na pozadí nad existujícím záměrem

- **Náprava:** Příprava, potvrzení a hromadná kontrola uloží záměr a hned vrátí operation ID. Omezený worker pokračuje podle uložené fáze.
- **Reuse:** Záměr v `publication-workflows`, journal sestavení a journal nasazení zůstávají autoritou.
- **Crash boundaries:** Pro každou fázi popsat stav před zápisem záměru, po sestavení, po projektovém commitu, před odesláním a po odeslání bez odpovědi.
- **Zachovat:** Potvrzení uživatele platí pro přesný plán. Obnova po restartu nesmí sama udělit souhlas ani zopakovat neznámý vnější účinek.
- **Akceptace:** Zavření okna ani ztracená odpověď nezaloží druhé sestavení; po restartu je původní operace dohledatelná a má pravdivý stav.

#### AUDIT-B10-T2 — Modely a monitoring oddělit od HTTP kapacity

- **Závisí na:** AUDIT-B10-T1
- **Problém:** Chat, externí modely, směrování úloh a ruční běhy monitoringu drží pracovní vlákno po celou dobu výpočtu.
- **Náprava:** Omezená kapacita běhů mimo HTTP vlákna; stream je jen pozorování běhu a jeho odpojení běh neukončí ani neopakuje.
- **Reuse:** Existující run journaly, leases a `run-control`.
- **Zachovat:** Context Manifest, kontroly privacy a oprávnění před voláním, stejné run ID a neznámý výsledek po odeslání.
- **Akceptace:** Při vyčerpané kapacitě běhů dál fungují projekty, telemetrie a zrušení; počet vláken a procesů zůstává omezený.

#### AUDIT-B10-T3 — Vyhradit kapacitu pro federaci

- **Závisí na:** AUDIT-B10-T1
- **Problém:** Příchozí `content-state` a `content-sync` soutěží s místním UI o stejná vlákna. Vytížený uzel tak pro ostatní vypadá jako nedostupný.
- **Náprava:** Malá samostatná a omezená kapacita pro ověřené uzly, aby se místní UI a federace navzájem nevytlačily.
- **Zachovat:** Podpisy, ochranu proti opakování, limity velikosti a serializovaný příjem.
- **Akceptace:** Při čtyřech dlouhých místních operacích uzel odpoví na dotaz na stav; záplava ze sítě nezablokuje místní UI.

#### AUDIT-B10-T4 — Dohledat přípravu publikace po ztracené odpovědi

- **Závisí na:** AUDIT-B10-T1
- **Problém:** Když se ztratí odpověď na `publish/prepare`, uživatel připravenou operaci nenajde a další kliknutí může spustit nové sestavení.
- **Příčina:** `pending` vrací jen potvrzené operace. Prohlížeč si vytvoří operation ID, ale `publishAttempt` uloží až po návratu přípravy.
- **Omezení důkazu:** Doloženo z kódu a sondou druhého auditu; skutečná ztráta odpovědi u uživatele zaznamenaná není.
- **Náprava:** Uložit identitu před odesláním. Server nabídne i nepotvrzenou přípravu a odliší přípravu, čekání na potvrzení, odesílání, neznámý a konečný výsledek.
- **Reuse:** `prepare` se stejným operation ID a požadavkem už dnes vrátí uložený náhled nebo naváže na uložený záměr.
- **Zachovat:** Nalezení přípravy není souhlas se zveřejněním. Změněný HEAD, binding nebo oprávnění vyžaduje novou přípravu.
- **Zdroje:** `spikes/publication_workflow.py` (`pending`, `prepare`), `spikes/publication_workspace_ui.py`, `spikes/publication_bulk_ui.py`.
- **Akceptace:** Po zahozené odpovědi a novém načtení UI najde původní přípravu; opakování nezaloží druhé sestavení; přípravu lze bezpečně opustit.

### AUDIT-B12 — Synchronizace projektů větších než 64 MiB

- **Závisí na:** AUDIT-B11
- **Priorita:** P1, samostatná dávka s popsanou obnovou po pádu.
- **Problém:** Projekt `proof-of-idea` se nesynchronizuje; uložená chyba je „Content sync bundle exceeds 64 MiB“ a první přenos se nikdy nemůže povést.
- **Důkaz:** Bundle celé větve `main` má 120,8 MiB proti limitu `MAX_BUNDLE` 64 MiB. `_build_bundle` sestavuje vždy celou historii, ne jen rozdíl proti známému stavu protistrany.

#### AUDIT-B12-T1 — Navrhnout přenos po částech a rozdílový bundle

- **Výstup:** Návrh protokolu a ADR; rozhodnout mezi přenosem po částech, rozdílovým bundle a jejich kombinací.
- **Rozdíl:** Pokud má protistrana potvrzený commit, posílat jen chybějící objekty. První přenos rozdělit na části s vlastním otiskem.
- **Odmítnuto:** Pouhé zvýšení limitu, protože problém jen odloží a zvětší data držená v paměti.
- **Zachovat:** Podpisy, ověření celé výsledné historie, privacy, politiku větví a sémantickou validaci před zveřejněním.
- **Crash boundaries:** Popsat přerušení mezi částmi, po poslední části před ověřením, po ověření před zápisem a ztracenou závěrečnou odpověď.
- **Kompatibilita:** Starší uzel dostane viditelnou informaci o nepodporované verzi podle AUDIT-B3.
- **Zdroje:** `spikes/federation_sync.py` (`_build_bundle`, `_prepare`), `spikes/git_transfer.py`, ADR 0042 a ADR 0081.

#### AUDIT-B12-T2 — Implementovat navazující přenos velkých projektů

- **Závisí na:** AUDIT-B12-T1
- **Výstup:** Přenos s trvalou evidencí přijatých částí, navázáním po výpadku a úklidem opuštěných částí.
- **Meze:** Omezená paměť, disk i doba; část přesahující limit se odmítne před zápisem.
- **Zrušení:** Zastaví před další částí a neponechá částečný projekt jako platný.
- **Akceptace:** Projekt s bundle nad 120 MiB se synchronizuje mezi dvěma izolovanými uzly; výpadek v každé fázi naváže bez duplicit; poškozená část se odmítne.
- **Závěrečné ověření:** Skutečný přenos `proof-of-idea` na Omnii až po samostatném souhlasu uživatele.

### AUDIT-B13 — Údržba úložišť a drobné opakované náklady

- **Závisí na:** AUDIT-B8
- **Priorita:** P2.
- **Rozsah:** Režim SQLite, uchovávání publikačních vydání a opakované kontroly umístění úložišť.

#### AUDIT-B13-T1 — Vyhodnotit WAL pro místní SQLite úložiště

- **Problém:** Žádný modul nenastavuje `journal_mode`, takže platí výchozí režim, ve kterém se zápis a čtení navzájem blokují.
- **Omezení důkazu:** Vliv na odezvu nebyl samostatně změřen.
- **Náprava:** Zapnout WAL jen u úložišť s doloženým souběhem čtení a zápisu, s řízenou migrací a omezením velikosti WAL souboru.
- **Rizika:** Čtení v režimu `mode=ro`, zálohy kopií souboru, kontroly povolených souborů ve stavovém adresáři a úložiště mimo místní disk.
- **Zachovat:** Trvanlivost journalu projektu podle ADR 0003 včetně `synchronous=FULL`.
- **Akceptace:** Měření před a po; testy pádu, zálohy a čtení bez zápisu; úložiště bez přínosu zůstane beze změny s uvedeným důvodem.

#### AUDIT-B13-T2 — Pravidlo uchovávání publikačních vydání

- **Problém:** Stav chatu zabírá 3,0 GB, z toho `publication-releases` 2,6 GB v 77 položkách a `publication-graph-previews` 298 MB. Úklid jsem v kódu nenašel.
- **Náprava:** Náhled úklidu s velikostí a důvodem, potom potvrzené odstranění. Zvážit společné ukládání stejných souborů mezi vydáními.
- **Nikdy nemazat:** Aktivní vydání, vydání pro návrat, základ rozpracované publikace a vydání potřebné k ověření nebo účtence.
- **Crash boundaries:** Přerušený úklid nesmí nechat částečné vydání vydávané za platné.
- **Akceptace:** Test ochrany každé uvedené skupiny; bez potvrzení uživatele se nic nesmaže.

#### AUDIT-B13-T3 — Neověřovat umístění úložišť přes Git při každém přístupu

- **Problém:** Fronta úkolů, IDE most a pracovní kontext spouštějí `git rev-parse --show-toplevel` při každém otevření úložiště.
- **Důkaz:** Jednotlivé HTTP požadavky takto spustily v pozorovaném okně 6 až 17 podprocesů.
- **Náprava:** Ověřit jednou za běh pro konkrétní adresář a jeho identitu; při změně adresáře ověřit znovu.
- **Zachovat:** Kontrolu vlastníka, práv a symbolických odkazů při každém přístupu a odmítnutí úložiště uvnitř repozitáře.
- **Zdroje:** `spikes/task_queue.py` (`_lock`), `spikes/ide_bridge.py` (`database`), `spikes/task_work.py` (`_db`).
- **Akceptace:** Opakovaný přístup nespustí Git; nahrazený adresář se ověří znovu.

## Výsledek dávky AUDIT-B8

Měřeno na stejných kopiích projektů, druhé čtení téhož commitu:

| Operace | Před | Po |
|---|---|---|
| Publikační stav `proof-of-idea` | 5,68 s, 591 volání Gitu | 0,07 s, 11 volání |
| Dotaz IDE na dva projekty | 2,62 s, 27 volání | 0,01 s, 7 volání |
| Definice monitoringu `pokus` | 1,42 s, 134 volání | 0,01 s, 4 volání |

Generovaný anonymní projekt (přes 2400 souborů, 200 MB): opakovaný cyklus
monitoringu a dotazu IDE trvá 17 ms, což je asi 0,15 % jádra při periodě 10 s.

Publikační záznamy (365) i důvěryhodné doklady (149) vyšly shodně. První čtení
nového commitu velkého projektu dál trvá asi 2,7 s. Živý desktop s novou verzí
se zatím neměřil. Návrh popisuje [ADR 0092](adr/0092-derived-results-of-immutable-commits.md).

## Výsledek dávky AUDIT-B11

- **T1:** Přechodné chyby se odkládají o 60 až 900 s, trvalé stojí do změny
  obsahu, sdílení, protistrany nebo limitu. Ruční pokus jde vždy. Administrace
  ukazuje důvod i čas dalšího pokusu. Pravidla popisuje
  [ADR 0081](adr/0081-complete-project-data-sync.md).
- **T2, zjištění:** Čekající operace `db791604` má platnou historii i podpisové
  součty. Nese prázdné vlákno chatu. Klient si vazbu účtu odvodí pro každý
  projekt, server ale jen pro projekty, kde je účet členem. Nový projekt
  s chatem proto server odmítne celý. Test tento rozdíl i odmítnutí dokládá.
- **T2, zbývá:** Že jde právě o tuto příčinu, je pravděpodobné, ale na Omnii
  neověřené. Po aktualizaci obou uzlů se důvod ukáže přímo v administraci.
- **Oprava původního nálezu:** `proof-of-idea` už dříve synchronizovaný byl.
  Selhává proto, že se vždy balí celá historie, ne jen rozdíl.

## Co je v pořádku a zůstane

- Journal, zápis přes Git a obnova po pádu.
- Příjem spojení a hlaviček mimo pracovní vlákna.
- Rezervovaná diagnostika a otevírání projektu z cache.
- Oddělený stav chatu, telemetrie, čtení RSS a stav Julia.
- Heartbeat, podpisy a trvalá odchozí operace ve federaci.

Cílené testy: 81 testů, OK, 2 přeskočené (`test_local_api`, `test_concurrency_p1`,
`test_http_ui_admission`, `test_project_http_ownership`, `test_journal`,
`test_backend_availability`, `test_federation_http_ownership`).

## Omezení

- Omnia se neprověřovala; příčina odmítnutí `db791604` není známá.
- Plná testovací sada, skutečná publikace a skutečný přenos se nespouštěly.
- Nejde o formální důkaz nepřítomnosti deadlocků.
- Údaje „druhého auditu“ pocházejí ze samostatného auditu téhož HEAD ze stejného
  dne (`/tmp/workspace-systematic-audit-2026-12-27/AUDIT.md`, dočasné umístění).
  Jeho nálezy S05, S07 a S08 jsou po ověření v kódu zahrnuté jako
  AUDIT-B10-T4, AUDIT-B8-T6 a AUDIT-B9-T4.
- Druhá kontrola téhož dne opravila příčinu v AUDIT-B8-T3 a doplnila AUDIT-B8-T7.
  Stav RSS vazeb se četl z místní databáze bez zápisu; příjem se neuvolňoval.

## Výsledek dávky AUDIT-B9

- **T1:** Linka `application` už nemá žádnou zařazenou cestu a `provider` je
  rozdělený podle služeb. Editace publikace patří projektu. Neúplné tělo
  požadavku nedrží žádnou linku. Pravidla popisuje
  [ADR 0050](adr/0050-bounded-http-monitor-concurrency.md).
- **T2:** Zrušení a stav nečekají na zámek ani na poskytovatele. Souběh zrušení
  s odesláním rozhoduje jedna transakce SQLite. Testy pokrývají pád i zrušení
  na hranicích před odesláním a ztracenou odpověď po něm.
- **T2, odchylky:** Příprava a potvrzení dál drží zámek migrace i během sítě,
  protože chrání jediný sdílený Worker. Stav vrací fázi bez času; čas přechodu
  se zatím neukládá.
- **T3:** Kolidující požadavek čeká nejvýš 20 s a nezabírá místo ve worker
  poolu. Přeplněná fronta odmítne požadavek před spuštěním. Pozici ve frontě
  klient nedostává, jen konečný důvod odmítnutí.
- **T4:** Test drží operaci každé služební linky a ověřuje fázi a vlastníka.
- **Neověřeno:** Živý desktop s novou verzí, skutečné nasazení na Cloudflare
  a Omnia.

## Výsledek dávky AUDIT-B10

- **T1:** Příprava, potvrzení a hromadná kontrola běží na pozadí nad
  existujícím záměrem. Zavření okna ani ztracená odpověď nezaloží druhé
  sestavení. Hranice pádu popisuje
  [ADR 0050](adr/0050-bounded-http-monitor-concurrency.md).
- **T2:** Dlouhé běhy se počítají do oddělené kapacity (6). Test drží zároveň
  publikaci, chat, monitoring a publikaci Julia; projekty, telemetrie
  i zrušení odpovídají. Odpojení klienta běh neukončí.
- **T3:** Příchozí požadavky uzlů mají vlastní kapacitu (3). Jejich záplava
  nezablokuje místní UI a místní běhy nezablokují je.
- **T4:** Nepotvrzená příprava se po ztracené odpovědi najde a nabídne ke
  stejnému potvrzení. Po změně projektu nebo připojení se nenabízí.
- **T2, omezení:** Běh modelu dál zabírá jedno vlákno procesu, jen ne místo
  v HTTP poolu. Počet vláken omezují uvedené stropy.
- **Neověřeno:** Živý desktop, skutečné nasazení na Cloudflare a Omnia.

## Výsledek dávky AUDIT-B12

- **T1:** Zvolená je kombinace: části po celých commitech a rozdílová závěrečná
  výměna. Rozhodnutí, hranice pádu a meze popisuje
  [ADR 0093](adr/0093-resumable-transfer-of-large-projects.md).
- **T2:** Projekt o 130 MiB se mezi dvěma izolovanými uzly přenesl v 8 částech
  za 49 až 51 s. Pozdější změna jednoho souboru trvala 25,6 s. Testy pokrývají
  výpadek, zrušení, ztracenou odpověď i poškozenou část.
- **Podmínka:** Obě strany musí mít novou verzi. Starší uzel velký projekt
  odmítne s viditelným důvodem.
- **Živé zjištění 28. 12. 2026:** `proof-of-idea` se nepřenese ani po částech.
  Od posledního přenosu přibylo v historii 30 položek `local-only`, hlavně
  pozastavené podklady publikace. Kontrola soukromí je proto zastaví ještě před
  první částí. Dřív to zakrývala chyba velikosti; karta teď důvod uvádí.
- **Neověřeno:** Skutečný přenos `proof-of-idea` na Omnii, její paměť a doba
  přes síť. Přenos vyžaduje samostatný souhlas.

## Výsledek dávky AUDIT-B13

- **T1:** Režim SQLite zůstává beze změny. U běžných krátkých transakcí WAL
  čtení nezrychlil; zápis zkrátil jen o jednotky milisekund. Přidal by soubory
  `-wal` a `-shm`, se kterými čtení `mode=ro`, zálohy a kontroly adresáře
  nepočítají.

  | Zápis | Režim | Čtení p50 / p99 / max | Zápis p50 / p99 / max |
  |---|---|---|---|
  | 1 řádek | výchozí | 1,8 / 2,9 / 5,4 ms | 1,2 / 3,5 / 3,5 ms |
  | 1 řádek | WAL | 1,8 / 2,8 / 3,8 ms | 0,2 / 1,4 / 2,0 ms |
  | 200 řádků | výchozí | 1,4 / 2,8 / 4,3 ms | 0,8 / 4,1 / 5,6 ms |
  | 200 řádků | WAL | 1,9 / 2,9 / 10,7 ms | 1,0 / 1,7 / 9,5 ms |
  | 5000 řádků (5 MB) | výchozí | 1,5 / 4,2 / 130,8 ms | 8,8 / 16,3 / 131,2 ms |
  | 5000 řádků (5 MB) | WAL | 1,3 / 2,4 / 5,2 ms | 8,5 / 14,2 / 63,7 ms |

  WAL pomáhá až u zápisů v jednotkách MB. Měřilo se na místním disku se třemi
  čtenáři a jedním zápisem; flash paměť Omnie změřená není.
- **T2:** Publikace má v technických podrobnostech tlačítko „Uvolnit místo po
  nepoužitých vydáních“. Ukáže počet a velikost, maže až po potvrzení a nic
  nemaže samo.
- **T2, co zůstává:** Vydání na webu, vydání zmíněná v operacích, záměrech
  a migracích, tři nejnovější a vše mladší než 7 dní; náhledy grafu 1 den.
  Když nejde zjistit, co je na webu, nesmaže se nic.
- **T2, hranice pádu:** Vydání opustí úložiště jedním přejmenováním. Zbytky
  v `publication-removing` nikdo nečte a dokončí je příští úklid.
- **T2, odchylka:** Společné ukládání stejných souborů mezi vydáními není
  zavedené. Úklid se na skutečných datech nespouštěl.
- **T3:** Umístění úložiště se ověří jednou pro daný adresář a jeho identitu.
  Vyměněný adresář nebo nově vzniklý repozitář nad ním se ověří znovu. Kontroly
  vlastníka, práv a symbolických odkazů běží dál při každém přístupu.
