<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->
# ADR 0093 — Navazující přenos projektů větších než 64 MiB

Datum: 27. 12. 2026. Stav: **implemented**, ověřeno testy a měřením mezi dvěma
izolovanými uzly na jednom počítači; čeká na review a ověření na Omnii.
Navazuje na [ADR 0042](0042-bidirectional-native-git-sharing-sync.md)
a [ADR 0081](0081-complete-project-data-sync.md), dávka AUDIT-B12.

## Problém

Obsahová výměna vždy balí celou historii povolených větví do jednoho Git
bundle. Jakmile balík přesáhne 64 MiB, projekt se přestane synchronizovat,
i když protistraně chybí jediný commit.

## Rozhodnutí

1. **Menší projekty se nemění.** Nový postup se použije, jen když celý balík
   přesáhne 64 MiB, nebo když jej protistrana odmítne poslat kvůli velikosti.
2. Historie se dělí na části po celých commitech, cílově 16 MiB a nejvýš
   25 commitů. Každá část je nativní Git bundle proti commitům, které
   protistrana už má, s vlastním SHA-256 a podpisem uzlu.
3. Části jdou přes nový endpoint `/v1/federation/content-part`. Příjemce je
   ověří a uloží do soukromé karantény mimo projekt.
4. Závěrečný krok je běžná podepsaná výměna podle ADR 0042, ve verzi 4 jen
   s chybějícím rozdílem. **Jen ona mění projekt**; části samy nic nezveřejní.
5. Odesílatel před první částí ověří celý izolovaný export podle ADR 0081.
   Skrytá větev ani obsah `local-only` se proto do částí nedostanou.

**Zamítnuto:** zvýšení limitu, protože problém jen odloží a zvětší data
v paměti; dělení po bajtech, protože část by nešla ověřit před uložením.

## Změna důvěry proti ADR 0081

Příjemce si nově mezi požadavky pamatuje, že commit v karanténě ověřil.
Platí to jen pro refs, které tam sám zapsal po úplné validaci části.
Karanténa je soukromý adresář uzlu, oddělený podle protistrany a projektu.
Závěrečná výměna dál ověřuje podpis, oprávnění, politiku větví a souhrn heads.

## Hranice pádu

| Přerušení | Co zůstane | Pokračování |
|---|---|---|
| Během části | Předchozí části, neúplná se zahodí | Od posledního ověřeného commitu |
| Po poslední části, před výměnou | Úplná karanténa, projekt beze změny | Jen závěrečná výměna |
| Po ověření, před zápisem | Záměr příjemce a karanténa | Obnova podle ADR 0042 |
| Po zápisu, ztracená odpověď | Uložená odpověď | Stejné ID operace, bez druhého zápisu |
| Ztracená karanténa | Projekt beze změny | Jednoznačné odmítnutí a nová výměna |

Postup nemá vlastní journal. Určují jej refs karantény, takže se s ní nemůže
rozejít. Po dokončení se karanténa smaže, opuštěná po 7 dnech. Zrušení se
projeví před další částí.

## Meze a kompatibilita

- Karanténa má nejvýš 2 GiB a na disku musí zůstat 256 MiB volných. Nad limit
  se část odmítne před zápisem.
- Jeden commit se musí vejít do 64 MiB. Větší se odmítne se srozumitelným
  důvodem.
- Limit 500 commitů na ověřovaný head platí i pro první přenos.
- Starší protistrana endpoint nemá. Velký projekt pak skončí viditelnou
  chybou, že je nutné ji aktualizovat; malé projekty fungují dál.

## Ověření

`tests/test_content_parts.py` pokrývá oba směry, rozdíl, divergenci, výpadek
a zrušení mezi částmi, ztracenou odpověď i karanténu, poškozenou část, starší
protistranu, limity a úklid.

Projekt o 130 MiB se přenesl v 8 částech za 49 až 51 s; pozdější změna jednoho
souboru trvala 25,6 s. Testovací proces s oběma uzly přitom měl asi 0,8 GB
paměti. Spotřeba samotné Omnie a doba přes síť změřené nejsou.
