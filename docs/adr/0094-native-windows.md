<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# ADR 0094 — hranice nativního desktopu pro Windows

Datum 31. 12. 2026. **Navrženo k review (designed).** Podklad pro WIN-01.
Rozšiřuje návrh [ADR 0013](0013-m1-stack.md). Do přijetí a samostatného
ověření Windows se rozsah podporovaných platforem nemění.

## Kontext

Uživatel požaduje samostatný lokální uzel bez WSL a bez závislosti na
vzdáleném serveru. [Audit](../windows-native-audit.md) ukázal, že desktop
načítá unixové služby i pro funkce, které při startu nepoužívá. Přímé
závislosti na POSIX se týkají i bezpečného čtení, obnovy a souběhu.
Samotné zabalení Pythonu tyto překážky neřeší.

## Navržené rozhodnutí

První cílová konfigurace je běžný uživatelský účet na Windows 11 x64,
lokální NTFS a jeden aplikační backendový proces. Síťové disky, další
souborové systémy a běh jako služba vyžadují zvláštní ověření.

1. **Zachovat společné jádro.** Desktop i server používají stejné validátory,
   `Workspace`, Git CLI, SQLite journal a index. Zachovat PySide6, Qt WebEngine
   a autentizované loopback HTTP. Unixový transport načítat jen při explicitní
   volbě. Nepřidávat druhý backend ani další IPC bez doložené potřeby.
2. **Oddělit operace podle chování.** Doménová služba určí požadovaný režim
   zámku, čekání a typ přístupu. Platformní implementace zajistí zámek,
   ověření vlastníka a přístupu, otevření bez úniku z kořene, trvalou náhradu
   souboru a umístění stavu uzlu. Rozhodnutí o oprávnění k projektové akci
   zůstává v aplikační vrstvě. Neznámé oprávnění nebo chybějící bezpečný
   způsob zápisu musí operaci zastavit před změnou dat.
3. **Izolovat volitelné služby.** Validace dokumentu musí fungovat bez
   importu linuxového runneru. Bez ověřené izolace nelze spustit výpočet
   ani přímým požadavkem na API. Nedostupná metrika neblokuje editor.
   Uživateli zobrazit konkrétní omezení.
4. **Kontrolovat přenositelnost před materializací stromu.** Posoudit názvy
   všech cest vůči cílovému svazku před prvním zápisem. Při kolizi vrátit
   dotčené cesty. Automatické přejmenování by měnilo vazby a historii.
   Zachovat možnost číst platný linuxový projekt na původní platformě.

## Obnova a souběh

Platí všechny hranice [ADR 0003](0003-coordinated-operation.md) a pravidla
[ADR 0050](0050-bounded-http-monitor-concurrency.md). Na NTFS navíc ověřit
selhání náhrady při otevřeném cíli a přerušení mezi náhradou a potvrzením
trvanlivosti. Při nejistém výsledku ponechat journal pro kontrolu skutečných
bajtů a HEAD. Neposouvat větev na základě pouhého pokusu o zápis.
Při již posunuté větvi ověřit uložené ID kandidáta a obnovit index bez
duplicitního commitu. Souběžný čtenář nesmí dostat zastaralou projekci
jako aktuální. Pád procesu nedokládá odolnost proti výpadku napájení.

## Posouzené možnosti a důsledky

- **Převzít** koordinaci a testovací scénáře uvedené v [katalogu](../../REUSE_CATALOG.md)
  a [auditu](../windows-native-audit.md). Druhá implementace zápisů by musela
  udržovat totožná pravidla obnovy a řešení konfliktů.
- **Adaptovat** `Journal.lock` a `bounded_flock` nad společným rozhraním pro
  sdílený, výhradní a neblokující přístup. Zachovat kódy obsazených prostředků
  a oddělit je od chyb oprávnění. Nejprve ověřit shodu na Linuxu.
- **Odmítnout** vypnutí kontrol podle platformy. [Rozšíření editoru](../../extensions/workspace-bridge/bridge.js)
  již rozlišuje Windows u POSIX režimů a [fronta](../../extensions/workspace-bridge/queue.js)
  u synchronizace adresářů. Vynechání těchto kroků nedokládá ochranu lokálního
  stavu ani trvanlivost projektového zápisu.

Otevřené zůstávají volba vazby na Win32, důkaz trvanlivosti na NTFS,
distribuce Gitu, správa tajemství, instalátor a licenční kontrola runtime.
Před deklarací podpory vyžadujeme [akceptaci konkrétního balíčku](../windows-native.md)
a výslovný seznam omezení včetně dostupnosti volitelných služeb.
