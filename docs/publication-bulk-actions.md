<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->

# Hromadná kontrola a aktualizace webů

V Projekt → Výstupy → Webové stránky otevřete záložku **Hromadné akce**.
Seznam zahrnuje hlavní weby, samostatné candidate stránky a sdílenou knihovnu
aktuálního publikačního celku. Soukromé hold stránky se nenabízejí.

1. Použijte **Vybrat vše**, případně označte jednotlivé weby.
2. **Zkontrolovat vybrané** sestaví aktuální návrh do dočasného adresáře a
   porovná soubory s přesným aktivním vydáním Workeru. Projektové soubory,
   schválení ani veřejné nasazení tím nezmění.
3. Stav rozlišuje **Aktuální obsah**, **K aktualizaci**, **Dosud nevydáno**,
   **Stav neověřen** a **Nedostupné**. U ověřených výsledků zobrazí počet
   odlišných souborů. Změna kódu Workeru se také nabízí k aktualizaci.
4. **Vybrat k aktualizaci** označí změněné a dosud nevydané weby z poslední
   kontroly. Výběr lze dál upravit. Společnou knihovnu je možné vydat zároveň
   s používajícími stránkami.
5. **Aktualizovat vybrané** uloží rozpracovanou stránku/konfiguraci standardním
   editorem, připraví společné přesné vydání a zobrazí jedno potvrzení s výčtem
   všech vybraných hostnames a počtem souborů. Rozpracovanou knihovnu je třeba
   předem uložit jejím editorem. Zrušení potvrzení nezpůsobí deployment.

Aktualizace má jedno schválení a jeden provider dispatch. Nevzniká série
nezávislých nasazení každé stránky. Nevybrané weby se převezmou bajt po bajtu
z aktivního vydání. Zachovává se dosavadní výjimka pro přidání přesného
immutable CSS do nevybrané knihovny, pokud je vybraná stránka potřebuje.
Při vydání knihovny zůstávají dostupné starší hashované CSS závislosti.
DNS ani připojení Custom Domains se touto akcí nemění.

## Význam kontroly

Kontrola porovnává vlastní soubory domény s aktuálním návrhem a hash kódu
Workeru s identitou aktivního vydání. Změny měnitelných společných prvků
zachytí kontrola knihovny; shoda samotného HTML stránky není důkaz shody
všech jejích budoucích dynamických závislostí. Proto seznam zahrnuje i knihovnu.
Zachované starší immutable styly nezpůsobují trvalé hlášení změny knihovny.
Kontrola neověřuje DNS, dostupnost všech veřejných HTTPS adres ani skutečné
nasazení připravené konfigurace návštěvnosti; ty mají samostatné přehledy.

Výsledek se nevydává za aktuální, pokud se při kontrole změnil provider nebo
projekt. Nedostupný provider a nedohledatelná baseline jsou přiznané jako
nedostupné/neověřené. Kontrola nepřepíná publikační autoritu, neopakuje
rozpracované deploymenty a nepřepisuje lokální text editoru.

Hromadný přehled si drží samostatnou revizi přečtené inventury. Čtení nového
návrhu nesmí posunout write revizi starého editoru. Před novou jednotlivou i
hromadnou publikací se porovná revize projektu. Novější revize může vzniknout
i vytvořením vydání nebo jinou projektovou operací, bez editace v jiném okně.
Čistý editor se před přípravou automaticky znovu načte, včetně konfigurace,
stránek a zachování vybraného webu i hromadného výběru. Během této obnovy je
panel dočasně inertní. Při neuložené konfiguraci, stránce nebo knihovně se
obnova odmítne a text zůstane zachovaný. Backendové CAS kontroly se nemění.
Rozpracované publikování se tímto postupem neobnovuje ani nerebasuje; vždy
se používá jeho původní identita a stavový postup. Po úspěšném vydání se čistý editor znovu načte. Pokud během
publikování vzniknou další neuložené změny, automatické znovunačtení je nesmaže.

## Přerušení a obnova

Rozpracovaný pokus zachovává původní výběr, operation ID a potvrzený digest.
Po obnovení panelu jej ukáže **Ověřit rozpracovanou akci**. Toto tlačítko
pouze načte stav a může provést existující read-only reconciliation.
Původní potvrzená, ale dosud neodeslaná akce se dokončuje se stejnou identitou;
UI předloží její původní výběr, nikoli nově zaškrtnuté weby. Nejasný výsledek
se znovu nenasazuje. Standardní ovládání umožňuje zrušit neodeslaný pokus nebo
výslovně uzavřít neověřený výsledek podle ADR 0091.

