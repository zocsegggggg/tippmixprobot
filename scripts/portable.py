from importlib import metadata
from pathlib import Path
from shutil import copyfile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def include_notices(directory: Path):
    notices = directory / "licenses"
    notices.mkdir(exist_ok=True)
    for file in (ROOT / "licenses").iterdir():
        copyfile(file, notices / file.name)
    for name in (
        "PySide6",
        "PySide6_Essentials",
        "PySide6_Addons",
        "shiboken6",
        "httpx",
        "httpcore",
        "certifi",
        "anyio",
        "idna",
        "h11",
        "psutil",
        "tzdata",
        "typing_extensions",
        "PyInstaller",
    ):
        dist = metadata.distribution(name)
        for item in dist.files or ():
            if any(part.lower() in {"license", "licenses"} for part in item.parts) or (
                item.name.lower().startswith(("license", "copying", "notice"))
                and any(part.endswith(".dist-info") for part in item.parts)
            ):
                source = dist.locate_file(item)
                if source.is_file():
                    target = notices / name / item.name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    copyfile(source, target)


def main():
    bundle = ROOT / "dist" / "FootballIntelligence"
    if not (bundle / "FootballIntelligence.exe").is_file():
        raise SystemExit("A Windows EXE nem található.")
    for name in ("README.md", "THIRD_PARTY.md"):
        copyfile(ROOT / name, bundle / name)
    include_notices(bundle)
    output = ROOT / "release"
    output.mkdir(exist_ok=True)
    with ZipFile(
        output / "FootballIntelligencePortable.zip", "w", ZIP_DEFLATED
    ) as archive:
        for file in sorted(bundle.rglob("*")):
            if file.is_file():
                archive.write(file, Path(bundle.name) / file.relative_to(bundle))
        archive.writestr(f"{bundle.name}/portable.flag", "")


if __name__ == "__main__":
    main()
