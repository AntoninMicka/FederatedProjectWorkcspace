<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->

# Sdílená knihovna webových prvků

Volitelné dekorativní [pozadí domény](publication-domain-backgrounds.md)
používá připnuté projektové podklady a statický náhled při zachování sandboxu.

Implementace ve feature větvi k review. Živé nasazení ani DNS nejsou tímto
záznamem doložené. Rozsah vychází z přímého zadání uživatele: společné hlavičky,
zápatí, loga a seznamy; stránky dynamicky používají nejnovější zveřejněný obsah.
Navazuje na [model A](publication-model-a-contract.md) a jeho přesná vydání.

## Použití

V Projekt → Výstupy → Webové stránky otevřete **Sdílená knihovna**:

1. Zadejte její vlastní doménu, například `content.proofofidea.cz`. Jde o
   deklaraci; doména se připojuje samostatně přes existující DNS a připojení.
   Adresa je po uložení pevná, aby změna nezneplatnila odkazy již vydaných webů.
2. Vytvořte prvek typu Hlavička, Zápatí, Logo nebo Seznam. Hlavičky, zápatí
   a seznamy obsahují text a seřazené odkazy s názvem a popisem. Logo vybírá
   projektový PNG zdroj, alternativní text a volitelný HTTPS odkaz.
3. Při vytvoření zvolte uchovávání verzí. Typ a režim se následně nemění.
   Verzovaný prvek ukládá předchozí revize; jejich načtení a následné uložení
   vytvoří novou revizi. Neverzovaný drží jen aktuální obsah a počítadlo změn.
   Interní Git audit se zachovává v obou případech.
4. Na vybrané stránce nastavte hlavičku, zápatí, logo a případně několik
   seznamů. Přehled prvku ukazuje používající domény. Nastavení se ukládá
   samostatně; na stránkách s novým runtime se změna použití zveřejní
   publikováním knihovny.
5. Otevřete doménu knihovny a použijte **Publikovat**. Existující workflow
   připraví přesné vydání a vyžádá jedno potvrzení. Ostatní publikované weby
   zachová z aktivního vydání, včetně jejich HTML. Uložení návrhu samo
   nezpůsobí veřejnou změnu.

Po prvním publikování používajících stránek už změna obsahu prvku vyžaduje
publikovat pouze knihovnu. Hlavička či zápatí nahradí první existující HTML
prvek příslušného typu; pokud chybí, vloží se na začátek či konec těla stránky.
Logo se vloží před obsah, seznamy za obsah před zápatí. Ve volbě Zachovat současný vzhled styly dědí ze stránky. Generický layout
používá společný styl z knihovny. Nejde o editor libovolných HTML/JavaScript
komponent.

## Dynamické načítání a cache

Stabilní veřejná adresa prvku má tvar
`https://<content-host>/artifacts/<uuid>/latest.json`. Neobsahuje číslo revize.
Vrací pouze aktuální veřejnou projekci. Historie návrhů zůstává v projektovém
editoru a není automaticky vydaná na internetu. Publikování knihovny zveřejní
aktuální projekce všech jejích prvků, i dosud nepoužitých.

Stránka načítá JSON při otevření, návratu z browser cache a návratu do viditelné
záložky. Viditelná stránka jej navíc obnovuje každých 60 sekund. Již zobrazená
stránka proto nemusí zachytit publikování okamžitě. Loader používá `no-store`,
bez credentials, a desetisekundový timeout; opožděná starší odpověď nesmí
přepsat novější. Při selhání ukáže nedostupnost a odstraní předchozí obsah.
Bez JavaScriptu zůstává informace o načítání; offline kopie se nedodává.

Worker pro adresy `latest.json`, `/bindings.json`, `/runtime.js` a `/layout.css` přidává `Cache-Control: no-store`, veřejné CORS
bez credentials a `nosniff`. Ostatní soubory včetně obrazů zachovávají stávající
obsluhu. PNG mají adresy odvozené od hashe přesných bajtů. Loader používá DOM
API a textContent; odkazy přijímají pouze HTTPS bez přihlašovacích údajů.

Soukromý náhled zobrazuje zmrazené návrhové hodnoty bez síťových požadavků.
Náhled konkrétního vydání používá JSON a obrázky uložené v tomto vydání;
nepředstírá, že jde o právě pozorovaný živý obsah knihovny.

