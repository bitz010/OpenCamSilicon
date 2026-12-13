#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <poll.h>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include "../native/runtime.h"
static constexpr int controlPort=39749;
int main(int argc,char** argv){
 if(getuid()!=0 || argc!=3)return 2;
 char* tail=nullptr;errno=0;unsigned long allowed=strtoul(argv[1],&tail,10);
 if(errno||!tail||*tail||allowed<10000||allowed>2000000)return 2;
 // The launcher verifies the pinned companion APK. A 256-bit app-private token
 // authenticates loopback requests without granting general root to the APK.
 const char* control=argv[2];
 if(strcmp(control,"/data/adb/modules/simulated_dcg_hal/control.sh"))return 2;
 int lock=open("/data/adb/dcg/overlay-broker.lock",O_CREAT|O_RDWR|O_CLOEXEC,0600);
 if(lock<0 || flock(lock,LOCK_EX|LOCK_NB))return 3;
 int packageFd=open("/data/user/0/com.dcg.control",O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
 if(packageFd<0)return 4;
 int filesFd=openat(packageFd,"files",O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);close(packageFd);
 if(filesFd<0)return 4;
 int tokenFd=openat(filesFd,"control.token",O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);close(filesFd);
 struct stat tokenStat{};char token[65]{};
 if(tokenFd<0 || fstat(tokenFd,&tokenStat) || !S_ISREG(tokenStat.st_mode) || tokenStat.st_uid!=allowed || (tokenStat.st_mode&077)!=0 || tokenStat.st_size!=64 || read(tokenFd,token,65)!=64)return 4;
 close(tokenFd);for(int i=0;i<64;++i)if(!((token[i]>='0'&&token[i]<='9')||(token[i]>='a'&&token[i]<='f')))return 4;
 int server=socket(AF_INET,SOCK_STREAM|SOCK_CLOEXEC,0);if(server<0)return 4;
 int reuse=1;setsockopt(server,SOL_SOCKET,SO_REUSEADDR,&reuse,sizeof(reuse));
 sockaddr_in address{};address.sin_family=AF_INET;address.sin_port=htons(controlPort);address.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
 if(bind(server,(sockaddr*)&address,sizeof(address)) || listen(server,8))return 4;
 signal(SIGPIPE,SIG_IGN);
 for(;;){
  int peer=accept4(server,nullptr,nullptr,SOCK_CLOEXEC);if(peer<0){if(errno==EINTR)continue;return 5;}
  std::string command;char ch=0;bool readable=true;
  const uint64_t deadline=dcg::boottimeMs()+1000;
  while(command.size()<150){
   const auto now=dcg::boottimeMs();if(now>=deadline){readable=false;break;}
   pollfd p{peer,POLLIN,0};if(poll(&p,1,int(deadline-now))<=0||read(peer,&ch,1)!=1){readable=false;break;}
   if(ch=='\n')break;command+=ch;
  }
  if(!readable || ch!='\n' || command.size()<65 || command[64]!=' '){close(peer);continue;}
  unsigned difference=0;for(int i=0;i<64;++i)difference|=static_cast<unsigned char>(command[i]^token[i]);
  if(difference){close(peer);continue;}command.erase(0,65);
  std::string ratio,mode,manualNs;const char* action=nullptr;
  if(command=="status")action="status";
  else if(command.rfind("ratio ",0)==0){ratio=command.substr(6);double parsed=0;if(dcg::configRatio(ratio,parsed))action="ratio";}
  else if(command.rfind("mode ",0)==0){
   const auto args=command.substr(5);const auto split=args.find(' ');mode=args.substr(0,split);
   dcg::ExposureMode parsed;int64_t ns=0;
   if(dcg::configExposureMode(mode,parsed)){
    if(split==std::string::npos)action="mode";
    else if(parsed==dcg::ExposureMode::Manual){manualNs=args.substr(split+1);if(dcg::configExposureNs(manualNs,ns))action="mode";}
   }
  }
  if(!action){close(peer);continue;}
  pid_t child=fork();
  if(child!=0){close(peer);if(child>0){int result=0;while(waitpid(child,&result,0)<0&&errno==EINTR){}}continue;}
  close(server);close(lock);alarm(3);
  // No shell command string or client-supplied path is evaluated.
  dup2(peer,STDOUT_FILENO);dup2(peer,STDERR_FILENO);close(peer);
  if(!mode.empty()){
   if(manualNs.empty())execl("/system/bin/sh","sh",control,action,mode.c_str(),(char*)nullptr);
   else execl("/system/bin/sh","sh",control,action,mode.c_str(),manualNs.c_str(),(char*)nullptr);
  }
  else if(ratio.empty())execl("/system/bin/sh","sh",control,action,(char*)nullptr);
  else execl("/system/bin/sh","sh",control,action,ratio.c_str(),(char*)nullptr);
  _exit(8);
 }
}
