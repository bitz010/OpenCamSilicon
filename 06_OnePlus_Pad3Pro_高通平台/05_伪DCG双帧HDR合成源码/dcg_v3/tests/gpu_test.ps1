$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
if (!(Test-Path "$root/native/gpu.h")) { throw 'Missing GPU interface' }
$shader = Get-Content "$root/native/gpu.comp" -Raw
if ($shader -notmatch 'hi-start') { throw 'Saturation must use high frame' }
& "$PSScriptRoot/gpu_build.ps1"
if ($LASTEXITCODE -ne 0) { throw 'Shader validation failed' }
'GPU shader build validation passed'
