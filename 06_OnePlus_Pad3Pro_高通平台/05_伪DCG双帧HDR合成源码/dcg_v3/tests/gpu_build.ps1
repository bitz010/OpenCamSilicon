param([string]$Ndk=$env:ANDROID_NDK_HOME)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot
$temp=Join-Path ([IO.Path]::GetTempPath()) ('dcg-'+[guid]::NewGuid()+'.spv')
try {
 & "$Ndk/shader-tools/windows-x86_64/glslc.exe" --target-env=vulkan1.0 -O "$root/native/gpu.comp" -o $temp
 if($LASTEXITCODE -ne 0){throw 'glslc failed'}
 & "$Ndk/shader-tools/windows-x86_64/spirv-val.exe" --target-env vulkan1.0 $temp
 if($LASTEXITCODE -ne 0){throw 'spirv-val failed'}
 $bytes=[IO.File]::ReadAllBytes($temp)
 $words=for($i=0;$i -lt $bytes.Length;$i+=4){'0x'+[BitConverter]::ToUInt32($bytes,$i).ToString('x8')+'u'}
 [IO.File]::WriteAllText("$root/native/gpu_spv.h", "#pragma once`n#include <cstdint>`nstatic const uint32_t dcg_shader[] = {`n"+($words -join ',')+"`n};`n")
} finally { if(Test-Path $temp){Remove-Item -LiteralPath $temp} }
