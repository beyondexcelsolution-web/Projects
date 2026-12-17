; ============================================================================
; Prajamach Global Solution - Multi-Branch ERP Professional Windows Installer
; Zero-Config SQLite + Zero-Storage RTDB Relay + Silent System Tray + Auto-Start
; ============================================================================

!include "MUI2.nsh"
!include "FileFunc.nsh"

; --- Product Metadata ---
!define APP_NAME        "Prajamach Global Solution ERP"
!define APP_VERSION     "1.1.0"
!define APP_PUBLISHER   "Prajamach Global Solution"
!define APP_EXE         "Prajamach_ERP.exe"
!define UNINST_KEY      "Software\Microsoft\Windows\CurrentVersion\Uninstall\PrajamachERP"
!define RUN_KEY         "Software\Microsoft\Windows\CurrentVersion\Run"

Name "${APP_NAME} ${APP_VERSION}"
OutFile "dist\Prajamach_ERP_Setup.exe"
InstallDir "$LOCALAPPDATA\Prajamach_ERP"
InstallDirRegKey HKCU "${UNINST_KEY}" "InstallLocation"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ShowInstDetails show
ShowUninstDetails show
Unicode True

; --- Version Info Properties ---
VIProductVersion "1.1.0.0"
VIAddVersionKey "ProductName"      "${APP_NAME}"
VIAddVersionKey "CompanyName"      "${APP_PUBLISHER}"
VIAddVersionKey "FileDescription"  "${APP_NAME} Windows Installer"
VIAddVersionKey "FileVersion"      "${APP_VERSION}"
VIAddVersionKey "ProductVersion"   "${APP_VERSION}"
VIAddVersionKey "LegalCopyright"   "Copyright (c) 2026 ${APP_PUBLISHER}"

; --- Modern UI 2 Branding (Royal Blue Theme + Blue P Icon) ---
!define MUI_ICON "installer_assets\prajamach.ico"
!define MUI_UNICON "installer_assets\prajamach.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "installer_assets\wizard_welcome.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "installer_assets\wizard_welcome.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "installer_assets\wizard_header.bmp"
!define MUI_ABORTWARNING

; Welcome Page text
!define MUI_WELCOMEPAGE_TITLE "Welcome to ${APP_NAME} Setup"
!define MUI_WELCOMEPAGE_TEXT "This wizard will install ${APP_NAME} on your computer. No Python, MySQL, or external database setup is required.$\r$\n$\r$\nKey Features:$\r$\n  • Runs silently in System Tray (Zero black CMD windows)$\r$\n  • Auto-starts with Windows so mobile entries sync anytime$\r$\n  • 100% Data owned locally + Automatic Google Drive Backup$\r$\n  • Multi-Branch Inventory, GST Billing, Field Expenses & GPS$\r$\n$\r$\nClick Next to continue."

; Finish Page text & auto-launch checkbox
!define MUI_FINISHPAGE_TITLE "Installation Complete!"
!define MUI_FINISHPAGE_TEXT "${APP_NAME} has been installed successfully and configured to run quietly in the background.$\r$\n$\r$\nLook for the blue 'P' icon near the Windows clock anytime you want to open or back up the ERP.$\r$\nClick Finish to launch now."
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Launch ${APP_NAME} now"

; --- Clean Next -> Next -> Install -> Finish Flow ---
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

; --- Uninstaller Pages ---
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "English"

; --- Main Installation Section ---
Section "Install"
    ; Stop any existing running instance silently before upgrading
    nsExec::ExecToLog 'taskkill /F /IM "${APP_EXE}"'
    Sleep 800

    SetOutPath "$INSTDIR"

    ; Core console-less standalone application + pre-bundled Relay preset + icon
    File "dist\${APP_EXE}"
    File "installer_assets\prajamach.ico"
    File "firebase_preset.json"
    File "README.md"

    ; Create local SQLite data, backups & uploads folders
    CreateDirectory "$INSTDIR\data"
    CreateDirectory "$INSTDIR\backups"
    CreateDirectory "$INSTDIR\uploads"
    CreateDirectory "$INSTDIR\logs"

    ; Create Uninstaller
    WriteUninstaller "$INSTDIR\Uninstall.exe"

    ; Desktop Shortcut (with Royal Blue P icon)
    CreateShortcut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\prajamach.ico" 0

    ; Start Menu Shortcuts
    CreateDirectory "$SMPROGRAMS\${APP_NAME}"
    CreateShortcut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\prajamach.ico" 0
    CreateShortcut "$SMPROGRAMS\${APP_NAME}\Uninstall ${APP_NAME}.lnk" "$INSTDIR\Uninstall.exe" "" "$INSTDIR\prajamach.ico" 0

    ; Auto-start silently with Windows so field mobile sync is ALWAYS active (no popup, no CMD!)
    WriteRegStr HKCU "${RUN_KEY}" "PrajamachGlobalERP" '"$INSTDIR\${APP_EXE}" --silent'

    ; Register in Windows Settings -> Apps / Add or Remove Programs
    ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
    IntFmt $0 "0x%08X" $0
    WriteRegStr HKCU "${UNINST_KEY}" "DisplayName"     "${APP_NAME}"
    WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion"  "${APP_VERSION}"
    WriteRegStr HKCU "${UNINST_KEY}" "Publisher"       "${APP_PUBLISHER}"
    WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon"     "$INSTDIR\prajamach.ico"
    WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" "$0"
    WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify"      1
    WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair"      1
SectionEnd

; --- Uninstaller Section ---
Section "Uninstall"
    nsExec::ExecToLog 'taskkill /F /IM "${APP_EXE}"'
    Sleep 800

    DeleteRegValue HKCU "${RUN_KEY}" "PrajamachGlobalERP"
    Delete "$DESKTOP\${APP_NAME}.lnk"
    RMDir /r "$SMPROGRAMS\${APP_NAME}"

    Delete "$INSTDIR\${APP_EXE}"
    Delete "$INSTDIR\prajamach.ico"
    Delete "$INSTDIR\firebase_preset.json"
    Delete "$INSTDIR\pwa_firebase_config.js"
    Delete "$INSTDIR\README.md"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir /r "$INSTDIR\logs"
    RMDir "$INSTDIR\uploads"
    RMDir "$INSTDIR\backups"
    RMDir "$INSTDIR\data"
    RMDir "$INSTDIR"

    DeleteRegKey HKCU "${UNINST_KEY}"
SectionEnd
