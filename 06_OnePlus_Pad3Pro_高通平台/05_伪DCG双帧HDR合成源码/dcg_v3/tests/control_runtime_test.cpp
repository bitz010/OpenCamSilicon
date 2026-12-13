#include "../native/runtime.h"
#include <cassert>
#include <iostream>
int main(){
 dcg::Config c;std::string error;
 assert(dcg::parseConfig("enabled=1\nratio=4\niso_low=0\niso_high=1600\nexposure_mode=manual\nexposure_high_ns=8333333\n",c,error));
 assert(c.isoLow==0); // Follow the Camera2 client unless explicitly locked.
 assert(dcg::parseConfig("enabled=1\nratio=4\niso_low=0\niso_high=1600\n",c,error));
 assert(c.enabled && c.isoLow==0);
 assert(c.exposureMode==dcg::ExposureMode::Ratio&&c.exposureHighNs==20833333);
 for(auto mode:{"ratio","manual","max"}){assert(dcg::parseConfig(std::string("enabled=1\nratio=4\niso_low=0\niso_high=1600\nexposure_mode=")+mode+"\nexposure_high_ns=1000000000\n",c,error));}
 for(auto extra:{"exposure_mode=manual\n","exposure_high_ns=1\n","exposure_mode=bad\nexposure_high_ns=1\n","exposure_mode=manual\nexposure_high_ns=0\n","exposure_mode=manual\nexposure_high_ns=1000000001\n","exposure_mode=manual\nexposure_high_ns=01\n","exposure_mode=manual\nexposure_high_ns=1\nexposure_mode=max\n","exposure_mode=manual\nexposure_high_ns=1\nexposure_high_ns=2\n"})assert(!dcg::parseConfig(std::string("enabled=1\nratio=4\niso_low=0\niso_high=1600\n")+extra,c,error));
 assert(dcg::parseConfig("enabled=1\nratio=4\niso_low=0\niso_high=1600\n",c,error));
 int resolved=0;
 assert(dcg::resolveFirstIso(c,500,100,1600,resolved,error) && resolved==500);
 assert(dcg::resolveFirstIso(c,100,100,1600,resolved,error) && resolved==100);
 assert(dcg::resolveFirstIso(c,1600,100,1600,resolved,error) && resolved==1600);
 assert(!dcg::resolveFirstIso(c,0,100,1600,resolved,error));
 assert(!dcg::resolveFirstIso(c,50,100,1600,resolved,error));
 assert(!dcg::resolveFirstIso(c,2000,100,1600,resolved,error));
 c.isoLow=200; assert(dcg::resolveFirstIso(c,500,100,1600,resolved,error) && resolved==200);
 c.isoLow=1; assert(!dcg::resolveFirstIso(c,500,100,1600,resolved,error));
 assert(!dcg::parseConfig("enabled=1\nratio=4\niso_low=1\niso_high=1600\n",c,error));
 assert(dcg::parseConfig("enabled=1\nratio=10\niso_low=100\niso_high=1600\n",c,error));
 assert(c.enabled&&c.ratio==10&&c.isoLow==100&&c.isoHigh==1600);
 for(const auto& ratio : {"0.1","0.125","0.333333","1.0","2.5","10.000000"}) {
   assert(dcg::parseConfig(std::string("enabled=1\nratio=")+ratio+"\niso_low=0\niso_high=1600\n",c,error));
   assert(c.ratio>=.1 && c.ratio<=10);
 }
 for(const auto& ratio : {"0","0.099999","10.000001","11","30","-2","+2","NaN","1e0","01","00.1",".1","1.","1.0000001"})
   assert(!dcg::parseConfig(std::string("enabled=1\nratio=")+ratio+"\niso_low=0\niso_high=1600\n",c,error));
 const char* invalid[]={"enabled=1\nratio=4\niso_low=100\niso_high=800\nextra=1\n","enabled=1\nratio=4\nratio=5\niso_low=100\niso_high=800\n","enabled=1\nratio=4x\niso_low=100\niso_high=800\n","enabled=1\nratio=04\niso_low=100\niso_high=800\n","enabled=2\nratio=4\niso_low=100\niso_high=800\n","enabled=1\nratio=31\niso_low=100\niso_high=800\n","enabled=1\nratio=4\niso_low=99\niso_high=800\n","enabled=1\nratio=4\niso_low=100\niso_high=1601\n","enabled=1\nratio=4\niso_low=100\niso_high=800\n\n","enabled=1\r\nratio=4\niso_low=100\niso_high=800\n","enabled=1\nratio=$(id)\niso_low=100\niso_high=800\n"};
 for(auto s:invalid){c.enabled=true;assert(!dcg::parseConfig(s,c,error));assert(!c.enabled);assert(!error.empty());}
 assert(!dcg::readConfig(c,error));assert(!c.enabled);
 assert(dcg::jsonEscape("a\n\"\\\t")=="a\\n\\\"\\\\\\t");
 std::cout<<"runtime parser and Camera2 ISO ownership checks passed\n";
}
