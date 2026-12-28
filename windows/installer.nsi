Unicode true
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 32
!include "MUI2.nsh"
!include "x64.nsh"
!include "WinVer.nsh"
!define INFO "Software\Microsoft\Windows\CurrentVersion\Uninstall\Shiying"
!define MUI_ICON "app.ico"
!define MUI_UNICON "app.ico"
!define MUI_ABORTWARNING
Name "拾影"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\Shiying"
VIProductVersion 1.2.0.0
VIAddVersionKey /LANG=2052 "ProductName" "拾影"
VIAddVersionKey /LANG=2052 "FileDescription" "拾影安装程序"
VIAddVersionKey /LANG=2052 "ProductVersion" "1.2.0"
VIAddVersionKey /LANG=2052 "FileVersion" "1.2.0.0"
VIAddVersionKey /LANG=2052 "LegalCopyright" "拾影"
!define MUI_WELCOMEPAGE_TITLE "安装拾影 1.2.0"
!define MUI_WELCOMEPAGE_TEXT "多平台视频与图文下载工具$\r$\n$\r$\n安装在当前账户下，并在桌面和开始菜单创建快捷方式。无需另外安装 Python 或 FFmpeg。$\r$\n$\r$\n请只下载有权保存的内容。"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\Shiying.exe"
!define MUI_FINISHPAGE_RUN_TEXT "打开拾影"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"

Function .onInit
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP|MB_OK "拾影需要 Windows 10 或 11 的 64 位系统。" /SD IDOK
    SetErrorLevel 2
    Abort
  ${EndIf}
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\Shiying"
  IfFileExists "$INSTDIR\*.*" 0 ready
    MessageBox MB_ICONINFORMATION|MB_OK "拾影安装目录已存在。请先在系统设置中卸载旧版，或检查安装目录。已下载的作品会保留。" /SD IDOK
    SetErrorLevel 3
    Abort
  ready:
FunctionEnd

Section "拾影"
  SetShellVarContext current
  SetRegView 64
  SetOutPath "$INSTDIR"
  SetOverwrite off
  File /r "${PAYLOAD}/*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "${INFO}" "DisplayName" "拾影"
  WriteRegStr HKCU "${INFO}" "DisplayVersion" "1.2.0"
  WriteRegStr HKCU "${INFO}" "DisplayIcon" "$INSTDIR\Shiying.exe"
  WriteRegStr HKCU "${INFO}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${INFO}" "InstallLocation" "$INSTDIR"
  WriteRegDWORD HKCU "${INFO}" "NoModify" 1
  WriteRegDWORD HKCU "${INFO}" "NoRepair" 1
  IfFileExists "$DESKTOP\拾影.lnk" noDesktop
    CreateShortCut "$DESKTOP\拾影.lnk" "$INSTDIR\Shiying.exe"
    WriteRegDWORD HKCU "${INFO}" "Desktop" 1
  noDesktop:
  IfFileExists "$SMPROGRAMS\拾影.lnk" noStart
    CreateShortCut "$SMPROGRAMS\拾影.lnk" "$INSTDIR\Shiying.exe"
    WriteRegDWORD HKCU "${INFO}" "Menu" 1
  noStart:
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  SetRegView 64
  ReadRegStr $0 HKCU "${INFO}" "InstallLocation"
  StrCmp $0 "$INSTDIR" +2 0
    Abort
  ClearErrors
  Delete "$INSTDIR\Shiying.exe"
  IfErrors 0 closed
    MessageBox MB_OK|MB_ICONEXCLAMATION "请先退出拾影，然后重新卸载。" /SD IDOK
    Abort
  closed:
  ReadRegDWORD $0 HKCU "${INFO}" "Desktop"
  StrCmp $0 1 0 +2
    Delete "$DESKTOP\拾影.lnk"
  ReadRegDWORD $0 HKCU "${INFO}" "Menu"
  StrCmp $0 1 0 +2
    Delete "$SMPROGRAMS\拾影.lnk"
  !include "${PAYLOAD}.nsh"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${INFO}"
SectionEnd
