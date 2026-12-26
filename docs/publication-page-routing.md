<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->

# Stránky pod doménou, přesuny a další adresy

Rozšíření publikačního modelu A podle schváleného zadání uživatele. Stav:
implementováno k lokálnímu review; živé DNS/TLS ani přesun existujících
veřejných webů nejsou tímto doloženy.

## Použití editoru

Stránka při změně adresy zachová UUID, text, zdrojové piny, obrázky a historii.
Má hlavní doménu a cestu; další adresy přesměrovávají přímo na její současnou
hlavní adresu. Nevytvářejí nezávislé kopie textu.

Strom Webové stránky zobrazuje domény, poddomény a cesty stránek. Vyberte
stránku a otevřete **Přesunout stránku a spravovat další adresy**. Zadejte
doménu a cestu, například `/dashboard/`, a případně přidejte další adresy.
Volba **Zachovat původní adresu jako přesměrování** je předvybraná.
**Zkontrolovat a uložit adresy** ověří kolize a ukáže potvrzení nové adresy,
počtu přesměrování, dotčených domén a ručních odkazů ke kontrole.

Uložení nic nepublikuje ani nemění DNS. Veřejný přesun vyžaduje nové přesné
vydání a samostatné potvrzení publikace. Připojení nového hostname k Workeru
a DNS/TLS mají vlastní [doménový lifecycle](publication-domain-management.md).

Například Dashboard, HA Hub, panely a e-paper lze zařadit pod
`smart-home.proofofidea.cz/dashboard/`, `/hub/`, `/panely/` a `/epaper/`.
Původní samostatné hostname mohou zůstat jako přesměrování. Jde o příklad,
nikoli automatickou migraci dat Proof of Idea.

Cesty používají malá ASCII písmena, číslice a pomlčky a začínají i končí `/`.
Podporují více úrovní. Segmenty `assets`, `styles`, `artifacts` a systémové
cesty nejsou adresami stránek. Query a fragment nepatří do konfigurace trasy;
query požadavku se při přesměrování zachovává.

Generované seznamy a rozcestník používají hlavní adresy. Ruční Markdown
odkazy se nepřepisují: potvrzení a výsledek vypíší stránky, kde je potřeba
staré odkazy zkontrolovat. Zachovaný alias je může dál obsluhovat.

## Data a kompatibilita

`fpw-publication-page-v1` rozšiřují nepovinná pole `path` a `aliases`.
Chybějící `path` znamená `/`, chybějící `aliases` prázdný seznam. Jde o aditivní
rozšíření uzavřeného v1 kontraktu; staré záznamy se nepřepisují. Alias má pouze
`hostname` a `path`; vlastníka i konečný cíl určuje UUID stránky.
Duplicitní adresy, i mezi candidate a hold, se odmítají. Kořenová prezentace
domény také obsazuje `/`.

Nový backend umí číst staré záznamy; starší backend s uzavřeným schématem
nová pole odmítne. Před sdílením upraveného projektu aktualizujte čtoucí uzly.
Content-save staršího frontendového klienta nad novým backendem pole zachovává. Změna adresy uložené stránky
vyžaduje samostatný potvrzený přesun. Stránky vložené jako home/profile/timeline
do kořenové prezentace se tímto nepřesouvají; vyžadují zvláštní rozhodnutí
o oddělení jejich obsahu do samostatné stránky.

Request-scoped API:

- `pages/route-preview`: project/site/page, expected HEAD, hostname, path,
  aliases a keep_previous; vrací přesný plán a digest bez zápisu.
- `pages/relocate`: stejný požadavek, operation ID, digest a approved=true;
  ukládá adresy stávajícím nativním writerem.
- preview a release-preview přijímají nepovinný `path`. Soukromý viewer vybere
  právě jednu stránku a její PNG; alias vyřeší uvnitř stejné neměnné sady.
  Odkazy na jiné stránky neotevírají z náhledu veřejný obsah.

Candidate projekce obsahuje `page_routes` a hash kódu adaptéru. Hold ani jeho
aliasy nevstupují do veřejných hostname, manifestu, katalogu nebo DNS grantů.
Platí dosavadní limity 32 hostname, souborů a bajtů. Alias domény jsou také
součástí cílového allowlistu.

## Renderer a Worker

