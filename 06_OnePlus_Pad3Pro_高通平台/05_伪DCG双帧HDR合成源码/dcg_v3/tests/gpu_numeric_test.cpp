// Android/device integration harness. Build with gpu.cpp and -lvulkan; no
// device run claimed.
#include "../native/gpu.h"
#include <cmath>
#include <cstdio>
#include <vector>
int main() {
  std::puts(
      "SYNTHETIC RAW fusion validation: upload + dispatch + wait + download "
      "only; excludes sensor capture and initialization; no camera FPS claim.");
  unsigned caseNumber = 0;
  dcg::Exposure a{100, 1000000}, b{250, 1600000};
  float black[4] = {64, 72, 80, 88}, white = 4095;
  float highBlack[4]={20,21.25f,24,28.5f},highWhite=4000;
  for (auto dims : {std::pair<uint32_t, uint32_t>{37, 29},
                    {64, 32},
                    {37, 29},
                    {4160, 3120},
                    {4160, 3120},
                    {4160, 3120}}) {
    uint32_t w = dims.first, h = dims.second;
    std::vector<uint16_t> lo(w * h), hi(w * h), out(w * h);
    for (uint32_t y = 0; y < h; y++)
      for (uint32_t x = 0; x < w; x++) {
        uint32_t i = y * w + x;
        float k = black[(y % 2) * 2 + x % 2];
        lo[i] = uint16_t(k + (i * 43) % 4000);
        float hk=highBlack[(y%2)*2+x%2];
        hi[i] = uint16_t(std::min(highWhite, hk + (lo[i] - k) * 4));
        if (i % 7 == 0)
          hi[i] = uint16_t(hk + 20);
      }
    std::string error;
    double ms = 0;
    if (!dcg::fuseGpu(lo.data(), hi.data(), out.data(), w, h, black, white, a,
                      b, &ms, &error,highBlack,highWhite)) {
      std::fprintf(stderr, "GPU failed: %s\n", error.c_str());
      return 1;
    }
    for (uint32_t y = 0; y < h; y++)
      for (uint32_t x = 0; x < w; x++) {
        uint32_t i = y * w + x;
        float k = black[(y % 2) * 2 + x % 2];
        float v = dcg::fusePixel(lo[i], hi[i], k, white, highBlack[(y%2)*2+x%2],highWhite,a,b);
        int expected =
            int(std::clamp(v / (white - k) * 65535.0f, 0.0f, 65535.0f) + 0.5f);
        if (std::abs(int(out[i]) - expected) > 1) {
          std::fprintf(stderr, "Mismatch %u: %u vs %d\n", i, out[i], expected);
          return 2;
        }
      }
    std::printf("Synthetic case %u, %ux%u: CPU reference match; measured "
                "fusion total %.3f ms\n",
                ++caseNumber, w, h, ms);
  }
  std::string error;
  uint16_t value = 0;
  double ms = 123;
  if (dcg::fuseGpu(&value, &value, &value, 0, 1, black, white, a, b, &ms,
                   &error) ||
      error.empty() || ms != 0)
    return 3;
  return 0;
}