Nevzniká nový persistentní writer. Rozšíření `publication_scope` přijímá buď
původní `hostname`, nebo seznam `hostnames`, a připíná stejnou baseline.
Společná generace dál používá Workspace Git/CAS/journal, build receipt a přesný
manifest. Pád před Git commitem obnoví journal; po commitu se doplní index a
receipt stejnou operací. Před publikací se ověří úplná shoda všech zachovaných
souborů a oprávnění. Provider prepared/dispatching/unknown a jeho obnova se
přebírají z [ADR 0091](adr/0091-project-publication-model-a.md).

## Ověřené a zbývající hranice

Backend testy pokrývají porovnání bez Git zápisu, aktualizaci stránky a knihovny
jedním vydáním, zachování všech nevybraných bajtů, neplatný a hold výběr,
změněný manifest, stale náhled, zrušení a idempotentní replay. Samostatný test
ukončuje skutečný proces po materializaci, před Git ref a po Git ref; opakuje
stejnou dávku a ověřuje identickou identitu vydání i nevybrané soubory.
Browser testy používají skutečné nativní API a kontrolují společný výběr,
zrušení, jedno potvrzení a jeden upload, obnovení unknown bez druhého uploadu
a ochranu write revize editoru po změně v jiném okně.

Jde o lokální implementaci. Žádné skutečné weby tímto vývojem nebyly nasazeny.

Cílený závěrečný běh backendu, knihovny, workflow, process recovery, nativního
UI, analytics a HTTP admission dokončil 77 testů za 155,170 s: 75 úspěšných,
dva přeskočené. Po posledních úpravách ochrany revize editoru a nezávislého
pozorování rozpracované akce prošly všechny tři browser testy hromadných akcí
za 27,207 s. Ověření zahrnuje i dokončení původní akce při nedostupném rendereru
současného návrhu. Kontrola odkazů, nových souborů a `git diff --check` prošla.
Celá projektová sada nebyla pro tuto navazující změnu opakována; před finálním
předáním PR zůstává plná brána podle AGENTS.md. Commit, push ani PR nebyly
provedeny.

## Revize editoru při souběžném načítání

Odpovědi `shared/list` a `pages/list` nepřepisují write revizi editoru.
Každé načtení je vázané na původní kontext, webový celek, revizi a pořadí
požadavku; po novějším zápisu nebo rozpracování textu se opožděná odpověď
zahodí. Odlišná aktuální revize vyžaduje nové načtení celého editoru.
Jinak mohla pomalá odpověď vrátit revizi před přípravou vydání a následující
Publikovat selhalo ještě před uložením publikačního intentu.

Po potvrzeném nasazení se čistý editor znovu načte jako celek. Rozpracovaný
text zůstává zachovaný; chyba následného načtení nemění potvrzený výsledek
nasazení. Stale příprava dostane konkrétní pokyn k uchování změn a novému
načtení místo obecné chyby obnovy publikování. Recovery hranice podle ADR
0091 se nemění: čtení neopravňuje k opětovnému odeslání neověřené operace.

Po opravě souběžných odpovědí prošel závěrečný cílený běh všech 16 browser
testů knihovny, projektového editoru, hromadných akcí a opožděných načtení.
Dále prošlo 33 backendových testů workflow, hromadných akcí a process recovery.
Plná projektová brána pro předání PR zůstává neprovedená.

## Čekání publikace na HTTP linku

Publikační POST požadavky čekají ve stávající FIFO frontě nejvýše 120 sekund,
včetně čekání na Web Lock jiného okna. `publicationRequest` nadále omezuje
celou cestu (frontu, přenos i případný potvrzený server-busy retry) na svých
120 sekund; jeho AbortSignal může čekání ukončit dříve. Ostatní HTTP požadavky
si ponechávají pětisekundovou frontu. Na místním projektu trvalo samotné
validované načtení snapshotu 5,758 s, takže původní pěti sekundový limit mohl
odmítnout další publikaci ještě před odesláním.

Úprava adaptuje existující browser admission a jeho časový rozpočet, nevytváří
další frontu ani persistenci. Požadavek si ponechá původní tělo a místo ve FIFO;
zůstává limit 64 požadavků a vlastnictví linky až do EOF. Vypršení před
odesláním je `not-started`; po odeslání platí dosavadní `unknown` a obnova
původní operace podle ADR 0091. Hranice filesystem/Git/index/journal a jejich
recovery se nemění. Tato změna nezrychluje validaci projektu.
