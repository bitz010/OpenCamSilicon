param(
    [string]$Ndk=$env:ANDROID_NDK_HOME,
    [string]$Output='',
    [switch]$SkipHost
)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot
if(-not $Output){$Output=Join-Path $root 'build\camx.provider-async.so'}
if(-not $SkipHost){
    $linuxRoot='/mnt/'+$root.Substring(0,1).ToLower()+$root.Substring(2).Replace('\','/')
    foreach($testName in @('timing_test','metadata_contract_test','async_capture_test','async_timing_test','async_vendor_error_test','session_barrier_test','session_adapter_test')){
        & wsl -d Ubuntu-24.04 -- g++ -std=c++17 -pthread -g '-fsanitize=address,undefined' -fno-omit-frame-pointer "-I$linuxRoot/tests/host" "$linuxRoot/tests/$testName.cpp" -o "/tmp/dcg_$testName"
        if($LASTEXITCODE -ne 0){throw "Host test compilation failed: $testName"}
        & wsl -d Ubuntu-24.04 -- "/tmp/dcg_$testName"
        if($LASTEXITCODE -ne 0){throw "Host transport/timing tests failed: $testName"}
    }
}
$compiler=Join-Path $Ndk 'toolchains\llvm\prebuilt\windows-x86_64\bin\clang++.exe'
$arguments=@('--target=aarch64-linux-android35','-std=c++17','-O2','-fPIC',
    '-fvisibility=hidden','-fvisibility-inlines-hidden','-shared','-static-libstdc++',
    '-Wl,-z,max-page-size=16384','-Wl,-soname,camx.provider-impl.so',
    (Join-Path $root 'native\provider.cpp'),(Join-Path $root 'native\gpu.cpp'),
    '-llog','-ldl','-lvulkan','-lbinder_ndk','-o',$Output)
& $compiler @arguments
if($LASTEXITCODE -ne 0){throw 'Android async candidate build failed'}
Get-FileHash -LiteralPath $Output -Algorithm SHA256
Write-Output 'Synthetic host transport tests and Android link only; no device capture or fps claim.'
