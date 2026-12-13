#include "../native/core.h"
#include <cassert>
#include <cmath>
#include <cstdio>
int main() {
    using namespace dcg;
    Exposure low{100, 10000000}, high{1600, 20000000};
    assert(std::abs(exposureMultiplier(low, high)-32.0)<1e-9);
    // A requested 4x ratio cannot override measured 2x exposure.
    assert(std::abs(normalizeHigh(704,64,low,high)-20)<1e-6);
    assert(std::abs(fusePixel(84,704,64,1023,low,high)-20)<1e-5);
    assert(std::abs(fusePixel(84,660,64,1023,20,1023,low,high)-20)<1e-5);
    // Saturated high ISO must contribute zero to preserved highlights.
    assert(std::abs(fusePixel(964,1023,64,1023,low,high)-900)<1e-5);
    assert(!validPair(Exposure{0,1},high));
    assert(!validPair(low,Exposure{1600,0}));
    assert(validExposureRequest(10000000,4,500000000));
    assert(!validExposureRequest(20000000,30,500000000));
    assert(!validExposureRequest(10000000,NAN,500000000));
    assert(!validExposureRequest(10000000,0,500000000));
    int64_t scaled=0;
    assert(scaledExposureNs(20833333,2.0,scaled)&&scaled==41666666);
    assert(scaledExposureNs(1000000,.125,scaled)&&scaled==125000);
    assert(scaledExposureNs(1000000,.333333,scaled)&&scaled==333333);
    assert(!scaledExposureNs(INT64_MAX,10,scaled));
    assert(!scaledExposureNs(1,.1,scaled));
    assert(validExposureRequest(10000000,.1,500000000));
    assert(!validExposureRequest(600000000,.1,500000000));
    std::puts("core: measured exposure, saturation and limits PASS");
}
