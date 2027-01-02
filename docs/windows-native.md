<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# Nativní desktop pro Windows

**Cílem je plnohodnotný lokální uzel přímo ve Windows.** Uživatel aplikaci
nainstaluje, otevře z nabídky Start a může bez sítě vytvořit projekt, upravit
dokument a prohlížet historii. Pro běh nepotřebuje WSL, Docker, virtuální stroj,
externí server ani ruční instalaci Pythonu a Qt. Po připojení má uzel podporovat
stejné možnosti federace jako linuxový desktop.

**Stav k 31. 12. 2026 — návrh (designed).** [Audit WIN-01](windows-native-audit.md)
vychází z vývojové větve po PR #185. [Návrh ADR 0094](adr/0094-native-windows.md)
vymezuje hranice portu. Podpora Windows zatím není ověřená. Podle [ADR 0013](adr/0013-m1-stack.md)
vyžaduje nová platforma i distribuce vlastní ověření. Prvním navrženým cílem
je Windows 11 x64 na lokálním NTFS.

## Co znamená nativní desktop

Aplikace poběží jako proces Windows a pro práci se soubory, identitou
a oprávněními použije služby Windows. Navrhujeme zachovat Python, PySide6,
stávající nativní editor i sdílené HTML/CSS/JavaScript UI v Qt WebEngine.
Uživatel nepotřebuje externí prohlížeč. Součástí aplikace však zůstane Chromium
včetně pomocných procesů. Požadavek na rozhraní zcela bez Chromia by vyžadoval
samostatné rozhodnutí a posouzení přepisu webových částí do Qt Widgets nebo QML.

## Hranice platformních operací ve WIN-02

[Společné rozhraní](../spikes/platform_ops.py) vybírá
[linuxovou implementaci](../spikes/platform_linux.py) až při volání operace.
Na jiném systému lze načíst modul desktopu. Spuštění desktopu a vytvoření
či připojení journalu se zastaví s `UnsupportedPlatform` před použitím stavu.
Desktop chybu vypíše a vrátí kód 1. Samotný import nedokládá běh GUI.

- Přímé volání `flock` je soustředěné v linuxové implementaci. Volající
  vlastní otevřený soubor nebo deskriptor. Žádají sdílený či výhradní režim
  a volí čekání. [HTTP vrstva](../spikes/request_ownership.py) může čekání
  zakázat a při kolizi předat konkrétní kód obsazeného prostředku.
- Rozhraní pokrývá také synchronizaci adresáře journalu, atomickou náhradu
  souboru, publikaci bez přepsání cíle, výměnu adresářů, kontrolované čtení
  pracovního souboru, výchozí adresář stavu a vybrané kontroly identity.
  Pořadí synchronizace a obnovy určuje dál volající podle ADR 0003.
- Unixový server se načítá pouze pro unixový transport. Modul `resource`
  potřebuje Julia při přípravě limitů výpočtu. Import šablon jej nevyžaduje.
- Mimo tento rozsah zůstávají další přímá použití POSIX oprávnění,
  `O_NOFOLLOW` a synchronizace adresářů v jednotlivých službách. Přidání
  další platformy vyžaduje ověřit i tyto cesty před povolením startu.

Přenosné testy rozhraní lze spustit příkazem
`python -m unittest -v tests.test_platform_ops.PlatformTests`.
Na Linuxu s připravenými závislostmi ověřte navíc skutečné zámky, soubory,
obnovu a obě varianty lokálního API.

```sh
python3 -m unittest -v tests.test_platform_ops tests.test_journal tests.test_workspace \
  tests.test_project_creation tests.test_project_http_ownership tests.test_busy_resource_codes \
  tests.test_user_profile tests.test_local_api
```

## WIN-03 — zámky mezi procesy

Pro zámky používá [implementace Win32](../spikes/platform_windows.py)
[LockFileEx](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-lockfileex)
a `UnlockFileEx` přes standardní knihovnu `ctypes`. Všichni účastníci zamykají
první bajt vyhrazeného souboru zámku, i když je soubor prázdný. Volající
předává synchronně otevřený soubor nebo jeho deskriptor a odpovídá za zavření.
Pouze `ERROR_LOCK_VIOLATION` při žádosti bez čekání překládáme na
`BlockingIOError`. Díky tomu mohou `Journal.lock` a `bounded_flock` zachovat
kódy obsazených prostředků a propagovat chyby oprávnění.

