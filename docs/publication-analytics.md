<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->

# Návštěvnost publikovaných webů

Publikační panel má záložku **Návštěvnost**. Výchozí zdroj je **Cloudflare
Web Analytics**; přepínač zachovává také původní **Vlastní měření D1**.
Zdroje se nesčítají: návštěva Cloudflare a relace D1 mají odlišnou definici.
Přístup k oběma přehledům vyžaduje oprávnění k projektu.

## Nativní Cloudflare Web Analytics

Nativní zdroj čte již existující data přes GraphQL API a stávající node-local
publikační token. Nevyžaduje D1 ani nové publikování. Ve Workspace otevřete
projekt → Výstupy → Webové stránky → Návštěvnost a ponechte zdroj **Cloudflare
Web Analytics**. Zvolte web a období; výchozí rozsah je posledních 30 dnů.
Token potřebuje **Account Analytics → Read** pro účet publikačního Workeru.
Samotný sběr spravujete v Cloudflare Web Analytics; čtení statistik jej nezapíná.

Přehled obsahuje návštěvy, zobrazení stránek, denní graf, weby, cesty stránek,
země, typy zařízení a odkazující weby. Prázdný odkazující web znamená, že
Cloudflare nevrátil odkazující hostname. Cesty neobsahují query ani fragmenty.
Jde o agregované Web Analytics/RUM metriky, nikoli historii jednotlivých lidí
nebo serverové počty HTTP požadavků, chyb a cache hitů. Návštěvy nejsou unikátní
lidé a vzorkované výsledky různých seskupení nemusí přesně souhlasit.

Použitý dataset je `rumPageloadEventsAdaptiveGroups`: `count` znamená
zobrazení stránek a `sum.visits` návštěvy podle Cloudflare. Data mohou být
vzorkovaná; zdrojový příznak `sampled=true` znamená tuto možnost, nikoli důkaz,
že konkrétní odpověď byla skutečně vzorkována. Denní hranice jsou **UTC**,
což UI i CSV výslovně uvádějí. D1 nadále používá `Europe/Prague`.

Backend nejprve ověřuje projekt, čitelnost celku a platné node-local přiřazení
publikačního cíle včetně binding revize. Hostnames jsou průnikem čitelných
projektových webů a administrátorem přiřazených domén. GraphQL filtr obsahuje
pouze tento výběr; nevzniká účetní přehled cizích webů. Nevybrané nebo do cíle
nepřiřazené projektové weby jsou výslovně označené. Neexistující/cizí projekt
a hostname se odmítají před provider dotazem. Změna bindingu nebo rozsahu
během načítání zahodí odpověď. Samotné držení provider credentials nezakládá
oprávnění k cizím projektům.

Před dotazem se načtou aktuální limity datasetu přes `settings`: dostupnost,
historie, délka období a velikost stránky. Nedostupná historie se netiše
nezkracuje ani nevyplňuje nulami. Zvolený rozsah zůstává omezený na nejvýše
366 dní; přísnější limit providera zobrazí výzvu ke zkrácení. HTTP chyby,
GraphQL `errors` i vedle částečných `data`, chybějící skupiny a neplatné řádky
vedou k nedostupnému přehledu bez starých dat, nikoli k nulové návštěvnosti.
Prázdná úspěšná odpověď naopak zobrazuje stav empty s upozorněním, že nedokládá
aktivní sběr na webu.

Celkový součet se dotazuje samostatně. Stránky, země, zařízení a odkazující
weby zobrazují nejvýše 200 nejčetnějších skupin; případné zkrácení je označené
v UI i CSV a nezmění celkový součet. Denní a doménové skupiny musí být úplné.
CSV uvádí zdroj, pásmo, čas načtení, možnost vzorkování a příznak zkrácení.
Volné textové hodnoty začínající znakem tabulkového vzorce se při exportu
neutralizují. Každý export načte nový report ve stejném vybraném rozsahu.

Nový zdroj nepřidává persistentní vrstvu ani nepřepisuje Git, nastavení D1,
release či deployment journal. Pád během čtení nemá externí mutační účinek;
nové načtení je opět read-only dotaz. D1 a publikační recovery níže se nemění.
Přepnutí zdroje, projektu nebo novější požadavek zneplatňuje starou UI odpověď.

