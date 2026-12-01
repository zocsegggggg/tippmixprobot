# Külső komponensek

Az OpenFootball mérkőzésadatokat a projekt közkincsként (public domain) teszi közzé. Forrás és adatfrissítési tájékoztató a [football.json tárolójában](https://github.com/openfootball/football.json) található.

A grafikus keretrendszer Qt for Python (PySide6 és Shiboken6). A terjesztés dinamikusan betöltött Qt-könyvtárakat használ. A Qt/PySide LGPLv3 feltételei, forrása és módosítási információja a [Qt for Python licencoldalán](https://doc.qt.io/qtforpython-6/licenses.html) és a [Qt for Python forrástárolójában](https://code.qt.io/cgit/pyside/pyside-setup.git/) található. A megfelelő Qt forrásverzió 6.8.3 a [Qt archívumból](https://download.qt.io/archive/qt/6.8/6.8.3/) érhető el. A csomag a telepített függőségek licencfájljait a `licenses` könyvtárban tartalmazza.

Az Ollama és a helyi modellek külön telepíthetők. A Qwen2.5-1.5B és 7B modellkártyái és licencei a [Qwen kiadói oldalán](https://huggingface.co/Qwen) érhetők el.

A helyi történelmi eseményimport a StatsBomb Open Data JSON-formátumát olvassa. Az adatfájlok külön szerezhetők be. A származtatott elemzés nyilvános megosztásakor a StatsBomb forrás- és logómegjelölési feltételeit kell követni. [StatsBomb Open Data](https://github.com/statsbomb/open-data)
