#pragma once
#include "core.h"
#include <atomic>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <iomanip>
#include <locale>
#include <sstream>
#include <string>
#include <time.h>
#include <unistd.h>
namespace dcg {
// isoLow == 0 follows the Camera2 client; 100..1600 explicitly locks it.
enum class ExposureMode { Ratio, Manual, Max };
inline const char* exposureModeName(ExposureMode mode) {return mode==ExposureMode::Manual?"manual":mode==ExposureMode::Max?"max":"ratio";}
inline bool configExposureMode(const std::string& value,ExposureMode& mode) {
 if(value=="ratio")mode=ExposureMode::Ratio;else if(value=="manual")mode=ExposureMode::Manual;else if(value=="max")mode=ExposureMode::Max;else return false;return true;
}
inline bool configExposureNs(const std::string& text,int64_t& value) {
 if(text.empty()||text.size()>10||text[0]=='0')return false;int64_t parsed=0;
 for(char ch:text){if(ch<'0'||ch>'9')return false;parsed=parsed*10+ch-'0';}
 if(parsed<1||parsed>1000000000)return false;value=parsed;return true;
}
struct Config { bool enabled=false; double ratio=4; int isoLow=0, isoHigh=1600; ExposureMode exposureMode=ExposureMode::Ratio; int64_t exposureHighNs=20833333; };
inline bool resolveFirstIso(const Config& config,int clientIso,int minimum,int maximum,int& iso,std::string& error) {
    iso=0;error.clear();
    const int requested=config.isoLow==0?clientIso:config.isoLow;
    if(minimum<=0 || maximum<minimum || (config.isoLow!=0 && (config.isoLow<100 || config.isoLow>1600)) || requested<minimum || requested>maximum) {
        error="First exposure ISO is unavailable or outside the sensor range";return false;
    }
    iso=requested;return true;
}
struct SafeInput {
 int requestedIso=0,appliedIso=0;
 int64_t requestedNs=0,appliedNs=0,secondNs=0,minNs=0,maxNs=0,phaseMaxNs=0,phaseDurationNs=0;
 bool limited=false;
 std::string reason;
};
inline bool limitManualInput(const Config& config,int clientIso,int64_t clientNs,
 int sensorIsoMin,int sensorIsoMax,int64_t exposureMin,int64_t exposureMax,
 int64_t phaseDurationNs,SafeInput& safe,std::string& error) {
 safe={};error.clear();safe.requestedIso=clientIso;safe.requestedNs=clientNs;
 if(!std::isfinite(config.ratio)||config.ratio<.1||config.ratio>10||exposureMin<=0||exposureMax<exposureMin||phaseDurationNs<=0){error="Native safety limits unavailable";return false;}
 const int minimum=std::max(100,sensorIsoMin),maximum=std::min(1600,sensorIsoMax);
 if(minimum>maximum){error="Native ISO range has no safe overlap";return false;}
 const int wanted=config.isoLow==0?clientIso:config.isoLow;
 safe.appliedIso=std::clamp(wanted,minimum,maximum);
 const int64_t margin=std::min<int64_t>(100000,std::max<int64_t>(0,phaseDurationNs-exposureMin));
 safe.phaseDurationNs=phaseDurationNs;
 safe.phaseMaxNs=std::min(exposureMax,phaseDurationNs-margin);
 const bool ratioMode=config.exposureMode==ExposureMode::Ratio;
 safe.minNs=ratioMode?static_cast<int64_t>(std::ceil(static_cast<long double>(exposureMin)/std::min(1.0,config.ratio))):exposureMin;
 safe.maxNs=ratioMode?static_cast<int64_t>(std::floor(static_cast<long double>(safe.phaseMaxNs)/std::max(1.0,config.ratio))):safe.phaseMaxNs;
 if(safe.minNs<=0||safe.maxNs<safe.minNs){error="Ratio leaves no safe pair exposure interval";return false;}
 safe.appliedNs=std::clamp(clientNs,safe.minNs,safe.maxNs);
 if(ratioMode){if(!scaledExposureNs(safe.appliedNs,config.ratio,safe.secondNs)){error="Invalid scaled exposure";return false;}}
 else if(config.exposureMode==ExposureMode::Manual){if(config.exposureHighNs<1||config.exposureHighNs>1000000000){error="Invalid manual second exposure";return false;}safe.secondNs=std::clamp(config.exposureHighNs,exposureMin,safe.phaseMaxNs);}
 else safe.secondNs=safe.phaseMaxNs;
 if(safe.secondNs<exposureMin||safe.secondNs>safe.phaseMaxNs){error="Second exposure cannot fit the safe frame slot";return false;}
 const bool secondLimited=config.exposureMode==ExposureMode::Manual&&safe.secondNs!=config.exposureHighNs;
 safe.limited=safe.appliedIso!=wanted||safe.appliedNs!=clientNs||secondLimited;
 if(safe.appliedIso!=wanted)safe.reason="ISO "+std::to_string(wanted)+" -> "+std::to_string(safe.appliedIso);
 if(safe.appliedNs!=clientNs){if(!safe.reason.empty())safe.reason+="; ";safe.reason+="T1 "+std::to_string(clientNs)+"ns -> "+std::to_string(safe.appliedNs)+"ns";}
 if(secondLimited){if(!safe.reason.empty())safe.reason+="; ";safe.reason+="T2 "+std::to_string(config.exposureHighNs)+"ns -> "+std::to_string(safe.secondNs)+"ns";}
 return true;
}
// Engineering quantization guard, not a calibrated sensor line-time model.
// Permit max(1000ns, ceil(planned/1000)) per phase (0.1%); never exceed phaseMaxNs.
inline int64_t exposureVerificationToleranceNs(int64_t planned) {return planned>0?std::max<int64_t>(1000,(planned+999)/1000):0;}
inline bool verifyActualShutters(const SafeInput& safe,int64_t lowNs,int64_t highNs,std::string& error) {
 error.clear();
 if(safe.appliedNs<=0||safe.secondNs<=0||safe.phaseMaxNs<=0||lowNs<=0||highNs<=0){error="Actual/planned shutter verification unavailable";return false;}
 if(lowNs>safe.phaseMaxNs||highNs>safe.phaseMaxNs){error="Actual shutter exceeds safe phase ceiling "+std::to_string(safe.phaseMaxNs)+"ns";return false;}
 for(auto phase:{std::pair<const char*,std::pair<int64_t,int64_t>>{"T1",{lowNs,safe.appliedNs}},{"T2",{highNs,safe.secondNs}}}){
  const auto actual=phase.second.first,planned=phase.second.second,tolerance=exposureVerificationToleranceNs(planned);
  if(std::abs(actual-planned)>tolerance){error=std::string("Actual ")+phase.first+" "+std::to_string(actual)+"ns differs from planned "+std::to_string(planned)+"ns (engineering tolerance "+std::to_string(tolerance)+"ns)";return false;}
 }
 return true;
}
inline bool configInteger(const std::string& text,int minimum,int maximum,int& value) {
    if(text.empty() || text.size()>4 || (text.size()>1 && text[0]=='0')) return false;
    int result=0;
    for(char ch:text){if(ch<'0'||ch>'9') return false;result=result*10+(ch-'0');}
    if(result<minimum || result>maximum) return false;
    value=result;return true;
}
inline bool configRatio(const std::string& text,double& value) {
    if(text.empty() || text.size()>10)return false;
    const auto dot=text.find('.');
    const size_t integer=dot==std::string::npos?text.size():dot;
    if(integer==0 || integer>2 || (integer>1 && text[0]=='0'))return false;
    if(dot!=std::string::npos && (text.size()-dot-1==0 || text.size()-dot-1>6))return false;
    double number=0, divisor=1;bool fractional=false;
    for(char ch:text) {
        if(ch=='.' && !fractional){fractional=true;continue;}
        if(ch<'0'||ch>'9')return false;
        if(fractional){divisor*=10;number+=(ch-'0')/divisor;}
        else number=number*10+(ch-'0');
    }
    if(!std::isfinite(number)||number<.1 || number>10)return false;
    value=number;return true;
}
// Config is data. Whitespace, comments, duplicate/unknown keys and CR are rejected.
inline bool parseConfig(const std::string& text,Config& out,std::string& error) {
    out=Config{};error.clear();Config parsed;unsigned keys=0;
    if(text.empty() || text.size()>512){error="Invalid configuration length; enhancement disabled";return false;}
    size_t begin=0;
    while(begin<text.size()) {
        const size_t newline=text.find('\n',begin);
        const auto line=text.substr(begin,newline==std::string::npos?std::string::npos:newline-begin);
        const auto split=line.find('=');
        if(split==std::string::npos || split==0 || line.find('=',split+1)!=std::string::npos) {error="Invalid configuration line; enhancement disabled";return false;}
        const auto key=line.substr(0,split),value=line.substr(split+1);unsigned bit=0;int number=0;
        if(key=="enabled") {bit=1;if(!configInteger(value,0,1,number)) bit=0;else parsed.enabled=number==1;}
        else if(key=="ratio") {bit=2;if(!configRatio(value,parsed.ratio)) bit=0;}
        else if(key=="iso_low") {bit=4;if(!configInteger(value,0,1600,parsed.isoLow) || (parsed.isoLow!=0 && parsed.isoLow<100)) bit=0;}
        else if(key=="iso_high") {bit=8;if(!configInteger(value,100,1600,parsed.isoHigh)) bit=0;}
        else if(key=="exposure_mode") {bit=16;if(!configExposureMode(value,parsed.exposureMode))bit=0;}
        else if(key=="exposure_high_ns") {bit=32;if(!configExposureNs(value,parsed.exposureHighNs))bit=0;}
        if(!bit || (keys&bit)){error="Invalid, duplicate or unknown configuration key/value; enhancement disabled";return false;}
        keys|=bit;
        if(newline==std::string::npos) break;
        begin=newline+1;
    }
    if(keys!=15 && keys!=63){error="Incomplete configuration; enhancement disabled";return false;}
    out=parsed;return true;
}
inline bool readConfig(Config& out,std::string& error) {
    out=Config{};error.clear();
    FILE* file=std::fopen("/data/vendor/camera/dcg/config","rb");
    if(!file){error="Configuration unavailable; enhancement disabled";return false;}
    char bytes[513];const auto count=std::fread(bytes,1,sizeof(bytes),file);
    const bool failed=std::ferror(file)!=0;std::fclose(file);
    if(failed || count>512){error="Configuration read failed or exceeded limit; enhancement disabled";return false;}
    return parseConfig(std::string(bytes,count),out,error);
}
inline std::string jsonEscape(const std::string& text) {
    std::string out;out.reserve(text.size());const char* hex="0123456789abcdef";
    for(unsigned char ch:text){
        switch(ch){case '"':out+="\\\"";break;case '\\':out+="\\\\";break;
        case '\n':out+="\\n";break;case '\r':out+="\\r";break;case '\t':out+="\\t";break;
        default:if(ch<32){out+="\\u00";out+=hex[ch>>4];out+=hex[ch&15];}else out+=static_cast<char>(ch);}
    }return out;
}
inline uint64_t boottimeMs() {
    struct timespec now{};
    if(clock_gettime(CLOCK_BOOTTIME,&now)!=0) return 0;
    return static_cast<uint64_t>(now.tv_sec)*1000+static_cast<uint64_t>(now.tv_nsec)/1000000;
}
inline bool publishReport(const char* name,const std::string& bytes) {
    static std::atomic<unsigned> sequence{0};
    const std::string target=std::string("/data/vendor/camera/dcg/")+name;
    const std::string temporary=target+".tmp."+std::to_string(getpid())+"."+std::to_string(sequence.fetch_add(1));
    const int fd=open(temporary.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0640);
    if(fd<0)return false;
    size_t offset=0;bool ok=true;
    while(offset<bytes.size()){
        const auto count=write(fd,bytes.data()+offset,bytes.size()-offset);
        if(count<0 && errno==EINTR)continue;
        if(count<=0){ok=false;break;}
        offset+=static_cast<size_t>(count);
    }
    // Runtime telemetry is cleared at boot. Atomic rename gives readers a
    // complete record; storage durability must not stall the capture worker.
    if(close(fd)!=0)ok=false;
    if(ok && rename(temporary.c_str(),target.c_str())!=0)ok=false;
    if(!ok)unlink(temporary.c_str());
    return ok;
}
// Only the capture pipeline may report fused, after returning a real fused buffer.
// This writer records facts supplied by the caller; it performs no capture itself.
inline bool writeState(const std::string& state,const std::string& error,const Config& requested,
                       Exposure low,Exposure high,double fusionMs,uint64_t fusedFrames,double outputFps=0,const SafeInput* safety=nullptr) {
    if(state!="idle" && state!="capturing" && state!="fused" && state!="bypass" && state!="error")return false;
    if(state=="fused" && (fusedFrames==0 || !validPair(low,high)))return false;
    const uint64_t updated=boottimeMs();if(updated==0)return false;
    std::string shutterVerificationError;const bool shutterVerified=safety&&verifyActualShutters(*safety,low.ns,high.ns,shutterVerificationError);
    std::ostringstream json;json.imbue(std::locale::classic());json<<std::setprecision(12);
    json<<"{\"schema\":1,\"state\":\""<<state<<"\",\"error\":\""<<jsonEscape(error)
        <<"\",\"requested_ratio\":"<<requested.ratio
        <<",\"requested_exposure_mode\":\""<<exposureModeName(requested.exposureMode)<<"\""
        <<",\"requested_exposure_high_ns\":"<<requested.exposureHighNs
        <<",\"requested_enabled\":"<<(requested.enabled?1:0)
        <<",\"requested_iso_low\":"<<requested.isoLow<<",\"requested_iso_high\":"<<requested.isoHigh
        <<",\"actual_ratio\":"<<(low.ns>0 && high.ns>0?double(high.ns)/double(low.ns):0)
        <<",\"actual_iso_low\":"<<low.iso<<",\"actual_iso_high\":"<<high.iso
        <<",\"actual_exposure_low_ns\":"<<low.ns<<",\"actual_exposure_high_ns\":"<<high.ns
        <<",\"fused_frames\":"<<fusedFrames<<",\"fusion_ms\":";
    if(std::isfinite(fusionMs) && fusionMs>=0)json<<fusionMs;else json<<"null";
    json<<",\"output_fps\":";
    if(std::isfinite(outputFps)&&outputFps>=0)json<<outputFps;else json<<"null";
    json<<",\"input_limited\":"<<((safety&&safety->limited)?"true":"false")
        <<",\"limit_reason\":\""<<jsonEscape(safety?safety->reason:"")<<"\""
        <<",\"requested_client_iso\":"<<(safety?safety->requestedIso:0)
        <<",\"requested_client_exposure_ns\":"<<(safety?safety->requestedNs:0)
        <<",\"planned_exposure_low_ns\":"<<(safety?safety->appliedNs:0)
        <<",\"planned_exposure_high_ns\":"<<(safety?safety->secondNs:0)
        <<",\"safe_exposure_high_max_ns\":"<<(safety?safety->phaseMaxNs:0)
        <<",\"safe_exposure_low_max_ns\":"<<(safety?safety->maxNs:0)
        <<",\"actual_exposure_verified\":"<<(shutterVerified?"true":"false")
        <<",\"exposure_verification_error\":\""<<jsonEscape(shutterVerificationError)<<"\""
        <<",\"exposure_tolerance_low_ns\":"<<(safety?exposureVerificationToleranceNs(safety->appliedNs):0)
        <<",\"exposure_tolerance_high_ns\":"<<(safety?exposureVerificationToleranceNs(safety->secondNs):0)
        <<",\"actual_exposure_low_error_ns\":"<<(safety&&low.ns>0?low.ns-safety->appliedNs:0)
        <<",\"actual_exposure_high_error_ns\":"<<(safety&&high.ns>0?high.ns-safety->secondNs:0)
        <<",\"actual_exposure_within_phase_ceiling\":"<<((safety&&low.ns>0&&high.ns>0&&low.ns<=safety->phaseMaxNs&&high.ns<=safety->phaseMaxNs)?"true":"false")
        <<",\"safe_phase_duration_ns\":"<<(safety?safety->phaseDurationNs:0);
    json<<",\"updated_boottime_ms\":"<<updated<<"}\n";
    const auto bytes=json.str();
    if(state=="fused")publishReport("last_success.json",bytes);
    if(state=="error"&&!error.empty())publishReport("last_error.json",bytes);
    return publishReport("status.json",bytes);
}

} // namespace dcg
