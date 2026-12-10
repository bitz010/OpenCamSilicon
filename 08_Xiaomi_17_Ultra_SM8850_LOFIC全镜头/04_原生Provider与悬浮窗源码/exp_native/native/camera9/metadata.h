#pragma once
#include "camera3_abi.h"
#include <dlfcn.h>
#include <vector>
#include <algorithm>

namespace x17 {
struct MetadataApi {
    camera_metadata_t *(*allocate)(size_t,size_t)=nullptr;
    void (*release)(camera_metadata_t *)=nullptr;
    int (*append)(camera_metadata_t *,const camera_metadata_t *)=nullptr;
    int (*find)(const camera_metadata_t *,uint32_t,CameraMetadataEntry *)=nullptr;
    int (*add)(camera_metadata_t *,uint32_t,const void *,size_t)=nullptr;
    int (*update)(camera_metadata_t *,size_t,const void *,size_t,CameraMetadataEntry *)=nullptr;
    int (*erase)(camera_metadata_t *,size_t)=nullptr;
    int (*entry)(const camera_metadata_t *,size_t,CameraMetadataEntry *)=nullptr;
    size_t (*size)(const camera_metadata_t *)=nullptr;
    size_t (*count)(const camera_metadata_t *)=nullptr;
    size_t (*data_count)(const camera_metadata_t *)=nullptr;
    size_t (*data_capacity)(const camera_metadata_t *)=nullptr;
    size_t (*entry_capacity)(const camera_metadata_t *)=nullptr;
    const char *(*tag_name)(uint32_t)=nullptr;
    bool load() {
        void *library=dlopen("libcamera_metadata.so",RTLD_NOW|RTLD_LOCAL);
        if (!library) return false;
#define X17_METADATA(field,name) field=reinterpret_cast<decltype(field)>(dlsym(library,name)); if (!field) return false
        X17_METADATA(allocate,"allocate_camera_metadata"); X17_METADATA(release,"free_camera_metadata");
        X17_METADATA(append,"append_camera_metadata"); X17_METADATA(find,"find_camera_metadata_ro_entry");
        X17_METADATA(add,"add_camera_metadata_entry"); X17_METADATA(update,"update_camera_metadata_entry");
        X17_METADATA(erase,"delete_camera_metadata_entry"); X17_METADATA(entry,"get_camera_metadata_ro_entry");
        X17_METADATA(size,"get_camera_metadata_size"); X17_METADATA(count,"get_camera_metadata_entry_count");
        X17_METADATA(data_count,"get_camera_metadata_data_count"); X17_METADATA(data_capacity,"get_camera_metadata_data_capacity");
        X17_METADATA(entry_capacity,"get_camera_metadata_entry_capacity");
        X17_METADATA(tag_name,"get_camera_metadata_tag_name");
#undef X17_METADATA
        return true;
    }
    camera_metadata_t *copy(const camera_metadata_t *source=nullptr) const {
        size_t source_bytes=source ? data_count(source) : 0;
        size_t source_entries=source ? count(source) : 0;
        if (source_bytes>8*1024*1024 || source_entries>16384) return nullptr;
        auto output=allocate(std::max(size_t(2048),source_entries+64),std::max(size_t(262144),source_bytes+65536));
        if (output && source && append(output,source)) { release(output); return nullptr; }
        return output;
    }
    bool put(camera_metadata_t *metadata,uint32_t tag,const void *data,size_t length) const {
        CameraMetadataEntry found{};
        return !(find(metadata,tag,&found) ? add(metadata,tag,data,length) : update(metadata,found.index,data,length,nullptr));
    }
    bool remove(camera_metadata_t *metadata,uint32_t tag) const {
        CameraMetadataEntry found{};
        return find(metadata,tag,&found) || !erase(metadata,found.index);
    }
    bool merge(camera_metadata_t *&destination,const camera_metadata_t *source) const {
        size_t needed_entries=count(destination)+count(source),needed_data=data_count(destination)+data_count(source);
        if (needed_entries>16384 || needed_data>8*1024*1024) return false;
        if (needed_entries>entry_capacity(destination) || needed_data>data_capacity(destination)) {
            auto replacement=allocate(needed_entries+64,needed_data+65536);
            if (!replacement) return false;
            if (append(replacement,destination)) { release(replacement); return false; }
            release(destination); destination=replacement;
        }
        for (size_t index=0;index<count(source);++index) {
            CameraMetadataEntry found{};
            if (entry(source,index,&found) || !put(destination,found.tag,found.data.ptr,found.count)) return false;
        }
        return true;
    }
    bool compact(camera_metadata_t *&target) const {
        auto replacement=allocate(count(target),data_count(target));
        if (!replacement) return false;
        if (append(replacement,target)) { release(replacement); return false; }
        release(target); target=replacement; return true;
    }
    template<class Value> Value value(const camera_metadata_t *metadata,uint32_t tag,Value fallback) const {
        CameraMetadataEntry found{};
        return metadata && !find(metadata,tag,&found) && found.count ? *static_cast<const Value *>(found.data.ptr) : fallback;
    }
};
}
