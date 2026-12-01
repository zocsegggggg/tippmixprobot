# Megvalósítási állapot

A teljes követelménylista a [MASTER_SPEC.md](MASTER_SPEC.md) fájlban található. Ez a dokumentum a helyi forrásverzió ellenőrzési eredményeit rögzíti.

## V2.0

A [V2.0 specifikáció](MASTER_SPEC_V2.md) alapján a következő fejlesztések kerültek a programba.

| Terület | Ellenőrzött megvalósítás | Fennmaradó feladat |
| --- | --- | --- |
| Felület | Monokróm sötét és világos téma, közös SVG-ikonok, összecsukható navigáció, öt onboardinglépés, egyszerű és haladó mód. Naptári és gördülő szűrők, mérkőzésfülek, kalibrációs diagram. | További hozzáférhetőségi ellenőrzés és a teljes specifikációban szereplő diagramok. |
| Szelvénygenerátor | Kockázati, odds-, idő-, piac-, liga- és mintaszűrés, szabályfájl, megszakítás, keresési korlát, ismételt időellenőrzés. Manuális és modell-fair odds. A beállítások a kombinációkat szűrik. | A heurisztikus kockázati skála külön történelmi kalibrációja, validált meccsek közötti függőség, részleges ázsiai piaci elszámolás. |
| Archívum | Változatlan mentett előrejelzések, demójelölés, dátum-, esély- és oddsszűrő, külön ellenőrzési előzmény, export, sikeres és sikertelen eredmények megőrzése. SQLite v1→v2 migráció mentéssel, v1-visszaállítási teszttel. | További egyéni dátumintervallumok és kiterjesztett lezárási státuszok. |
| AI | Bizonyítékjegyzék forrásazonosítókkal, ellenőrzött JSON-séma, kizárólag hivatkozott forrás- vagy modellszámok, bővített magyar tudásjegyzetek, beszélgetés exportálása. | Valódi Ollama-következtetés ezen a gépen, teljes beszélgetéskezelés és a részletes szakértői pipeline. |
| Adatforrások | OpenFootball öt ligával, CSV és történelmi StatsBomb JSON. Egyező csapatneveknél forrásütközés-szűrés. Az ellenőrzés 3 504 OpenFootball-meccset olvasott, ebből 2 001 befejezett. Egy valódi StatsBomb-import 3 440 rendes játékidejű eseményt, 27 játékos összesítését és két történelmi kezdőt mutatott. | Aktuális sérülési, időjárási és játékvezetői adatok, további forrásengedélyek és az eltérő csapatnév-aliasok kezelése. |
| Modellek | Helyszínspecifikus Poisson, korábbi Elo és Dixon–Coles összevetés, kalibráció, reprodukálható adaptív Monte Carlo, külön rátaérzékenység. | Új modellek önálló validációja, részletes játékos- és taktikai predikció, automatikus modellpromóció. |
| Kompatibilitás | Helyi verziózott szabály és külön szolgáltatói státusz. A szolgáltatói közvetlen ellenőrzés kikapcsolt. | Élő szolgáltatói ajánlat vagy fogadási felület csak dokumentált engedéllyel és megfelelő adatokkal integrálható. |
| Ellenőrzés | 38 helyi pytest-teszt, Qt navigáció 1366×768, 1920×1080, 2560×1440 és 3840×2160 méretben. A GitHub Windows-folyamat külön 125%, 150% és 200% méretezési indítási próbát tartalmaz. | A teljes specifikációs és végfelhasználói tesztmátrix. |

## V1 kiinduló állapot

