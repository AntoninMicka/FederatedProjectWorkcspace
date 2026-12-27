<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->

# Projektový editor, dynamické seznamy a správa domén

Rozšíření PUB-CONTENT-01-02/03 vychází z přímého zadání uživatele. Rozšiřuje
omezení prvního adaptéru v ADR 0028 o samostatný lifecycle DNS a Custom Domains;
nezaměňuje jej s uploadem obsahu. Jde o model A, nikoli delegaci projektu či DNS.

Editor má strom deklarovaných domén a poddomén. Vybraná doména určuje stránky,
sekce, náhled a operace poskytovatele. Dynamický seznam ukládá pravidla výběru,
řazení, limit a zobrazení; položky renderer sestavuje z explicitní projekce
projektových stránek nebo již schválených katalogových výstupů. Nevzniká AI
požadavek ani implicitní souhlas se zveřejněním zdrojů.

DNS změny jsou oprávněny současně správou daného projektu a správou uzlu.
Rozsah je odvozen z uloženého site-set a jeho candidate stránek; hold adresy
nejsou cílem poskytovatele. Zóna musí patřit do explicitně připojeného účtu.
Čtení ani plán nevytvářejí zónu či záznam. Běžné DNS a připojení Worker Custom
Domain jsou oddělené operace. Připojení domény může u Cloudflare vytvořit DNS
záznam a certifikát; UI předkládá tento účinek zvlášť. Neprovádí automatické
převzetí domény od jiného Workeru ani mazání kolidujícího CNAME.

Crash boundaries: nativní editace používají CAS/journal podle ADR 0003/0091.
Provider operace sdílejí existující node-local privátní SQLite store a writer
lock; mají vlastní tabulku, takže je release reconciliation nemůže omylem
uzavřít. Před prvním externím efektem se trvale uloží přesný plán, actor, scope,
binding a operation ID jako prepared, poté dispatching. Pád před dispatch lze
obnovit jen stejným požadavkem a opětovnou kontrolou plánu. Jakákoli chyba po
dispatch znamená unknown bez automatického opakování. Read-only refresh porovná
přesný výsledný záznam či Custom Domain; absence při create není důkaz neúspěchu.
Unknown se nesmí změnit na úspěch bez odpovídajícího ověření. Dokončený replay
vrací původní receipt. Změna credentials je blokovaná při nedokončené operaci.
DNS není součást projektového Gitu a nepřebírá autoritu nad projektovým obsahem.