## Autorita, oprávnění a obnova

`fpw-publication-shared-library-v1` drží doménu, mapování domén na sloty
a volitelně `layout` a společné `defaults`. Starší záznamy bez těchto polí
zachovávají existující vzhled i původní přiřazení.
`fpw-publication-shared-item-v1` drží typ, režim, aktuální obsah, pořadí revize
a případnou interní historii. Oba jsou běžné artefakty `publication.json`.
Nativní API `shared/list`, `shared/save`, `shared/configure` je pod
`/v1/project-publication/` a používá současné request-scoped oprávnění.
Generický editor/import nemůže měnit jejich obsah. Nevzniká další CMS databáze.

Výběr obsahu vyžaduje projektový přístup, zápis roli editora a veřejná publikace
správu projektu i uzlu podle existujícího workflow. Chráněné zdroje a hold
stránky se nepřidávají. PNG mají stejné limity jako stávající redakční obrázky:
8 MiB, rozměry nejvýše 4096 × 4096 a nejvýše 16 milionů pixelů.

Vstupní snapshot připíná veřejnou projekci knihovny, mapování, metadata,
aktuální obrazové hashe a revizi hostitelského rendereru. Změna po sestavení
blokuje nové schválení či dispatch starého vydání. Přesná identita vydání nadále
popisuje nasazované soubory. Vzhled stránky po spuštění JavaScriptu navíc závisí
na explicitně vybraných měnitelných prvcích; původní schválení stránky není
schválením všech budoucích změn knihovny. Každé její nové zveřejnění prochází
vlastním potvrzením. Odvolání původního vydání samo neodstraňuje již zveřejněné
bajty ani nepředstavuje okamžité stažení všech známých kopií.

Crash boundaries se přebírají z [ADR 0091](adr/0091-project-publication-model-a.md):

- Před Git commitem vlastní rozpracovaný zápis Workspace journal se stejným
  operation ID a expected HEAD; stale edit se odmítne.
- Po změně Git ref se stejná operace obnoví a doplní index/receipt. Replay
  nevytvoří další revizi prvku. Odvozená build cache není obsahová autorita.
- Před potvrzením neproběhne veřejné schválení ani externí mutace.
- Po provider dispatch má nejasný výsledek stav unknown. Obnova používá
  původní workflow a read-only reconciliation, bez automatického nového uploadu.
- Aktualizace knihovny a první nasazení odkazujících stránek nejsou jedinou
  transakcí. Nejprve připojte a publikujte knihovnu; chybějící veřejný obsah
  stránky přiznají jako nedostupný. Globální atomický pohled několika prvků
  ani živé push doručování nejsou součástí tohoto kontraktu.

Návrhový směr rozšiřuje předchozí čistě sestavované stránky podle přímého
upřesnění uživatele. Nepřebírá schválení cizích projektových výstupů, nepovoluje
automatický deployment a nemění autoritu plánování ve Workspace.


## Automatické prvky, dědění a generický layout

Knihovna automaticky sestavuje tři prvky se stabilními ID odvozenými od celku:
společnou hlavičku, zápatí a **Weby a poddomény**. Jsou to odvozené položky bez
vlastního zápisu a historie verzí; nejsou upravitelné ručním editorem prvku.
Generovaný obsah se sestaví při čtení knihovny, náhledu a sestavení vydání.
Na veřejnou adresu `latest.json` se dostane až potvrzenou publikací knihovny.

Seznam obsahuje deklarované kořenové weby a samostatné candidate stránky
stejného celku, seřazené podle hostname. Neprovádí DNS discovery a netvrdí,
že jsou návrhové adresy již připojené nebo dostupné. Vynechává obsahovou doménu,
hold stránky a stránky či zdrojové vazby s nepřípustnou privacy. Zobrazuje
název, HTTPS adresu a popis. U kořenů čerpá popis z konfigurace webu; u stránek
z nového volitelného pole `description` (nejvýše 512 znaků), jinak z úvodního
odstavce textu. Veřejná publikace seznamu může zveřejnit i názvy a popisy
candidate stránek, které ještě nemají vlastní veřejné vydání; před potvrzením
je proto třeba zkontrolovat náhled knihovny a vydání.