| Követelménycsoport | Állapot | Elérhető és fennmaradó munka |
| --- | --- | --- |
| 1–4 · Alaparchitektúra | TESTED | Moduláris Python/PySide6 kliens, helyi konfiguráció, forgó naplózás, SQLite WAL és v1 séma. |
| 5–6, 71 · EXE, portable, telepítő | PARTIALLY_IMPLEMENTED | PyInstaller onedir specifikáció, Windows batch build, portable ZIP-generátor, Inno Setup és Windows CI. Linuxon az onedir csomagot sikerült futtatni. Windows build és telepítési próba szükséges. |
| 7–10 · Felület és első indítás | PARTIALLY_IMPLEMENTED | Magyar sötét Qt-felület, összecsukható menü, rendezhető listák, 72 órás áttekintő, F11, háromlépéses varázsló. A teszt az oldalak navigációját és a demóelemzést lefedi. Világos téma, játékoskártyák, interaktív diagramok és teljes felbontásmátrix hátravan. |
| 11–12, 45 · Helyi AI és hardverprofil | PARTIALLY_IMPLEMENTED | Loopback Ollama modellista, stream, megszakítás, időkorlát és JSON kimeneti opció. CPU és RAM alapján két Qwen méret ajánlható. Az API-szerződést szimulált HTTP-válaszokkal teszteltük. A gépen működő Ollama és letöltött modell kell a valódi következtetéshez. Beépített modellletöltés, GPU-felismerés és teljes profilkezelés hátravan. |
| 13–19 · Tudásbázis, memória, szakértők | PARTIALLY_IMPLEMENTED | Magyar alapjegyzetek, kulcsszavas visszakeresés, az elemzési lap kontextusa és kikapcsolható SQLite-chatmemória. A teljes szakértői pipeline, az embeddings keresés és a többügynökös ellenőrzés hátravan. |
| 20–26, 59 · Források, mérkőzésfelderítés és tárolás | PARTIALLY_IMPLEMENTED | UTF-8 CSV és OpenFootball. HTTPS használat fix hosttal, robots.txt, 403/429-felfüggesztés, feltételes lekérés, méretkorlát és gyorsítótár. Öt liga, két szezon ligánként, stabil forráson belüli azonosítás. További adapterek, adatkészletverziók és források közti csapatazonosítás hátravan. |
| 27–33, 47 · Futballanalitika | PARTIALLY_IMPLEMENTED | 365 napos eredmények, egyszerű forma, gólok és egymás elleni meccsek. A részletes taktika, eseményszintű xG, játékosok, sérülések, eltiltások, kezdők és külső körülmények más adatkészletet igényelnek. |
| 34–38, 56–58 · Matematikai modell és minőségellenőrzés | PARTIALLY_IMPLEMENTED | Időben súlyozott helyszínspecifikus Poisson, 16 kimenet, minimum minta, nyers modelljelzés, 10 000 futásos Monte Carlo és Wilson-intervallum. Időrendi 1X2 visszateszt ligaalapú és Elo-referenciával, elkülönített 1X2 kalibrációs és Dixon–Coles-próbával. ML/ensemble, modellszintű bizonytalanság és a teljes minőségellenőrzés hátravan. |
| 39–44 · Szelvények és szolgáltatói szabályok | PARTIALLY_IMPLEMENTED | 1–12 esemény kézzel vagy a következő 72 órából szimulált összeállítással, egymással összefüggő piacok pontos közös becslése, külön meccsekre megjelölt függetlenségi feltevés. Helyi verziózott szabályfájl és nyers odds-normalizáló függvény. A live szolgáltatói funkció, elszámolás és kalibrált kategóriák hátravannak. |
| 46, 48–50, 52–54 · Háttérüzem | PARTIALLY_IMPLEMENTED | Egy párhuzamos Qt háttérfeladat, állapotnapló, óránkénti OpenFootball-frissítés, kezdés- és eredményváltozások, opcionális tálca és értesítés, Gaming Mode szüneteltetés. Windows tálcaértesítés, prioritásos ütemezés és automatikus újraelemzés külön ellenőrzést vagy fejlesztést igényel. |
| 51, 55, 57 · Tartós előrejelzések és modellfejlesztés | PARTIALLY_IMPLEMENTED | Jövőbeli mérkőzéshez mentett becslés, utólagos végeredmény-összekötés, visszateszt és kalibrációs próba. Automatikus heti értékelés, előléptetési és visszagörgetési folyamat hátravan. |
| 60–65 · Rendszer, export, mentés és biztonság | PARTIALLY_IMPLEMENTED | CPU/RAM, egypéldányos zár, SQLite backup és validált visszaállítás mentéssel, CSV-export, paraméterezett SQL, korlátozott helyi modellkapcsolat. PDF/Excel export, részletes erőforrásprofil és további biztonsági ellenőrzés hátravan. |
| 66–70, 72–73 · Demó, tesztek és dokumentáció | PARTIALLY_IMPLEMENTED | Elkülönített szintetikus demó, forrás- és grafikus tesztek, magyar használati és build útmutató, eredeti specifikáció, állapotjelentés. A teljes termékteszt és a Windows kiadási ellenőrzés hátravan. A Python szolgáltatásmodulokat más kliens is felhasználhatja. |

## Külső ellenőrzések

- OpenFootball · A Premier League, Bundesliga, La Liga, Serie A és Ligue 1 2025–26-os és 2026–27-es állományai betöltődtek. 3 504 fixturesor, 2 001 végeredmény. A próba legfrissebb közzétett végeredménye 2026. szeptember 20-i volt. Egy újabb Premier League-kérés a helyi gyorsítótárból futott.
- Időrendi visszateszt · Az utolsó 400 eredményből 331 értékelhető és 69 minta miatt kimaradt. 1X2 log loss 1,0083, ligaalapú referencia 1,0684, többosztályos Brier 0,6018. Egy ellenőrzött adatpillanat eredményei, a jelenlegi modell minőségéről adnak korlátozott tájékoztatást.
- Ollama · A valódi modellletöltés és futtatás nem igazolt. A felhőben nincs Ollama, és a modellregiszter ellenőrzése HTTP 403-at adott.
- Tippmix és TippmixPRO · A közvetlen hozzáférést a felhőproxy HTTP 403-mal elutasította. Aktuális szolgáltatóspecifikus szabályokat és automatizált használati engedélyt nem sikerült igazolni. A helyi szabályszimuláció használható.

## Ellenőrzött fejlesztői környezet

- Linux, Python 3.12.14 · 28 sikeres pytest-teszt. A Ruff ellenőrzése és a Python-fordítási próba sikeres.
- A PySide6 alkalmazás forrásból és a megépített, 197 MiB-os Linux PyInstaller onedir csomagból is elindult elkülönített demómódban. A csomag másik munkakönyvtárból is elindult.
- A Windows x64 Python 3.12 függőségeihez találtunk bináris csomagokat. A telepítő és az EXE tényleges Windows-futtatása még nyitott.
- A 115 későbbi mérkőzésen mért kalibrációs 1X2 log loss 1,00084-ről 0,99908-ra változott. A Dixon–Coles-próba ugyanazon minta pontos végeredményén 3,03886-ról 3,04409-ra változtatta a log loss értéket. A kísérletek nem módosítják a kijelzett előrejelzéseket.
