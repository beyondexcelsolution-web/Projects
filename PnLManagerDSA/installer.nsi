!include "MUI2.nsh"

; ==================== APP METADATA (FIXED ID SO ALWAYS OVERWRITES SAME APP) ====================
!define APP_NAME "P&L Manager"
!define APP_FULL_NAME "P&L Manager — DSA Finance Suite"
!define APP_VERSION "2.3.2"
!define APP_PUBLISHER "Andromeda DSA Solutions"
!define APP_EXE "PnL_Manager.exe"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PnLManagerDSA"

Name "${APP_NAME} ${APP_VERSION}"
OutFile "installer_out\PnL_Manager_Setup.exe"
InstallDir "$LOCALAPPDATA\PnL_Manager"
InstallDirRegKey HKCU "${UNINST_KEY}" "InstallLocation"
RequestExecutionLevel user
SetCompressor /SOLID lzma
Unicode True

; ==================== MODERN UI APPEARANCE ====================
!define MUI_ICON "static\icons\app.ico"
!define MUI_UNICON "static\icons\app.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Welcome to ${APP_NAME} Setup"
!define MUI_WELCOMEPAGE_TEXT "This wizard will install or update ${APP_FULL_NAME} (v${APP_VERSION}) on your laptop.$\r$\n$\r$\nIf an older version is already installed, it will safely update the same app while keeping your existing database intact.$\r$\n$\r$\nClick Next to continue."

!define MUI_FINISHPAGE_TITLE "${APP_NAME} Ready!"
!define MUI_FINISHPAGE_TEXT "${APP_NAME} v${APP_VERSION} has been installed on your laptop.$\r$\n$\r$\nClick Finish to launch the app on localhost."
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Launch ${APP_NAME} now"

; ==================== WIZARD PAGES ====================
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "English"

; ==================== INSTALL / IN-PLACE OVERWRITE SECTION ====================
Section "Install"
  ; Ensure ANY running older instance (PnL_Manager or older PnL_Manager_Demo) is stopped before overwriting
  nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /F /T /IM "${APP_EXE}"'
  nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /F /T /IM "PnL_Manager_Demo.exe"'
  Sleep 1200
  nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /F /T /IM "${APP_EXE}"'
  Sleep 500

  ; Clean old bundled UI & runtime directories so NO stale older files survive
  ; (PnL_Manager_Data\ database folder is NEVER touched!)
  RMDir /r "$INSTDIR\static"
  RMDir /r "$INSTDIR\templates"
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\${APP_EXE}"
  Delete "$DESKTOP\P&L Manager Demo.lnk"

  SetOutPath "$INSTDIR"
  SetOverwrite on

  ; Overwrite app binaries & assets ONLY (PnL_Manager_Data\ database is NEVER touched!)
  File /r "dist\PnL_Manager\*.*"
  File "CLIENT_TESTING_GUIDE.txt"

  ; Skip Desktop/Registry hooks ONLY during automated build self-verification
  IfFileExists "$INSTDIR\.verify_only" skip_sys_hooks

  ; Overwrite exact same Desktop & Start Menu shortcuts (never creates duplicate apps)
  CreateShortcut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\static\icons\app.ico" 0

  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\static\icons\app.ico" 0
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\Testing Guide.lnk" "$INSTDIR\CLIENT_TESTING_GUIDE.txt"
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\Uninstall ${APP_NAME}.lnk" "$INSTDIR\Uninstall.exe"

  ; Single consistent Windows Add/Remove Programs registration
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APP_FULL_NAME}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1

  skip_sys_hooks:
SectionEnd

; ==================== UNINSTALL SECTION ====================
Section "Uninstall"
  nsExec::ExecToLog 'taskkill /F /IM "${APP_EXE}"'
  Sleep 400
  Delete "$DESKTOP\${APP_NAME}.lnk"
  RMDir /r "$SMPROGRAMS\${APP_NAME}"
  Delete "$INSTDIR\Uninstall.exe"
  Delete "$INSTDIR\CLIENT_TESTING_GUIDE.txt"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "${UNINST_KEY}"
SectionEnd