Stávající reviewovaný modul zachovává kontrakt jedné samostatné stránky
na hostname. Hostitelský adaptér používá pro vnořené stránky deterministické
dočasné hostname uvnitř izolovaného renderer volání, přemístí výstup pod
cílovou cestu a upraví generované odkazy. Dočasná jména se nedostanou do
vydání ani provider plánu. Checkout modulu a jeho předchozí rozpracované
změny zůstávají zachované. Galerie se přesune se stránkou; společný layout
se použije na všechny HTML stránky domény, nejen na její kořen.

Pro dotčené hostname vzniká `_routes.json` verze `fpw-publication-routes-v1`.
Je to běžný hashovaný release asset, nikoli nová živá databáze. Worker z vlastní
neměnné mapy vrací HTTP 308 pro alias a normalizaci cesty; hlavní adresu obslouží
příslušným `index.html`. Kanonická cesta `/_routes.json` vrací 404; mapa však
je součástí schváleného odvozeného vydání, nikoli soukromé úložiště. Obsahuje
UUID a adresy stránek, žádné credentials ani zdrojové texty. Cíl musí patřit
mezi hostname vydání. GET/HEAD zachovávají existující omezení Workeru.

## Společná publikace přesunu

Publication scope se uzavírá podle UUID stránky na staré i nové hostname,
včetně map ověřeného posledního baseline. Při změně adres se přidá sdílená
knihovna kvůli katalogu. Potvrzení ukazuje skutečný rozšířený seznam domén.
Generátor je vymění v jednom vydání a ostatní soubory převezme z baseline
beze změny bajtů.

Odebrání posledního aliasu již publikovaného samostatného hostname není
implicitní smazání domény. Hostname musí zůstat deklarovaný, například
s kořenovou prezentací nebo přesměrováním; jinak se příprava blokuje.
Odstranění domény a jejího externího připojení je samostatný lifecycle.
Vypnutí zachování původní adresy samo nestáhne dříve zveřejněný obsah.
U starého vydání bez routovacích map zachovejte alias, nebo původní hostname
vyřešte samostatnou výměnou či odstraněním jeho veřejného obsahu.

## Reuse a crash boundaries

Reuse: `PublicationPages`, `ProjectPublications._write`, `Workspace.transact`,
nativní CAS/journal, prepare/confirm/status, scoped baseline merge a provider
reconciliation. Adapt: uzavřené schéma, renderer výstup, shared directory,
náhled, sidebar a Worker. Reject: druhý CMS store, přímé Git zápisy, kopie
textů pro aliasy a automatické DNS/deploy.
[ADR 0091](adr/0091-project-publication-model-a.md) zachovává základní hranice.

Před move-confirm se projekt nemění. Přesun i celý seznam aliasů jsou jedna
nativní operace. Pád před ref commitem obnovuje journal stejným operation ID;
po commitu lze index obnovit z HEAD. Replay vrací stejný receipt. Stale HEAD
a změněný digest se blokují. Nevzniká další persistentní vrstva pro adresy.

Generování připíná adresy, revizi adaptéru i routovací soubory v přesném
input/release. Pozdější změna adresy blokuje approval nebo dispatch starého
návrhu. Historické vydání lze prohlížet z jeho bajtů bez nového renderování.
Nejasný výsledek po dispatch zůstává unknown bez automatického upload retry.

## Ověření

Testy pokrývají UUID/metadata/piny, kolize, chráněné cesty, hold, sourozence
pod jednou doménou a PNG, společný layout a katalog, opakované přesuny,
replay, pády před/po ref commitu, rozšíření scope, zachování cizího baseline
a unknown bez opakovaného dispatch. Node.js test vykonává Worker pro redirect,
query, GET/HEAD a 404. Browser testy používají skutečné desktopové a ověřené
webové API. Výsledky posledního běhu jsou uvedené v závěrečném review.

### Lokální výsledek 26. 12. 2026

Úplná sada: **2 855 testů, 74 přeskočených, bez chyb**. Izolované CI shardy
pokrývají všech 268 top-level modulů právě jednou; po opravě mocku chybějící
routovací mapy byl celý poslední shard zopakován ve čtyřech izolovaných částech
se zmrazeným seznamem modulů. Produkční kód se při tomto opakování neměnil.
Prošel také samostatný lokální smoke nad skutečným rendererem pro vnořený
candidate, galerii, původní hostname alias a oddělený vnořený hold náhled.
Živé DNS/TLS ani publikace skutečných přesunů nebyly provedené.
