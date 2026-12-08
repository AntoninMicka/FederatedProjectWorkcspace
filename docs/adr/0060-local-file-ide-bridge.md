<!-- SPDX-FileCopyrightText: 2026 Antonín Mička -->
<!-- SPDX-License-Identifier: MPL-2.0 -->
# ADR 0060 — Lokální souborový IDE bridge

Datum: 2026-10-28. Stav: accepted (rozhodnutí uživatele).
Navazuje na ADR 0003, 0008, 0055 a 0059; feature DEV-IDE-TODO-01.

## Rozhodnutí a autorita

### Obnova po trvalém odmítnutí inboxu (0.5.9)

Explicitně zastaralé hlášení nesmí znemožnit prázdný poll a načtení nového
zadání. Adaptace používá původní UUID/digest replay a atomický souborový writer;
podrobnosti popisuje [předání fronty](../ide-queue-handoff.md#chyba-a-obnova).
Marker `rejections/<id>.json` je lokální záznam odmítnutí, nikoli backendový
receipt nebo autorita review. Původní zpráva zůstává v inboxu.

Crash boundaries: před atomickou publikací markeru se opakuje stejné UUID;
již přijatá zpráva se podle serverového digestu pouze přehraje. Po publikaci
markeru se přesně stejné odmítnuté bajty neodesílají. Pád před novým snapshotem
opraví další prázdný poll. Změněné bajty pod odmítnutým UUID jsou chyba,
nikoli povolení opakovat zápis. Neznámé účinky ani `503` marker nevytvářejí.
Git, projektový index, journal a lidské review se touto obnovou nemění.

VS Code/VSCodium rozšíření vystaví obyčejné TODO.md, INSTRUCTIONS.md,
snapshot.json, inbox/*.json a receipts/*.json v privátním globalStorage
editoru. Nejsou projektovými artefakty ani novým autoritativním plánem.
Git-backed Workspace zůstává autoritou; stav úkolu mění výhradně běžný editor
s Workspace/Journal/Git/index recovery. Zpráva completed je návrh k lidskému
posouzení, nikoli akceptace. Nevyvolává commit ani spuštění agenta.

Uživatel výslovně odmítl FUSE a FileSystemProvider a požaduje neverzované
komunikační soubory. Adapter odmítá úložiště uvnitř libovolného Git worktree,
symlinky, neprivátní adresáře a neodpovídající zdrojový repozitář. Backendová
schránka je mimo projektový Git vedle node konfigurace a rovněž odmítá Git
worktree. Tyto cesty se nevkládají do zdrojového repozitáře ani jako záložní
kopie TODO; `.gitignore` není jedinou ochrannou hranicí. Explicitní `git add -f`
či pozdější ruční vytvoření Gitu uživatelem nejsou operace bridge; při další
synchronizaci se Git-contained storage odmítne.

## Propojení, privacy a instalace

Uživatelské upřesnění z 28. 10. 2026 znovu otevřelo akceptaci feature.
Ve verzi 0.2 je plnohodnotná stránka Nastavení → IDE a editory nezávislá na
otevřeném projektu. Rozlišuje připojení editoru k Workspace a tabulku
propagovaných projektů s konkrétní složkou či .code-workspace.

Nový generovaný VSIX schema-v2 nese připojení k Workspace, nikoli projekt.
Připojení samo nezpřístupní žádný projektový obsah: dovolí katalog aktuálně
oprávněných projektů a explicitní vytvoření/odvolání jejich mapování také
z nastavení rozšíření. Je to rozšíření původního credential scope schválené
uživatelem; token nesmí obsloužit obecné API. Každé mapování má vlastní
immutable projektový snapshot a schránku. Propagace bez vybraného lokálního
cíle zůstává unbound; před prvním exportem musí IDE potvrdit konkrétní cíl.
Repozitář a editor_workspace jsou oddělené údaje: .code-workspace může nést
více složek, jeho konkrétní Git root uživatel zvolí zvlášť.

Desktop instaluje přes potvrzené code/codium CLI bez shellu, web stáhne VSIX
pro lokální instalaci. Přihlašovací klíč není v URI ani argumentech CLI, ale
v citlivém generovaném VSIX a SecretStorage. Uživatel balíček po instalaci
odstraní. Jeden profil editoru používá jedno aktivní připojení a více mapování;
přepnutí připojení odstraní starý aktivní credential, zachová soubory.
Původní schema-v1 projektové relace i jejich zprávy/odvolání zůstávají dostupné.

Token má náhodných 32 bajtů, backend ukládá jen SHA-256. Výchozí oprávnění
k synchronizaci platí 30 dní a je odvolatelné; prodloužení vymezuje doplnění
níže. Schema-v2 autentizuje `/v1/ide-bridge/connection/exchange` a úzce
vymezenou obnovu expirace, schema-v1 pouze původní `/v1/ide-bridge/exchange`.
Web při každém přístupu
znovu kontroluje aktivní účet a credential_ref. Katalog nabízí jen aktuální
RW projekty editora; mapování i exchange navíc ověří projektová oprávnění,
read-only replikaci a privacy. Cizí připojení nesmí běžný člen spravovat.
Bootstrap admin připojení odvolává explicitně; změna bootstrap tokenu sama
není odvoláním vydaných credentialů. Odvolání rodiče blokuje všechny potomky;
odvolání mapování neodpojí ostatní projekty.

Standardní Host/Origin/JSON/no-CORS ochrany zůstávají. Síťový server vyžaduje
HTTPS, plaintext je dovolen jen na loopback desktopu. Soukromá CA se vybírá
lokálně, TLS validace se nevypíná. Local-only obsah se neexportuje ani přes
desktop. Bridge sám nevolá externí LLM a nepřidává mu oprávnění k cestám.

První profil je lokální desktopové IDE napojené na desktop či web Workspace.
Browser-only rozšíření, Remote SSH, WSL a Codespaces nejsou podporované.
Windows používá tentýž Node adaptér, fyzické ověření Windows je samostatná
akceptace. Codex není hostitelem rozšíření; orchestrace a spuštění patří DEV-02/04.

## Prodloužení připojení z obou stran (8. 12. 2026, rozšíření 0.6.2)

Uživatel požaduje obnovu bez opakované instalace a možnost prodloužit přístup
z Workspace i z již připojeného IDE. Dosavadní expirace vyžadovala nový VSIX,
což směšovalo instalaci rozšíření se správou přístupu. Schema-v2 proto nově
chápe expiraci jako konec oprávnění k běžné synchronizaci, nikoli odvolání
uloženého credentialu. Držitel původního tokenu může výslovně prodloužit
připojení i po expiraci. Automatická synchronizace platnost neprodlužuje.
Definitivní zablokování zajišťuje odvolání připojení nebo účtu/credential_ref.
Jde o výslovné rozšíření předchozího credential scope; schema-v1 se nemění.

Workspace nabízí „Prodloužit o 30 dní“ vlastníkovi nebo administrátorovi přes
`/v1/ide-bridge/connection/renew`. IDE vyžaduje potvrzený příkaz
`Workspace: Prodloužit připojení`. Jeho token autentizuje novou úzce vymezenou
route `/v1/ide-bridge/connection/renewal` také po expiraci: dovolí pouze čtení
ID/data platnosti a výslovné prodloužení stejného připojení. Nedovolí katalog,
projektová data, mapování ani jiné API. Obě cesty znovu kontrolují účet,
credential_ref a odvolání. Běžný exchange nadále odmítá expirovaný token.

Platnost se posune o 30 dní od pozdějšího z aktuální expirace a času serveru.
`expected_expires_at` chrání opakování: pokud mezitím proběhlo prodloužení,
vrátí se aktuální datum bez dalšího přičtení. Příští výslovné prodloužení
musí použít tuto novou hodnotu. Zachová se connection ID, token, všechna
session ID, snapshoty, cíle, souhlasy s exportem, zprávy a receipts.
Odvolaná připojení ani mapování se neaktivují.

Crash boundaries doplňující body 7–10 níže:

1. Rodič a všechna neodvolaná projektová mapování aktualizují pouze datum
   expirace v jediné SQLite writer transakci. Selhání uprostřed vrátí všechny
   hodnoty. Nové mapování pod stejným writerem převezme aktuální datum rodiče.
   Projektový Git, index a journal se nemění.
2. Po commitu před odpovědí/discovery může přijít výpadek. Retry se stejnou
   očekávanou expirací vrátí commitnuté datum a znovu zveřejní discovery.
   Podepsaná lokální discovery nově zahrnuje i expirovaná neodvolaná schema-v2
   připojení, aby šla obnovit po restartu desktopu se změněným portem.
   Podpis/formát se nemění; discovery sama neuděluje oprávnění.
3. IDE uloží potvrzené datum do stávajícího SecretStorage záznamu. Výpadek
   před uložením opraví opakovaný příkaz nebo další synchronizace: ta pro
   lokálně expirované připojení načte pouze serverové datum a převezme již
   potvrzenou obnovu. Pokud serverová expirace trvá, sync se zastaví s odkazem
   na příkaz prodloužení. Čtení metadat nikdy samo neposune expiraci.
4. Schránka a čekající zprávy zůstávají na stejných cestách. Jejich následné
   doručení a atomické přegenerování STATUS používá dosavadní recovery,
   nikoli instalaci VSIX nebo nové párování. Chyba následného syncu není
   důvodem vrátit již commitnuté prodloužení.

Reuse/adapt: stávající `IdeBridge` SQLite writer a kontrola účtu/vlastníka,
same-origin HTTP s vlastní bridge autorizací, podepsaná discovery,
SecretStorage a stejný synchronizační tok. Reject: instalace jako obnova,
nový token/mapování při každém prodloužení, automatické posouvání expirace
a zpřístupnění projektů expirovaným credentialem. Integrační důkazy poskytují
`tests/test_ide_connection_renewal.py` a `tests/ide_connection_renewal.cjs`;
živé přijetí v uživatelově profilu je samostatné ověření.

## Revize, zprávy a recovery

Export vyžaduje validní plán se stabilními ID; obsahuje přesný projektový
commit, revizi plánu a všechny kanonické definice včetně zahrnutých souborů.
Je immutable v rámci relace; původní limit 1 MiB nahrazuje níže popsaný
rozpočet 2 MiB pro HTTP podobu snapshotu. Při změně HEAD je relace stale a
nové zprávy mají stale receipt. Původní kontrakt vyžadoval ruční vytvoření
nového propojení; automatickou obnovu již potvrzeného cíle od 0.2.4 vymezuje
doplnění níže. Snapshot běžící relace se nepřepisuje. Zdrojový repozitář zůstává oddělený: zpráva
nese jeho skutečný commit, nikoli tvrzení backendu o ověřeném obsahu diffu.

Zpráva obsahuje message_id (UUID), task_id, kind completed/clarification/message,
body (nejvýše 16 KiB), revision a repository_commit. Zpracování je nejvýše
20 zpráv na exchange. Neznámá pole, cizí task ID/revize a kolize stejného
message_id s jinými bajty jsou odmítnuty. Stejné ID a payload vrátí stejné
potvrzení. received označuje pouze trvalé přijetí, acceptance zůstává
pending-human-review. Přehled ve Workspace zobrazuje zprávy jako bezpečný text;
člověk posoudí důkazy a případně upraví autoritativní TODO běžným editorem.

Crash boundaries:

1. Vytvoření relace zapisuje jednu SQLite transakci. Pád před commitem
   nezaloží platný token; pád po commitu před vrácením VSIX může nechat
   nepoužitou relaci. Je viditelná v přehledu a lze ji odvolat; nové propojení
   má nové ID. Nevznikl žádný projektový Git účinek.
2. Lokální zpráva se zapisuje do dočasného souboru, fsync a rename zveřejní
   hotový JSON. Rozpracované `.tmp` se neposílají; automaticky se nemažou.
3. Backend SQLite je autoritou přijetí a receipts. Každá zpráva a její
   receipt se commitnou spolu. Pád před commitem umožní nový příjem, pád po
   commitu před HTTP odpovědí vrátí při retry stejné potvrzení. U více zpráv
   může být přijatý prefix: retry celé dávky je idempotentní.
4. Klient zapisuje receipts atomicky a ponechává inbox beze změny. Pád před
   lokálním receipt způsobí bezpečný retry. Restart IDE načte SecretStorage
   a opět projde schránku; timer je jen probuzení, ne autorita doručení.
5. Snapshot soubory se nahrazují po jednom a snapshot.json se zveřejní po
   TODO a instrukcích. Pád uprostřed opraví další sync stejné immutable
   relace; nevzniká směs dvou revizí. STATUS není důkaz akceptace úkolu.
6. Odvolání a zveřejnění receipt sdílejí SQLite writer transakci. Již přijatá
   data zůstávají zachována. Odpojení v IDE zastaví sync a odstraní aktivní
   SecretStorage klíč, nemaže lokální zprávy; server se odvolává v aplikaci.

Doplněné crash boundaries mapování (stejná SQLite autorita, žádný Git zápis):

7. Tabulka connections vznikne přes CREATE TABLE IF NOT EXISTS, původní
   sessions/messages se nemění. Pád při inicializaci lze opakovat bez migrace
   původních credentialů. DDL a provozní zápisy používají uzavřené connection.
8. Změna cíle/revize odvolá předchozí session a vloží novou v jediné SQLite
   writer transakci. Pád či chyba mezi těmito kroky vrátí původní mapování;
   po commitu je aktivní pouze nové. Historické messages/receipts se nemažou.
   expected_mapping blokuje stale přepsání, stejný payload po ztrátě odpovědi
   vrátí aktuální relaci. Opakované vypnutí pozná odpovídající tombstone.
9. Bind přiřadí ověřený lokální repo/editor workspace a bound flag společně.
   Pád před commitem ponechá unbound, po commitu lze přesný bind opakovat.
   Klient uloží lokální přiřazení do SecretStorage až po potvrzení serveru;
   po ztrátě odpovědi konfigurace zopakuje map/bind bez ztráty zpráv.
10. Parent revokace, výměna mapování a receipt commit sdílejí SQLite writer
    hranici. Před přijetím zprávy se znovu ověří aktivní child i parent.
    Zpráva dokončená před revokací zůstane historickým přijetím, další
    zápis je odmítnut. Selhání jednoho lokálního projektu neblokuje sync jiných.

SQLite bridge journal není obnovitelný projektový index ani náhrada
Workspace journalu. Nevzniká operace zapisující současně Git a bridge SQLite;
proto se stávající ADR 0003 publikační recovery nemění. Testy pádu procesu
nenahrazují ověření výpadku napájení a Windows ACL.

## Reuse a zdroje

Reuse/adapt: Projects a ArtifactActions pro přesný validovaný snapshot,
same-origin handler pro transport, stdlib SQLite pro trvalý příjem, existující
sdílené UI a nativní navigační capability pro desktop instalaci. Malé nové
rozšíření používá stabilní Extension API, Node filesystem/HTTP a Git CLI.
Žádný externí kód se nekopíruje; soukromá inventura nenabídla hotový ekvivalent.
Odmítá se další writer, FUSE, FileSystemProvider, broker a povinné MCP.

Primární podklady ověřené 28. 10. 2026:
[VSIX distribuce](https://code.visualstudio.com/api/working-with-extensions/publishing-extension),
[CLI instalace](https://code.visualstudio.com/docs/configure/command-line),
[Extension API](https://code.visualstudio.com/api/references/vscode-api).
Runtime výsledky drží TODO, po uzavření WORK_LOG; dokument sám není důkaz testů.


## Doplnění 30. 10. 2026 — restart desktopu (DEV-IDE-RECONNECT-01)

Fyzický uživatelský log vykázal ECONNREFUSED na uloženém loopback portu.
Desktop running_api používá náhodný port při každém startu; připnutá síťová
adresa proto nestačila pro trvalé propojení. Zachováváme dynamický loopback
server a přidáváme node-local obnovitelnou discovery, nikoli pevný společný
port nebo nové párování. Zachování mapování je podmínka opravy.

Desktop zveřejní pro každé aktivní neexpirované připojení a původní schema-v1
relaci ID, aktuální loopback origin a HMAC-SHA256 podpis. Klíčem je existující
SHA-256 digest credentialu v SQLite; editor jej odvodí z SecretStorage.
Podepisované bajty jsou UTF-8 `id + "\n" + origin`. Token se do souboru
neukládá. Schema-v2 potomci používají descriptor rodiče, nikoli nový token.
Discovery je v privátní složce stejného lokálního uživatele mimo Git pod
`~/.local/state/federated-workspace/ide-discovery/`; ID oddělují uzly.
Rozšíření kontroluje typ/vlastníka/práva/symlinky, ID, podpis a přesnou HTTP
adresu 127.0.0.1 ještě před přenosem credentialu. HTTPS discovery nepoužívá.
Hranicí důvěry je stejný OS uživatel, nikoli ochrana před kompromitovaným
účtem s přístupem k databázi či SecretStorage. Server stále kontroluje
credential, expiraci, revokaci, privacy a oprávnění při každém požadavku.

Crash boundaries rozšiřují původní body výše:

1. Credential/mapování je commitnuté v SQLite před publikací descriptoru.
   Pád při publikaci nezruší credential; další start obnoví projekci z DB.
   Ztracená instalační odpověď má dosavadní recovery přes přehled připojení.
2. Publikace používá privátní dočasný soubor, fsync, rename a fsync adresáře.
   Čtenář vidí celý starý nebo nový descriptor; `.tmp` nepoužívá. Pád před
   rename může ponechat starou adresu, následující start ji znovu zveřejní.
3. Při ukončení descriptor zůstává: havárie a řádné vypnutí mají stejnou
   obnovu. Odmítnuté spojení nemaže SecretStorage, mapování ani zprávy.
   Další automatická synchronizace načte nově podepsanou adresu. Neplatný
   descriptor se odmítne bez síťového požadavku; chybějící descriptor zachová
   kompatibilitu s původním endpointem staršího desktopu.
4. Obecný aktualizační VSIX neobsahuje pairing.json. Aktualizace rozšíření
   stejného ID/profilu zachová credentials a mapování bez nového párování.
   Expirace, odvolání a explicitní změna identity uzlu tím nejsou obcházené.

Recovery testy a skutečný IDE smoke této opravy jsou evidovány u samostatné
feature dávky; původní historické důkazy zůstávají platné v původním rozsahu.

## Doplnění 30. 10. 2026 — automatická obnova zadání (DEV-01-F-IDE-02)

Uživatel požaduje, aby změna zadání ve Workspace nevyžadovala opakované
ruční přiřazení stejného projektu. Schema-v2 sync proto po doručení čekajících
zpráv automaticky použije existující map/bind kontrakt pro aktuální HEAD.
Zachová přesný projekt, repository, editor_workspace a instructions.
Původní relace zůstává immutable, nová má vlastní ID a schránku; nevzniká
další Git writer ani změna autoritativního plánu. První přiřazení a změna
cíle stále vyžadují potvrzení. Schema-v1 se nemění. Toto rozhodnutí mění
původní požadavek ručního potvrzení každé nové revize pro stejný cíl.

Crash boundaries navazují na body 8–10:

1. Po úspěšném exchange a doručení celé čekající fronty klient persistuje
   do SecretStorage původní session, požadovaný HEAD a přesný cíl obnovy.
   Selhání tohoto zápisu nesmí spustit map. Staré zprávy se nerevidují.
2. Map atomicky odvolá starou session a vytvoří novou unbound. Pád před
   commitem ponechá starou; další cyklus znovu ověří aktuální HEAD. Pád po
   commitu či ztracená odpověď ponechá lokální intent: klient v katalogu
   přijme pouze nové mapování se shodným projektem, HEAD, cílem i instrukcemi.
   Jinou změnu nebo odvolání nepřepíše. Pokud se HEAD mezitím posunul,
   nejprve dokončí rozpracovanou revizi a novější převezme v dalším cyklu.
3. Přesný bind je idempotentní. Teprve po jeho odpovědi se lokální mapování
   přepne v SecretStorage. Selhání bind či finálního store ponechá původní
   intent pro další cyklus/restart. Serverové unbound okno není úspěšná obnova.
4. Nový snapshot se publikuje do nové schránky podle bodu 5; výpadek
   uprostřed opraví další sync. Původní adresář, inbox a receipts se nemažou.
   Klient si u nového lokálního přiřazení ponechá ID předchozí relace,
   aby i po pádu mezi uložením mapování a exportem přepnul viditelné TODO
   při dalším úspěšném sync. Agent používající starou
   cestu se sám nepřesměruje; pozdě zapsané historické zprávy zůstávají pro
   ruční posouzení. Obnova není automatické spuštění či přerušení agenta;
   řízené předání běhu patří DEV-02/DEV-04.

Reuse/adapt: stávající katalog, map CAS, bind a immutable mailbox; nový
serverový endpoint, databázové schéma ani závislost nejsou potřeba.
Regrese a fyzická aktivace rozšíření se evidují odděleně v TODO.

## Doplnění 31. 10. 2026 — panel a explicitní lidské review (DEV-03)

Nativní TreeViews zobrazují úkoly, zprávy, podklady a pravidla. Detail má
escapovaný obsah, CSP bez skriptů a žádné projektové aktivní HTML. Panel
znovu používá scoped parent connection / mapping; nové panel/document akce
neotevírají obecné API. Export dokumentů je samostatný příznak mapování,
výchozí false, který rozšiřuje pouze oprávněný člověk ve Workspace.
IDE credential si přístup k dokumentům sám nepřidělí. Čtení kontroluje
připnutou i aktuální privacy, revokaci, účet, projekt a artifact ID.

Dokumenty jsou UTF-8 do 1 MiB, přesné bajty ověřené SHA-256 v neutrálních
content-addressed souborech mimo Git. Explicitně označená pravidla mají
project/directory/task scope. Lokální AGENTS.md se pouze čte v ověřeném
repozitáři; export nic nepřepisuje a neurčuje tichou prioritu pravidel.
Manifest `fpw-ide-context-v1` vzniká až po úplných souborech a poslední
kontrole aktuálního mapování/HEAD. Je local-only a neopravňuje externí LLM.
Pád před manifestem ponechá nejvýše neodkazované kopie, po manifestu zůstává
jedna úplná připnutá revize. Spuštění agenta je samostatný budoucí kontrakt.

Zprávy jsou nadále lidské návrhy. Projektová zpráva má `task_id: null`;
completion/progress se týkají konkrétního leaf úkolu a checklistu. Human-only
review endpoint kontroluje živý účet a práva; IDE credential je odmítnut.
Přijetí completion/progress používá výhradně `Workspace.transact` a validaci
celého graphu, přesné zdrojové revize a checklistu. Partial progress nemůže
sám dokončit otevřený úkol. Zachovává se frontmatter i neovlivněný obsah.

Review má explicitní crash boundaries: bridge SQLite commitne neměnný
intent s operation ID, uvolní writer lock, native journal provede projektovou
transakci a bridge uloží outcome. Obnova použije tentýž native operation ID
včetně receiptu po commitu; nevytvoří druhý commit. Intent bez zahájené native
operace a s mezitím změněným HEAD končí jako stale bez aplikace. Připravené
review může obnovit původní reviewer nebo administrátor; oprávnění se znovu
ověří. Pending projekt neznepřístupní přehled s tlačítkem obnovy: label/HEAD
se čtou z validovaného Gitu, nikoli ze zastaralé indexové projekce.
Odmítnutí a přijetí obecné zprávy neprovádějí projektový Git zápis.

Reuse/adapt: existing mailbox, SQLite, native journal/writer, task graph,
společné desktop/web UI a editorová API. Žádný nový provider ani závislost.
FUSE, FileSystemProvider a přímý bridge Git writer byly odmítnuty: nejsou
potřeba pro lokální export a obcházely by stávající recovery hranice.
Důkazy a platformní omezení drží [specifikace DEV-03](../ide-workspace-sidebar.md).

## Rozpočet exportu většího plánu (6. 11. 2026)

Skutečný plán hostitelského projektu s 765 položkami překročil původní limit
1 MiB: validovaný Git snapshot měl export 1 168 508 bajtů v kompaktním UTF-8
JSON a 1 308 168 bajtů v HTTP podobě. Autosync proto opakoval chybu
`Bridge export exceeds 1 MiB`; nové párování ani obnova spojení ji neřeší.

Backend dovoluje snapshot do 2 MiB v přesném kódování `Handler.reply`
(`json.dumps`, včetně escapování Unicode). IDE od verze 0.5.8 ukládá snapshot
jako kompaktní JSON bez odsazování, takže přijatá data nepřekročí dosavadní
2 MiB limit souborové čtečky. HTTP limit 4 MiB ponechává prostor pro obálku
odpovědi. Žádná položka, popis ani zdrojový text se nezkracují. Snapshot,
který překročí tento rozpočet, zůstává explicitní chybou; nehlásí se jako
aktuální neúplný export. Dokumentové a bezpečnostní limity se nemění.

Reuse/adapt: existující snapshot, HTTP odpověď, ověřená souborová čtečka,
atomic-file helper a autosync. Nové úložiště ani druhý writer nejsou potřeba.
Crash boundaries a recovery se nemění: snapshot je poslední zveřejněný soubor
exportu; temporary + fsync + rename zachovává původní soubor při přerušení.
Opakovaný poll obnoví stejná data. Změna neprovádí projektový zápis do Gitu,
indexu či journalu, nemění oprávnění a nesnižuje kontroly integrity.

Ověření zahrnuje export přes 1 MiB přes skutečné HTTP do skutečné schránky,
druhý autosync a úplnou shodu dat po načtení čtečkou IDE; dále případ, kdy by
odsazovaný JSON překročil souborový limit, a odmítnutí přes limit HTTP podoby
kvůli escapování českých znaků bez projektové mutace.

## Doplnění 18. 11. 2026 — protokolová verze rozšíření a backendu (AUDIT-B3)

Nález B-VER-04 ([audit B1](../audit-b1-locks-versions-oddities.md#nálezy-b-ver)):
mezi rozšířením a backendem není deklarovaná protokolová verze. Novější
rozšíření s novým polem zprávy dostane jen „Invalid message“. Rozšíření přijímá
pairing `{1, 2}` a neznámou verzi hlásí jako neplatné nebo expirované
propojení. Stav doplnění: **implemented** (AUDIT-B3-T2, T3; rozšíření 0.5.10), čeká
na review.
Obecné pravidlo je v [kontraktu kompatibility](../version-compatibility.md).

Rozhodnutí:

- Protokolová verze je celé číslo, nezávislé na verzi balíčku rozšíření
  a na `schema_version` souboru pairing. Dnešní chování je protokol 1.
- Rozšíření posílá v každém HTTP požadavku na backend hlavičku
  `X-Workspace-Bridge-Protocol: <verze>`. Chybějící hlavička znamená
  protokol 1, takže dnešní rozšíření funguje beze změny.
- Backend odpovídá hlavičkou `X-Workspace-Bridge-Protocol: <min>-<max>`.
  Verzi mimo rozsah odmítne **před** kontrolou polí kódem 426 a JSON
  `{"error": …, "code": "unsupported_version", "kind": "ide-protocol",
  "found": N, "supported": [min, max], "update": "backend" | "extension"}`.
  Hláška bez credentials uvádí, kterou stranu aktualizovat.
- V rámci jedné protokolové verze zůstávají množiny polí uzavřené, včetně
  `set(message) <= {…}` v `ide_bridge.py`. Nové pole zprávy nebo nový
  povinný význam odpovědi vyžaduje novou protokolovou verzi.
- Akce `connection/exchange` s `action: "extension-update"` se přijímá pro
  každý protokol od 1 výš, i když je jinak pod minimem. Starší rozšíření se tak
  vždy může aktualizovat. Updater nadále jen nabízí a instaluje vyšší stabilní
  verzi stejného rozšíření a nemění pairing.
- Rozšíření s neznámou novější `schema_version` pairing hlásí: „Propojení
  vytvořil novější Workspace (schéma N, podporováno 1–2). Aktualizujte
  rozšíření.“ Neplatný či expirovaný pairing hlásí jako dosud.
- Typované stavy odpovědí (`queue_refresh_state`, `code: "server_busy"`,
  `code: "stale_report"`) podle K6 kontraktu se zavádějí v protokolu 1
  jako **doplňková** pole. Backend ponechává dosavadní text, takže starší
  rozšíření stav rozpozná. Nové rozšíření bez kódu použije dosavadní
  rozpoznání textu. Text lze odstranit až zvýšením minima protokolu.

Reuse/adapt: existující `httpRequest`, `Handler.reply`, uzavřené validátory
zpráv a updater. Nový kanál ani perzistentní stav nevzniká.

Crash boundaries a recovery se nemění. Hlavička i odmítnutí jsou bezstavové,
vznikají před dispatchem a nezapisují do journalu, Gitu, indexu ani schránky.
Odmítnutý požadavek lze po aktualizaci strany beze změny opakovat. Idempotence
podle `message_id` zůstává.

Ověření (AUDIT-B3-T3): starší rozšíření bez hlavičky × nový backend
(synchronizace, review podle textu, `extension-update`); nové rozšíření × backend
bez hlavičky a kódu; protokol nad maximem → 426 s `update: backend` bez
mutace; pod minimem → `update: extension` a stále funkční `extension-update`;
pairing schema 3 → hláška o novějším Workspace.
