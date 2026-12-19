"""Assemble a coherent x86 Qt runtime without copying wheel plugins of a different version."""
import shutil
import sys
import subprocess
from pathlib import Path

MODULES = ("Core", "Gui", "Widgets", "Svg", "Network", "Qml")
PLUGINS = ("platforms/qwindows.dll", "styles/qwindowsvistastyle.dll",
           "imageformats/qsvg.dll", "imageformats/qico.dll", "imageformats/qjpeg.dll",
           "iconengines/qsvgicon.dll")


def assemble(lab, output):
    qt = lab / "qt"
    vc = qt / "crt"
    version = subprocess.check_output([qt / "bin/qmake.exe", "-query", "QT_VERSION"], text=True).strip()
    if version != "5.15.18":
        raise RuntimeError(version)
    target = output / "CFR_TaskTracker_win32"
    raw = output / "intermediate" / target.name
    target.mkdir()
    for path in raw.rglob("*"):
        rel = path.relative_to(raw)
        name = path.name.lower()
        if path.is_dir() or "plugins" in rel.parts or name.startswith(("qt5", "msvcp140", "vcruntime140")):
            continue
        if name in {"qtnetwork.pyd", "libegl.dll", "libglesv2.dll", "opengl32sw.dll", "d3dcompiler_47.dll"}:
            continue
        dst = target / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dst)
    pyside = target / "PySide2"
    (target / "qt.conf").write_text("[Paths]\nPrefix=PySide2\nPlugins=plugins\nTranslations=translations\n", encoding="ascii")
    for module in MODULES:
        shutil.copy(qt / f"bin/Qt5{module}.dll", pyside)
    for plugin in PLUGINS:
        dest = pyside / "plugins" / plugin
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(qt / "plugins" / plugin, dest)
    for dll in ("msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_atomic_wait.dll",
                "msvcp140_codecvt_ids.dll", "vcruntime140.dll", "concrt140.dll"):
        shutil.copy(vc / dll, target)
    notices = target / "licenses"
    notices.mkdir()
    shutil.copyfile(Path(__file__).with_name("runtime-notices.txt"), notices / "Runtime.txt")
    assert len(list(target.rglob("Qt5*.dll"))) == len(MODULES)
    assert (pyside / "translations/qtbase_ru.qm").is_file()


if __name__ == "__main__":
    assemble(*map(Path, sys.argv[1:]))
