"""Сверяет PE и упаковывает проверяемое дерево без пользовательских данных."""
import hashlib
import json
import struct
import sys
import sqlite3
from pathlib import Path
from importlib.metadata import version

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def architecture(path):
    with path.open("rb") as f:
        assert f.read(2) == b"MZ"
        f.seek(60)
        f.seek(struct.unpack("<I", f.read(4))[0])
        assert f.read(6) == b"PE\0\0L\x01", path
        f.seek(18, 1)
        assert f.read(2) == b"\x0b\x01", path

def package(dest):
    folder = dest / "CFR_TaskTracker_win32"
    root = Path(__file__).resolve().parent
    inputs = ("*.py", "*.ps1", "CFR.spec", "requirements.txt", "runtime-notices.txt",
              "ci/*.py", "ci/*.ps1", "distribution/*.nsi", "distribution/package.py",
              "distribution/readme.ru.txt", "assets/*.svg", "assets/*.ttf", "assets/Noto-LICENSE.txt")
    sources = {p.relative_to(root).as_posix(): digest(p) for pattern in inputs for p in sorted(root.glob(pattern))}
    files = {p.relative_to(folder).as_posix(): digest(p) for p in sorted(folder.rglob("*")) if p.is_file()}
    for required in ("CFR_TaskTracker.exe", "ucrtbase.dll", "python310.dll", "Qt5Core.dll", "qwindows.dll",
                     "NotoSans-SemiBold.ttf", "check.svg", "MSVCP140.dll"):
        assert any(p.split("/")[-1].lower() == required.lower() for p in files), required
    assert not any(name.lower().endswith("qtnetwork.pyd") for name in files)
    required_qt = {"Qt5" + mod + ".dll" for mod in ("Core", "Gui", "Widgets", "Qml", "Network", "Svg")}
    assert {Path(key).name for key in files if Path(key).match("Qt5*.dll")} == required_qt
    count = 0
    for name in files:
        ext = Path(name).suffix.lower()
        assert ext not in (".sqlite", ".db", ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".djvu", ".djv")
        if ext in (".pyd", ".exe", ".dll"):
            architecture(folder / name)
            count += 1
    packages = {line.split("==")[0]:version(line.split("==")[0])
                for line in (root/"requirements.txt").read_text().splitlines() if line}
    import pefile
    versions = {}
    for rel in files:
        if Path(rel).name in required_qt or (rel.startswith("PySide2/plugins/") and rel.endswith(".dll")):
            with pefile.PE(str(folder / rel), fast_load=True) as pe:
                pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
                info = pe.VS_FIXEDFILEINFO[0]
                value = (info.FileVersionMS >> 16, info.FileVersionMS & 65535, info.FileVersionLS >> 16)
                assert value == (5, 15, 18), (rel, value)
                versions[rel] = ".".join(map(str, value))
    data = dict(target="Windows 8.1 x86 (6.3.9600)", host=sys.getwindowsversion()[:3], python=sys.version, qt="5.15.18", qt_files=versions,
                python_packages=packages, sqlite=sqlite3.sqlite_version, arch="x86", pe_count=count,
                exe_sha256=files["CFR_TaskTracker.exe"], sources=sources,
                files=files)
    (dest/"build-manifest.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print("PE32", count, "files", len(files), "exe", data["exe_sha256"])

if __name__ == "__main__":
    package(Path(sys.argv[1]))