Použité provider kontrakty:
[DNS records](https://developers.cloudflare.com/api/dns/records/),
[Worker domains](https://developers.cloudflare.com/api/workers/domains/),
[Custom Domains](https://developers.cloudflare.com/workers/configuration/routing/custom-domains/).
Živá změna DNS ani připojení nové domény není součástí vývojových testů.

## Ověřený rozsah a provozní hranice

Strom je přímo v hlavním sidebaru Výstupy pod Webové stránky, včetně rozbalování
poddomén. Střední panel obsahuje záložky Obsah, Dynamické seznamy, Náhled,
Vydání a nasazení, DNS a připojení. DNS část zobrazuje stav (OK, Neexistuje,
Nepřipojeno, Chybí oprávnění, Kolize, Nedostupné) a tlačítko Nastavit.
Ruční DNS formulář v běžném editoru není; nízkoúrovňové DNS operace zůstávají
v odděleném autorizovaném API. CV, timeline, kontakty a odkazy mají
strukturované položky s řazením; projektový editor neparsuje pipe-delimited text.
Pravidla seznamů obsahují `source`, `kind`, `sort`, `limit`, `layout`, `include`.
Zdrojem jsou candidate stránky téhož celku, přesně schválené veřejné výstupy
nebo explicitní položky CV/timeline domény. Hold se nepřidává do candidate seznamu.

Implementované DNS typy jsou A, AAAA, CNAME, TXT, MX a NS. Zóny se nevytvářejí,
rozsah se ověřuje proti účtu připojení. Čtení i mutace jsou omezené a stránkované;
DNS a Worker-domain journal blokují přenastavení credentials, dokud není operace
vyřešena. Prepared změnu lze zrušit bez externího účinku. Unknown create se nesmí
uzavřít podle absence; delete se ověřuje i přímým čtením původního record ID.

Živá kontrola 25. 12. 2026: Worker připojení funguje. Po doplnění práv funguje
také čtení zóny a tří Worker domén; DNS záznamy stále vracejí 403.
Nízkoúrovňová správa záznamů vyžaduje DNS Read/Edit. Jednoduché připojení
webu používá Workers Custom Domains a tato oprávnění pro čtení DNS inventáře
není povinná; případná nepřístupnost inventáře neblokuje stav Worker domény.
Pro vlastní připojení je potřeba odpovídající Workers oprávnění. Credentials nebyly změněny.
Provider workflow je ověřeno proti simulaci; živá DNS/TLS propagace zůstává
neověřená. Následné PUB-CONTENT-01-04 sjednocuje candidate render s nativním vydáním,
jak popisuje doplnění níže. Veřejné schválení ani externí změna nejsou automatické.

Provider API nenabízí společnou transakci s projektovým Gitem. Změna se před
odesláním znovu porovná s projektem a provider snapshotem; tato kontrola není
atomický provider compare-and-set proti cizím souběžným administrátorům.

Nový celek začíná prázdným seznamem domén; nepřebírá tři původní adresy modulu.
Doména se deklaruje explicitně v hlavním sidebaru. Odebrání z draftu neprovádí
externí DNS změnu a neodstraňuje vydání z historie; doménu s navázaným obsahem
je nutné nejprve obsahově přesunout. Deklarace návrhové adresy není DNS grant.

## Přímé doplnění po kontrole skutečného editoru

Uživatel nad DNS formulářem požadoval srozumitelnou cestu připojení webu.
Primární operace je Worker Custom Domain; nevyžaduje ruční IP ani TTL.
Na další výslovný požadavek uživatele je rozhraní zjednodušené na Nastavit
a stav. Tlačítko načte aktuální stav, připraví přesný plán, ukáže stručné
potvrzení domény a Workeru a teprve poté provede stejný journalovaný confirm.
Při unknown se neopakuje mutace, při prepared lze obnovit pouze původní
domain-attach, nikoli jinou DNS operaci pod zavádějícím názvem. Připojení adresy a publikace obsahu jsou dvě
samostatné potvrzené operace. Aby nový hostname neskončil na Workeru bez obsahu,
seznam kandidátních stránek a dynamické seznamy se zahrnou i do společného
nativního release. Hold projekce není použitelná pro veřejné generování.

Vstupní snapshot vydání ukládá textovou projekci, hashe stránek a obrazové piny,
nikoli base64 kopie všech originálů. Host před renderováním znovu ověří jejich
bytes a privacy. Routing manifest obsahuje přesně kořenové a candidate adresy.
Po změně stránek, seznamů, assetů nebo privacy se původní release nesmí nově
schválit či nasadit bez nového sestavení. Schválení vydání reklasifikuje jen
přesné odvozené soubory; původní texty, obrázky, metadata a CLOCK se nezveřejní.
Build journal, native commit, cache recovery a externí deployment hranice
zůstávají dle ADR 0091/0028. Žádné automatické externí volání se tím nezavádí.


### Oddělení Worker domény a nízkoúrovňových DNS záznamů

Read-only stav používá Worker Domains API. DNS inventář je volitelný a nese
samostatný `dns_readable` příznak; jeho nepřístupnost nesmí být vydávána za
neexistující záznamy. Nízkoúrovňové `dns-*` plány nadále vyžadují jeho úplné
načtení. Custom Domain operace neprovádí takeover a Cloudflare odmítne kolidující
CNAME nebo cizí origin podle svého API kontraktu. Stav OK znamená konfiguraci
připojení u poskytovatele, nikoli nově ověřenou veřejnou dostupnost obsahu/TLS.

U jedné externí DNS/Domain operace se explicitní provider odmítnutí HTTP
400/401/403/409/422 ukládá jako rejected bez opakování. Timeout, ztracená odpověď,
pád po dispatch a jiná nejednoznačná chyba zůstávají unknown. Původní vícekrokový
Workers upload má původní konzervativní recovery; nové rozlišení jej neoslabuje.


### Izolace náhledu domén

Přímá reklamace uživatele odhalila, že kombinovaný viewer vkládal všechna těla
webů a všechny styly do jednoho HTML a skrýval nevybrané stránky CSS. Tento
postup je odstraněn. Odpověď náhledu nyní obsahuje právě jednu doménu, její styly
a její PNG; ostatní weby nejsou skrytou součástí HTML. Přepnutí v levém stromu
vyžádá novou izolovanou odpověď, starý asynchronní výsledek se nepřenese do jiné
domény. Odkazy mezi doménami v náhledu neotevírají starý veřejný obsah; v přesném
vydání zůstávají skutečné HTTPS odkazy. Společný release nadále obsahuje všechny
explicitně zvolené candidate domény, každou v samostatném adresáři.

### Běžný publikační postup

Editor nabízí **Uložit**, **Náhled**, **Publikovat**. Poslední akce uloží rozepsaná
projektová data a připraví přesné nativní vydání. Jedno potvrzení ukáže domény,
počet souborů a cílový Worker; interně vznikne veřejné schválení a přesný
provider dispatch. Při prvním použití může totéž potvrzení zahrnovat zálohovaný
převod původního společného portálu do projektu. Podrobnosti viz rozšíření
[ADR 0091](adr/0091-project-publication-model-a.md). DNS se tím nemění.
Technické kroky a historie jsou pod volitelnými podrobnostmi v záložce Provoz.

**Publikovat se týká právě vybrané domény, bez poddomén.** Společný Worker
přebere ostatní domény z ověřené poslední publikované verze beze změny bajtů.
Jejich rozpracované změny ani nové nevybrané stránky se tím nezveřejní.
Uložení, náhled a obnovení dat zachovávají vybranou doménu, stránku a záložku.
Staré PoC tagy mají automatické ověření proti živému obsahu; jejich neexistující
lokální cesta se nesmí hlásit jako poškozený projekt.

### Stránky pod cestami a další adresy

Doména může obsahovat více samostatných stránek, například `/dashboard/`
a `/hub/`. Strom zobrazuje jejich cesty a aliasy. Potvrzený přesun zachová
UUID, obsah i historii a může ponechat původní adresu jako přesměrování.
Publikace přesunu zahrne všechny potřebné domény a při změně adres i katalog;
její potvrzení proto může být širší než právě zvolená doména. Podrobný
[postup, kompatibilita a recovery](publication-page-routing.md).