Na Windows s lokálním NTFS a na Linuxu spusťte
`python -m unittest -v tests.test_platform_ops.NativeLockTests`.
Testy ověřují sdílené čtení, výhradní zápis, uvolnění při zavření souboru
a převzetí zámku čekajícím procesem po vynuceném ukončení držitele.
Pro kontrolu kódu obsazeného journalu volají přímo jeho metodu zámku
bez otevření databáze. Uvolnění zámku nevypovídá o dokončení operace.
Start desktopu i běžné otevření journalu ve Windows nadále odmítá
`require_supported()`. Samostatné testy obnovy používají dočasné projekty.

## WIN-03 — náhrada souboru a publikace adresáře

Pro přesun na stejném svazku používáme
[`MoveFileExW`](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-movefileexw)
s `MOVEFILE_WRITE_THROUGH`. Náhrada souboru navíc nastaví
`MOVEFILE_REPLACE_EXISTING`. Při publikaci adresáře rozhodne o kolizi přímo
Windows v rámci přesunu. Ani jedna operace nepovoluje přechod na kopírování
a smazání přes hranici svazku. Výměna dvou existujících adresářů zůstává
nedostupná. Také `rename_new` při vytváření projektu odmítne přesun předem,
protože celý postup vytvoření a obnovy projektu zatím na Windows není ověřený.

### Synchronizace adresáře na NTFS

Funkce `sync_dir` otevře existující adresář přes
[`CreateFileW`](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew)
se zápisovým přístupem a příznaky `FILE_FLAG_BACKUP_SEMANTICS`
a `FILE_FLAG_OPEN_REPARSE_POINT`. Na otevřeném objektu zkontroluje typ
a zavolá [`FlushFileBuffers`](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-flushfilebuffers).
Odmítne soubor i koncový reparse point včetně junction. Kontrola nepokrývá
nadřazené složky cesty. Chybu otevření, kontroly či synchronizace předá
volajícímu. Úspěch tohoto volání na lokálním NTFS sám o sobě nedokládá
trvanlivost změn adresáře při výpadku napájení.

[Testy souborové fáze](../tests/test_windows_storage.py) spustíte na lokálním
NTFS příkazem `python -m unittest -v tests.test_windows_storage`. V izolovaném
dočasném projektu obcházejí vstupní kontrolu podporované platformy.
Používají skutečný SQLite journal, zámky, `fsync` dočasného souboru,
přesun Win32 a synchronizaci adresářů. Chybu `FlushFileBuffers` vyvolávají
v testech cíleně. Ověřené scénáře zahrnují tyto hranice.

- Při otevření cíle bez sdílení pro smazání zůstanou původní bajty i záměr.
  Po zavření cíle lze zápis dokončit.
- Při ukončení procesu před přesunem nebo hned po něm před synchronizací
  adresáře obnova dokončí zápis a opakovaná obnova už nemá práci.
- Při cizí úpravě obnova ponechá její obsah i nevyřízený záměr.
- Selže-li po přesunu synchronizace cílového adresáře nebo adresáře journalu,
  zůstane záměr v SQLite. Obnova znovu provede zápis a synchronizaci.
- Při chybě synchronizace po smazání souboru obnova opakuje synchronizaci
  i v případě, že soubor už chybí. Při další chybě záměr opět zachová.

## WIN-03 — společná obnova journalu, Gitu a indexu

Na lokálním NTFS jsme ověřili obnovu po pádu procesu podle
[ADR 0003](adr/0003-coordinated-operation.md). [Testy Workspace](../tests/test_workspace.py)
používají stávající koordinaci zápisů, Git CLI a obě databáze SQLite.
Na Windows při konstrukci testovacího Workspace v dočasném repozitáři
nahrazují jen kontrolu podporované platformy. Stejnou cestou procházejí
i procesy, které test ukončí uprostřed operace.

Test přeruší operaci v 18 bodech od potvrzení záměru přes zápisy souborů,
vytvoření kandidáta, posun větve a přestavbu indexu až po úklid journalu.
Ověřuje odmítnutí zastaralé projekce po posunu HEAD, shodu výsledných bajtů
s Gitem a jediný nový commit i po opakované obnově. Další testy kontrolují
kolizi dvou zapisujících procesů, cizí změny a opakovaný pád během obnovy.
Při vynucené chybě synchronizace cílového adresáře zůstane HEAD na výchozím
commitu a Workspace blokuje čtení do obnovy.

