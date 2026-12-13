param([string]$DeviceSerial = $env:ANDROID_SERIAL)
$ErrorActionPreference='Stop'
$savedSerial=$env:ANDROID_SERIAL
try {
 $env:ANDROID_SERIAL=$DeviceSerial
 $periods=@{15=66666667L;24=41666667L;30=33333333L}
 $ceilings=@{15=33233334L;24=20733334L;30=16566667L}
 foreach($fps in @(15,24,30)) {
  $common=@{Frames=96;Preview=$true;ExposureNs=1000000L;ClientIso=500;ModuleIsoLow=0;ModuleIsoHigh=1600;DurationNs=$periods[$fps];ExpectedFps=$fps;TimeoutSeconds=30}
  foreach($ratio in @(1,2)) {
   & .\dcg_v3\tests\run_probe.ps1 @common -ExposureMode ratio -Ratio $ratio -OutputDirectory "audit/2026-10-20/shutter-modes-hd$fps-ratio$ratio"
  }
  & .\dcg_v3\tests\run_probe.ps1 @common -ExposureMode manual -SecondExposureNs 8333333 -ExpectedHighExposureNs 8333333 -OutputDirectory "audit/2026-10-20/shutter-modes-hd$fps-manual-short"
  & .\dcg_v3\tests\run_probe.ps1 @common -ExposureMode manual -SecondExposureNs 1000000000 -ExpectedHighExposureNs $ceilings[$fps] -ExpectLimited -OutputDirectory "audit/2026-10-20/shutter-modes-hd$fps-manual-limited"
  & .\dcg_v3\tests\run_probe.ps1 @common -ExposureMode max -ExpectedHighExposureNs $ceilings[$fps] -OutputDirectory "audit/2026-10-20/shutter-modes-hd$fps-max"
  & adb shell pidof vendor.qti.camera.provider-service_64
 }
} finally {
 $env:ANDROID_SERIAL=$savedSerial
}
