<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->
# ADR 0092 — Výsledky odvozené z neměnných commitů

Datum: 27. 12. 2026. Stav: **implemented**, ověřeno testy a měřením na kopiích
projektů; čeká na review a živé ověření. Navazuje na ADR 0003 a 0050
a na [audit z 27. 12. 2026](../performance-blocking-audit-2026-12-27.md),
dávka AUDIT-B8.

## Problém

Otevření projektu, publikace, monitoring i dotaz IDE při každém čtení znovu
načetly a ověřily tentýž commit, často pod zámkem journalu.

## Rozhodnutí

1. `spikes/validated_commits.py` drží v paměti procesu výsledky, které závisí
   jen na přesném commitu a na načtené verzi validátorů: tabulku souborů,
   metadata, reportingové a publikační záznamy, definice monitoringu a bajty
   `project.json`.
2. Klíčem je repozitář (cesta a identita adresáře `.git`), úplné ID commitu
   a druh výsledku. Limit je 128 položek a 64 MiB; nejstarší se odstraní.
3. Souběžní čtenáři čekají na jeden výpočet, nejdéle do svého termínu. Chyba
   se neukládá a další čtenář výpočet zopakuje.
4. Obsah souborů se trvale nedrží. `CommitFiles` čte bloby podle ověřených ID
   až při použití a po malém počtu čtení přejde na hromadné.
5. Repozitáře s `refs/replace`, grafts, shallow historií nebo reftable se
   neukládají, protože ID commitu v nich neurčuje obsah a předky jednoznačně.

Cache není autorita ani druhý index. Živě se dál ověřuje oprávnění, privacy
hranice, HEAD, větev, pracovní `project.json`, vlastnictví journalu
a nedokončené operace. Zápis (`transact`) cache k ověření kandidáta nepoužívá.

## Publikační čtení

Zámek journalu se drží jen při připnutí HEAD a nativních dokladů. Validace běží
mimo něj a na konci se znovu ověří HEAD, pending operace a oprávnění. Zápis
souběžný se čtením proto projde a čtenář dostane odmítnutí, ne starý stav.
Předky ověřuje jeden `rev-list`, doklady dvě volání `cat-file --batch`; dál se
porovnávají přesné bajty, režim souboru a cesta z původního receiptu.

## Pozastavený příjem RSS

Příjem s neznámým výsledkem se podle ADR 0076 a 0082 sám neopakuje. Nově je to
vidět u zdroje včetně času a akce pro uvolnění a plánovač takovou vazbu
nepovažuje za splatnou. Pravidlo výslovného uvolnění se nemění.

## Crash boundaries

Cache nemá trvalý stav. Po pádu nebo restartu vznikne znovu z Gitu; journal,
index, záměry publikace ani místní databáze monitoringu nemění formát ani
obnovu.

## Odmítnuto

- Uložit výsledky na disk: vznikla by další vrstva k obnově a zneplatnění.
- Držet všechny soubory v paměti: jeden velký projekt má přes 200 MB.
- Odpověď IDE „beze změny“: po odstranění opakované validace nepřináší
  měřitelný užitek a vyžadovala by změnu protokolu.

## Omezení

První čtení nového commitu dál stojí plné ověření. U největšího měřeného
projektu jde asi o 2,7 s po každém zápisu.
