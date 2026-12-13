param([string]$Ndk=$env:ANDROID_NDK_HOME, [string]$Output=(Join-Path $env:TEMP 'dcg_gpu_numeric_test'))
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot
& "$PSScriptRoot/gpu_build.ps1" -Ndk $Ndk
& "$Ndk/toolchains/llvm/prebuilt/windows-x86_64/bin/aarch64-linux-android28-clang++.cmd" -std=c++17 -O2 -Wall -Wextra -Wno-missing-field-initializers "$PSScriptRoot/gpu_numeric_test.cpp" "$root/native/gpu.cpp" -lvulkan -o $Output
if($LASTEXITCODE -ne 0){throw 'Android numeric harness build/link failed'}
Write-Output "Built Android synthetic validation harness: $Output"
Write-Output 'Not executed. Android Vulkan availability and vendor linker namespace access remain untested.'
