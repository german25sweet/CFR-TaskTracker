#Requires -Version 7.2
param([Parameter(Mandatory)][string]$Work)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\tools.ps1"
$Work = [IO.Path]::GetFullPath($Work)
$qt = "$Work\qt"
$logs = "$Work\logs"
New-Item -ItemType Directory -Path $logs | Out-Null

function Invoke-QtStep([string]$Name, [string]$Program, [string[]]$Params) {
    Write-Host "Qt 5.15.18 x86 / $Name"
    $log = Join-Path $logs "$Name.log"
    & $Program @Params *> $log
    if ($LASTEXITCODE -ne 0) {
        Select-String -LiteralPath $log -Pattern 'error |fatal |failed' | Select-Object -First 12 | ForEach-Object { Write-Host $_.Line }
        Get-Content -LiteralPath $log -Tail 15
        throw "Qt step failed ($Name)"
    }
}

# Use the x64 host compiler targeting x86. Keep Windows SDK headers and libraries in sync.
$programs = [Environment]::GetFolderPath('ProgramFilesX86')
$vs = & "$programs\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products '*' -version '[17.0,18.0)' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$vs) { throw 'Visual Studio 2022 C++ tools are required' }
$vc = (Get-ChildItem -LiteralPath "$vs\VC\Tools\MSVC" -Directory -Filter '14.44.*' | Sort-Object Name -Descending | Select-Object -First 1).FullName
$redist = (Get-ChildItem -LiteralPath "$vs\VC\Redist\MSVC" -Directory -Filter '14.44.*' | Sort-Object Name -Descending | Select-Object -First 1).FullName
$sdk = "$programs\Windows Kits\10"
$version = '10.0.19041.0'
$inc = "$sdk\Include\$version"
$lib = "$sdk\Lib\$version"
$crt = "$redist\x86\Microsoft.VC143.CRT"
foreach ($path in @("$vc\bin\Hostx64\x86\cl.exe","$crt\msvcp140.dll","$inc\um\Windows.h","$lib\um\x86\kernel32.lib","$sdk\bin\$version\x64\rc.exe")) {
    if (!(Test-Path -LiteralPath $path)) { throw "Required MSVC or Windows SDK component missing at $path" }
}
$env:PATH = "$vc\bin\Hostx64\x86;$vc\bin\Hostx64\x64;$sdk\bin\$version\x64;$Work\buildqt\bin;$env:PATH"
$env:INCLUDE = "$vc\include;$inc\ucrt;$inc\shared;$inc\um;$inc\winrt"
$env:LIB = "$vc\lib\x86;$lib\ucrt\x86;$lib\um\x86"
$env:VSCMD_ARG_TGT_ARCH = 'x86'
$env:VCINSTALLDIR = "$vs\VC\"
$env:CL = '/MP4 /utf-8'

$archives = [ordered]@{
    qtbase = 'B7218518B03F42A3DDE075F27BFDEF30E236B95F6AAE58DB763F4453F5CE6E7D'
    qtsvg = '51E79736446896F264823436E38FF55B27D159D8C27B5D6601662CFF381A44A9'
    qtdeclarative = '68FBE42FA5AD61C8E0F2BB588FCB669701285656F13E1FB9CDDD817D9225BA01'
}
foreach ($module in $archives.Keys) {
    $file = "$module-everywhere-opensource-src-5.15.18.zip"
    Get-VerifiedArchive "$Work\$file" $archives[$module] @(
        "https://download.qt.io/archive/qt/5.15/5.15.18/submodules/$file",
        "https://qt.mirror.constant.com/archive/qt/5.15/5.15.18/submodules/$file"
    )
    Invoke-CheckedProgram 'tar.exe' @('-xf', "$Work\$file", '-C', $Work)
}

$base = "$Work\qtbase-everywhere-src-5.15.18"
$declarative = "$Work\qtdeclarative-everywhere-src-5.15.18"
$qmake = "$Work\buildqt\bin\qmake.exe"
New-Item -ItemType Directory -Path "$Work\buildqt","$Work\buildsvg","$Work\buildqml" | Out-Null
Set-Location -LiteralPath "$Work\buildqt"
Invoke-QtStep 'configure' "$base\configure.bat" @(
    '-opensource','-confirm-license','-release','-shared','-platform','win32-msvc','-prefix',$qt,
    '-mp','-nomake','tests','-nomake','examples','-opengl','dynamic','-no-angle','-no-openssl',
    '-no-dbus','-no-icu','-no-sql-sqlite','-no-sql-odbc'
)
# qwindows uses the bundled EGL headers even with the ANGLE library disabled.
$env:INCLUDE = "$base\src\3rdparty\angle\include;$env:INCLUDE"
Invoke-QtStep 'qtbase' 'nmake.exe' @('/NOLOGO')
Invoke-QtStep 'install' 'nmake.exe' @('/NOLOGO','install')

Set-Location -LiteralPath "$Work\buildsvg"
Invoke-QtStep 'svg-configure' "$qt\bin\qmake.exe" @("$Work\qtsvg-everywhere-src-5.15.18\qtsvg.pro")
Invoke-QtStep 'svg' 'nmake.exe' @('/NOLOGO')
Invoke-QtStep 'svg-install' 'nmake.exe' @('/NOLOGO','install')

# PySide2 loads Qt5Qml.dll even for a Qt Widgets application.
Set-Location -LiteralPath "$Work\buildqml"
Invoke-QtStep 'qml-configure' $qmake @("$declarative\qtdeclarative.pro")
New-Item -ItemType Directory -Force -Path 'src' | Out-Null
Set-Location -LiteralPath "$Work\buildqml\src"
Invoke-QtStep 'qml-src' $qmake @("$declarative\src\src.pro")
Invoke-QtStep 'registrar' 'nmake.exe' @('/NOLOGO','sub-qmltyperegistrar')
Invoke-QtStep 'qml' 'nmake.exe' @('/NOLOGO','sub-qml')
Copy-Item -LiteralPath "$base\LICENSE.LGPL3" -Destination $qt
New-Item -ItemType Directory -Path "$qt\crt" | Out-Null
Get-ChildItem -LiteralPath $crt -Filter '*.dll' | Copy-Item -Destination "$qt\crt"
Copy-Item -LiteralPath "$Work\buildqml\bin\Qt5Qml.dll" -Destination "$qt\bin"
