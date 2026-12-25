<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->

# Sdílená knihovna webových prvků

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
   samostatně; změna použití vyžaduje publikování příslušné stránky.
5. Otevřete doménu knihovny a použijte **Publikovat**. Existující workflow
   připraví přesné vydání a vyžádá jedno potvrzení. Ostatní publikované weby
   zachová z aktivního vydání, včetně jejich HTML. Uložení návrhu samo
   nezpůsobí veřejnou změnu.

Po prvním publikování používajících stránek už změna obsahu prvku vyžaduje
publikovat pouze knihovnu. Hlavička či zápatí nahradí první existující HTML
prvek příslušného typu; pokud chybí, vloží se na začátek či konec těla stránky.
Logo se vloží před obsah, seznamy za obsah před zápatí. Styly dědí ze stránky;
nejde o editor libovolných HTML/JavaScript komponent.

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

Worker pro adresy `latest.json` přidává `Cache-Control: no-store`, veřejné CORS
bez credentials a `nosniff`. Ostatní soubory včetně obrazů zachovávají stávající
obsluhu. PNG mají adresy odvozené od hashe přesných bajtů. Loader používá DOM
API a textContent; odkazy přijímají pouze HTTPS bez přihlašovacích údajů.

Soukromý náhled zobrazuje zmrazené návrhové hodnoty bez síťových požadavků.
Náhled konkrétního vydání používá JSON a obrázky uložené v tomto vydání;
nepředstírá, že jde o právě pozorovaný živý obsah knihovny.

## Autorita, oprávnění a obnova

`fpw-publication-shared-library-v1` drží doménu a mapování domén na sloty.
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
