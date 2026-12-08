<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->
# Workspace file bridge

## Aktualizace od verze 0.4.1

Rozšíření při spuštění a od 0.5.8 poté každou minutu kontroluje verzi
na připojeném backendu Workspace. Novou verzi nabídne tlačítkem
**Aktualizovat**; bez kliknutí ji neinstaluje. Ruční kontrolu spustí
**Workspace: Zkontrolovat aktualizace rozšíření**, nezávisle na Auto Sync.
Po instalaci nabídne **Obnovit okno**. Obnovení lze odložit, běžící verze
a synchronizace pokračují do obnovení okna.

Od verze 0.5.0 se nová verze instaluje bez potvrzení. Aplikační nastavení
**Workspace bridge → Auto Update** to může vypnout, aktualizace se pak jen
nabídne. Obnovení okna se potvrzuje vždy. Zdroj spustitelného kódu je připojený důvěryhodný backend Workspace,
nikoli Marketplace. Balíček neobsahuje párování ani credentials a instaluje
se do profilu běžícího IDE. SecretStorage, mapování a schránky se zachovají.

Backend i rozšíření musí tuto funkci podporovat. Verzi 0.4.0 a starší je
nutné jednou aktualizovat ručně přes VSIX; bez updateru se samy neaktualizují.
Původní schema-v1 připojení automatické aktualizace nepodporuje. Při selhání
otevřete výstup **Workspace bridge** a použijte ruční kontrolu. Aktualizace
neprovádí downgrade ani instalaci stejné verze.

## Připojení a synchronizace

Připojte lokální VS Code/VSCodium k webovému nebo desktopovému Workspace.
Aplikace připraví VSIX v **Nastavení → IDE a editory**. Po instalaci spusťte
**Workspace: Připojit Workspace**. Tento krok ještě nevyžaduje projekt.

Od verze **0.6.2** příkaz **Workspace: Prodloužit připojení** po potvrzení
prodlouží stejné připojení o 30 dní, i když už jeho platnost vypršela.
Stejnou akci nabízí Workspace v **Nastavení → IDE a editory** tlačítkem
**Prodloužit o 30 dní**. IDE si tam potvrzené prodloužení převezme při další
synchronizaci. Nový VSIX ani nové párování nejsou součástí obnovy;
projekty, složky a čekající zprávy zůstanou zachované. Automatický sync
platnost sám neprodlužuje a odvolané připojení obnovit nelze.

**Workspace: Nastavení projektů** vybere projekty, které chcete propagovat,
a přiřadí jim lokální složku či `.code-workspace` a Git repozitář.
**Workspace: Přiřadit projekt v IDE** změní cíl jednotlivého projektu.
Přiřazení lze spravovat také v tabulce na stránce Workspace; lokální cíl
potvrdíte v IDE. Jeden editor synchronizuje více samostatných projektů.
Nastavení **Workspace bridge → Auto Sync** umožní vypnout automatický sync.
Od verze 0.2.4 sync také obnoví změněné zadání již přiřazeného schema-v2
projektu při zachování cílového repozitáře a instrukcí. Nejprve doručí
čekající zprávy pod původní revizí; nová revize dostane vlastní schránku.
Viditelné původní TODO se otevře v nové revizi. Staré soubory i receipts
zůstávají zachované. Restart dokončí rozpracované mapování bez nového
párování; změna cíle či odvolání přístupu se automaticky neobchází.
Zprávy vytvořené ve staré schránce po přepnutí vyžadují ruční posouzení.
Aktualizace exportu sama nevkládá nové zadání do běžící konverzace agenta.

**Workspace: Otevřít komunikační soubory** nabídne projekt, otevře jeho TODO
a zkopíruje cestu ke složce mimo Git. Ta obsahuje TODO.md, INSTRUCTIONS.md,
snapshot.json, inbox/ a receipts/. Zprávy vytvoří příkaz **Workspace: Odeslat
výsledek nebo dotaz** nebo obyčejný zápis JSON podle instrukcí. Dokončení je
návrh k posouzení ve Workspace. Automatický sync běží po 10 sekundách
u všech lokálně přiřazených projektů a obnoví se po restartu IDE.

