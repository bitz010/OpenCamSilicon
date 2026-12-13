#include "../native/timing.h"
#include <cassert>
#include <iostream>
#include <limits>
int main() {
  dcg::SessionTiming timing;
  timing.known = true;
  timing.nativeMinNs = 33333333;
  timing.maximumNs = 1000000000;
  timing.hasRaw = true;
  timing.fixed15 = true;
  timing.sourceFpsMin = 15;
  timing.sourceFpsMax = 30;
  dcg::RequestTiming plan;
  std::string error;
  int64_t output = 0;
  assert(dcg::planTiming(timing, true, true, true, 66666666, 1000000, 4000000,
                         plan, error));
  assert(plan.paired && plan.lowNs == 33333333 && plan.highNs == 33333333);
  assert(dcg::planTiming(timing, true, true, true, 100000000, 1000000, 4000000,
                         plan, error));
  assert(plan.lowNs == 50000000 && plan.highNs == 50000000);
  assert(dcg::planTiming(timing, true, true, true, 100000001, 1000000, 4000000,
                         plan, error));
  assert(plan.lowNs == 50000001 && plan.highNs == 50000001);
  assert(dcg::planTiming(timing, true, true, true, 66666666, 20000000, 80000000,
                         plan, error));
  assert(plan.lowNs == 33333333 && plan.highNs == 80000000);
  assert(dcg::actualTiming(plan, 33333333, 80000000, timing.maximumNs, output,
                           error) &&
         output == 113333333);
  assert(
      !dcg::actualTiming(plan, 0, 80000000, timing.maximumNs, output, error));
  assert(
      !dcg::actualTiming(plan, 33333333, 0, timing.maximumNs, output, error));
  assert(!dcg::actualTiming(plan, std::numeric_limits<int64_t>::max(), 1,
                            std::numeric_limits<int64_t>::max(), output,
                            error));
  assert(
      !dcg::actualTiming(plan, 33333333, 80000000, 100000000, output, error));
  assert(dcg::planTiming(timing, true, false, true, 100000000, 1000000, 0, plan,
                         error));
  assert(!plan.paired && plan.lowNs == 100000000);
  assert(
      dcg::actualTiming(plan, 100000000, 0, timing.maximumNs, output, error));
  assert(
      !dcg::actualTiming(plan, 33333333, 0, timing.maximumNs, output, error));
  assert(dcg::planTiming(timing, true, true, false, 100000000, 1000000, 4000000,
                         plan, error));
  assert(!plan.paired && plan.fixed15 && plan.lowNs == 66666666);
  auto unknown = timing;
  unknown.known = false;
  assert(!dcg::planTiming(unknown, true, true, true, 66666666, 1000000, 4000000,
                          plan, error));
  timing.maximumNs = 100000000;
  assert(!dcg::planTiming(timing, true, true, true, 66666666, 20000000,
                          80000000, plan, error));
  dcg::TimingCatalog catalog;
  catalog.replace({{32, 1920, 1080, 33333333}, {35, 1920, 1080, 40000000}},
                  true, {{15, 15}, {30, 30}, {15, 30}});
  camera3_stream_t raw{}, preview{};
  raw.format = 32;
  raw.width = 1920;
  raw.height = 1080;
  preview = raw;
  preview.format = 35;
  camera3_stream_t *streams[] = {&raw, &preview};
  camera3_stream_configuration_t config{};
  config.num_streams = 2;
  config.streams = streams;
  auto configured = catalog.configure(config, 1000000000);
  assert(configured.known && configured.nativeMinNs == 40000000 &&
         configured.hasRaw && configured.fixed15);
  assert(configured.sourceFpsMin == 15 && configured.sourceFpsMax == 30);
  assert(catalog.snapshotRanges().size() == 3);
  preview.width = 640;
  assert(!catalog.configure(config, 1000000000).known);
  timing.maximumNs = 260468750;
  assert(dcg::planTiming(timing, true, true, true, 200000000, 1000000, 4000000,
                         plan, error) &&
         plan.lowFps == 10 && plan.highFps == 10);
  assert(!dcg::planTiming(timing, true, true, true, 260000000, 1000000, 4000000,
                          plan, error));
  assert(!dcg::planTiming(timing, true, false, true, 500000000, 1000000, 0,
                          plan, error));
  int32_t selected = 0;
  int64_t quantized = 0;
  assert(dcg::sourceCadence(33333334, 30, selected, quantized, error) &&
         selected == 30);
  assert(dcg::sourceCadence(50000001, 30, selected, quantized, error) &&
         selected == 20);
  // A sensor mode with verified 16.67ms RAW duration supplies a 30fps pair,
  // even when the vendor's global AE table still tops out at30.
  catalog.replace({{32,1920,1080,16666667},{32,4160,3120,33333333}},true,{{15,15},{30,30}});
  config.num_streams=1;raw.width=1920;raw.height=1080;
  auto fast=catalog.configure(config,1000000000);
  assert(fast.sourceFpsMax==60);
  assert(dcg::planTiming(fast,true,true,true,33333333,1000000,2000000,plan,error));
  assert(plan.lowFps==60&&plan.highFps==60&&plan.virtualFps==30);
  raw.width=4160;raw.height=3120;auto full=catalog.configure(config,1000000000);
  assert(full.sourceFpsMax==30);
  assert(dcg::planTiming(full,true,true,true,33333333,1000000,2000000,plan,error)&&plan.virtualFps==15);
  std::cout << "timing tests passed: external/internal periods, rounding, "
               "exposure budget, actual metadata validation, AE/off bypass, "
               "configured stream maximum\n";
}
