!include "MUI2.nsh"

!ifndef APP_VERSION
  !define APP_VERSION "0.3.0"
!endif
!ifndef OUT_FILE
  !define OUT_FILE "Muse-Immortal-Setup.exe"
!endif

Name "Muse 灵境 ${APP_VERSION}"
OutFile "${OUT_FILE}"
Unicode True
InstallDir "$LOCALAPPDATA\Programs\MuseImmortal"
RequestExecutionLevel user

!define MUI_ICON "..\..\assets\muse-icon.ico"
!define MUI_UNICON "..\..\assets\muse-icon.ico"
!define MUI_ABORTWARNING

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\Muse-Immortal.exe"
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"

Section "Muse 灵境主程序" SecMain
  SetOutPath "$INSTDIR"
  File "/oname=Muse-Immortal.exe" "${BIN_PATH}"
  !ifdef FASCON_DLL
    File "/oname=muse_fascon_core.dll" "${FASCON_DLL}"
  !endif
  File "..\..\assets\muse-icon.ico"

  CreateDirectory "$SMPROGRAMS\Muse 灵境"
  CreateShortcut "$SMPROGRAMS\Muse 灵境\Muse 灵境.lnk" "$INSTDIR\Muse-Immortal.exe" "" "$INSTDIR\muse-icon.ico" 0
  CreateShortcut "$SMPROGRAMS\Muse 灵境\卸载 Muse 灵境.lnk" "$INSTDIR\Uninstall.exe" "" "$INSTDIR\muse-icon.ico" 0
  CreateShortcut "$DESKTOP\Muse 灵境.lnk" "$INSTDIR\Muse-Immortal.exe" "" "$INSTDIR\muse-icon.ico" 0

  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MuseImmortal" "DisplayName" "Muse 灵境"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MuseImmortal" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MuseImmortal" "DisplayIcon" "$INSTDIR\muse-icon.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MuseImmortal" "Publisher" "Muse Team"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MuseImmortal" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\Muse 灵境.lnk"
  Delete "$SMPROGRAMS\Muse 灵境\Muse 灵境.lnk"
  Delete "$SMPROGRAMS\Muse 灵境\卸载 Muse 灵境.lnk"
  RMDir "$SMPROGRAMS\Muse 灵境"
  Delete "$INSTDIR\Muse-Immortal.exe"
  Delete "$INSTDIR\muse_fascon_core.dll"
  Delete "$INSTDIR\muse-icon.ico"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MuseImmortal"
SectionEnd
