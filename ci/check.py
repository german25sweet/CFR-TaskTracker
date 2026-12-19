"""Run the test suite with the same Qt binaries used by the frozen application."""
import os
import shutil
import sys
import unittest
from pathlib import Path

base = Path(sys.argv[1]).resolve()
source = Path(__file__).resolve().parents[1]
site = base / "env/Lib/site-packages"
dest = base / "qt-test/PySide2"
dest.mkdir(parents=True)
shutil.copytree(site / "shiboken2", dest.parent / "shiboken2")
for path in (site / "PySide2").glob("*"):
    if path.suffix == ".py" or path.name in (
        "QtWidgets.pyd", "QtTest.pyd", "QtCore.pyd", "QtGui.pyd", "pyside2.abi3.dll"
    ):
        shutil.copy(path, dest)
for dll in ("Core", "Gui", "Widgets", "Test", "Network", "Svg", "Qml"):
    shutil.copy(base / f"qt/bin/Qt5{dll}.dll", dest)
for file in (base / "qt/crt").glob("*.dll"):
    shutil.copy(file, dest)
os.environ["QT_PLUGIN_PATH"] = str(base / "qt/plugins")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PATH"] = str(dest) + os.pathsep + os.environ["PATH"]
sys.path[:0] = [str(source), str(dest.parent)]
from PySide2.QtCore import qVersion

assert qVersion() == "5.15.18", qVersion()
print(f"Python {sys.version} • Qt {qVersion()}", flush=True)
tests = unittest.defaultTestLoader.discover(str(source))
assert tests.countTestCases() > 0
result = unittest.TextTestRunner(verbosity=2).run(tests)
sys.exit(not result.wasSuccessful())
