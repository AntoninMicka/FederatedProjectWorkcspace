<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# WIN-01 — audit přenositelnosti desktopu

Statická kontrola z 31. 12. 2026 vychází z `develop` na `cafa4ea` (PR #185).
Větev `feature/win01` na `573a4dd` přidala pouze původní návrh a odkaz.
Jde o samostatný podklad k [návrhu ADR 0094](adr/0094-native-windows.md).
Bez exportu Workspace nebyla ověřena revize zadání ani jeho akceptace.
Desktop a testy na Windows nebyly spuštěny.

## Proč desktop nedojde k otevření okna

[Desktop](../spikes/desktop.py) načítá služby na úrovni modulu ještě před
importem PySide6 ve spouštěcí funkci. Při čtení importů jsou patrné čtyři
nezávislé překážky. Oprava té první pouze odkryje další.

1. `desktop_management` načítá [request_ownership](../spikes/request_ownership.py),
   který přímo importuje [fcntl](https://docs.python.org/3/library/fcntl.html).
   Totéž dělá mimo jiné administrace a journal.
2. `desktop_management → desktop_ui → document_patterns → julia_computation`.
   [Šablony](../spikes/document_patterns.py) potřebují validátor deskriptoru.
   [Výpočetní modul](../spikes/julia_computation.py) přitom načte i unixový
   [resource](https://docs.python.org/3/library/resource.html). Oddělit validaci
   od spuštění výpočtu. Vypnuté tlačítko v UI tento import nevyřeší.
3. [Profil](../spikes/user_profile.py) importuje [pwd](https://docs.python.org/3/library/pwd.html)
   pro výchozí údaje účtu. Zobrazované jméno oddělit od identity pro kontrolu přístupu.
4. [Lokální API](../spikes/local_api.py) importuje `UnixStreamServer` a definuje
   `UnixAPI` bez podmínky. Desktop volá `running_api('http', ...)` na
   `127.0.0.1` s dynamickým portem. Unixovou větev se `SO_PEERCRED` lze izolovat.

Po importech následuje v desktopu kontrola `os.geteuid()`, výběr cesty uzlu
a příprava služeb. První kontrola portu má proto zvlášť ověřit import,
start pod běžným účtem, obsluhu požadavku a čisté ukončení.

## Rozsah přímých závislostí

Počet souborů s alespoň jednou textovou shodou v Pythonu. Sloupce zahrnují
i pomocné moduly a vložené skripty. Řádky se překrývají. Pro opakování
v PowerShellu dosaďte výraz do `$pattern` a spusťte
`@(rg -l -g '*.py' $pattern spikes).Count` a obdobně pro `tests`.

| Výraz pro rg | spikes | tests |
| --- | ---: | ---: |
| `^import fcntl` | 21 | 8 |
| `os\.get(e)?uid\(\|\.st_uid\b` | 66 | 3 |
| `os\.O_NOFOLLOW` | 57 | 1 |
| `os\.O_DIRECTORY` | 22 | 0 |
| `os\.fchmod\|os\.chmod\|\.chmod\(` | 14 | 36 |
| `symlink_to\|os\.symlink` | 0 | 23 |
| `^import (pwd\|resource)` | 3 | 1 |

## Které chování musí port zachovat

| Oblast a podklad | Riziko a ověření |
| --- | --- |
| [Journal](../spikes/journal.py), [HTTP souběh](adr/0050-bounded-http-monitor-concurrency.md) | Dva čtenáři mohou držet sdílený zámek. Zapisovatel musí být vyloučen i napříč procesy. HTTP nesmí čekat na zámek neomezeně. Zachovat rozlišení obsazeného prostředku a neznámého výsledku. |
| [Čtení pracovního souboru](../spikes/working_file.py) | Průchod po komponentách používá `dir_fd`, `O_NOFOLLOW` a porovnání identity po čtení. Ověřit záměnu rodiče během čtení, junction, odkaz a více pevných odkazů. Samotná kontrola textu cesty nestačí. |
| [Administrace](../spikes/administration.py), [uzel](../spikes/project_creation.py), [IDE bridge](../spikes/ide_bridge.py) | Výchozí cesta uzlu respektuje XDG, discovery používá vlastní cestu v domovském adresáři. Sladit ji s editorem i při explicitním `--node`. Ověřit odmítnutí přístupu druhému účtu a zachování soukromí po výměně souboru. |
| [Git a index](../spikes/storage.py), [validace cest](../spikes/metadata.py) | Git již nastavuje `core.autocrlf=false`. Ověřit přesné bajty a české názvy při použití Git for Windows. `safe_path` kontroluje jednotlivé relativní cesty, sama neodhalí dvojici `A.md` a `a.md` ani `NUL.txt`. Ověřit celý strom před zápisem. |
| [Telemetrie](../spikes/node_telemetry.py) | Čtení z procfs může vrátit nedostupnost. Chybějící `os.statvfs` ale vyvolá `AttributeError`, který větev pro disk nezachytí. Ověřit dostupnost UI bez metrik a odlišit chybějící údaj od nuly. |
| [Julia](adr/0057-julia-computation-contract.md), [nasazení LXC](../spikes/lxc_deployment.py) | Linuxový runner vyžaduje bubblewrap a limity prostředků. Bez ověřené izolace výpočet odmítnout. U vzdáleného nasazení oddělit lokální SSH s `/dev/null` od příkazů určených pro linuxový cíl. |
| [Desktop](../spikes/desktop.py), [launcher](../run.sh), [závislosti](../requirements.txt) | Bash a cesta do linuxového venv vyžadují alternativu. Požadavky obsahují PyYAML a Segno, Qt se dodává zvlášť. Ověřit start WebEngine, jeho pomocné procesy, restart a test pádu rendereru, který používá `SIGKILL`. |

## Přenos existujících testů

- [Journal](../tests/test_journal.py) používá ve vloženém procesu přímo
  `fcntl`. Zachovat nezávislý druhý proces a ověřit také uvolnění po pádu.
  [Busy kódy](../tests/test_busy_resource_codes.py) a testy vlastnictví
  [IDE](../tests/test_ide_http_ownership.py) a [projektu](../tests/test_project_http_ownership.py)
  importují `fcntl` při načtení. Oddělit přípravu konfliktu od společných asercí.
- Převzít [scénáře Workspace](../tests/test_workspace.py) pro pád v každé fázi,
  opakovaný pád obnovy, cizí editaci a kolizi indexu po publikaci. Zachovat
  kontrolu HEAD, obsahu, journalu i odmítnutí zastaralého indexu.
- V [testech API](../tests/test_local_api.py) oddělit unixová oprávnění od
  společných HTTP testů. V [měření čtení](../tests/test_immutable_read_cost.py)
  izolovat `resource.getrusage` od funkčních kontrol.
- [CI](../.github/workflows/ci.yml) používá Ubuntu. Navržené pořadí ověření na
  Windows je načtení testů, cílené testy úložiště na NTFS, desktop v grafické
  relaci a [čistá instalace](windows-native.md). U každého vynechaného testu
  uvést důvod a odpovídající důkaz na cílovém systému.