VSIX obsahuje přístupový údaj: nesdílejte jej ani nevkládejte do Gitu,
po instalaci ho smažte. Přístup lze ve Workspace odvolat pro celý editor
nebo pro jednotlivé mapování. Credentials jsou v SecretStorage. Soukromou
CA lze vybrat při připojení; TLS validace se nevypíná. Starší projektové
VSIX schema-v1 zůstávají podporované. V jednom profilu je aktivní jedno
připojení Workspace, obsahující více projektových mapování.

Instalace a aktivace jsou ověřené na Linux ARM64 v izolovaných profilech
VSCodium 1.105.17075 a VS Code 1.144.0. Windows a macOS vyžadují samostatné ověření. Webový Workspace funguje přes HTTPS, rozšíření běží
v lokálním IDE. Remote SSH, WSL a browser-only IDE nejsou podporované.
Bridge nespouští coding agenta ani mu automaticky nepřidává práva k souborům.

Od verze 0.2.2 se přechodná odpověď `503 server busy` opakuje nejvýše třikrát
s odstupem 250, 500 a 1000 ms. Trvalé vytížení se zobrazí jako chyba;
jiné HTTP chyby ani nejasné síťové selhání se automaticky neopakují.

Od verze 0.5.11 se selhání hlášení nedostupnosti do Workspace zapíše do
výstupu Workspace bridge; původní chyba spojení se zobrazí jako dosud.

Od verze 0.5.10 rozšíření posílá protokolovou verzi
(`X-Workspace-Bridge-Protocol: 1`). Vytížení, zastaralý report a čekání na
review rozpoznává podle strojového kódu odpovědi. U staršího backendu, který
kód neposílá, použije dosavadní text. Nekompatibilní protokol hlásí backend
odpovědí 426 a uvede, zda aktualizovat Workspace, nebo rozšíření. Aktualizace
rozšíření zůstává dostupná vždy. Propojení vytvořené novějším Workspace
(neznámé schéma pairing) se hlásí jako potřeba aktualizovat rozšíření. Kontrakt:
[kompatibilita verzí](../../docs/version-compatibility.md).

Od verze 0.2.1 se při restartu aktualizovaného desktopu automaticky obnoví
jeho adresa z lokální podepsané discovery. Uložené projekty a credentials
zůstávají zachované, včetně propojení vytvořených starší verzí. Obecný VSIX
bez pairing.json lze použít pro aktualizaci stejného profilu bez párování.
Při vypnutém desktopu stav ukazuje čekání na spuštění; Auto Sync opakuje pokus
každých 10 sekund. Odvolání a 30denní expirace zůstávají platné. Podrobný
postup a omezení: docs/ide-file-bridge.md ve zdrojovém repozitáři.

## Panel Workspace od verze 0.3.0

Po aktualizaci stejného profilu použijte **Developer: Reload Window**.
V activity baru otevřete **Workspace**: čtyři pohledy zobrazují **Úkoly**,
**Zprávy**, **Podklady** a **Pravidla agentů**. U úkolů lze filtrovat otevřené
položky a otevřít bezpečný detail s checklistem a závislostmi. Akce úkolu
nabízí zprávu, dotaz, částečné splnění checklistu nebo návrh dokončení.
Na projektu lze odeslat obecnou zprávu bez úkolu. Rozpracovaná zpráva se při
změně revize během psaní zachová jako neodeslaný koncept.

Podklady a exportovaná pravidla jsou výchozím stavem vypnuté. Člověk je
povolí zvlášť pro projekt v **Workspace → Nastavení → IDE a editory →
Podklady a pravidla**. IDE credential si toto oprávnění nemůže přidělit.
Při zachování stejného lokálního cíle sync převezme nové mapování; při
změně cíle je nutné nové potvrzení. Aktualizujte také backend Workspace.