Dokumentace providera: [GraphQL API](https://developers.cloudflare.com/analytics/graphql-api/),
[limity datasetů](https://developers.cloudflare.com/analytics/graphql-api/features/discovery/settings/),
[typy analytiky](https://developers.cloudflare.com/analytics/types-of-analytics/),
[Web Analytics FAQ](https://developers.cloudflare.com/web-analytics/faq/).

### Ověření rozšíření

Cílený závěrečný běh dokončil 61 backendových testů nativního/D1 přehledu,
Cloudflare transportu, CMS a publikačního workflow za 60,171 s; všechny prošly.
Dalších 11 browser testů analytiky, opožděných odpovědí a hromadných akcí
prošlo za 53,480 s. Testy zahrnují izolaci projektu/hostname, změnu bindingu,
provider limity, chybějící a neplatné skupiny, chyby GraphQL vedle částečných
dat, explicitně prázdnou odpověď, omezené top seznamy, CSV a přepnutí zdroje
během rozpracovaného dotazu. Původní D1 konfigurační a publikační testy prošly.

Read-only ověření proti skutečnému účtu vrátilo data i všechna podrobná
členění přes nový backend. Nejde o potvrzení běhu nové UI verze v již spuštěné
aplikaci; ta potřebuje restart. Kontrola odkazů a `git diff --check` prošla.
Plná projektová testovací brána nebyla opakována a zůstává před předáním PR;
commit, push ani veřejné nasazení nebyly provedené.

## Vlastní měření D1

Tento zdroj poskytuje denní relace, zobrazení stránek, přehled webů a stránek
a CSV za období do 366 dnů. Nastavení vyžaduje správce projektu i uzlu a již
přiřazený publikační cíl. Následující provozní kroky se týkají pouze D1.

## Připojení a zapnutí

1. V účtu používaném publikačním Workerem vytvořte samostatnou Cloudflare D1
   databázi, například `fpw-publication-visits`. Přes Wrangler lze použít:

   ```bash
   npx wrangler d1 create fpw-publication-visits
   npx wrangler d1 execute fpw-publication-visits --remote --file scripts/publication/visits.sql
   ```

   Jde o výslovné provozní kroky: vytvářejí vzdálenou databázi a schéma.
   Workspace je nespouští při otevření statistik ani při uložení nastavení.
   K inicializaci použijte oprávnění vlastníka D1; backendový Cloudflare token
   potřebuje pro kontrolu schématu a statistiky `D1 Read` pro tento účet,
   vedle již používaných oprávnění publikace Workeru.
2. Restartujte aplikaci s novým kódem. Otevřete projekt → Výstupy → Webové
   stránky → Návštěvnost → Nastavení měření. Vyplňte `database_id` získané při
   vytvoření D1 a vyberte měřené weby. Uložení pouze přečte schéma a atomicky
   uloží místní připojení a receipt. Chybné připojení se neuloží.
3. Použijte stávající **Publikovat** a potvrďte vydání. Worker dostane D1
   binding a nastavení vybraných webů. Při publikaci jedné domény se HTML
   ostatních webů zachovává ze současného vydání; veřejný Worker může vložit
   collector i do něj. Není nutné upravovat obsah každé stránky.
4. Znovu otevřete veřejný web a poté načtěte statistiky ve Workspace. Měření
   není zpětné; starší otevřená či čerstvě lokálně cachovaná stránka bez
   collector skriptu začne přispívat až po novém načtení HTML z Workeru.

Prázdný výběr měřených webů připraví vypnutí. Také vypnutí vyžaduje potvrzenou
publikaci. Dosavadní součty v D1 se nemažou a přehled je dál může číst.
Nastavení rozlišuje připravenou konfiguraci od veřejného účinku; prázdná
statistika sama nedokládá, že je sběr nasazený a aktivní.

## Co se počítá

- **Relace:** první úspěšně započtené otevření webu v kartě prohlížeče za den.
- **Započtená otevření stránek:** první otevření každé cesty v téže kartě a dni.
  Opakovaný refresh stejné stránky se znovu nezapočte.
- Den se řídí `Europe/Prague`; `/index.html` se v součtech sjednotí s `/`.
- Samostatné obsahové stránky současného rendereru mají vlastní hostname;
  přehled stránek proto zobrazuje hostname i cestu.

Nejde o přesné unikátní návštěvníky ani důkaz lidské návštěvy. Více karet,
vymazaná nebo nedostupná `sessionStorage` mohou součty nadhodnotit. Prohlížeč
s `Do Not Track: 1` se nezapočítá. Blokovaný JavaScript, síťové chyby a blokátory
měření naopak mohou vést k nižším součtům. Není poskytována historie jednotlivých
návštěv ani automatické zjištění identity uživatele.

Klient posílá pouze cestu bez query a fragmentu a dva příznaky nového započtení.
D1 ukládá klíč projekt + publikační celek, hostname, den, cestu a čítače.
Aplikace do těchto tabulek neukládá IP, user-agent, cookies, visitor ID, referrer,
parametry reklamních kampaní ani obsah formulářů. Lokální denní značky
`sessionStorage` se neodesílají. Případné infrastrukturní logy poskytovatele
nejsou tímto datovým modelem řízené.

## Sběr a zobrazení

Veřejný Worker vkládá samostatný `/_analytics/client.js` do úspěšných HTML
odpovědí měřených webů. Funguje i bez sdílené knihovny. Nemění uložené projektové
HTML; změna Workeru a jeho hash zůstávají součástí přesného vydání.
Pro upravené HTML odstraní staré podmíněné cache validátory a nastaví `no-store`.
Náhledy v editoru neposílají veřejné události.

`POST /_analytics/visit` přijímá omezené JSON tělo, kontroluje známý hostname,
origin a cestu veřejného HTML. Neexistující stránky, další typy souborů,
query, traversal a cizí origin jsou odmítnuté. Žádné statistiky nejsou dostupné
veřejným endpointem. Zápis může používat již dostupný Worker rate limiter;
počitadlo samo neposkytuje spolehlivou ochranu před simulovanými návštěvami.

Workspace používá `/v1/project-publication/analytics/status`, `configure`,
`report` a `export`. SQL dotazy jsou parametrizované a omezené na oprávněný
projekt, publikační celek, domény a období. Nedostupná D1 se zobrazuje jako
nedostupná data, nikoli nula. Při neúspěšném načtení UI odstraní starý přehled.
CSV obsahuje oddělené řádky `daily`, `domains` a `pages`; tyto různé pohledy se
nemají sčítat dohromady. Export načte nový souhrn ve stejném vybraném rozsahu,
takže při přibývajícím provozu může být novější než poslední zobrazená tabulka.

## Persistence a recovery

Provozní součty v D1 jsou samostatná autorita měření. Nejsou projektový Git,
obnovitelný projektový SQLite index ani Workspace journal. Místní připojení
měření a credentials zůstávají s instancí uzlu. D1 tabulka používá společný
klíč projektu i celku, takže shoda hostname či UUID celku v jiném projektu
neotevře cizí statistiky.

Místní konfigurace, expected revision a receipt používají SQLite deployment
store, stejný writer lock a jednu transakci. Pád po commitu před odpovědí
obnoví replay stejného operation ID bez nové revize či vzdáleného zápisu.
Změna připojení je blokovaná při nedokončené externí operaci. Backend při
konfiguraci neposílá DDL ani nevytváří databázi.

Deployment preview připíná konfiguraci měření vedle přesného Worker skriptu.
Změna databáze nebo výběru hostnames zneplatní staré potvrzení. Další vydání
zachová D1 binding. Statistická data se při publikování ani rollbacku Workeru
nepřepisují. Provider prepared/dispatching/unknown a read-only reconciliation
zůstávají podle ADR 0091, bez automatického opakování nejasného deploymentu.

Dva související čítače veřejné události se zapisují pomocí atomického D1 batch.
Ztracená odpověď není důkaz neprovedeného zápisu. Klient nastavuje denní značky
teprve po HTTP 204. Další otevření nebo návrat na stránku může odeslat novou
událost a vést k duplicitě. Není poskytován serverový idempotentní replay
jednotlivých návštěv; bez jejich identifikátorů nelze garantovat exactly-once
započítání.

Použité provider kontrakty:
[D1 SQL API](https://developers.cloudflare.com/api/d1/methods/query/),
[D1 batch](https://developers.cloudflare.com/d1/worker-api/d1-database/),
[HTMLRewriter](https://developers.cloudflare.com/workers/runtime-apis/html-rewriter/),
[verze a provozní úložiště](https://developers.cloudflare.com/workers/versions-and-deployments/).

## Ověřený stav

Implementováno a lokálně ověřeno; veřejná D1 ani nový deployment nebyly tímto
vývojem vytvořené. Cílená sada publikačního adaptéru, nového API/UI, sdílené
knihovny, workflow, process recovery a HTTP admission dokončila 85 testů za
108,126 s: 83 úspěšných, dva přeskočené. Po upřesnění aktuálního Cloudflare
pole `database_id` prošlo dalších 31 testů nového měření a CMS adaptéru za
16,539 s, včetně kontroly skutečně sestaveného version payloadu.

Testy pokrývají místní crash po konfiguraci a replay receiptu, odmítnutí stale
revize, scope/role/domény/období, nedostupná data, CSV, půlnoc v collector
logice, nedostupnou sessionStorage, Do Not Track, cizí origin, neplatnou cestu,
atomické čítače a obnovení po odmítnutém zápisu. Browser test používá také
skutečné nativní Workspace API pro připojení, statistiky a export. Samostatný
lokální workerd/D1 smoke ověřil skutečný HTMLRewriter, obejití starého
podmíněného HTML, `no-store`, D1 batch a odmítnutí cizího originu. Čtení
Cloudflare REST API a jeho chybové stavy jsou v regresích řízené adaptérem;
živá oprávnění konkrétního účtu a veřejný sběr zůstávají k provoznímu ověření.

Celá projektová sada nebyla pro tuto navazující změnu opakována; před finálním
předáním PR zůstává plná brána podle AGENTS.md. Základ předchozí feature má
zdokumentované samostatné selhání souběžné obnovy úkolu, jehož izolovaný rerun
prošel; tato změna jej neopravuje. Kontrola místních odkazů a
`git diff --check` prošla. Implementace je na samostatné navazující větvi,
bez commitu, push nebo nového PR.
