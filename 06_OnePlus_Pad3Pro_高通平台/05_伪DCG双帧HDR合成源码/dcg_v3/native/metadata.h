#pragma once
#include "abi.h"
#include <dlfcn.h>
#include <vector>
#include <camera/NdkCameraMetadataTags.h>
// Public camera metadata API, loaded from the vendor linker namespace.
struct MetadataApi {
    camera_metadata_t* (*alloc)(size_t,size_t)=nullptr;
    void (*free)(camera_metadata_t*)=nullptr;
    int (*append)(camera_metadata_t*,const camera_metadata_t*)=nullptr;
    int (*find)(const camera_metadata_t*,uint32_t,camera_metadata_entry_t*)=nullptr;
    int (*add)(camera_metadata_t*,uint32_t,const void*,size_t)=nullptr;
    int (*update)(camera_metadata_t*,size_t,const void*,size_t,camera_metadata_entry_t*)=nullptr;
    size_t (*size)(const camera_metadata_t*)=nullptr;
    size_t (*count)(const camera_metadata_t*)=nullptr;
    int (*entry)(const camera_metadata_t*,size_t,camera_metadata_entry_t*)=nullptr;
    bool load() {
        void* h=dlopen("libcamera_metadata.so",RTLD_NOW);
        if(!h)return false;
#define MDLOAD(field,name) field=reinterpret_cast<decltype(field)>(dlsym(h,name)); if(!field)return false
        MDLOAD(alloc,"allocate_camera_metadata"); MDLOAD(free,"free_camera_metadata");
        MDLOAD(append,"append_camera_metadata"); MDLOAD(find,"find_camera_metadata_ro_entry");
        MDLOAD(add,"add_camera_metadata_entry"); MDLOAD(update,"update_camera_metadata_entry");
        MDLOAD(size,"get_camera_metadata_size");
        MDLOAD(count,"get_camera_metadata_entry_count"); MDLOAD(entry,"get_camera_metadata_ro_entry");
#undef MDLOAD
        return true;
    }
    camera_metadata_t* copy(const camera_metadata_t* src) {
        auto p=alloc(1024,262144);
        if(p&&src&&append(p,src)){free(p);return nullptr;} return p;
    }
    bool put(camera_metadata_t* p,uint32_t tag,const void* data,size_t n) {
        camera_metadata_entry_t e{};
        return (find(p,tag,&e)==0?update(p,e.index,data,n,nullptr):add(p,tag,data,n))==0;
    }
    bool merge(camera_metadata_t* to,const camera_metadata_t* from) {
        for(size_t i=0;i<count(from);++i){camera_metadata_entry_t e{};if(entry(from,i,&e)||!put(to,e.tag,e.data.ptr,e.count))return false;}
        return true;
    }
    template<class T> T value(const camera_metadata_t* p,uint32_t tag,T fallback) {
        camera_metadata_entry_t e{};
        return p&&find(p,tag,&e)==0&&e.count?*reinterpret_cast<T*>(e.data.ptr):fallback;
    }
};
static MetadataApi md;
constexpr uint32_t TAG_AE=ACAMERA_CONTROL_AE_MODE, TAG_EXPOSURE=ACAMERA_SENSOR_EXPOSURE_TIME,
 TAG_DURATION=ACAMERA_SENSOR_FRAME_DURATION, TAG_ISO=ACAMERA_SENSOR_SENSITIVITY,
 TAG_TIMESTAMP=ACAMERA_SENSOR_TIMESTAMP, TAG_DYNAMIC_BLACK=ACAMERA_SENSOR_DYNAMIC_BLACK_LEVEL,
 TAG_DYNAMIC_WHITE=ACAMERA_SENSOR_DYNAMIC_WHITE_LEVEL, TAG_BLACK=ACAMERA_SENSOR_BLACK_LEVEL_PATTERN,
 TAG_WHITE=ACAMERA_SENSOR_INFO_WHITE_LEVEL, TAG_EXPOSURE_RANGE=ACAMERA_SENSOR_INFO_EXPOSURE_TIME_RANGE,
 TAG_MAX_DURATION=ACAMERA_SENSOR_INFO_MAX_FRAME_DURATION, TAG_ISO_RANGE=ACAMERA_SENSOR_INFO_SENSITIVITY_RANGE,
 TAG_PARTIAL_COUNT=ACAMERA_REQUEST_PARTIAL_RESULT_COUNT;