Podklady ukazují dokumenty odkazované vybraným úkolem; příkaz **Workspace:
Zobrazit všechny podklady** rozšíří katalog. Otevírá se ověřená UTF-8 kopie
s neutrální příponou `.txt` mimo Git, nejvýše 1 MiB na soubor. Binární,
local-only a neplatný obsah se nevydává. Historie zpráv je omezená na 100
položek a velikost panelu; starší záznamy zůstávají v bridge databázi.

Pravidla Workspace musí mít tag `agent-rules`. Markdown má projektový rozsah.
Strukturovaný JSON může vypadat takto:

```json
{"schema":"fpw-agent-rules-v1","scope":{"kind":"directory","path":"src"},"body":"Používej existující komponenty."}
```

Další scope jsou `{"kind":"project"}` a `{"kind":"task","task_id":"TASK-01"}`.
Panel přidá lokální AGENTS.md z ověřeného repozitáře. Žádný AGENTS.md nepřepisuje.
**Workspace: Zkopírovat předání úkolu a pravidel** uloží neměnné kopie a manifest
`fpw-ide-context-v1`, potom zkopíruje jeho cestu. Rozpory pravidel zůstávají
viditelné bez automatické priority. Manifest má privacy `local-only`;
nevytváří souhlas s externím LLM ani nespouští agenta.

Návrhy posuzuje člověk ve Workspace v přehledu zpráv připojení. Může přidat
poznámku, přijmout nebo odmítnout. Dokončení a checklist zapisuje jediný
nativní writer až po ověření původního HEAD. Zastaralý návrh se neaplikuje;
částečný checklist nedokončí celý úkol. Při přerušení review je dostupná
obnova stejné operace. Výsledek se vrací do panelu IDE po synchronizaci.

## Fronta od verze 0.4.0

Workspace připraví neměnný balíček fronty přes **Předat frontu do IDE**.
Povolte export podkladů v aktuálním mappingu; následně synchronizujte IDE.
Pohled **Fronta úkolů** ukazuje vedle sebe připravenost, agentní hlášení, ruční
žádost a lidské přijetí a dávku rozbalí na podúkoly. Ikona ✓ odešle ruční žádost
o potvrzení, kterou uzavřete ve Workspace; úkol sama nedokončí. Podrobně viz
[předání fronty](../../docs/ide-queue-handoff.md). Předání agentovi kopíruje cesty
manifestu a AGENT.md. Agent hlásí splnění ordinary-file zprávou; oprávněný
člověk ji přijímá ve Workspace. Doručení není dokončení.

Podklady se ověřují hashy a znovu používají z pinned exportní cache přes
hardlink, bezpečný symlink nebo copy fallback. Nepropojují se s pracovními
soubory Workspace. Balíček se kvůli změně plánu tiše nepřepisuje a mapping
s aktivním packetem se automaticky nepřipíná na jiný commit.
Podrobný postup, completion schema a recovery: `docs/ide-queue-handoff.md`
v projektu Workspace; architektonické hranice: ADR 0062.

Od verze 0.5.2 ukazuje strom úkolů a fronta také pracovní stav z plánu
(Plánováno, Probíhá, Vyřešeno, Selhalo, Dokončeno, Odloženo) a režim SUM.
Stav se upravuje ve Workspace přes editor položky; synchronizace jej
přenese do IDE. Zprávy agenta, připravenost a lidské přijetí se zobrazují
odděleně. Zastaralý balíček ukazuje poslední známý stav, nikoli potvrzení
aktuálnosti. Po instalaci aktualizace znovu načtěte okno IDE a synchronizujte.

Ve verzi 0.5.3 je ve zprávách dostupná volba **Probíhá**, také bez checklistu.
Po přijetí ve Workspace synchronizace zobrazí pracovní stav v detailu,
stromu i frontě. Hlášení zahájení neznačí splnění. U SUM skupin hlaste práci
na podúkolu. Dokončení a důkazy se nadále posílají samostatně.

Od verze 0.5.4 se u závislých úkolů rozlišuje zahájení a dokončení. Zahájit
lze po Vyřešeno/Dokončeno všech předpokladů s nejvýše jedním Probíhá.
Dvě probíhající nebo libovolná nevyřešená závislost start blokují. Dokončení
stále čeká na potvrzené splnění všech závislostí.

