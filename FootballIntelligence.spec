from pathlib import Path

root = Path(SPECPATH)
assets = root / "fiai" / "resources"
a = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    binaries=[],
    datas=[(str(assets / "knowledge_hu.md"), "fiai/resources"),
           (str(assets / "fiai.png"), "fiai/resources")],
    hiddenimports=["tzdata"],
    excludes=["tkinter", "unittest"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name="FootballIntelligence",
    console=False, icon=str(assets / "fiai.ico"), upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="FootballIntelligence")
