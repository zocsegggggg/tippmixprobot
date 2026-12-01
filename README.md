# Football Intelligence AI 2.0

A FIAI magyar nyelvű asztali futballelemző. Helyi SQLite-adatbázisból készít mérkőzés- és formaelemzést, Poisson-alapú piaci becsléseket, szelvényszimulációt és időrendi modellértékelést. A demó offline fut. A valós adatokhoz OpenFootball vagy saját CSV használható. A történelmi részletes adatlap StatsBomb Open Data fájlokat is fogad. Az AI-asszisztens a gépeden futó Ollamához kapcsolódik.

## Gyors kezdés Windows 10 és 11 alatt

A terjesztési cél x64, Windows 10 1809 vagy újabb és Windows 11. A Windows-csomag érvényesítésének állapotát az [implementációs jelentés](IMPLEMENTATION_STATUS.md) mutatja.

- **Portable.** Bontsd ki a `FootballIntelligencePortable.zip` teljes tartalmát egy írható könyvtárba. Indítsd a `FootballIntelligence.exe` fájlt a kibontott mappából. A `portable.flag` melletti `data` könyvtárban lesz az adatbázis.
- **Telepítő.** Futtasd a `FootballIntelligenceSetup.exe` fájlt. A telepítő felhasználói jogosultsággal telepít, és asztali vagy automatikus indítási parancsikont kínál. Az adatok a `%LOCALAPPDATA%\FootballIntelligenceAI` mappában vannak, és eltávolítás után megmaradnak.
- **Első indítás.** Válaszd a demó- vagy valós adatnézetet, nézd meg a hardver alapján ajánlott modellt, majd válassz bajnokságot és opcionális automatikus frissítést. A forráskódos vagy csomagolt alapműködéshez külön AI-telepítés csak a chat használatához szükséges.

Az erőforrásigény a tárolt adatok és a modell méretétől függ. 64 bites, 2 magos gépen 4 GB RAM javasolt a demóhoz és az adatbázis-kezeléshez, a kisebb modellhez 8 GB, a 7B modellhez 16 GB vagy több. Ezek tervezési irányértékek. Az Ollama által forgalmazott `qwen2.5:1.5b` modell hozzávetőleg 1 GB, a `qwen2.5:7b` körülbelül 4,7 GB lemezt igényel. A modell futás közben további RAM-ot használ.

## Mérkőzéskeresés és adatforrások