V nastavení knihovny zvolte **Generický layout – text a sdílené prvky**.
Získáte společnou responzivní strukturu, navigaci a styl. Knihovna nabídne
výchozí generovanou hlavičku, seznam webů jako navigaci a generované zápatí.
Můžete je nahradit vlastními prvky a přidat společné logo nebo další seznamy.
Při zapnutém generickém layoutu akce Přidat doménu vytvoří návrh jednoduché
obsahové stránky, která se uloží až po doplnění textu; nepřidává další kopii
kořenové prezentace. Samotná stránka dál vlastní svůj název, popis a Markdown text; adresa, stav,
obrázky a související obsah zůstávají dostupné v rozbalovacím nastavení.

Chybějící slot v mapování stránky znamená **Dědit z knihovny**. Explicitní
prázdný výběr znamená **Bez prvku**, tedy potlačení děděné hodnoty. Vlastní
výběr přepíše společnou hodnotu pouze pro danou doménu. Přehled použití ručních
prvků započítává i dědění. Slot `navigation` přijímá jeden seznam; `lists`
přijímá více seznamů. Výchozí volby se ukládají do `defaults`, konkrétní výjimky
do `bindings`. Nově vytvořená knihovna v editoru nabízí generický layout;
existující knihovna se nepřepne automaticky. Starší API request bez nových
polí zachovává jejich dosavadní uložené hodnoty.

Generický renderer zachová již bezpečně vyrenderovaný obsah `<main>` a vloží
jej do společné struktury. Markdown, galerie a seznamy dál zpracovává stávající
reviewovaný modul; nevzniká druhý Markdown renderer. Původní šablony a artefakty
se nepřepisují. Generický vzhled se při publikování zvolené domény uplatní také
na původní prezentační web, pokud je pro celek zapnutý. Přechod na generický
layout a nový runtime je nutné jednou publikovat na každém dotčeném webu. Potom změna sdíleného obsahu, přiřazení, generovaného
seznamu, společného CSS a runtime vyžaduje publikovat jen knihovnu;
HTML ostatních domén zůstává stejné.

Veřejné generické stránky uchovávají `styles/<sha256>.css` jako počáteční
záložní styl a za ním načítají aktuální `/layout.css`. Společný `/runtime.js`
načítá `/bindings.json` s mapováním slotů pro daný hostname a revizemi CSS a
runtime. Změna mapování přestaví pouze společné prvky, vlastní `<main>` stránky
zůstává zachovaný. Prázdný slot potlačí prvek i po vydání stránky.

Při otevření, návratu z browser cache, návratu do viditelné záložky a každých
60 sekund ve viditelné stránce se načte aktuální konfigurace a obsah s
`no-store`. Změna revize CSS obnoví odkaz na styl; změna revize runtime načte
nový společný skript a ukončí timer a listenery předchozího runtime. Samotné
neúspěšné načtení nového skriptu ponechá dosavadní runtime schopný dalšího
pokusu. Neověřená konfigurace vyvolá viditelné upozornění; neplatná konfigurace
nepřepíše dosavadní mapování. Přepnutí všech souborů v otevřené stránce není
atomické. Bez JavaScriptu zůstává informace o načítání společného obsahu.

Nový runtime vyžaduje jednorázové publikování knihovny a poté každé používající
stránky. Příprava stránky odmítne baseline bez runtime, konfigurace a CSS s
pokynem nejprve publikovat knihovnu. Starší již vydaná HTML se automaticky
nepřepisují; stále používají svou původní logiku. Soukromý náhled i náhled
přesného vydání používají uložené CSS a obsah bez externí sítě a bez spuštění
runtime. Pozdější vydání knihovny zachovává starší hashované CSS.

Nová pole používají stejný nativní `shared/configure` zápis, expected HEAD,
Workspace journal a recovery. Generovaný seznam ani CSS nemají samostatný
persistentní writer. Input snapshot zahrnuje jejich aktuální projekci a revizi
hostitelského rendereru; změny vstupů blokují staré schválení. Při publikování
samotné knihovny se stále přebírají přesné bajty ostatních domén z aktivního
vydání podle ADR 0091.


## Převod původních hlavních prezentací na textové stránky

Knihovna může při generickém layoutu uložit volitelnou mapu `content_pages`:
kořenový hostname → UUID existující redakční stránky. Výběr je dostupný pod
Jednoduchý obsah hlavních webů. Stránka musí být candidate ve stejném celku,
patřit k příslušnému kořenovému hostname a mít umístění home, profile či timeline.
Hold ani stránku jiné domény vybrat nelze. Vynechání pole ve starším requestu
zachová dosavadní výběr; prázdná mapa výběr zruší.

