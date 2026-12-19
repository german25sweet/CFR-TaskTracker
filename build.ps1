#Requires -Version 7.2
param([Parameter(Mandatory)][string]$Work)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = '1'
$env:PYTHONHASHSEED = '0'
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
. "$PSScriptRoot\ci\tools.ps1"

$Work = [IO.Path]::GetFullPath($Work)
$Output = Join-Path $Work 'output'
$Dist = Join-Path $Work 'distribution'
$Python = Join-Path $Work 'env\Scripts\python.exe'
$env:PYINSTALLER_CONFIG_DIR = Join-Path $Work 'pyi-config'
$env:CFR_UCRT = Join-Path $Work 'c\Redist\10.0.19041.0\ucrt\DLLs\x86'
if ((Test-Path -LiteralPath "$Work\env") -or (Test-Path -LiteralPath $Output) -or (Test-Path -LiteralPath "$Dist\package")) {
    throw 'Select a fresh build directory'
}
Push-Location -LiteralPath $PSScriptRoot
try {
    New-Item -ItemType Directory -Force -Path $Dist | Out-Null
    Get-VerifiedArchive "$Work\pythonx86.zip" '583728E637F29E641A039B7AE1E88285DAAA4527193225D2C01D63A467E2A826' @(
        'https://api.nuget.org/v3-flatcontainer/pythonx86/3.10.11/pythonx86.3.10.11.nupkg'
    )
    Get-VerifiedArchive "$Work\sdk.zip" '35074CAFACC99A47E87C25641F98E0952576487FE29607103F83D61540AD0523' @(
        'https://api.nuget.org/v3-flatcontainer/microsoft.windows.sdk.cpp/10.0.19041.5/microsoft.windows.sdk.cpp.10.0.19041.5.nupkg'
    )
    Get-VerifiedArchive "$Dist\nsis-3.13.zip" 'BA63DFFC4410EE89193E1CB5A41989991BD77C61068DA17E3156D136B7B0B3D8' @(
        'https://downloads.sourceforge.net/project/nsis/NSIS%203/3.13/nsis-3.13.zip',
        'https://netix.dl.sourceforge.net/project/nsis/NSIS%203/3.13/nsis-3.13.zip'
    )
    Invoke-CheckedProgram 'tar.exe' @('-xf', "$Dist\nsis-3.13.zip", '-C', $Dist)
    Invoke-CheckedProgram 'tar.exe' @('-xf', "$Work\sdk.zip", '-C', $Work, 'c/Redist/10.0.19041.0/ucrt/DLLs/x86')
    New-Item -ItemType Directory -Path "$Work\py310" | Out-Null
    Invoke-CheckedProgram 'tar.exe' @('-xf', "$Work\pythonx86.zip", '-C', "$Work\py310")
    Invoke-CheckedProgram "$Work\py310\tools\python.exe" @('-I','-m','venv',"$Work\env")
    Invoke-CheckedProgram $Python @('-I','-c',"import struct,sys; assert struct.calcsize('P')==4 and sys.version_info[:3]==(3,10,11)")
    Invoke-CheckedProgram $Python @('-I','-m','pip','install','--only-binary=:all:','--require-hashes','-r','requirements.txt')
    Invoke-CheckedProgram $Python @('-I','-m','pip','check')

    if (!(Test-Path -LiteralPath "$Work\qt\bin\Qt5Qml.dll")) {
        Invoke-CheckedProgram 'pwsh.exe' @('-NoProfile','-File',"$PSScriptRoot\ci\qt.ps1",'-Work',$Work)
    }
    Invoke-CheckedProgram $Python @('-I','ci/check.py',$Work)
    Invoke-CheckedProgram $Python @('-I','-m','PyInstaller','--clean','--distpath',"$Output\intermediate",'--workpath',"$Work\build",'CFR.spec')
    Invoke-CheckedProgram $Python @('-I','runtime81.py',$Work,$Output)
    $Notices = Join-Path $Output 'CFR_TaskTracker_win32\licenses'
    Copy-Item -LiteralPath "$Work\qt\LICENSE.LGPL3" -Destination "$Notices\Qt.LGPL3.txt"
    Copy-Item -LiteralPath "$Work\py310\tools\LICENSE.txt" -Destination "$Notices\Python.txt"
    foreach ($module in 'PySide2','shiboken2') {
        foreach ($license in 'LGPLv3','GPLv3') {
            Copy-Item -LiteralPath "$Work\env\Lib\site-packages\$module-5.15.2.1.dist-info\LICENSE.$license" -Destination "$Notices\$module.$license.txt"
        }
    }
    Invoke-CheckedProgram $Python @('-I','manifest.py',$Output)
    Invoke-CheckedProgram $Python @('-I','distribution/package.py',$Dist,$Output)
} finally {
    Pop-Location
}
