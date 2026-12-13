#pragma once
// Verified donor ABI: one nontrivial pointer object, returned through x8 sret.
// Its owner is the actual ndk::ScopedAStatus caller; this erased carrier does
// not destroy the forwarded AStatus pointer.
struct Status {void* status=nullptr;~Status(){}};
static_assert(sizeof(Status)==sizeof(void*));
#ifdef DCG_ASYNC_HOST_TEST
struct HostStatusToken {bool ok;int code;};
struct HostCloseFailstop {};
static Status makeErrorStatus(int code,const char*){Status result;result.status=new HostStatusToken{false,code};return result;}
static Status makeOkStatus(){Status result;result.status=new HostStatusToken{true,0};return result;}
static bool opaqueStatusOk(const Status& result){return result.status&&static_cast<HostStatusToken*>(result.status)->ok;}
static void discardOpaqueStatus(Status& result){delete static_cast<HostStatusToken*>(result.status);result.status=nullptr;}
#else
#include <android/binder_status.h>
static Status makeErrorStatus(int code,const char* message){Status result;result.status=AStatus_fromServiceSpecificErrorWithMessage(code,message);return result;}
static bool opaqueStatusOk(const Status& result){return result.status&&AStatus_isOk(static_cast<const AStatus*>(result.status));}
static void discardOpaqueStatus(Status& result){if(result.status)AStatus_delete(static_cast<AStatus*>(result.status));result.status=nullptr;}
#endif