Renderer pak z bezpečně vygenerovaného `<main>` převezme pouze vybraný redakční
`<article>` včetně vnořených seznamů/karet. Původní pevné sekce prezentace se
nepřipojují podruhé. Hlavní nadpis vybraného článku se zobrazí jako h1. Původní
projektová šablona, zdrojové artefakty a jejich historie zůstávají zachované;
nejde o přepsání originálů. Editor po otevření převedeného hostname vybere přímo
jeho textovou stránku. Popis ve společném rozcestníku převezme z tohoto článku.

Převod existujícího obsahu je projektová redakční operace, ne nové veřejné
schválení. Více souvisejících stránek, společné prvky a konfiguraci lze zapsat
jednou nativní Workspace transakcí s expected HEAD a stejným operation ID pro
recovery/replay. Zdrojový Git drží implementaci, nikoli kopii živých webových
textů. Lokální náhledy ověřují draft; k veřejné změně je stále nutné samostatné
publikování příslušných domén a knihovny.

## Načítání knihovny přes hostname stránky

Navigační rozcestník zobrazuje hlavní domény jako kořenové položky a pod nimi
odsazené poddomény. Další úrovně se vnořují pod nejbližšího rodiče, který je
skutečně uveden ve veřejném seznamu. Pokud rodič v seznamu není, web zůstane
samostatnou položkou; renderer nevymýšlí odkaz ani neodhaduje registrovatelnou
doménu. Každý uzel zachovává odkaz, název, hostname a popis. Strom používá
sémantické vnořené seznamy označené „Hlavní domény“ a „Poddomény“.
Statický náhled i dynamický loader používají totožná pravidla. Veřejný JSON
zůstává plochý a kompatibilní; ostatní sdílené seznamy se tím nemění.
Na stránkách s novým runtime změna vyžaduje publikovat pouze knihovnu; starší inline loader potřebuje jednorázový
přechod na nový runtime. Zápisové a recovery hranice se nemění.

Veřejné stránky používají relativní prefix `/_shared/<content-host>/` pro
`styles/<sha256>.css`, `layout.css`, `runtime.js`, `bindings.json` a
`artifacts/<uuid>/latest.json`. Worker je mapuje na stejné
soubory knihovny ve svém asset bindingu; neprovádí síťový fetch na obsahovou
doménu a nevytváří druhou kopii obsahu. Změna vydané knihovny se proto projeví
stejně jako dříve, bez závislosti stránky na DNS cache jiné poddomény. Kanonické
adresy na `content` zůstávají dostupné pro přímé použití a zachovávají veřejné
CORS. Logo z kanonického JSON se při načtení přepíše na stejnou interní cestu.

Přístup je omezen na hostnames přesného vydání a na CSS layoutu, společný
runtime, konfiguraci, runtime JSON prvků a obrazové PNG soubory pojmenované hashem. Jiný hostname, další cesta či
index jiného webu se touto cestou nezpřístupňuje. Request z neznámého hostname
je nadále odmítnut. Náhledy rozumějí kanonickým i relativním adresám a zobrazují
přesné soubory vydání bez externí sítě.

Při samostatném publikování používající stránky příprava ověří, že aktivní
výchozí vydání obsahuje JSON vybraných prvků. Pokud chybí, zobrazí pokyn nejprve
publikovat knihovnu. Přesná CSS závislost vzniká při sestavení stránky a přidá
se pod obsahovým hashem; existující soubory knihovny a ostatních webů se nesmějí
přepsat. Schvalování kontroluje přesnou cestu, hash, velikost a typ přidaného CSS.
Samotné plné lokální sestavení může nadále obsahovat stránky i knihovnu společně.

Tři dříve připojené aliasy `www.proofofidea.cz`, `www.antoninmicka.cz` a
`www.tonymicka.cz` přesměruje Worker pomocí HTTPS 308 na příslušnou hlavní adresu,
včetně cesty a query. Přesměrování platí jen tehdy, když je hlavní hostname
součástí konkrétního vydání; pokud je alias sám explicitním webem vydání,
zachová jeho vlastní obsah. Nejde o obecné povolení dalších poddomén ani změnu
DNS nebo Worker Custom Domains.
