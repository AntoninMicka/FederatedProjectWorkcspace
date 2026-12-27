<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->

# Velikost projektů a publikačních vydání

Limity jsou ochrana prostředků procesu, nikoli rezervovaný prostor na disku
nebo kvóta konkrétního uživatele. Správce uzlu je nastavuje před spuštěním
backendu. Projekt ani vzdálený požadavek je nemohou zvýšit.

| Oblast | Výchozí hodnota | Nastavení |
| --- | ---: | --- |
| Aktuální projektový snapshot | 256 MiB | `FPW_PROJECT_SNAPSHOT_MIB`, 64–1024 |
| Celé publikační vydání | 64 MiB | `FPW_PUBLICATION_RELEASE_MIB`, 25–256 |
| Jeden projektový soubor | 16 MiB | Beze změny |
| Soubory projektového snapshotu | 10 000 | Beze změny |
| Jeden vybraný PNG v editoru | 8 MiB | Beze změny |
| Jeden publikační asset při čtení | 25 MiB | Beze změny, samostatné omezení |
| Soubory jednoho vydání | 1 000 | Beze změny |

Hodnoty proměnných jsou celá čísla v MiB bez přípony nebo mezer. Limit vydání
nesmí překročit limit projektu. Chybné nastavení zastaví start s názvem
proměnné a přípustným rozsahem; nevrací se tiše k výchozí hodnotě.

Například před spuštěním uzlu v daném shellu:

```sh
export FPW_PROJECT_SNAPSHOT_MIB=512
export FPW_PUBLICATION_RELEASE_MIB=128
```

U služby patří stejné proměnné do prostředí jejího procesu. Po změně je nutný
restart backendu; obnovení stránky v prohlížeči nestačí. Pro původní hranice
PoC lze explicitně nastavit hodnoty `64` a `25`. Nejde o nastavení v GUI ani
o hodnoty uložené v `project.json`.

Projektový snapshot zahrnuje aktuální soubory pod `artifacts/` a `registries/`,
včetně zdrojových obrázků a zachovaných odvozených vydání. Nezapočítává celou
historii Gitu. Čtení Git stromu ověří součet před načtením blobů; stejné
nastavení používá sémantická validace zápisu. Jednotlivé limity se nenásobí:
celý snapshot musí vyhovět součtu i limitu každého souboru.

Vyšší hranice umožňuje načíst více bajtů do paměti. Snapshoty a generování
jsou stále materializované v paměti, nikoli streamované. U různých uzlů může
být politika odlišná: menší příjemce větší projekt odmítne. Limity importní
dávky, síťových přenosů a Git bundle zůstávají samostatné; toto není záruka
přenosu každého většího projektu přes stávající transport.

## Identita, zápis a obnova

Reuse: stávající Git reader, validátor snapshotu, release manifest a native
CAS/journal. Adapt: jediná validovaná politika při startu procesu. Reject:
neomezené velikosti, nastavení dodané projektem a zvýšení limitu jednoho assetu
spolu se součtem vydání. Nová persistentní vrstva ani schéma nevznikají.

Hranice obnovy podle [ADR 0091](adr/0091-project-publication-model-a.md#persistence-a-obnova)
se nemění. Změna limitu nemění bajty, hashe ani identitu existujícího vydání.
Pokud se limit sníží pod velikost dat, čtení/validace/recovery se zastaví;
žádný artefakt se kvůli tomu nemaže ani nezkracuje. Správce musí obnovit
dostatečné nastavení a pokračovat původním operation ID. Před commitem
nadále rozhoduje journal, po commitu je index obnovitelný z HEAD. Vyšší limit
není veřejné schválení ani oprávnění k deploymentu.

## Lokální ověření

Prošlo 73 cílených testů v modulech `test_resource_limits`, `test_storage`,
`test_metadata`, `test_publication_pages`, `test_project_publication`
a `test_publication_cms`. Kontrolují neplatná nastavení, hranice, stejné
limity ve čtecích a zápisových cestách, oddělené omezení jednoho souboru,
zachování manifestu a původní publikační/recovery scénáře.

Při obsahovém review prošel i skutečný projektový snapshot 94,9 MiB
a celé nativní místní vydání 43,7 MiB. Kontrolní čtení se starým profilem
64/25 MiB oba výsledky odmítlo; vyšší politika nezměnila jejich obsah.
Nejde o důkaz nasazení nebo akceptace na jiném uzlu. Úplná testovací sada
po této změně nebyla spuštěna.
