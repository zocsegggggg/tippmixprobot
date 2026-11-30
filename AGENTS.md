# FIAI fejlesztése

- A teljes termékkövetelmény a MASTER_SPEC.md fájlban található. A fejlesztési állapotot az IMPLEMENTATION_STATUS.md fájlban vezesd, és csak lefuttatott ellenőrzést jelölj teszteltnek.
- Az üzleti logika Pythonban legyen. Az importált adatok eredetét őrizd meg, a demót külön tárold, a hiányzó adatokat jelöld.
- A program helyben működik, és kizárólag elemzést és szimulációt végez. Fogadási fiókhoz, fizetéshez és szelvénybeküldéshez nincs integráció.
- Automatikus adatlekéréshez használj dokumentált, megengedett adatforrást. A helyi nyelvi modell válasza szöveg, nincs parancs- vagy eszközvégrehajtása.
- Fejlesztéskor futtasd a pytest teszteket és a grafikus indítási ellenőrzést. Windows-csomagot Windows alatt készíts és indíts.
