[CmdletBinding()]
param(
    [switch]$Preflight,
    [switch]$Ensaio
)

$ErrorActionPreference = 'Stop'
if ($Preflight -and $Ensaio) { throw 'Selecione apenas um modo.' }
$adsRaiz = Split-Path -Parent $PSScriptRoot
$adsPython = Join-Path $adsRaiz '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $adsPython -PathType Leaf)) { throw 'Python .venv em falta.' }
$adsAnterior = $env:PYTHONUTF8
Push-Location -LiteralPath $adsRaiz
try {
    $env:PYTHONUTF8 = '1'
    $adsArgumentos = @('-B', '-m', 'scripts.campanha_fase_10')
    if ($Preflight) { $adsArgumentos += '--preflight' }
    if ($Ensaio) { $adsArgumentos += '--ensaio' }
    & $adsPython @adsArgumentos
    $adsCodigo = $LASTEXITCODE
}
finally {
    $env:PYTHONUTF8 = $adsAnterior
    Pop-Location
}
exit $adsCodigo
