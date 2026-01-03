param(
    [string]$ServiceExePath = "C:\Program Files\NoiseGuard\NoiseGuardSvc.exe"
)

if (Test-Path $ServiceExePath) {
    & $ServiceExePath stop | Out-Null
    & $ServiceExePath remove | Out-Null
} else {
    sc.exe stop NoiseGuardSvc | Out-Null
    sc.exe delete NoiseGuardSvc | Out-Null
}
