Unicode true
RequestExecutionLevel user
ManifestDPIAware true
ManifestSupportedOS all
SetCompressor /SOLID lzma
SetCompressorDictSize 32
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "WinVer.nsh"
!define CAPTION "CFR — Контроль заданий"
!define REGKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\CFR-TaskTracker"
!define TARGET "$LOCALAPPDATA\Programs\CFR-TaskTracker"
Name "${CAPTION}"
OutFile "CFR-Setup-x86.exe"
InstallDir "${TARGET}"
ShowInstDetails nevershow
ShowUninstDetails nevershow
VIProductVersion "1.4.0.0"
VIAddVersionKey "ProductName" "CFR"
VIAddVersionKey "FileDescription" "Установка CFR для Windows x86"
VIAddVersionKey "FileVersion" "1.4"
VIAddVersionKey "LegalCopyright" "CFR"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Установка CFR"
!define MUI_WELCOMEPAGE_TEXT "Журнал проверок будет установлен для текущего пользователя.$\r$\n$\r$\nПапка программы$\r$\n$INSTDIR$\r$\n$\r$\nЯрлык появится в меню «Пуск». Рабочая база хранится отдельно и сохраняется при удалении программы.$\r$\n$\r$\nЗакройте открытые окна CFR и нажмите «Установить»."
!define MUI_WELCOMEPAGE_BUTTON "Установить"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "CFR установлен"
!define MUI_FINISHPAGE_TEXT "Откройте «CFR — Контроль заданий» в меню «Пуск»."
!define MUI_FINISHPAGE_RUN "$INSTDIR\CFR_TaskTracker.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Запустить CFR"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Russian"

Var OwnedFolder
Var OwnedRegistration
Var OwnedShortcut

!macro ClearRegistration
  DeleteRegValue HKCU "${REGKEY}" "DisplayName"
  DeleteRegValue HKCU "${REGKEY}" "DisplayVersion"
  DeleteRegValue HKCU "${REGKEY}" "DisplayIcon"
  DeleteRegValue HKCU "${REGKEY}" "InstallLocation"
  DeleteRegValue HKCU "${REGKEY}" "UninstallString"
  DeleteRegValue HKCU "${REGKEY}" "NoModify"
  DeleteRegValue HKCU "${REGKEY}" "NoRepair"
  DeleteRegValue HKCU "${REGKEY}" "EstimatedSize"
  DeleteRegKey /ifempty HKCU "${REGKEY}"
!macroend

Function .onInstFailed
  SetOutPath "$TEMP"
  ${If} $OwnedShortcut == 1
    Delete "$SMPROGRAMS\${CAPTION}.lnk"
  ${EndIf}
  ${If} $OwnedFolder == 1
    Delete "$INSTDIR\CFR_TaskTracker.exe"
    !include "remove-files.nsh"
    !include "remove-dirs.nsh"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir "$INSTDIR"
  ${EndIf}
  ${If} $OwnedRegistration == 1
    !insertmacro ClearRegistration
  ${EndIf}
FunctionEnd

Function .onInit
  SetShellVarContext current
  StrCpy $INSTDIR "${TARGET}"
  ${IfNot} ${AtLeastWin8.1}
    MessageBox MB_OK|MB_ICONSTOP "Нужна Windows 8.1 или более новая версия." /SD IDOK
    Abort
  ${EndIf}
  IfFileExists "$INSTDIR\*.*" 0 +3
    MessageBox MB_OK|MB_ICONSTOP "Папка программы уже существует. Если CFR установлен, удалите его через панель управления. Рабочая база сохранится. Для повторной установки папка программы должна быть свободна." /SD IDOK
    Abort
  IfFileExists "$SMPROGRAMS\${CAPTION}.lnk" 0 +3
    MessageBox MB_OK|MB_ICONSTOP "В меню «Пуск» уже есть одноимённый ярлык. Проверьте прежнюю установку." /SD IDOK
    Abort
FunctionEnd

Section "CFR"
  SetShellVarContext current
  StrCpy $INSTDIR "${TARGET}"
  ; Reserve a fresh registration. Never take over an existing entry.
  System::Call 'advapi32::RegCreateKeyExW(p 0x80000001, w "${REGKEY}", i 0, p 0, i 0, i 0x2001F, p 0, *p .r1, *i .r2) i .r0'
  StrCmp $0 0 0 occupied
  System::Call 'advapi32::RegCloseKey(p r1)'
  StrCmp $2 1 claimed
  occupied:
    MessageBox MB_OK|MB_ICONSTOP "Не удалось создать новую запись CFR. Проверьте прежнюю установку и права текущего пользователя." /SD IDOK
    Abort
  claimed:
  StrCpy $OwnedRegistration 1
  CreateDirectory "$LOCALAPPDATA\Programs"
  StrCpy $0 "$INSTDIR"
  System::Call 'kernel32::CreateDirectoryW(w r0, p 0) i .r1'
  StrCmp $1 0 failed
  StrCpy $OwnedFolder 1
  ClearErrors
  SetOutPath "$INSTDIR"
  SetOverwrite off
  File /r "Portable\App\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  IfErrors failed
  IfFileExists "$SMPROGRAMS\${CAPTION}.lnk" failed
  CreateShortcut "$SMPROGRAMS\${CAPTION}.lnk" "$INSTDIR\CFR_TaskTracker.exe"
  IfErrors failed
  StrCpy $OwnedShortcut 1
  WriteRegStr HKCU "${REGKEY}" "DisplayName" "${CAPTION}"
  WriteRegStr HKCU "${REGKEY}" "DisplayVersion" "1.4"
  WriteRegStr HKCU "${REGKEY}" "DisplayIcon" "$INSTDIR\CFR_TaskTracker.exe"
  WriteRegStr HKCU "${REGKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${REGKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${REGKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${REGKEY}" "NoRepair" 1
  WriteRegDWORD HKCU "${REGKEY}" "EstimatedSize" ${PACKAGE_KB}
  IfErrors failed finished
  failed:
    MessageBox MB_OK|MB_ICONSTOP "Не удалось завершить установку. Проверьте права на папку и свободное место." /SD IDOK
    Abort
  finished:
SectionEnd

Function un.onInit
  SetShellVarContext current
  ReadRegStr $0 HKCU "${REGKEY}" "InstallLocation"
  StrCmp $INSTDIR "${TARGET}" 0 invalid
  StrCmp $0 $INSTDIR accepted invalid
  invalid:
    MessageBox MB_ICONSTOP|MB_OK "Не удалось подтвердить папку установленного CFR." /SD IDOK
    Abort
  accepted:
FunctionEnd

Section "Uninstall"
  SetShellVarContext current
  SetOutPath "$TEMP"
  ClearErrors
  Delete "$INSTDIR\CFR_TaskTracker.exe"
  IfErrors locked
  !include "remove-files.nsh"
  IfErrors locked
  !include "remove-dirs.nsh"
  ClearErrors
  Delete "$SMPROGRAMS\${CAPTION}.lnk"
  IfErrors locked
  Delete "$INSTDIR\Uninstall.exe"
  IfErrors locked
  !insertmacro ClearRegistration
  RMDir "$INSTDIR"
  Goto removed
  locked:
    MessageBox MB_ICONSTOP|MB_OK "Не удалось удалить все файлы. Закройте CFR и повторите удаление через панель управления." /SD IDOK
    Abort
  removed:
SectionEnd
