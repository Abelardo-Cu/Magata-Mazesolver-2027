# Construye el arnés anfitrión C++17 (no es el firmware). Requiere Visual Studio
# Build Tools con MSVC x64; no descarga dependencias.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (-not (Test-Path $vswhere)) { throw 'No se encontró vswhere; se requiere Visual Studio con herramientas C++ x64.' }
$installation = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if ($LASTEXITCODE -ne 0 -or -not $installation) { throw 'No se encontró una instalación de Visual Studio con MSVC x64.' }
$devcmd = Join-Path ($installation | Select-Object -First 1) 'Common7\Tools\VsDevCmd.bat'
if (-not (Test-Path $devcmd)) { throw "No se encontró VsDevCmd.bat en $installation" }
Push-Location $root
try {
    New-Item -ItemType Directory -Force -Path build | Out-Null
    $command = '"' + $devcmd + '" -arch=x64 -host_arch=x64 >nul && cl /nologo /std:c++17 /O2 /EHsc /W4 /I firmware\include /I host firmware\src\kernel.cpp host\main.cpp /Fe:build\ares_host.exe /Fo:build\ '
    & cmd.exe /d /s /c $command
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    if (-not (Test-Path 'build\ares_host.exe')) { throw 'MSVC terminó sin producir build\ares_host.exe' }
} finally { Pop-Location }
