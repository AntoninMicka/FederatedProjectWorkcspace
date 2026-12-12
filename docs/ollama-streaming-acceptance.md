<!--
SPDX-FileCopyrightText: 2026 Antonín Mička
SPDX-License-Identifier: MPL-2.0
-->

# Checklist streamované odpovědi Ollamy

Checklist ověřuje `F-M3-OLLAMA-STREAM-01` nad explicitně uloženým Ollama
bindingem. Použijte testovací projekt a neodesílejte citlivá data na LAN cíl,
dokud není ověřený HTTPS pin a síťová hranice.

## Výstupní rozpočty

Ollama používá pro blokové Markdown operace a přesné dokumentové patche
výstupní limit 16 384 tokenů (dříve 4 096); strukturované doplnění seznamu
úkolů má 32 768 tokenů. Kontrola závislostí používá
8 192 tokenů (dříve 2 048). Hodnoty platí pro Ollama adaptér včetně
explicitně připojeného LAN bindingu. Kontextové okno pro blokové operace
a závislosti rezervuje odpovídající výstup a 512 tokenů navíc; horní hranice
128k zůstává stejná, takže velký vstup může vyžadovat menší vybraný rozsah.
Streamovaná explicitní úloha Ollamy má výchozí čas 15 minut, s nabídkou
prodloužení po 3 minutách až na 30 minut celkem. Ostatní provideři
si zachovávají své nastavení.

Změna **adaptuje** stávající request builder a výpočet kontextového okna;
nová komponenta ani externí kód nejsou potřeba. Vyšší limit je součástí
nového request digestu. Rozpracované nebo dokončené běhy se neopakují.
Crash boundaries a recovery se nemění: původní Ollama run journal,
validace a potvrzení návrhu zůstávají zachované. Nedokončený výstup
(`done_reason=length`) se ani s vyšším limitem nepřijímá jako platný patch.
Reálné dokončení delší odpovědi a paměťové nároky konkrétního modelu
vyžadují ověření po restartu backendu; automatické testy ověřují request
a odmítnutí useknutého návrhu.

## Běžný průchod

- [ ] Ukončete případný dříve spuštěný desktop a spusťte aktuální checkout přes
  `./run.sh desktop`. Již běžící proces si novou frontendovou implementaci
  nenačte.
- [ ] Po čistém spuštění neotvírejte Nastavení. Otevřete rovnou projekt a
  proveďte první Brainstorming běh; ve Spotřebě nesmí být `stream nebyl v UI
  zapnutý`.
- [ ] Otevřete **Nastavení → AI backend**. Volba **Streamovat odpovědi Ollamy
  v režimu Brainstorming** musí být zaškrtnutá a text pod ní musí uvádět
  **Streamování je zapnuto**.
- [ ] Volbu vypněte, zavřete Nastavení a po restartu ověřte, že zůstala
  vypnutá. Poté ji znovu zapněte a pro další body ji ponechte zapnutou.
- [ ] Spusťte desktop, otevřete projekt a v režimu **Brainstorming** vyberte
  **Ollama** a dostupný model.
- [ ] Odešlete prompt, který vygeneruje několik odstavců. UI má postupně ukázat
  přípravu kontextu, připojování, čekání na první část, případné
  **Ollama přemýšlí…** a generování. Interní reasoning text se nezobrazuje ani
  neukládá. Dokud nezačne odpověď, musí být vidět animovaný indikátor a
  průběžně rostoucí čas běhu přímo v historii zpráv nad composerem.
- [ ] Text se má objevovat průběžně, ale v seznamu zpráv vznikne assistant
  zpráva až po dokončení. Stručný stav je oznamovaný přes `aria-live`; samotné
  přibývající části textu se čtečce neoznamují po každém tokenu. Rozepsaná
  odpověď má při růstu zůstat ve viditelné části okna.
- [ ] Použijte prompt s odpovědí delší než jedna obrazovka. Pohled musí
  průběžně sledovat poslední přibývající řádek. Během generování
  odscrollujte nahoru: aplikace vás nesmí vracet dolů. Po ručním návratu
  na konec se automatické sledování musí obnovit.
- [ ] Přepněte na **Orchestrace** a odešlete další úlohu. Ihned se musí objevit
  časovaný stav a průběžný obsah výsledku. Lokální explicitní úloha používá
  stream; návrh se přesto zpřístupní k potvrzení až po validním dokončení.
- [ ] Po dokončení porovnejte průběžný text s uloženou assistant zprávou a
  zkontrolujte ve Spotřebě běhu `stream N částí`, čas první textové části a
  celkový UI čas. Hodnota vyšší než nula potvrzuje textové delta události;
  dále zkontrolujte providerem vrácené počty tokenů a časy, pokud je model
  poskytl.
- [ ] V bočním panelu otevřete **Chaty**. Nové vlákno musí být v části
  **Zařazené** a označené jako chat tohoto právě otevřeného projektu; nesmí
  skončit mezi nezařazenými chaty.
- [ ] U staršího vlákna v části **Nezařazené** otevřete nabídku `⋮`, zvolte
  **Zařadit do tohoto projektu** a ověřte jeho přesun do části **Zařazené**.
- [ ] Restartujte aplikaci. Dokončená zpráva musí zůstat ve vlákně a stejný
  dokončený run se nesmí znovu odeslat.

## Chybové a privacy hranice

- [ ] Přerušte spojení až po začátku generování. Částečný text musí zmizet,
  assistant zpráva nesmí vzniknout a běh musí zůstat `unknown`; další kliknutí
  smí vytvořit pouze vědomě nový run s novými ID.
- [ ] Ověřte nedostupný endpoint nebo odmítnutý request. Stav má být `failed`
  s bezpečnou diagnostikou a bez automatického fallbacku na jiný model či
  provider.
- [ ] U `private-network` bindingu ověřte správný TLS pin a odmítnutí
  `local-only`. Změna bindingu nebo jeho revize před dispatch se musí odmítnout.
- [ ] U lokální explicitní úlohy ověřte po 3 minutách nabídku ukončení nebo
  prodloužení. Bez volby skončí za 15 minut, po prodloužení nejpozději za
  30 minut od začátku dispatch. Opakování prodloužení neposouvá tuto hranici.
- [ ] Ukončení přeruší příjem bez vytvoření částečného návrhu a bez nového
  providerového požadavku. Creator/opponent workflow a starší celistvá API
  cesta si zachovávají dosavadní chování.

Automatická regrese pokrývá request digest, fragmentované NDJSON čtení, limity,
neplatný finální rámec, přerušení, restart bez retry, finální durable výsledek a
workspace NDJSON endpoint. Reálný model a fyzické přerušení zůstávají cílovou
akceptací podle tohoto checklistu.