Ve verzi 0.5.5 má pohled **Fronta úkolů** vedle ✓ také ikonu ▶ **Ručně
navrhnout zahájení (Probíhá)**. Je dostupná jen u aktuální, nezablokované,
zahajitelné položky, která ještě neprobíhá a není skupinou SUM. Odešle
`kind: progress` s `reported_by: user` a připnutým balíčkem, bez checklistu
a důkazů. Úspěch se hlásí jen při doručeném receiptu `received`, jinak
zpráva zůstává v inboxu ke kontrole.

Od verze 0.5.6 Workspace zahájení (Probíhá bez checklistu) přijímá
automaticky, bez potvrzení uživatelem. Platí to pro ▶ ve frontě, volbu
Probíhá ve zprávách i pro hlášení agenta. Pokud zahájení nejde přijmout,
třeba kvůli mezitím změněným závislostem, IDE to ohlásí a zpráva čeká
na posouzení ve Workspace. Dokončení, částečný checklist a dotazy dál
potvrzuje člověk.

## Jedna fronta a projekty v IDE od verze 0.6.0

Pohled **Fronta úkolů** ukazuje frontu projektu otevřeného v tomto okně
a pod ní položku **Všechny úkoly ve frontě**. Ta obsahuje jeden sloučený
seznam úkolů ze všech přiřazených projektů ve společném pořadí, které spravuje
Workspace. Každý řádek uvádí projekt a nabízí jeho akce (▶ zahájení,
✓ ruční žádost, předání agentovi). Ty se vždy odesílají v rámci připnutého
balíčku daného projektu. Pořadí se v IDE nemění. Starší Workspace bez
společného pořadí řadí položky po projektech a v popisu to uvádí.

**Workspace: Přepnout projekt** (ikona ⇄ v záhlaví pohledů) vybere projekt
pro panel tohoto okna. Volba **Všechny projekty** zobrazí jen sloučený seznam.
Volba **Podle otevřené složky** vrátí automatický výběr. U projektu otevřeného
jinde nabídne jeho otevření zde nebo v novém okně.

**Workspace: Vytvořit projekt v IDE k projektu Workspace** vytvoří lokální
projekt k existujícímu projektu Workspace. Nabídne klon Git repozitáře
do nové složky, výběr existující složky nebo `.code-workspace`, nebo nový
prázdný repozitář. Klon nečeká na interaktivní zadání hesla. Pro soukromý
repozitář použijte credential helper nebo SSH agenta. Po potvrzení se projekt
přiřadí, synchronizuje a nabídne se jeho otevření.

Při více otevřených oknech synchronizuje na pozadí jen jedno z nich. Ostatní
okna zobrazují jím uložené soubory a stav. Ruční **Obnovit** funguje v každém
okně, a pokud synchronizace právě běží, počká na její výsledek.
Odpověď `503 resource busy` se u čtení opakuje. Projekt se pak označí jako
**Zaneprázdněné · poslední známý stav**, nikoli jako nedostupný, a další
pokus se odloží až na 60 s. Rozhodnutí a hranice popisuje
[ADR 0090](../../docs/adr/0090-ide-unified-queue-and-window-coordination.md).
Sloučené pořadí vyžaduje také aktualizovaný backend Workspace.

## Ikony stavů od verze 0.6.1

Strom **Úkoly** a **Fronta úkolů** odlišují pracovní stav z plánu ikonou
v barvách motivu: Plánováno ○, Probíhá ▶ (modrá), Vyřešeno ✓ (zelená),
Dokončeno ✔ (plná, zelená), Selhalo ✕ (červená), Odloženo ‖ (šedá).
Neznámý stav má otazník, nikdy ikonu Plánováno. Ve frontě mají přednost
problém hierarchie (varování), přijetí uživatelem (Dokončeno) a pozastavení
(‖, žlutá). Textový popis stavu zůstává u položky beze změny.