Samostatný test otevírá druhý Workspace nad stejným projektem a stavovým
adresářem. Čtenář v jiném vlákně používá režim omezeného čekání podle
[ADR 0050](adr/0050-bounded-http-monitor-concurrency.md). Při přípravě
operace (`prepared`), po posunu větve (`ref-updated`), během transakce
indexu (`index-state`) i po jejím potvrzení (`index-published`) dostane
`ProjectBusy` s kódem `project-journal`. Zapisující proces v těchto bodech
stále drží výhradní zámek. Po jeho uvolnění čtenář získá nový obsah
a ID commitu shodné s výsledkem zápisu.

[Projektový index](../spikes/storage.py) před otevřením SQLite kontroluje
poslední část cesty. Linux používá `O_NOFOLLOW`. Windows kontroluje atributy
otevřeného souboru s `FILE_FLAG_OPEN_REPARSE_POINT`. Pouze inicializace smí
soubor vytvořit. Testy ověřily odmítnutí junction na Windows a souborového
symlinku na Linuxu. Windows účet neměl oprávnění vytvořit souborový symlink.
SQLite cestu znovu otevírá po zavření kontrolního handle. Ochrana před
výměnou cesty mezi těmito kroky, kontrola nadřazených adresářů a ACL
zůstávají otevřené.

Cílené ověření lze zopakovat z kořene repozitáře s Git CLI v PATH.

```sh
python -m unittest -v tests.test_workspace tests.test_platform_ops tests.test_windows_storage
python -m unittest -v tests.test_index_projection.ProjectionTests.test_attach_preserves_legacy_validation_and_current_projection tests.test_storage.StorageSpike.test_recovery_after_commit_before_index_update
```

## WIN-04 — soukromý adresář uzlu a lokální HTTP

Výchozí cesta uzlu na Windows je `LocalAppData\federated-workspace\node.json`.
[Platformní vrstva](../spikes/platform_windows.py) získá `LocalAppData`
od systému přes `SHGetKnownFolderPath`. Samotné zjištění cesty nic nevytváří.
Pro volání Windows používáme `pywin32` 311. [Závislosti](../requirements.txt)
ho instalují pouze na Windows. Zařazení do distribuovaného balíčku a kontrola
jeho licence zůstávají součástí přípravy instalátoru.

Funkce `platform_ops.private_directory` kontroluje soukromý adresář.
S `create=True` může vytvořit poslední složku pod existujícím rodičem.
Používá ji [registr vytváření projektů](../spikes/project_creation.py)
pro svůj pracovní adresář. [Lokální API](../spikes/local_api.py) žádá jen
kontrolu existujícího adresáře. Linux dál vyžaduje vlastníka podle UID
a režim 0700. Na Windows platí pro tuto operaci následující omezení.

- Cesta musí být na pevném místním svazku NTFS. Kontrola odmítne reparse
  point včetně junction v cestě k adresáři.
- Při vytvoření předáváme [CreateDirectoryW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createdirectoryw)
  chráněný DACL s jedinou položkou. Plný přístup dostane SID uživatele
  procesu. Položku dědí nové soubory i podsložky.
