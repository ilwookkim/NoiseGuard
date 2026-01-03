param(
    [string]$ServiceExePath = "C:\Program Files\NoiseGuard\NoiseGuardSvc.exe"
)

if (-not (Test-Path $ServiceExePath)) {
    Write-Error "Service exe not found: $ServiceExePath"
    exit 1
}

$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()
).IsInRole([Security.Principal.WindowsBuiltInRole] "Administrator")
if (-not $isAdmin) {
    Write-Error "Run this script as Administrator."
    exit 1
}

$serviceName = "NoiseGuardSvc"
$displayName = "Noise Guard Service"

Write-Host "Removing existing service (if any)..."
sc.exe stop $serviceName | Out-Null
sc.exe delete $serviceName | Out-Null

Write-Host "Installing service..."
sc.exe create $serviceName binPath= "`"$ServiceExePath`"" start= auto DisplayName= "`"$displayName`""
sc.exe description $serviceName "Monitors noise and controls internet blocking based on thresholds."

Write-Host "Starting service..."
sc.exe start $serviceName
if ($LASTEXITCODE -ne 0) {
    Write-Error "Start failed with exit code $LASTEXITCODE. Check C:\\ProgramData\\NoiseGuard\\logs\\service_boot.log"
    exit 1
}

Write-Host "Service installed and started."
