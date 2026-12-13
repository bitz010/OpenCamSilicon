param(
 [string]$Camera='9',[int]$Width=1920,[int]$Height=1080,
 [int]$Frames=60,[long]$ExposureNs=1000000,[double]$Ratio=4,
 [int]$ClientIso=100,[int]$ModuleIsoLow=100,[int]$ModuleIsoHigh=1600,
 [int]$ExpectedLowIso=0,[switch]$ExpectLimited,
 [ValidateSet("ratio","manual","max")][string]$ExposureMode="ratio",[long]$SecondExposureNs=20833333,
 [long]$ExpectedHighExposureNs=0,[double]$ExpectedFps=0,
 [int]$Template=2,[long]$DurationNs=33333333,[int]$AeFps=0,[switch]$Auto,
 [switch]$Preview,[int]$TimeoutSeconds=90,[string]$OutputDirectory=''
)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot
$control='sh /data/adb/modules/simulated_dcg_hal/control.sh'
function Invoke-Adb([string[]]$Arguments){
 $result=& adb @Arguments 2>&1
 if($LASTEXITCODE -ne 0){throw ('adb failed: '+($result -join "`n"))}
 return ($result -join "`n")
}
if($Frames -lt 1 -or $Width -lt 1 -or $Height -lt 1){throw 'Positive frames and dimensions required'}
if(!$OutputDirectory){$OutputDirectory=Join-Path $root ('build/probe-'+(Get-Date -Format 'yyyyMMdd-HHmmss'))}
New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
$before=Invoke-Adb -Arguments @('shell','su','-c',"$control status")
$old=($before|ConvertFrom-Json).config
if($SecondExposureNs -lt 1 -or $SecondExposureNs -gt 1000000000){throw 'SecondExposureNs must be 1..1000000000'}
if([double]::IsNaN($ExpectedFps) -or [double]::IsInfinity($ExpectedFps) -or $ExpectedFps -lt 0){throw 'ExpectedFps must be finite and positive when provided'}
if($Camera -eq '9' -and !$Auto -and $ExposureMode -ne 'ratio' -and $ExpectedHighExposureNs -le 0){throw 'Non-ratio Camera9 probes require independent ExpectedHighExposureNs'}
$oldMode=if($old.exposure_mode){$old.exposure_mode}else{'ratio'}
$oldSecond=if($old.exposure_high_ns){$old.exposure_high_ns}else{20833333}
$ratioText=$Ratio.ToString("0.######",[Globalization.CultureInfo]::InvariantCulture)
$actualLow=if($ExpectedLowIso -gt 0){$ExpectedLowIso}elseif($ModuleIsoLow -eq 0){$ClientIso}else{$ModuleIsoLow}
$traceProcess=$null
try {
 $tracePath=Join-Path ([IO.Path]::GetFullPath($OutputDirectory)) "hal.txt"
 $traceProcess=Start-Process -FilePath (Get-Command adb).Source -ArgumentList @('logcat','-T','1','-v','threadtime','-s','DCG_V3:I','*:S') -WindowStyle Hidden -PassThru -RedirectStandardOutput $tracePath -RedirectStandardError ($tracePath+".stderr")
 if($Camera -eq '9'){[void](Invoke-Adb -Arguments @('shell','su','-c',"$control set 1 $ratioText $ModuleIsoLow $ModuleIsoHigh $ExposureMode $SecondExposureNs"))}
 [void](Invoke-Adb -Arguments @('shell','am','force-stop','com.dcg.validation'))
 $launch=Invoke-Adb -Arguments @('shell','am','start','-W','-n','com.dcg.validation/.ProbeActivity','--es','camera',$Camera,'--ez','raw','true','--ez','preview',"$([bool]$Preview)",'--ei','width',"$Width",'--ei','height',"$Height",'--ei','frames',"$Frames",'--ei','iso',"$ClientIso",'--el','exposure_ns',"$ExposureNs",'--ei','template',"$Template",'--el','duration_ns',"$DurationNs",'--ei','ae_fps',"$AeFps",'--ez','auto',"$([bool]$Auto)",'--el','timeout_ms',"$($TimeoutSeconds*1000)")
 $launch | Set-Content -Encoding utf8 (Join-Path $OutputDirectory 'launch.txt')
 $deadline=[DateTime]::UtcNow.AddSeconds($TimeoutSeconds+5)
 $log=''
 do {
  Start-Sleep -Milliseconds 250
  $log=Invoke-Adb -Arguments @('shell','run-as','com.dcg.validation','cat','files/probe.txt')
  if($log -match '(?m)^FINAL '){break}
 }while([DateTime]::UtcNow -lt $deadline)
 $logPath=Join-Path $OutputDirectory 'capture.txt'
 $log | Set-Content -Encoding utf8 $logPath
 $native=Invoke-Adb -Arguments @('shell','su','-c',"$control status")
 $native | Set-Content -Encoding utf8 (Join-Path $OutputDirectory 'status.json')
 if($traceProcess -and !$traceProcess.HasExited){Stop-Process -Id $traceProcess.Id;$traceProcess.WaitForExit()}
 $python=if($env:DCG_PYTHON){$env:DCG_PYTHON}else{'python'}
 $probeArgs=@($logPath,'--frames',"$Frames");if($ExpectedFps -gt 0){$probeArgs+=@('--expected-fps',$ExpectedFps.ToString([Globalization.CultureInfo]::InvariantCulture))}
 & $python (Join-Path $PSScriptRoot 'validate_probe.py') @probeArgs
 if($LASTEXITCODE -ne 0){throw 'Capture evidence validation failed; inspect output files'}
 if($Camera -eq '9' -and !$Auto){
  $halLog=[IO.File]::ReadAllText((Join-Path $OutputDirectory 'hal.txt'))
  if(!$halLog.Contains('async pair external=')){throw 'Missing actual HAL pair log; cached status cannot validate Camera9 output'}
  $pairArgs=@($OutputDirectory,'--frames',"$Frames",'--iso-low',"$actualLow",'--iso-high',"$ModuleIsoHigh")
  if($ExposureMode -eq 'ratio'){$pairArgs+=@('--ratio',$ratioText)}
  else {
   if($ExpectedHighExposureNs -le 0){throw 'Non-ratio probes require independently specified ExpectedHighExposureNs (native-range and phase-budget clipped T2)'}
   $pairArgs+=@('--expected-high-exposure-ns',"$ExpectedHighExposureNs")
  }
  & $python (Join-Path $PSScriptRoot 'validate_hal_pairs.py') @pairArgs
  if($LASTEXITCODE -ne 0){throw 'Actual native pair evidence does not match received Camera2 outputs'}

 }
 if($ExpectLimited){$limitedRecord=($native|ConvertFrom-Json).last_success;if(!$limitedRecord.input_limited -or $limitedRecord.requested_exposure_mode -ne $ExposureMode -or $limitedRecord.requested_exposure_high_ns -ne $SecondExposureNs -or $limitedRecord.requested_client_iso -ne $ClientIso -or $limitedRecord.requested_client_exposure_ns -ne $ExposureNs){throw "No matching requested-versus-actual input limit report"};Write-Output ("Safety limit confirmed: "+$limitedRecord.limit_reason)}
 Write-Output "Evidence saved to $OutputDirectory"
} finally {
 if($traceProcess -and !$traceProcess.HasExited){Stop-Process -Id $traceProcess.Id;$traceProcess.WaitForExit()}
 if($Camera -eq '9'){
  [void](Invoke-Adb -Arguments @('shell','su','-c',"$control set $($old.enabled) $($old.ratio) $($old.iso_low) $($old.iso_high) $oldMode $oldSecond"))
 }
}