1. A **Kezdőlap** a mai és a következő 72 órás mérkőzéseket, a közelmúlt elemzéseit és a legutóbbi adatfrissítést mutatja. A megjelenített dátumok a magyar időzónát követik.
2. A **Mérkőzések** oldalon kereshetsz csapat vagy liga szerint, és dátum, ország, liga vagy elemzési állapot alapján szűrhetsz. Az adatlap az Előrejelzés, Csapatok, Korábbi forma és Források füleken mutatja az adatokat.
3. Valós módban az **Adatforrások** lapon válassz az öt OpenFootball-liga közül. A frissítés az előző és az aktuális szezont kéri le. Több liga egymás után tölthető be. Az óránkénti figyelés a kiválasztott ligát vagy mind az öt támogatott ligát frissíti, amíg az alkalmazás fut. Az alapadathalmaz mezői a csapat, dátum, esetleges kezdési idő és végeredmény. A szolgáltatott időt a liga helyi időzónájában értelmezzük.
4. A sikeres lekérés az állomány elérhetőségét igazolja. Az eredmények frissessége a forrás közreműködőitől függ. A gyorsítótár 30 percig használható, utána ETag vagy Last-Modified segítségével frissül. Hozzáférési tiltáskor az adapter leállítja a lekéréseket. Forrás és licenc az [OpenFootball oldalán](https://github.com/openfootball/football.json).

### CSV-import

Az állomány UTF-8 kódolású, vesszővel tagolt, legfeljebb 8 MiB. Kötelező fejléc:

```csv
date,league,season,home,away,home_goals,away_goals,id,kickoff
```

Az `id` és `kickoff` mező elhagyható. Az egységesen használt, forráson belül egyedi `id` újraimportnál megőrzi a mérkőzés azonosságát dátumváltozáskor is, ha a liga, a szezon és a csapatnevek azonosak. `date` formátuma `YYYY-MM-DD`, a `kickoff` mező ISO 8601 időzónával, például `2026-12-01T20:00:00+01:00`. Lejátszás előtt mindkét gólmező legyen üres. Végeredményhez két egész szám szükséges. Adj meg egységes neveket, mert a CSV és az OpenFootball adatai külön modellminták.

### StatsBomb történelmi mérkőzések

Az **Adatforrások → StatsBomb JSON importálása** gombhoz a versenysorozat szezonjának mérkőzésfájlját és a kiválasztott mérkőzés azonosítójával elnevezett eseményfájlt válaszd ki. A befejezett mérkőzés adatlapján a rendes játékidő lövései, xG-lefedettsége, passzai, játékosai és közzétett történelmi kezdői láthatók. Nyilvános megosztásnál kövesd a közzétevő forrás- és logómegjelölési feltételeit. [StatsBomb Open Data](https://github.com/statsbomb/open-data)

## Egyszerű és haladó nézet

A **Beállítások** oldalon indítás nélkül válthatsz világos és sötét téma, illetve egyszerű és haladó mód között. A haladó nézetben található a gólráták érzékenységi táblája, az adaptív szimuláció, a visszateszt kalibrációs diagramja és a tevékenységnapló.

## Elemzés és szelvényszimuláció

- Az elemzés az előző 365 nap szigorúan korábbi végeredményeiből épül. Hazai és vendég mutatókat, utolsó öt eredményből számolt formát és az egymás elleni meccsek darabszámát mutatja.
- A modell időben súlyozott, ligaátlaghoz simított hazai és idegenbeli gólrátát használ, majd két Poisson-eloszlásból állítja össze a végeredményeloszlást. Az eloszlás várható góljai a modell által számolt λ értékek. Minimum 24 ligaeredmény és csapatonként négy megfelelő helyszínű eredmény kell hozzá. Az eredmények nyers becslések.
- A **10 000 szimuláció** a modellből mintáz. A Wilson-intervallum a Monte Carlo-becslés mintavételi hibáját mutatja. A modell és a valóság eltérését külön az időrendi visszateszt mutatja.
- A **Szelvénygenerátor** beállításaiban választhatsz 3–168 órás vagy időzónával megadott egyéni időablakot, 1–12 eseményt, öt kockázati szintet és minimum/maximum oddsot. A További beállítások között eseményenkénti odds, bajnokság, piac, adatminőség, kezdési puffer és további korlátok adhatók meg. Az automatikus keresés mérkőzésenként legfeljebb egy eseményt választ. A mérkőzések együttes esélye függetlenségi feltevésen alapul. A kézi szelvény az azonos mérkőzésen belüli piacokat közös góleloszlásból számítja.
- A fair odds a modellbecslés reciproka. Importált odds kiválasztásakor csak a megadott állomány időben érvényes sorai használhatók. A kockázati és odds-szűrés a találati listát módosítja. A kockázati sáv jelenleg heurisztika, és a találatok nem garantáltak.
- Az eredmények elmenthetők és CSV-be exportálhatók. A **Mentett szelvények** az eredeti becsléseket és a külön rögzített újraellenőrzéseket mutatja, a sikertelen eredményekkel együtt.

### Odds-import

Válaszd az **Importált odds** típust, majd egy UTF-8 CSV-t a következő oszlopokkal. Az időpontok ISO 8601 formátumúak, időzónával. A `market` a szelvény CSV-exportjában is megtalálható piackód. A `captured_at` a rögzítés időpontja, a `kickoff` az akkor ismert kezdés. A tizedesvesszős értéket CSV-idézőjelek közé tedd.

```csv
match_id,market,odds,captured_at,kickoff
```

### Modellértékelés

- A **Statisztikák** oldalon bajnokság szerint szűrhető, legfeljebb 400 mérkőzésből álló időrendi 1X2 visszateszt fut. Megjelenik a Brier-pontszám, log loss, találati arány, ligaalapú referencia, Elo és valószínűségi gyakoriságtábla. Elegendő minta esetén egy korábbi időszakon illesztett hőmérsékleti kalibrációt későbbi eredményeken is mér. A Dixon–Coles korrekció a pontos eredmény log loss értékén mérhető ugyanilyen időrendi felosztással. A két próba eredménye az értékelő oldalon jelenik meg.
- A megnyitott, valós, jövőbeli meccsek becslése menthető, és a teljesítményoldalon követhető, amikor az import végeredményt hoz. A piacok nyers valószínűségei az elemzésoldalról CSV-be exportálhatók.

### Helyi szolgáltatói szabályfájl

A Tippmix és a TippmixPRO külön választható. A szelvény statisztikai elemzésre szolgál, és élő kompatibilitást egyik szolgáltatóhoz sem igazol. Kézzel ellenőrzött, saját JSON-szabályfájl importálható. A mezők:

| Mező | Típus |
| --- | --- |
| `service` | `Tippmix` vagy `TippmixPRO` |
| `rule_id`, `version` | Szöveges azonosítók |
| `source` | Hivatalos HTTPS-hivatkozás |
| `reviewed`, `valid_from`, `valid_until` | ISO dátum |
| `min_legs`, `max_legs` | Egész szám 1–12 között |
| `allow_same_match` | Logikai érték |
| `forbidden_pairs` | Opcionális lista kételemű piackódpárokkal |

A generátor érvényes helyi szabály esetén `LOCAL_VALID`, szabálysértéskor `LOCAL_REJECTED`, elavult szabálynál `EXPIRED`, hiányzó szabálynál `UNKNOWN` állapotot ad. A szolgáltatói ellenőrzés külön mező. Eseményazonosítókhoz, élő oddsokhoz, elszámoláshoz és fogadáskészítőhöz külön hiteles integráció kell.

## Magyar nyelvű helyi AI

Telepítsd az [Ollamát](https://ollama.com/download/windows). A helyi futtatást engedélyezd, a felhőfunkciókat tiltsd le (`OLLAMA_NO_CLOUD=1`, majd indítsd újra az Ollamát), és tölts le egy helyi modellt. Például:

```powershell
ollama pull qwen2.5:1.5b
```

A FIAI az alapértelmezett `127.0.0.1:11434` címen keresi a futtatókörnyezetet. Az **AI asszisztens** oldalon frissítsd a modelllistát, válassz modellt, majd kérdezz a kiválasztott mérkőzésről vagy a módszerről. A kiválasztott helyi modell a forrásjegyzék azonosítóit adja vissza. A program ellenőrzi a válasz szerkezetét, és a hivatkozott tényeket, számokat és adathiányokat közvetlenül a tárolt forrásokból vagy a matematikai számításból jeleníti meg. A Bizonyítékok gomb modell nélkül is működik. A beszélgetés exportálható, a tartós helyi memória választható és törölhető.

## Mentés, visszaállítás és Gaming Mode

A **Beállítások** oldalon az alkalmazás futása közben is készíthetsz SQLite-mentést. Visszaállításhoz zárd be a FIAI-t a tálcáról is, majd futtasd a forráskiadásból az alábbi parancsot. A program a visszaállítás előtt mentést készít a jelenlegi adatbázisról. Portable kiadásnál az adatkönyvtár az alkalmazás melletti `data`.

```powershell
.venv\Scripts\python.exe main.py --restore "D:\mentések\fiai-mentes.sqlite3"
```

A tálcán tartás opcionális. Gaming Mode-ban szünetel az ütemezett adatfrissítés, az AI-válasz, a szelvénykeresés és a számításigényes modellértékelés. A program az állapotot ritkábban méri, és szünetelteti az opcionális értesítéseket. A forrásfrissítés továbbra is elindítható kézzel. A futó háttérfeladatokat és hibáikat a státuszsáv és a tevékenységnapló mutatja. A tartós forgó napló az adatkönyvtár `logs` almappájában található.

## Fejlesztés és összeállítás

Forráskiadáshoz Python 3.12 szükséges. Windows alatt futtasd az `install_dependencies.bat`, majd a `run_dev.bat` fájlt. Linux fejlesztői gépen:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
QT_QPA_PLATFORM=offscreen .venv/bin/python main.py --smoke-test
.venv/bin/python main.py
```

A normál grafikus indításhoz grafikus munkamenet szükséges. A `--smoke-test` elkülönített ideiglenes adatkönyvtárat használ. A `--data-dir` kapcsolóval ugyanaz a gép külön adatállománnyal is tesztelhető.

- Windows x64 gépen a `build_exe.bat` telepíti a rögzített fejlesztői függőségeket, futtatja a teszteket, elkészíti és elindítja a PyInstaller onedir csomagot. Az EXE a `dist\FootballIntelligence\FootballIntelligence.exe` útvonalra, a ZIP a `release\FootballIntelligencePortable.zip` útvonalra kerül.
- A `build_installer.bat` az Inno Setup 6 fordítóját használja. Eltérő helyhez állítsd be az `FIAI_ISCC` változót. A telepítő a `release\FootballIntelligenceSetup.exe` útvonalra kerül.
- Ha a helyi build megáll, a forrásmappában a `build_exe.log` fájlban keresd az utolsó számozott lépést és az azt követő hibát. A szkript az egész forrás-ZIP kibontása után futtatható. A Windows-buildhez 64 bites Python 3.12 kell, amelyet a szkript a `py -3.12` vagy a PATH-ból elérhető `python` paranccsal keres.
- A GitHub Actions Windows-workflow csomagolást, EXE-indítást, portable indítást, telepítést és eltávolítást futtat. A kész csomagot bejelentkezve a sikeres futás **Artifacts** részéből töltheted le. [Windows-buildek](https://github.com/zocsegggggg/tippmixprobot/actions/workflows/windows.yml)
- Az első V2.0 indítás mentést készít a meglévő v1 SQLite-adatbázisról, majd hozzáadja az archívum és a történelmi eseményadatok tábláit. Portable módban az új alkalmazásmappába helyezhető át a régi `data` mappa, ha mindkét példány zárva van.

A `fiai/ui` tartalmazza a Qt-nézeteket és háttérfeladatok bekötését, a `fiai/analytics.py` a modellezést és validálást, a `fiai/sources.py` az adatadaptert, a `fiai/storage.py` a tárat és sémaverziót. A `tests` mappában az automatizált ellenőrzések találhatók. Az [eredeti specifikáció](MASTER_SPEC.md), a [V2.0 specifikáció](MASTER_SPEC_V2.md), a [megvalósítási állapot](IMPLEMENTATION_STATUS.md) és a [külső licencek](THIRD_PARTY.md) külön dokumentumban szerepelnek.
