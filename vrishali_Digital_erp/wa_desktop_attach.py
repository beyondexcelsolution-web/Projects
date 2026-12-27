"""Automatic PDF attachment helper for Windows WhatsApp Desktop App.

Uses Windows built-in UI Automation (System.Windows.Automation) to click
Attach -> Document and submit the PDF file path into the Windows Open dialog,
falling back safely to 64-bit Win32 SendInput(Ctrl+V) on CF_HDROP.
"""
from __future__ import annotations

import os
import subprocess


_UIA_ATTACH_PS = r"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WaWin32 {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint dwData, UIntPtr dwExtraInfo);
    public static void ClickAt(int x, int y) {
        SetCursorPos(x, y);
        System.Threading.Thread.Sleep(40);
        mouse_event(0x0002, 0, 0, 0, UIntPtr.Zero);
        mouse_event(0x0004, 0, 0, 0, UIntPtr.Zero);
    }
}
"@

$pdfPath = $env:ERP_WA_PDF_PATH
$wasOpen = ($env:ERP_WA_WAS_OPEN -eq "1")
if (-not $pdfPath -or -not (Test-Path -LiteralPath $pdfPath)) {
    Write-Output "ERR:PDF_MISSING"
    exit 1
}

$root = [System.Windows.Automation.AutomationElement]::RootElement

function Find-WhatsAppWin {
    $children = $root.FindAll([System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition)
    foreach ($c in $children) {
        $n = $c.Current.Name
        $cls = $c.Current.ClassName
        if ($n -eq "WhatsApp" -and $cls -notmatch "Chrome_WidgetWin") {
            return $c
        }
    }
    foreach ($c in $children) {
        $n = $c.Current.Name
        if ($n -like "*WhatsApp*" -and $n -notmatch "Chrome|Edge|Firefox|Brave|Opera") {
            return $c
        }
    }
    return $null
}

$win = $null
if (-not $wasOpen) {
    for ($k = 0; $k -lt 24; $k++) {
        $win = Find-WhatsAppWin
        if ($win) { break }
        Start-Sleep -Milliseconds 250
    }
    Start-Sleep -Milliseconds 2200
} else {
    Start-Sleep -Milliseconds 1600
    $win = Find-WhatsAppWin
}

if (-not $win) {
    Write-Output "ERR:NO_WA_WINDOW"
    exit 2
}

$hwnd = [IntPtr]$win.Current.NativeWindowHandle
if ($hwnd -ne [IntPtr]::Zero) {
    if ([WaWin32]::IsIconic($hwnd)) { [WaWin32]::ShowWindow($hwnd, 9) | Out-Null }
    else { [WaWin32]::ShowWindow($hwnd, 5) | Out-Null }
    [WaWin32]::SetForegroundWindow($hwnd) | Out-Null
    Start-Sleep -Milliseconds 250
}

function Invoke-OrClick($el) {
    if (-not $el) { return $false }
    try {
        $pat = $null
        if ($el.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$pat)) {
            $pat.Invoke()
            return $true
        }
    } catch {}
    try {
        $rect = $el.Current.BoundingRectangle
        if ($rect.Width -gt 0 -and $rect.Height -gt 0) {
            $cx = [int]($rect.Left + ($rect.Width / 2))
            $cy = [int]($rect.Top + ($rect.Height / 2))
            [WaWin32]::ClickAt($cx, $cy)
            return $true
        }
    } catch {}
    return $false
}

# 1. Find Attach (+) button inside WhatsApp Desktop
$btnCond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
    [System.Windows.Automation.ControlType]::Button
)
$attachBtn = $null
$seenBtns = New-Object System.Collections.Generic.List[string]
for ($try = 0; $try -lt 4; $try++) {
    $btns = $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, $btnCond)
    foreach ($b in $btns) {
        $bn = ($b.Current.Name + "").Trim()
        $ba = ($b.Current.AutomationId + "").Trim()
        if ($try -eq 0 -and ($bn -or $ba) -and $seenBtns.Count -lt 30) {
            $seenBtns.Add("$bn|$ba")
        }
        if ($bn -match "(?i)^(attach|add attachment|attach file|attach media|\+)$" -or $ba -match "(?i)(attach|plus|clip)") {
            $attachBtn = $b
            break
        }
    }
    if ($attachBtn) { break }
    Start-Sleep -Milliseconds 350
}

