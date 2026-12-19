Unicode true
RequestExecutionLevel user
ManifestDPIAware true
ManifestSupportedOS all
!include "LogicLib.nsh"
!include "WinVer.nsh"
Name "CFR Portable"
SilentInstall silent
AutoCloseWindow true
OutFile "Portable\CFR-Portable.exe"
VIProductVersion "1.4.0.0"
VIAddVersionKey "ProductName" "CFR Portable"
VIAddVersionKey "FileDescription" "Переносной журнал проверок CFR"
VIAddVersionKey "FileVersion" "1.4"
VIAddVersionKey "LegalCopyright" "CFR"

Section
  ${IfNot} ${AtLeastWin8.1}
    MessageBox MB_OK|MB_ICONSTOP "Нужна Windows 8.1 или более новая версия."
    SetErrorLevel 1
    Quit
  ${EndIf}
  IfFileExists "$EXEDIR\App\CFR_TaskTracker.exe" ready
    MessageBox MB_ICONSTOP|MB_OK "Распакуйте папку Portable целиком. Не найден App\CFR_TaskTracker.exe."
    SetErrorLevel 1
    Quit
  ready:
  ClearErrors
  CreateDirectory "$EXEDIR\Data"
  IfErrors readonly
  GetTempFileName $0 "$EXEDIR\Data"
  IfErrors readonly
  Delete "$0"
  IfErrors readonly
  SetOutPath "$EXEDIR\App"
  ExecWait '"$EXEDIR\App\CFR_TaskTracker.exe" --data-dir "$EXEDIR\Data"' $0
  IfErrors failed
  SetErrorLevel $0
  Quit
  readonly:
    MessageBox MB_ICONSTOP|MB_OK "Для работы CFR нужна запись в папку Portable\Data. Перенесите всю папку Portable в доступное место."
    SetErrorLevel 2
    Quit
  failed:
    MessageBox MB_ICONSTOP|MB_OK "Не удалось запустить CFR. Распакуйте архив полностью и проверьте доступ к файлам."
    SetErrorLevel 3
SectionEnd
