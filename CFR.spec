import os
name = "CFR_TaskTracker"
a = Analysis(["main.py"], pathex=[SPECPATH],
             datas=[("assets/NotoSans-*.ttf", "assets"), ("assets/*.svg", "assets"),
                    ("assets/Noto-LICENSE.txt", "assets")], hiddenimports=[], excludes=["tkinter"])
# Collect as data after dependency analysis so system API sets are not filtered.
from pathlib import Path
ucrt = Path(os.environ["CFR_UCRT"])
assert (ucrt / 'ucrtbase.dll').is_file()
for dll in sorted(ucrt.glob('*.dll')):
    a.datas.append((dll.name, str(dll), 'DATA'))
pyz = PYZ(a.pure, a.zipped_data)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name=name,
          console=False, strip=False, upx=False)
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas, strip=False, upx=False,
               name=name + "_win32")
