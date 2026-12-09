param(
    [string]$ProjectRoot = "",
    [string]$ShortcutName = "CPSC Production Office Inventory",
    [string]$StopShortcutName = "Stop CPSC Production Office Inventory",
    [switch]$Remove
)

$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($ProjectRoot)) {
    $ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
} else {
    $ProjectRoot = (Resolve-Path $ProjectRoot).Path
}

$launcher = Join-Path $ProjectRoot "CPSC Inventory.bat"
$stopLauncher = Join-Path $ProjectRoot "Stop CPSC Inventory.bat"
$icon = Join-Path $ProjectRoot "static\img\cpsc_app.ico"
$stopIcon = Join-Path $ProjectRoot "static\img\cpsc_stop.ico"

$desktop = [Environment]::GetFolderPath("Desktop")
if ([string]::IsNullOrWhiteSpace($desktop) -or -not (Test-Path $desktop)) {
    Write-Host "FAILED: could not find the Desktop folder."
    exit 1
}

$lnkPath = Join-Path $desktop ($ShortcutName + ".lnk")
$stopLnkPath = Join-Path $desktop ($StopShortcutName + ".lnk")

if ($Remove) {
    foreach ($p in @($lnkPath, $stopLnkPath)) {
        if (Test-Path $p) {
            Remove-Item $p -Force
            Write-Host "Removed: $p"
        } else {
            Write-Host "Nothing to remove: $p"
        }
    }
    exit 0
}

$missing = @()
if (-not (Test-Path $launcher)) { $missing += $launcher }
if (-not (Test-Path $stopLauncher)) { $missing += $stopLauncher }
if ($missing.Count -gt 0) {
    Write-Host "FAILED: launcher(s) not found:"
    foreach ($m in $missing) { Write-Host "  $m" }
    exit 1
}

$shell = New-Object -ComObject WScript.Shell

function New-DesktopShortcut($lnk, $target, $desc, $windowStyle, $icoPath) {
    $shortcut = $shell.CreateShortcut($lnk)
    $shortcut.TargetPath = $target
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

New-DesktopShortcut $lnkPath $launcher `
    "Start the CPSC Production Office Inventory system" 7 $icon
New-DesktopShortcut $stopLnkPath $stopLauncher `
    "Stop the CPSC Production Office Inventory system and MySQL safely" 1 $stopIcon

Write-Host "Shortcuts created:"
Write-Host "  $lnkPath"
Write-Host "    runs: $launcher"
Write-Host "  $stopLnkPath"
Write-Host "    runs: $stopLauncher"
Write-Host ""
Write-Host "Start: double-click the first icon."
Write-Host "Stop: double-click the second icon before shutting the PC down."
exit 0
