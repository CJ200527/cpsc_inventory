param(
    [string]$ProjectRoot = "",
    [string]$ShortcutName = "CPSC Production Office Inventory System (Admin)",
    [string]$StopShortcutName = "Stop CPSC Production Office Inventory",
    [switch]$Remove
)

$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($ProjectRoot)) {
    $ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
} else {
    # A caller may hand over a quoted path or one ending in a backslash
    # ("C:\...\System\" makes the \" escape the closing quote when the
    # .bat passes it to powershell, and Resolve-Path then fails with
    # "Illegal characters in path"). Clean both off first.
    $ProjectRoot = $ProjectRoot.Trim().Trim('"')
    if ($ProjectRoot.Length -gt 3 -and $ProjectRoot.EndsWith('\')) {
        $ProjectRoot = $ProjectRoot.Substring(0, $ProjectRoot.Length - 1)
    }
    $ProjectRoot = (Resolve-Path $ProjectRoot).Path
}

$launcher = Join-Path $ProjectRoot "CPSC Inventory.bat"
if (-not (Test-Path $launcher)) {
    $launcher = Join-Path $ProjectRoot "Guides and Launchers\CPSC Inventory.bat"
}
$icon = Join-Path $ProjectRoot "static\img\cpsc_app.ico"

$desktop = [Environment]::GetFolderPath("Desktop")
if ([string]::IsNullOrWhiteSpace($desktop) -or -not (Test-Path $desktop)) {
    Write-Host "FAILED: could not find the Desktop folder."
    exit 1
}

$lnkPath = Join-Path $desktop ($ShortcutName + ".lnk")
$stopLnkPath = Join-Path $desktop ($StopShortcutName + ".lnk")
$legacyLnkPath = Join-Path $desktop "CPSC Production Office Inventory.lnk"

if ($Remove) {
    foreach ($p in @($lnkPath, $legacyLnkPath, $stopLnkPath)) {
        if (Test-Path $p) {
            Remove-Item $p -Force
            Write-Host "Removed: $p"
        } else {
            Write-Host "Nothing to remove: $p"
        }
    }
    $uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\CPSCProductionOfficeInventory"
    if (Test-Path $uninstallKey) {
        Remove-Item $uninstallKey -Force
        Write-Host "Removed the Control Panel entry (CPSC Production Office Inventory System (Admin))."
    } else {
        Write-Host "No Control Panel entry was registered."
    }
    exit 0
}

if (-not (Test-Path $launcher)) {
    Write-Host "FAILED: launcher not found:"
    Write-Host "  $launcher"
    exit 1
}

# One shortcut only: it starts the system, and when the system is already
# running a second double-click just reopens the dashboard in the browser.
# The old separate Stop shortcut is retired (stopping lives in the app window).
if (Test-Path $stopLnkPath) {
    Remove-Item $stopLnkPath -Force
    Write-Host "Removed the old Stop shortcut: $stopLnkPath"
}

# The shortcut used to be called "CPSC Production Office Inventory"; drop
# that old-named icon so the Desktop holds only the renamed one.
if ((Test-Path $legacyLnkPath) -and ($legacyLnkPath -ne $lnkPath)) {
    Remove-Item $legacyLnkPath -Force
    Write-Host "Removed the old-named shortcut: $legacyLnkPath"
}


$shell = New-Object -ComObject WScript.Shell

function New-DesktopShortcut($lnk, $target, $arguments, $desc, $windowStyle, $icoPath) {
    $shortcut = $shell.CreateShortcut($lnk)
    $shortcut.TargetPath = $target
    if ($arguments) {
        $shortcut.Arguments = $arguments
    }
    $shortcut.WorkingDirectory = $ProjectRoot
    $shortcut.Description = $desc
    $shortcut.WindowStyle = $windowStyle
    if (Test-Path $icoPath) {
        $shortcut.IconLocation = "$icoPath,0"
    } else {
        Write-Host "WARNING: icon not found (that shortcut will use the default icon):"
        Write-Host "  $icoPath"
    }
    $shortcut.Save()
}

# Make the app show up in Control Panel > Programs and Features
# (and Settings > Apps) for this Windows user. HKCU needs no admin
# rights, and its Uninstall button simply removes the shortcut and this
# entry again - the app folder itself is untouched.
function Register-AppInControlPanel($root, $icoPath) {
    $uninstallKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\CPSCProductionOfficeInventory"
    if (-not (Test-Path $uninstallKey)) {
        New-Item -Path $uninstallKey -Force | Out-Null
    }
    $ps1 = Join-Path $PSScriptRoot "CreateDesktopShortcut.ps1"
    $uninstall = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $ps1 + '" -Remove'
    Set-ItemProperty -Path $uninstallKey -Name DisplayName -Value "CPSC Production Office Inventory System (Admin)"
    Set-ItemProperty -Path $uninstallKey -Name DisplayVersion -Value "1.0"
    Set-ItemProperty -Path $uninstallKey -Name Publisher -Value "CPSC"
    Set-ItemProperty -Path $uninstallKey -Name InstallLocation -Value $root
    Set-ItemProperty -Path $uninstallKey -Name UninstallString -Value $uninstall
    if (Test-Path $icoPath) {
        Set-ItemProperty -Path $uninstallKey -Name DisplayIcon -Value "$icoPath,0"
    }
    Set-ItemProperty -Path $uninstallKey -Name NoModify -Value 1 -Type DWord
    Set-ItemProperty -Path $uninstallKey -Name NoRepair -Value 1 -Type DWord
}

# Prefer pythonw.exe directly: Windows never creates a console window, so no
# command prompt can flash (or sit minimised in the taskbar) during startup.
# The .bat stays the fallback for PCs without pythonw on PATH.
$pythonw = $null
$cmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
if ($cmd) {
    $pythonw = $cmd.Source
}
if ($pythonw) {
    $launcherPy = Join-Path $ProjectRoot "scripts\launcher.py"
    New-DesktopShortcut $lnkPath $pythonw ('"' + $launcherPy + '"') `
        "Start the CPSC Production Office Inventory system" 1 $icon
    Write-Host "Shortcut created (windowless pythonw launch):"
    Write-Host "  $lnkPath"
    Write-Host "    runs: $pythonw `"$launcherPy`""
} else {
    New-DesktopShortcut $lnkPath $launcher "" `
        "Start the CPSC Production Office Inventory system" 7 $icon
    Write-Host "Shortcut created:"
    Write-Host "  $lnkPath"
    Write-Host "    runs: $launcher"
}
Register-AppInControlPanel $ProjectRoot $icon

Write-Host ""
Write-Host "The app now also appears in Control Panel > Programs and Features"
Write-Host "as ""CPSC Production Office Inventory System (Admin)"" (its Uninstall"
Write-Host "button only removes the Desktop icon and that listing - the app folder"
Write-Host "stays)."
Write-Host ""
Write-Host "Double-click it to start the system. If the system is already"
Write-Host "running, double-clicking it opens the dashboard again."
Write-Host "To stop: use the Stop & Exit button in the app window."
exit 0