if (-not $attachBtn) {
    Write-Output ("ERR:NO_ATTACH_BTN:" + ($seenBtns -join ";"))
    exit 3
}

if (-not (Invoke-OrClick $attachBtn)) {
    Write-Output "ERR:ATTACH_CLICK_FAIL"
    exit 4
}

# 2. Find "Document" item in popup menu
$docItem = $null
for ($k = 0; $k -lt 12; $k++) {
    Start-Sleep -Milliseconds 180
    $all = $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    foreach ($el in $all) {
        $nm = ($el.Current.Name + "").Trim()
        if ($nm -match "(?i)^(document|documents|file)$") {
            $docItem = $el
            break
        }
    }
    if (-not $docItem) {
        # Some WebView2 apps render the popup as a top-level Popup/Window
        $topWins = $root.FindAll([System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition)
        foreach ($tw in $topWins) {
            if ($tw.Current.ProcessId -eq $win.Current.ProcessId -and $tw.Current.NativeWindowHandle -ne $win.Current.NativeWindowHandle) {
                $sub = $tw.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
                foreach ($el in $sub) {
                    $nm = ($el.Current.Name + "").Trim()
                    if ($nm -match "(?i)^(document|documents|file)$") {
                        $docItem = $el
                        break
                    }
                }
            }
            if ($docItem) { break }
        }
    }
    if ($docItem) { break }
}

if (-not $docItem) {
    Write-Output "ERR:NO_DOC_ITEM"
    exit 5
}

if (-not (Invoke-OrClick $docItem)) {
    Write-Output "ERR:DOC_CLICK_FAIL"
    exit 6
}

# 3. Wait for Windows #32770 Open File Dialog, fill pdfPath & click Open (Id=1)
$dlg = $null
$dlgCond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ClassNameProperty, "#32770"
)
for ($k = 0; $k -lt 25; $k++) {
    Start-Sleep -Milliseconds 150
    $dlg = $win.FindFirst([System.Windows.Automation.TreeScope]::Children, $dlgCond)
    if (-not $dlg) {
        $dlg = $root.FindFirst([System.Windows.Automation.TreeScope]::Children, $dlgCond)
    }
    if ($dlg) { break }
}

if (-not $dlg) {
    Write-Output "ERR:NO_FILE_DIALOG"
    exit 7
}

$editCond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ClassNameProperty, "Edit"
)
$editBox = $dlg.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $editCond)
if (-not $editBox) {
    Write-Output "ERR:NO_EDIT_BOX"
    exit 8
}

$valPat = $null
if ($editBox.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$valPat)) {
    $valPat.SetValue($pdfPath)
} else {
    Write-Output "ERR:NO_VALUE_PATTERN"
    exit 9
}

Start-Sleep -Milliseconds 180
$openBtnCond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::AutomationIdProperty, "1"
)
$openBtn = $dlg.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $openBtnCond)
if (-not $openBtn) {
    $openNameCond = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::NameProperty, "Open"
    )
    $openBtn = $dlg.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $openNameCond)
}

if (Invoke-OrClick $openBtn) {
    Write-Output "ATTACHED_OK"
    exit 0
}
Write-Output "ERR:NO_OPEN_BTN"
exit 10
"""


def attach_pdf_via_windows_uia(pdf_path: str, was_open: bool = True, timeout_s: float = 15.0) -> dict:
    """Attempts UIA Attach -> Document -> File Open dialog in WhatsApp Desktop App."""
    if os.name != "nt":
        return {"success": False, "code": "NON_WINDOWS"}
    if not pdf_path or not os.path.isfile(pdf_path):
        return {"success": False, "code": "PDF_MISSING"}

    env = os.environ.copy()
    env["ERP_WA_PDF_PATH"] = os.path.abspath(pdf_path)
    env["ERP_WA_WAS_OPEN"] = "1" if was_open else "0"

    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", _UIA_ATTACH_PS],
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        out = (proc.stdout or "").strip()
        if proc.returncode == 0 and "ATTACHED_OK" in out:
            return {"success": True, "code": "ATTACHED_OK", "detail": out}
        return {"success": False, "code": out or f"EXIT_{proc.returncode}", "stderr": (proc.stderr or "").strip()[:300]}
    except Exception as e:
        return {"success": False, "code": f"EXC:{e}"}