- U nového i existujícího adresáře kontrolujeme vlastníka a DACL
  [přes otevřený handle](https://learn.microsoft.com/en-us/windows/win32/api/aclapi/nf-aclapi-getsecurityinfo).
  Při odlišných oprávněních operace skončí bez přepisu ACL. Při přerušení
  po vytvoření složky se při dalším pokusu zopakuje stejná kontrola.

Ověření na Windows s Pythonem 3.12 a lokálním NTFS lze zopakovat z kořene
repozitáře v aktivním virtuálním prostředí.

```powershell
python -m pip install -r requirements.txt
python -m unittest -v tests.test_private_directory tests.test_private_credentials tests.test_local_api
```

[Testy adresáře](../tests/test_private_directory.py) ověřují také dědění
oprávnění nového souboru, nesoulad SID a odmítnutí širšího přístupu.
Nesoulad SID je v automatických testech simulovaný. Při samostatné
[zkoušce pod druhým účtem](#zkouška-pod-druhým-účtem-windows) uživatel
2. ledna 2027 potvrdil, že Windows odmítl čtení i zápis ukázkového souboru.
Kontrola předpokládá stabilní nadřazené složky. Běžný start
desktopu a journalu na Windows zůstává vypnutý.

[Testy místního API](../tests/test_local_api.py) na Windows používají skutečné
HTTP na `127.0.0.1`. Ověřují mimo jiné povinný token, odmítnutí cizího
Host a Origin a neplatnost starého tokenu po restartu. Na Linuxu zachovávají
také unixový transport a kontrolu UID protistrany.

### Uložení a výměna přihlašovacích údajů

[Administrace](../spikes/administration.py) zachovává postup podle
[ADR 0039](adr/0039-federation-relationship-modes.md#persistentní-hranice-enrollmentu-a-recovery).
Databáze `credentials.sqlite` a `node-credentials.sqlite` uchovávají otisky
tokenů. Před otevřením SQLite kontrolujeme vlastníka, oprávnění a počet
pevných odkazů databáze i případných souborů `-journal`, `-wal` a `-shm`.
SQLite poté soubory otevírá znovu podle cesty. Aplikační zámek registru
koordinuje spolupracující procesy. Nechrání proti cizí souběžné výměně cesty.

Klient potřebuje pro registraci samotný token. [Síťová služba](../spikes/network_backend.py)
ho ukládá mimo Git do soukromé složky vedle konfigurace uzlu. Nadřazená
složka musí existovat. Na NTFS přijímá soubor s jediným oprávněním pro
vlastníka podle SID, zděděným ze soukromé složky nebo výslovně chráněným.
Při výměně kontroluje původní cíl, otevřený dočasný soubor před zápisem
a nový cíl po přesunu. Stejnou cestou publikuje síťové nastavení a certifikát CA.

- Při chybě před přesunem zůstává původní token. Při běžné výjimce se
  dočasný soubor odstraní. Po pádu procesu může v soukromé složce zůstat.
- Při chybě po přesunu může být nový token už viditelný. Chyba se propaguje
  před schválením místní vazby. Opakování registrace vydá další token.
- Odvolání kontroluje lokální soubor před jeho odstraněním. Soubor s dalším
  pevným odkazem nebo příliš širokým přístupem odmítne.

[Testy úložiště](../tests/test_private_credentials.py) používají dočasné
adresáře a skutečné databáze SQLite. Na Windows ověřují jednotlivé operace
bez spuštění celého registru a TLS serveru. Integrovaný průchod registrací
a obnovu po ztrátě odpovědi pokrývají na Linuxu
[testy federace](../tests/test_federation_enrollment.py).

### Zkouška pod druhým účtem Windows

1. V prvním účtu spusť z kořene projektu v aktivním prostředí
   `python -m scripts.windows_private_probe`. [Pomocný program](../scripts/windows_private_probe.py)
   ve veřejných dokumentech vytvoří kontrolní soubor s ID běhu a SID vlastníka
   a soukromou složku se stejnými ukázkovými daty. Používá přímo
   `platform_ops.private_directory`, takže testuje stejná oprávnění jako uzel.
   Poznamenej si ID běhu. Okno nech otevřené.
2. Přepni uživatele bez odhlášení. V jiném běžném účtu na stejném počítači
   otevři PowerShell bez zvýšených oprávnění. Vlož celý následující blok
   a na výzvu zadej ID běhu. Druhý účet nepotřebuje Python ani zdrojový kód.

<!-- WIN04-PROBE -->
```powershell
& {
    $ErrorActionPreference = 'Stop'
    $run = Read-Host 'WIN-04 run'
    if ($run -cnotmatch '^[a-f0-9]{32}$') { throw 'Invalid run' }
    $base = Join-Path $env:PUBLIC "Documents\fpw-$run"
    $control = [IO.File]::ReadAllText("$base.txt")
    if ($control -cnotmatch "^$run (S-1-[0-9-]+)$") { throw 'Invalid control' }
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    if ($identity.User.Value -eq $Matches[1]) { throw 'Same account' }
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Use a non-elevated session'
    }
    foreach ($access in 'Read', 'Write') {
        try {
            $file = [IO.File]::Open("$base\sample.txt", 'Open', $access, 'ReadWrite')
            $file.Dispose()
            throw "Unexpected access $access"
        } catch {
            if ($_.Exception.GetBaseException().HResult -ne -2147024891) { throw }
            "DENIED $access"
        }
    }
    "PASS WIN-04 $run"
}
```

3. Zaznamenej výstup druhého účtu a vrať se k prvnímu. Stiskni Enter.
   Program ověří obsah a oprávnění soukromého souboru a odstraní testovací data.
   K potvrzení jsou potřeba oba výsledky, tedy `DENIED Read`, `DENIED Write`
   a `PASS` pro dané ID i úspěšná závěrečná kontrola vlastníka. Otevření pro
   zápis nemění obsah. Počítá se pouze chyba přístupu `0x80070005`.
   Chybějící soubor nebo nepřístupný kontrolní soubor znamená neplatný pokus.
   Po násilném ukončení mohou zůstat `fpw-<ID>.txt` a `fpw-<ID>\sample.txt`
   ve veřejných dokumentech.

### Registr a podpisová identita existujícího uzlu

[Integrační testy administrace](../tests/test_node_administration.py) vyžadují
Git a OpenSSL s podporou Ed25519 v `PATH`. Na Windows byly ověřeny s Git for
Windows 2.56.1 a OpenSSL 4.1.0. Testy používají dočasný `node.json` bez projektů.

```powershell
python -m unittest -v tests.test_node_administration
```

Administrace používá stejnou kontrolu soukromých adresářů pro stav uzlu
i pro `registry.git`. Čtení v režimu omezeného čekání používá sdílený
zámek a chybějící registr nezakládá. Git dostává obsah registru v UTF-8
a položku stromu s koncem řádku LF přes binární vstup. Při zápisu objektů
i reference žádáme Git o `core.fsync=all` a `core.fsyncMethod=fsync`.
Na Windows tak zápis objektu synchronizuje Git, dokud má otevřený soubor
pro zápis. Na Linuxu zachováváme také explicitní `fsync` souborů.

- Před úspěšným `update-ref` platí původní registr. Samotný otisk tokenu
  v SQLite nového uživatele neopravňuje k přístupu. Po změně reference
  může být uživatel zapsaný i při chybě závěrečné synchronizace adresáře.
  Po restartu načteme aktuální registr. Pokud se token nedoručil, správce
  může vydat nový.
- [Podpisová identita](../spikes/federation_accounts.py) zůstává mimo Git.
  Klíč a následně veřejný klíč pro kontrolu identity publikujeme přes
  synchronizované dočasné soubory přesunem bez přepsání cíle. Po přerušení
  mezi přesuny doplní start veřejnou část z existujícího klíče.
  Při nesouladu nebo chybějícím klíči s uloženou veřejnou částí je nutné
  obnovit původní identitu. Po pádu může zůstat soukromý dočasný soubor.

Testy registru simulují chyby zápisu za běhu procesu. Výpadek napájení
zůstává neověřený. Ruční zkouška pod druhým účtem se týká oprávnění
ukázkového souboru v soukromé složce.

## Společné jádro a rozdíly platforem

Desktop i server mají sdílet jedno aplikační jádro a jeden backendový proces
na uzel. Zachováme Git CLI, SQLite, doménové služby i koordinaci zápisů přes
`Workspace`. Platformní vrstva oddělí následující operace. Uvedené varianty
pro Windows jsou kandidáti k ověření.

| Oblast | Dnešní závislost na Linuxu | Co ověřit ve Windows |
| --- | --- | --- |
| Serializace zápisů | `fcntl.flock` v linuxové implementaci | Zámky Win32 přímo nebo přes knihovnu, souběh procesů a uvolnění po pádu |
| Identita a soukromá data | UID a režimy 0600/0700 v [administraci](../spikes/administration.py), `geteuid` v linuxové implementaci | SID, vlastnictví, zděděná i explicitní oprávnění NTFS ACL a přístup druhého účtu |
| Trvanlivost zápisů | Synchronizace adresáře přes `os.O_DIRECTORY` | Náhrada souboru, zápis na disk a bezpečné odmítnutí při otevřeném souboru |
| Lokální komunikace | Desktop používá HTTP na loopbacku. [Lokální API](../spikes/local_api.py) odděluje unixový server | Ověřit autentizované HTTP v běžícím desktopu na Windows |
| Stav uzlu | Lokální adresáře s POSIX oprávněními | Oddělit stav uzlu v `%LOCALAPPDATA%` od uživatelských projektů, pro vhodné přihlašovací údaje posoudit Windows Credential Manager |

### Obnova po přerušení zápisu

Při ověření integrovaného desktopu zopakujte scénáře
[ADR 0003](adr/0003-coordinated-operation.md) bez testovací výjimky pro start.

- Před potvrzením záměru v SQLite journalu se projekt ani HEAD nesmí změnit.
- Během výměny souborů řídí dokončení journal mimo projektový Git. Při cizí
  úpravě se obnova zastaví a zachová její obsah.
- Mezi přípravou commitu a posunem větve je nutné porovnat uložené ID kandidáta,
  výchozí HEAD a skutečný stav větve. Obnova nesmí vytvořit duplicitní commit
  ani přepsat cizí posun větve.
- Po posunu větve lze obnovit projektový SQLite index z validovaného HEAD.
  Dokud ID nesouhlasí, aplikace nesmí zobrazovat starý index jako aktuální.

Výsledky testů pádu procesu a výpadku napájení se vyhodnotí odděleně.
Historický kontext ochran obsahuje [V-06 v archivu](../BACKLOG.md).

## Navržené rozdělení práce

Označení WIN-01 až WIN-08 slouží k diskusi o rozsahu jednotlivých feature
dávek. Prioritu a aktivaci řídí [kanonický Workspace](dev-01-handoff-review.md).
Každá schválená dávka má mít
vlastní větev a jeden PR do `develop`.

| ID | Výstup a způsob ověření |
| --- | --- |
| WIN-01 | Inventura závislostí v kódu a testech, kontrola existujících řešení a návrh ADR s hranicemi podpory Windows |
| WIN-02 | Společné rozhraní platformních operací a linuxová implementace ověřená regresními testy |
| WIN-03 | Windows zámky a úložiště ověřené souběžnými zápisy a přerušením operací na NTFS podle ADR 0003 |
| WIN-04 | Ochrana stavu uzlu, přihlašovacích údajů a lokální komunikace ověřená i pokusem o přístup z jiného účtu |
| WIN-05 | Spuštění ze zdrojů přes PowerShell, otevření projektu, editace, uložení a restart desktopu pod běžným účtem |
| WIN-06 | Obousměrný přenos projektů Linux ↔ Windows a automatizované testy na obou systémech |
| WIN-07 | Instalační balíček s vyřešenými závislostmi, licencemi, aktualizací a odinstalací |
| WIN-08 | Akceptace konkrétního balíčku na čistém Windows 11 x64 a zveřejnění ověřeného rozsahu i omezení |

## Distribuce a závěrečná akceptace

Pro zabalení aplikace připadají v úvahu PyInstaller nebo Nuitka, pro instalátor
Inno Setup nebo WiX. Před výběrem ověřit přibalení Qt WebEngine včetně jeho
pomocných procesů, zdrojů a překladů. Rozhodnout, zda bude Git for Windows
součástí instalace, nebo samostatnou závislostí. Pro skutečně distribuovaný
obsah provést [licenční kontrolu](legal/COMPLIANCE.md).

Podporu Windows deklarovat až po doložení těchto výsledků pro konkrétní verzi.

1. Na čistém systému funguje instalace, spuštění z nabídky Start a lokální práce
   bez sítě pod běžným účtem. Instalátor srozumitelně řeší chybějící závislosti.
2. Po restartu i vynuceném ukončení zůstávají data, historie a index konzistentní
   podle výše uvedených pravidel obnovy.
3. Projekt lze upravit na obou platformách bez nechtěných změn obsahu či historie.
   Testy pokryjí LF/CRLF, Unicode, délky cest, kolize velikosti písmen, rezervované
   názvy, symbolické odkazy a junctions. Nekompatibilní cesty musí aplikace
   rozpoznat před zápisem a vysvětlit uživateli důvod odmítnutí.
4. Přenos a federace zachovají projektová data a historii. Identita uzlu,
   přihlašovací údaje, journal a obnovitelný index zůstávají lokální.
5. Upgrade zachová projekty i stav uzlu. Odinstalace nesmaže uživatelské projekty.
