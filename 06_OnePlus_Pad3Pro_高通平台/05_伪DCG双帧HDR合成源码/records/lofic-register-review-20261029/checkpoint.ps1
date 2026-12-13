param([string]$ReferenceRoot = '<REFERENCE_ROOT>')
$ErrorActionPreference = 'Stop'
$workspace = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$taskPython = 'python'
$taskOutput = $PSScriptRoot
$taskCommands = @(
    @((Join-Path $workspace 'tools/documentation_snapshot.py'), '--sessions-root', (Join-Path $HOME '.codex/sessions'), '--checkpoint', 'lofic-register-review-20261029'),
    @((Join-Path $workspace 'tools/build_learning_record.py')),
    @((Join-Path $workspace 'tools/validate_learning_docs.py'))
)
$taskResults = @()
for ($taskIndex = 0; $taskIndex -lt $taskCommands.Count; $taskIndex++) {
    $taskArgs = $taskCommands[$taskIndex]
    $taskStart = [DateTimeOffset]::UtcNow.ToString('o')
    $taskLog = Join-Path $taskOutput "documentation-$taskIndex.txt"
    & $taskPython @taskArgs > $taskLog 2>&1
    $taskExit = $LASTEXITCODE
    $taskResults += @{
        executable = $taskPython; argv = $taskArgs; started_utc = $taskStart
        ended_utc = [DateTimeOffset]::UtcNow.ToString('o'); exit_code = $taskExit
        log = $taskLog; sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $taskLog).Hash.ToLower()
    }
    $taskResults | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $taskOutput 'documentation-checks.json') -Encoding utf8
    Write-Output "command $taskIndex exit=$taskExit log=$taskLog"
}
$taskManifestFiles = @('RESULTS.md', 'inspect_local.py', 'inspection.json', 'checkpoint.ps1', 'documentation-checks.json')
$taskManifest = @($taskManifestFiles | ForEach-Object {
    $taskFile = Join-Path $taskOutput $_
    @{path=$taskFile;sha256=(Get-FileHash -Algorithm SHA256 -LiteralPath $taskFile).Hash.ToLower()}
})
$taskHistoric = Join-Path $ReferenceRoot 'records/sensor-controls-2026-10-21/current-sensor-controls.ghidra.c'
$taskManifest += @{path=$taskHistoric;sha256=(Get-FileHash -Algorithm SHA256 -LiteralPath $taskHistoric).Hash.ToLower();scope='historical decompilation reread, not regenerated'}
$taskManifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $taskOutput 'manifest.json') -Encoding utf8
