param(
    [string]$ServiceExe = "C:\Program Files\NoiseGuard\NoiseGuardSvc.exe",
    [string]$TrayExe = "C:\Program Files\NoiseGuard\NoiseGuardTray.exe",
    [string]$EdgeExe = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    [string]$GroupName = "NoiseGuard Internet Block"
)

Write-Host "Creating rules..."
Get-NetFirewallRule -Group $GroupName | Remove-NetFirewallRule -ErrorAction SilentlyContinue

New-NetFirewallRule -DisplayName "NoiseGuard Block All Outbound" -Direction Outbound -Action Block -Program Any -Profile Any -RemoteAddress Internet -Group $GroupName | Out-Null
New-NetFirewallRule -DisplayName "NoiseGuard Allow Service" -Direction Outbound -Action Allow -Program $ServiceExe -Profile Any -OverrideBlockRules True -Group $GroupName | Out-Null
New-NetFirewallRule -DisplayName "NoiseGuard Allow Tray" -Direction Outbound -Action Allow -Program $TrayExe -Profile Any -OverrideBlockRules True -Group $GroupName | Out-Null
New-NetFirewallRule -DisplayName "NoiseGuard Allow Edge" -Direction Outbound -Action Allow -Program $EdgeExe -Profile Any -OverrideBlockRules True -Group $GroupName | Out-Null

Write-Host "Enable block mode for 15 seconds..."
Enable-NetFirewallRule -Group $GroupName
Start-Sleep -Seconds 15
Write-Host "Disable block mode..."
Disable-NetFirewallRule -Group $GroupName
