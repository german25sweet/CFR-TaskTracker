"""Assemble the two x86 editions from the verified onedir snapshot."""
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess as sp
import sys
import zipfile

src = Path(__file__).resolve().parent
root = Path(sys.argv[1]).resolve()
release = Path(sys.argv[2]).resolve()
compiler = root / "nsis-3.13/makensis.exe"
dest = root / "package"
verified = json.loads((release/"build-manifest.json").read_text(encoding="utf-8"))
files = verified["files"]
assert verified["target"] == "Windows 8.1 x86 (6.3.9600)" and verified["qt"] == "5.15.18"
assert verified["python"].startswith("3.10.11 ")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
for name,digest in verified["sources"].items():
    assert sha(src.parent / name) == digest, name
assert sha(root/"nsis-3.13.zip") == "ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8"
with zipfile.ZipFile(root/"nsis-3.13.zip") as nsis:
    for name in nsis.namelist():
        if not name.endswith("/"):
            assert (root/name).read_bytes() == nsis.read(name), name
dest.mkdir()
portable = dest/"Portable"
app = portable/"App"
app.mkdir(parents=True)
commands = []
folders = set()
total = 0
for name, digest in sorted(files.items()):
    origin = release/"CFR_TaskTracker_win32"/name
    assert name and all(c.isalnum() or c in " ./_-+" for c in name) and not Path(name).is_absolute() and ".." not in name
    assert origin.is_file() and sha(origin) == digest
    target = app/name
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(origin,target)
    assert sha(target)==digest
    total += target.stat().st_size
    if name!="CFR_TaskTracker.exe":
        commands.append('Delete "$INSTDIR\\%s"' % Path(name))
    folders.update(d for d in Path(name).parents if d!=Path('.'))
directories = ['RMDir "$INSTDIR\\%s"' % d for d in sorted(folders,key=lambda d:(len(d.parts),str(d)),reverse=True)]
(dest/"remove-dirs.nsh").write_text("\n".join(directories)+"\n",encoding="utf-8-sig")
(dest/"remove-files.nsh").write_text("\n".join(commands)+"\n",encoding="utf-8-sig")
for fn in ["portable.nsi","setup.nsi"]:
    shutil.copyfile(src/fn,dest/fn)
    sp.run([compiler,"/V3","/INPUTCHARSET","UTF8",f"/DPACKAGE_KB={total//1024+160}",fn],check=True,cwd=dest)
for exe in [dest/"CFR-Setup-x86.exe",portable/"CFR-Portable.exe"]:
    data=exe.read_bytes()
    pe=struct.unpack_from("<I",data,60)[0]
    assert data[pe:pe+6]==b"PE\0\0L\x01"
    print(exe.name,sha(exe))
readme=dest/"README.txt"
readme.write_text((src/"readme.ru.txt").read_text(encoding="utf-8"),encoding="utf-8-sig")
shutil.copyfile(root/"nsis-3.13/COPYING",dest/"NSIS-LICENSE.txt")
table = {p.relative_to(dest).as_posix():sha(p) for p in
          [dest/"CFR-Setup-x86.exe",readme,dest/"NSIS-LICENSE.txt",portable/"CFR-Portable.exe"]+
          [app/n for n in files]}
assert len(table) == len(files) + 4
archive=dest/"CFR-1.4-Windows-8.1-x86.zip"
with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for n in table:
        z.write(dest/n,n)
with zipfile.ZipFile(archive) as z:
    assert z.namelist()==list(table) and z.testzip() is None
    for n,d in table.items():
        assert hashlib.sha256(z.read(n)).hexdigest()==d
(dest/"verification.json").write_text(json.dumps({"zip":sha(archive),"files":table},indent=2),encoding="utf-8")
print("OK",len(table),archive.stat().st_size,sha(archive))
