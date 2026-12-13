param([switch]$Baseline,[switch]$Staging)
$ErrorActionPreference='Stop'
$ndk=$env:ANDROID_NDK_HOME
if(-not $ndk){throw 'Set ANDROID_NDK_HOME to the Android NDK directory'}
$compiler=Join-Path $ndk 'toolchains\llvm\prebuilt\windows-x86_64\bin\clang++.exe'
$out=Join-Path $PSScriptRoot 'build'
New-Item -ItemType Directory -Path $out -Force | Out-Null
$argsList=@('--target=aarch64-linux-android35','-std=c++17','-O2','-fPIC','-fvisibility=hidden','-fvisibility-inlines-hidden','-shared','-static-libstdc++','-Wl,-z,max-page-size=16384','-Wl,-soname,camx.provider-impl.so',(Join-Path $PSScriptRoot 'native\provider.cpp'),'-llog','-ldl','-lbinder_ndk','-o',(Join-Path $out 'camx.provider-impl.so'))
if($Baseline){$argsList+='-DDCG_BASELINE'}
else{$argsList+=(Join-Path $PSScriptRoot 'native\gpu.cpp');$argsList+='-lvulkan';$argsList+=@('-DDCG_ASYNC_MAX_PAIRS=4','-DDCG_ASYNC_LEASE_CREDITS=1','-DDCG_RETAINED_RAW_BUFFERS=2','-DDCG_REUSE_RAW_SCRATCH=1')}
if($Staging){$argsList+='-DDCG_STAGING'}
& $compiler @argsList
if($LASTEXITCODE -ne 0){throw 'Native build failed'}
Copy-Item -LiteralPath (Join-Path $out 'camx.provider-impl.so') -Destination (Join-Path $out 'camx.provider-impl.unstripped.so') -Force
& (Join-Path $ndk 'toolchains\llvm\prebuilt\windows-x86_64\bin\llvm-strip.exe') --strip-unneeded (Join-Path $out 'camx.provider-impl.so')
if($LASTEXITCODE -ne 0){throw 'Native strip failed'}
Get-FileHash (Join-Path $out 'camx.provider-impl.so') -Algorithm SHA256
