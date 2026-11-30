# FIAI szakmai jegyzetek

## Poisson és góleloszlás
A λ az eloszlás várható gólértéke. A helyszínspecifikus támadó- és védekezőátlagok ligaátlaghoz simított értékeiből számítjuk. A két csapat gólfolyamának függetlensége egyszerűsítő feltételezés. A jósolt gólszám eltér a lövések minőségéből becsült xG-től.

## Visszateszt és kalibráció
Egy 70%-ra jelölt esemény azonos feltételek mellett hosszú távon körülbelül tízből hétszer következik be, ha a modell kalibrált. A Brier-pontszám a valószínűség és az indikátor négyzetes eltérése, több osztálynál összegezve. A log loss erősen bünteti a tényleges kimenetelhez rendelt igen kis valószínűséget. Az értékelésnek időrendben kell történnie.

## Taktika és eseményadatok
A letámadás értékeléséhez a labdaszerzések helye, labdakihozatal elleni akciók és ellenfélhez igazított mutatók használhatók. A felállás pozícióiban játszó játékosok meccs közben is szerepet válthatnak. Egy puszta eredménysorból nem állapítható meg megbízhatóan az alkalmazott taktika.

## Szelvények és közös események
Az azonos meccs piacainak együttes valószínűsége a mindegyik feltételt teljesítő végeredmények tömegének összege. Különböző meccsek között a szorzás függetlenségi feltevést igényel. A kombináció statisztikai modellje külön kérdés a szolgáltató kínálatától és szabályaitól.

## Eredménypiacok és odds
Az 1X2 három kizárólagos kimenetelt jelöl. Decimális odds mellett a nyers implicit valószínűség az odds reciproka. Egy teljes és kizárólagos piac inverz oddsainak összegéből egyet levonva kapjuk a túlkerekítést. Arányos normalizálással közelítő, modellfüggetlen nézet áll elő.

## Adatminőség
A minta mérete, frissessége, helyszíni bontása és származása befolyásolja az elemzést. A halasztott vagy bizonytalan kezdésű eseményt időpont nélkül nem lehet pontos órás ablakba sorolni. A sérülés, eltiltás és kezdőcsapat publikálása forrásfüggő.
