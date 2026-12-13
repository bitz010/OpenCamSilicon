#include "../native/runtime.h"
#include <cassert>
#include <cmath>
#include <iostream>
int main(){
 dcg::Config c;c.enabled=true;c.isoLow=0;c.isoHigh=1600;c.ratio=.5;
 dcg::SafeInput s;std::string error;
 assert(dcg::limitManualInput(c,3200,71428571,100,1600,1000,260000000,33333333,s,error));
 assert(s.appliedIso==1600&&s.appliedNs==33233333&&s.secondNs==16616667&&s.limited);
 assert(s.requestedIso==3200&&s.requestedNs==71428571&&!s.reason.empty());
 assert(dcg::limitManualInput(c,500,1000000,100,1600,1000,260000000,33333333,s,error));
 assert(s.appliedIso==500&&s.appliedNs==1000000&&!s.limited);
 c.ratio=2;
 assert(dcg::limitManualInput(c,3200,71428571,100,1600,1000,260000000,16666667,s,error));
 assert(s.appliedIso==1600&&s.appliedNs==8283333&&s.secondNs==16566666&&s.limited);
 c.ratio=.1;
 assert(dcg::limitManualInput(c,0,0,100,1600,1000,260000000,16666667,s,error));
 assert(s.appliedIso==100&&s.appliedNs==10000&&s.secondNs==1000&&s.limited);
 c.isoLow=200;
 assert(dcg::limitManualInput(c,500,1000000,100,1600,1000,260000000,16666667,s,error)&&s.appliedIso==200&&!s.limited);
 c.isoLow=0;c.ratio=0;
 assert(!dcg::limitManualInput(c,500,1000000,100,1600,1000,260000000,16666667,s,error));
 c.ratio=10;
 for(int fps:{15,24,30}){const int64_t period=1000000000LL/(fps*2),ceiling=period-100000;
  c.exposureMode=dcg::ExposureMode::Manual;c.exposureHighNs=8333333;
  assert(dcg::limitManualInput(c,500,10000000,100,1600,20833,260416667,period,s,error));assert(s.appliedNs==10000000&&s.secondNs==8333333&&!s.limited);
  c.exposureHighNs=1000000000;assert(dcg::limitManualInput(c,3200,10000000,100,1600,20833,260416667,period,s,error));assert(s.appliedNs==10000000&&s.secondNs==ceiling&&s.appliedIso==1600&&s.reason.find("T2 ")!=std::string::npos);
  c.exposureMode=dcg::ExposureMode::Max;assert(dcg::limitManualInput(c,500,10000000,100,1600,20833,260416667,period,s,error));assert(s.appliedNs==10000000&&s.secondNs==ceiling&&!s.limited);
  c.exposureMode=dcg::ExposureMode::Ratio;c.ratio=2;assert(dcg::limitManualInput(c,500,100000000,100,1600,20833,260416667,period,s,error));assert(s.appliedNs==ceiling/2&&std::abs(s.secondNs-ceiling)<=1);c.ratio=10;
 }
 dcg::SafeInput verify;verify.appliedNs=1000000;verify.secondNs=8333333;verify.phaseMaxNs=16566667;
 assert(dcg::verifyActualShutters(verify,1000000,8333333,error));assert(dcg::verifyActualShutters(verify,1000000+1000,8333333-1000,error));
 assert(!dcg::verifyActualShutters(verify,1500000,12500000,error)&&error.find("T1")!=std::string::npos);
 assert(!dcg::verifyActualShutters(verify,1000000,8500000,error)&&error.find("T2")!=std::string::npos);
 verify.secondNs=verify.phaseMaxNs;assert(!dcg::verifyActualShutters(verify,1000000,verify.phaseMaxNs+1,error)&&error.find("ceiling")!=std::string::npos);
 assert(dcg::verifyActualShutters(verify,1000000,verify.phaseMaxNs-9,error));
 std::cout<<"manual safety limits PASS: ISO3200 and1/14 clamped, valid500 preserved, full/HD ratio-aware bounds, missing inputs and explicit locks"<<std::endl;
}
