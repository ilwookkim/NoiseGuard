param(
    [string]$TrayExePath = "C:\Program Files\NoiseGuard\NoiseGuardTray.exe"
)

$startup = [Environment]::GetFolderPath("Startup")
$shortcutPath = Join-Path $startup "NoiseGuardTray.lnk"

$wsh = New-Object -ComObject WScript.Shell
$shortcut = $wsh.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $TrayExePath
$shortcut.WorkingDirectory = Split-Path $TrayExePath
$shortcut.Save()
