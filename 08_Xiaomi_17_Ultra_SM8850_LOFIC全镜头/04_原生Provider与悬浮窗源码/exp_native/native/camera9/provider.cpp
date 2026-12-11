#include "capture.h"
#include "fps_policy.h"
#include "sensor_activation.h"
#include "status.h"
#include "reference.h"
#include <android/dlext.h>
#include <android/log.h>
#include <camera/NdkCameraMetadataTags.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/mman.h>
#include <array>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <mutex>
#include <vector>
#include <algorithm>

#define X17_LOG(...) __android_log_print(ANDROID_LOG_INFO,"X17_CAMERA9",__VA_ARGS__)
namespace {
struct MetadataParcel { std::vector<uint8_t> data; };
struct VendorTag { int32_t id; std::string name; int32_t type; };
struct VendorSection { std::string name; std::vector<VendorTag> tags; };
struct ResourceCost { int32_t cost; std::vector<std::string> conflicts; };
static_assert(sizeof(MetadataParcel)==24 && sizeof(VendorTag)==40 && sizeof(VendorSection)==48 && sizeof(ResourceCost)==32);
using ListFunction=CameraStatus (*)(void *,std::vector<std::string> *);
using GetFunction=CameraStatus (*)(void *,const std::string &,std::shared_ptr<void> *);
using TagsFunction=CameraStatus (*)(void *,std::vector<VendorSection> *);
using CharacteristicsFunction=CameraStatus (*)(void *,MetadataParcel *);
using PhysicalFunction=CameraStatus (*)(void *,const std::string &,MetadataParcel *);
using OpenFunction=CameraStatus (*)(void *,const std::shared_ptr<void> &,std::shared_ptr<void> *);
using ResourceFunction=CameraStatus (*)(void *,ResourceCost *);
using DestructorFunction=void (*)(void *);
constexpr const char *virtual_name="device@1.1/vendor_qti/9";
constexpr const char *source_name="device@1.1/vendor_qti/0";
constexpr const char *payload_root="/data/vendor/camera/x17-camera9";
using SessionFactory=std::shared_ptr<void> (*)(void *,Camera3Device *,const camera_metadata_t *,const std::shared_ptr<void> &);
using ModuleOpen=int (*)(const void *,const char *,HardwareDevice **);
void *camera_module=nullptr;
ModuleOpen module_open=nullptr;
SessionFactory session_factory=nullptr;
std::shared_ptr<void> adapter_provider;
android_namespace_t *provider_namespace=nullptr;
void *original_provider_library=nullptr;
x17::MetadataApi metadata;
std::mutex contexts_mutex;
struct ProviderContext {
    std::array<uintptr_t,18> table{};
    ListFunction list=nullptr; GetFunction get=nullptr;
    x17::CaptureConfiguration configuration;
    bool ready=false;
};
struct DeviceContext {
    std::array<uintptr_t,23> table{};
    CharacteristicsFunction characteristics=nullptr;
    PhysicalFunction physical=nullptr;
    OpenFunction open=nullptr;
    ResourceFunction resource=nullptr;
    DestructorFunction destroy=nullptr,destroy_delete=nullptr;
    x17::CaptureConfiguration configuration;
    std::mutex mutex;
};
std::map<void *,std::shared_ptr<ProviderContext>> providers;
std::map<void *,std::shared_ptr<DeviceContext>> devices;
std::shared_ptr<DeviceContext> device_methods;
bool patch_methods(uintptr_t *table,const std::vector<std::pair<size_t,uintptr_t>> &changes) {
    if (!table || changes.empty()) return false;
    uintptr_t page_size=uintptr_t(sysconf(_SC_PAGESIZE));
    uintptr_t first=uintptr_t(table+changes.front().first)&~(page_size-1);
    uintptr_t last=(uintptr_t(table+changes.back().first)+sizeof(uintptr_t)+page_size-1)&~(page_size-1);
    if (mprotect(reinterpret_cast<void *>(first),last-first,PROT_READ|PROT_WRITE)) return false;
    for (const auto &change:changes) table[change.first]=change.second;
    return !mprotect(reinterpret_cast<void *>(first),last-first,PROT_READ);
}
template<class Context> std::shared_ptr<Context> context(std::map<void *,std::shared_ptr<Context>> &map,void *object) {
    std::lock_guard<std::mutex> guard(contexts_mutex);
    auto found=map.find(object); return found==map.end() ? nullptr : found->second;
}
int sensor_iterate(x17::sensor::Loader::Visitor visit,void* state,void*) noexcept { return dl_iterate_phdr(visit,state); }
void* sensor_pin(const char* path,void*) noexcept {
    if (!provider_namespace) return nullptr;
    android_dlextinfo extension{}; extension.flags=ANDROID_DLEXT_USE_NAMESPACE; extension.library_namespace=provider_namespace;
    return android_dlopen_ext(path,RTLD_NOW|RTLD_LOCAL|RTLD_NOLOAD,&extension);
}
void* sensor_symbol(void* handle,const char* name,void*) noexcept { return dlsym(handle,name); }
int sensor_unpin(void* handle,void*) noexcept { return dlclose(handle); }
bool load_parameters(x17::CaptureConfiguration &configuration) {
    std::string path=std::string(payload_root)+"/parameters.bin";
    FILE *file=fopen(path.c_str(),"rb"); if (!file) return false;
    bool okay=fread(&configuration.parameters,1,sizeof(configuration.parameters),file)==sizeof(configuration.parameters) && fgetc(file)==EOF;
    fclose(file);
    const auto &parameters=configuration.parameters;
    okay=okay && parameters.width==4096 && parameters.height==3072 && parameters.stride_dcg==7168 && configuration.lofic_format() && x17::make_linear16_push(parameters,1024,configuration.linear);
    configuration.shader_path=std::string(payload_root)+"/linear16_multi.spv";
    if (access(configuration.shader_path.c_str(),R_OK)!=0 && parameters.stride_lofic==5120)
        configuration.shader_path=std::string(payload_root)+"/linear16.spv";
    if (FILE* fps=fopen((std::string(payload_root)+"/exp-fps").c_str(),"rb")) {
        char value[16]{};
        size_t n=fread(value,1,sizeof(value),fps);
        if (!ferror(fps) && feof(fps)) {
            size_t start=0;
            while (start<n && std::isspace(static_cast<unsigned char>(value[start]))) ++start;
            while (n>start && std::isspace(static_cast<unsigned char>(value[n-1]))) --n;
            if (n-start==2 && value[start]=='6' && value[start+1]=='0') configuration.max_fps=60;
        }
        fclose(fps);
    }
    configuration.gain_path=std::string(payload_root)+"/sensor-gains";
    configuration.runtime_alignment=false; // Fixed startup profile; no scene-driven transfer fitting.
    int marker_error=0;
    const auto sensor_policy=x17::sensor_control_policy(payload_root,marker_error);
    configuration.require_sensor_lease=sensor_policy!=x17::SensorControlPolicy::ExplicitlyOff;
    X17_LOG("Camera9 mode=5 sensor_control=%s marker_errno=%d max_fps=%d",
            sensor_policy==x17::SensorControlPolicy::Required ? "required" :
            sensor_policy==x17::SensorControlPolicy::ExplicitlyOff ? "explicitly_off" : "invalid_off_marker",
            marker_error,configuration.max_fps);
    configuration.sensor_loader={sensor_iterate,sensor_pin,sensor_symbol,sensor_unpin,nullptr};
    std::string routing_path=std::string(payload_root)+"/observed-routing-160.bin";
    FILE *routing=fopen(routing_path.c_str(),"rb");
    if (routing) {
        configuration.use_observed_routing=fread(configuration.observed_routing.data(),1,160,routing)==160 && fgetc(routing)==EOF;
        fclose(routing);
        X17_LOG("observed fixed-mode routing profile loaded=%d",int(configuration.use_observed_routing));
    }
    return okay && sensor_policy!=x17::SensorControlPolicy::MarkerError && !access(configuration.shader_path.c_str(),R_OK);
}
bool patch_characteristics(MetadataParcel *parcel,x17::CaptureConfiguration &configuration) {
    if (!parcel || parcel->data.empty()) return false;
    auto original=reinterpret_cast<const camera_metadata_t *>(parcel->data.data());
    configuration.partial_count=metadata.value<int32_t>(original,ACAMERA_REQUEST_PARTIAL_RESULT_COUNT,1);
    configuration.cfa=metadata.value<uint8_t>(original,ACAMERA_SENSOR_INFO_COLOR_FILTER_ARRANGEMENT,255);
    if (!configuration.partial_count || configuration.partial_count>16) return false;
    if (configuration.cfa>3) return false;
    auto copy=metadata.copy(original); if (!copy) return false;
    int32_t streams[]={32,4096,3072,0,34,640,480,0,35,640,480,0},maximum_outputs[]={1,1,0},black[4],white=65535;
    for (auto &value:black) value=int32_t(configuration.linear.output_black);
    int32_t zero=0;
    int32_t min_iso=50;
    CameraMetadataEntry iso_entry{};
    if (!metadata.find(original,ACAMERA_SENSOR_INFO_SENSITIVITY_RANGE,&iso_entry) && iso_entry.type==1 && iso_entry.count>=1 && iso_entry.data.i32[0]>0)
        min_iso=std::min(iso_entry.data.i32[0],800);
    int32_t sensitivity_range[]={min_iso,800},max_analog_iso=800;
    const int64_t duration=x17::fps::min_duration_ns(configuration.max_fps);
    int64_t minimum[]={32,4096,3072,duration,34,640,480,duration,35,640,480,duration},stall[]={32,4096,3072,0,34,640,480,0,35,640,480,0};
    uint8_t capabilities[]={1,3,5},hardware=0,flash=0;
    bool okay=metadata.put(copy,ACAMERA_SCALER_AVAILABLE_STREAM_CONFIGURATIONS,streams,12)
        && metadata.put(copy,ACAMERA_SCALER_AVAILABLE_MIN_FRAME_DURATIONS,minimum,12)
        && metadata.put(copy,ACAMERA_SCALER_AVAILABLE_STALL_DURATIONS,stall,12)
        && metadata.put(copy,ACAMERA_REQUEST_MAX_NUM_OUTPUT_STREAMS,maximum_outputs,3)
        && metadata.put(copy,ACAMERA_REQUEST_AVAILABLE_CAPABILITIES,capabilities,3)
        && metadata.put(copy,ACAMERA_INFO_SUPPORTED_HARDWARE_LEVEL,&hardware,1)
        && metadata.put(copy,ACAMERA_SENSOR_BLACK_LEVEL_PATTERN,black,4)
        && metadata.put(copy,ACAMERA_SENSOR_INFO_WHITE_LEVEL,&white,1)
        && metadata.put(copy,ACAMERA_SENSOR_INFO_SENSITIVITY_RANGE,sensitivity_range,2)
        && metadata.put(copy,ACAMERA_SENSOR_MAX_ANALOG_SENSITIVITY,&max_analog_iso,1)
        && metadata.put(copy,ACAMERA_CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES,x17::fps::kRanges.data(),x17::fps::range_value_count(configuration.max_fps))
        && metadata.put(copy,ACAMERA_FLASH_INFO_AVAILABLE,&flash,1)
        && metadata.put(copy,ACAMERA_REQUEST_START+8,&zero,1);
    const uint32_t remove[]={ACAMERA_LOGICAL_MULTI_CAMERA_PHYSICAL_IDS,ACAMERA_LOGICAL_MULTI_CAMERA_SENSOR_SYNC_TYPE,
        ACAMERA_SCALER_AVAILABLE_STREAM_USE_CASES,ACAMERA_SENSOR_INFO_ACTIVE_ARRAY_SIZE_MAXIMUM_RESOLUTION,
        ACAMERA_SENSOR_INFO_PIXEL_ARRAY_SIZE_MAXIMUM_RESOLUTION,ACAMERA_SENSOR_INFO_PRE_CORRECTION_ACTIVE_ARRAY_SIZE_MAXIMUM_RESOLUTION,
        ACAMERA_SCALER_AVAILABLE_STREAM_CONFIGURATIONS_MAXIMUM_RESOLUTION,ACAMERA_SCALER_AVAILABLE_MIN_FRAME_DURATIONS_MAXIMUM_RESOLUTION,
        ACAMERA_SCALER_AVAILABLE_STALL_DURATIONS_MAXIMUM_RESOLUTION,ACAMERA_REQUEST_AVAILABLE_PHYSICAL_CAMERA_REQUEST_KEYS};
    for (auto tag:remove) metadata.remove(copy,tag);
    for (size_t index=0;index<metadata.count(copy);) {
        CameraMetadataEntry entry{};
        if (metadata.entry(copy,index,&entry)) { okay=false; break; }
        auto name=metadata.tag_name(entry.tag);
        if (name && (!strcmp(name,"supportedBufferManagementVersion") || !strcmp(name,"availableHighSpeedVideoConfigurations"))) {
            X17_LOG("Camera9 removed inherited characteristic name=%s tag=%x",name,entry.tag);
            if (metadata.erase(copy,index)) { okay=false; break; }
        } else ++index;
    }
    if (okay) parcel->data.assign(reinterpret_cast<uint8_t *>(copy),reinterpret_cast<uint8_t *>(copy)+metadata.size(copy));
    metadata.release(copy); return okay;
}
CameraStatus get_characteristics(void *object,MetadataParcel *parcel) {
    auto device=context(devices,object); if (!device) return device_methods->characteristics(object,parcel);
    X17_LOG("Camera9 characteristics request object=%p",object);
    auto status=device->characteristics(object,parcel);
    X17_LOG("Camera9 donor characteristics status=%d bytes=%zu",int(status.isOk()),parcel ? parcel->data.size() : 0);
    if (!status.isOk()) return status;
    {
        std::lock_guard<std::mutex> guard(device->mutex);
        if (!patch_characteristics(parcel,device->configuration)) { X17_LOG("Camera9 metadata patch failed partial_count=%u",device->configuration.partial_count); return CameraStatus::error(6,"Camera9 metadata validation failed"); }
    }
    X17_LOG("Camera9 RAW16 characteristics returned bytes=%zu",parcel->data.size()); return status;
}
CameraStatus open_device(void *object,const std::shared_ptr<void> &callback,std::shared_ptr<void> *session) {
    auto device=context(devices,object); if (!device) return device_methods->open(object,callback,session);
    if (!callback || !session || !module_open || !session_factory) return CameraStatus::error(1,"Camera9 open arguments invalid");
    MetadataParcel stock;
    auto status=device->characteristics(object,&stock);
    if (!status.isOk() || stock.data.empty()) return CameraStatus::error(6,"Camera9 donor metadata unavailable");
    {
        std::lock_guard<std::mutex> guard(device->mutex);
        if (!patch_characteristics(&stock,device->configuration)) return CameraStatus::error(6,"Camera9 session metadata invalid");
    }
    HardwareDevice *hardware_device=nullptr;
    int opened=module_open(camera_module,"0",&hardware_device);
    X17_LOG("Camera9 native module open status=%d device=%p",opened,hardware_device);
    if (opened || !hardware_device) return CameraStatus::error(opened==-16 ? 7 : 6,"Camera9 native camera open failed");
    if (hardware_device->version<0x302 || !hardware_device->close) {
        if (hardware_device->close) hardware_device->close(hardware_device);
        return CameraStatus::error(6,"Camera9 native camera ABI rejected");
    }
    *session=session_factory(nullptr,reinterpret_cast<Camera3Device *>(hardware_device),reinterpret_cast<const camera_metadata_t *>(stock.data.data()),callback);
    if (!*session) { hardware_device->close(hardware_device); return CameraStatus::error(6,"Camera9 session factory failed"); }
    bool installed=false;
    {
        std::lock_guard<std::mutex> guard(device->mutex);
        installed=x17::install_capture(session->get(),metadata,device->configuration);
    }
    if (!installed) {
        auto methods=*reinterpret_cast<uintptr_t **>(session->get());
        reinterpret_cast<CameraStatus (*)(void *)>(methods[6])(session->get());
        session->reset(); return CameraStatus::error(6,"Camera9 native bridge installation failed");
    }
    X17_LOG("Camera9 native session open complete session=%p",session->get());
    return status;
}
CameraStatus resource_cost(void *object,ResourceCost *cost) {
    auto device=context(devices,object); if (!device) return device_methods->resource(object,cost);
    if (!cost) return CameraStatus::error(1,"Camera9 resource query invalid");
    auto status=device->resource(object,cost); if (!status.isOk()) return status;
    cost->cost=100; cost->conflicts.clear();
    for (int index=0;index<9;++index) cost->conflicts.push_back(std::string("device@1.1/vendor_qti/")+std::to_string(index));
    return status;
}
void destroy_device(void *object) {
    auto device=context(devices,object); if (!device) { device_methods->destroy(object); return; }
    device->destroy(object);
    std::lock_guard<std::mutex> guard(contexts_mutex); devices.erase(object);
}
void delete_device(void *object) {
    auto device=context(devices,object); if (!device) { device_methods->destroy_delete(object); return; }
    device->destroy_delete(object);
    std::lock_guard<std::mutex> guard(contexts_mutex); devices.erase(object);
}
CameraStatus get_list(void *object,std::vector<std::string> *list) {
    auto provider=context(providers,object); if (!provider) return CameraStatus::error(6,"Camera9 provider context missing");
    auto status=provider->list(object,list);
    if (status.isOk() && list && provider->ready) {
        bool exists=false; for (auto &name:*list) exists|=name==virtual_name;
        if (!exists) list->emplace_back(virtual_name);
        X17_LOG("provider list includes Camera9 size=%zu",list->size());
    }
    return status;
}
CameraStatus get_device(void *object,const std::string &name,std::shared_ptr<void> *output) {
    auto provider=context(providers,object); if (!provider) return CameraStatus::error(6,"Camera9 provider context missing");
    if (name!=virtual_name) return provider->get(object,name,output);
    if (!provider->ready) return CameraStatus::error(4,"Camera9 native payload unavailable");
    auto status=provider->get(object,std::string(source_name),output);
    if (!status.isOk() || !output || !output->get()) return status;
    auto object_device=output->get(); auto original=*reinterpret_cast<uintptr_t **>(object_device);
    auto inherited=device_methods;
    Dl_info location{};
    if (!inherited && (!dladdr(reinterpret_cast<void *>(original[6]),&location) || original[6]-uintptr_t(location.dli_fbase)!=0x351d8 || original[10]-uintptr_t(location.dli_fbase)!=0x359a0)) {
        output->reset(); return CameraStatus::error(6,"Camera9 current device ABI guard failed");
    }
    auto device=std::make_shared<DeviceContext>(); device->configuration=provider->configuration;
    device->characteristics=inherited ? inherited->characteristics : reinterpret_cast<CharacteristicsFunction>(original[6]); device->physical=inherited ? inherited->physical : reinterpret_cast<PhysicalFunction>(original[7]);
    device->resource=inherited ? inherited->resource : reinterpret_cast<ResourceFunction>(original[8]); device->open=inherited ? inherited->open : reinterpret_cast<OpenFunction>(original[10]);
    device->destroy=inherited ? inherited->destroy : reinterpret_cast<DestructorFunction>(original[0]); device->destroy_delete=inherited ? inherited->destroy_delete : reinterpret_cast<DestructorFunction>(original[1]);
    {
        std::lock_guard<std::mutex> guard(contexts_mutex);
        devices[object_device]=device;
        if (!device_methods) {
            device_methods=device;
            if (!patch_methods(original,{{0,reinterpret_cast<uintptr_t>(&destroy_device)},{1,reinterpret_cast<uintptr_t>(&delete_device)},
                {6,reinterpret_cast<uintptr_t>(&get_characteristics)},{8,reinterpret_cast<uintptr_t>(&resource_cost)},{10,reinterpret_cast<uintptr_t>(&open_device)}})) {
                devices.erase(object_device); return CameraStatus::error(6,"Camera9 device method patch failed");
            }
        }
    }
    X17_LOG("Camera9 device created donor=0 object=%p",object_device); return status;
}
bool initialize(void *object,std::shared_ptr<ProviderContext> &provider) {
    if (!metadata.allocate && !metadata.load()) return false;
    auto original=*reinterpret_cast<uintptr_t **>(object);
    provider=std::make_shared<ProviderContext>(); provider->list=reinterpret_cast<ListFunction>(original[8]); provider->get=reinterpret_cast<GetFunction>(original[9]);
    auto tags_function=reinterpret_cast<TagsFunction>(original[7]); std::vector<VendorSection> sections;
    auto status=tags_function(object,&sections);
    if (!status.isOk()) return false;
    for (const auto &section:sections) for (const auto &tag:section.tags) {
        const auto name=section.name+"."+tag.name;
        provider->configuration.tags[name]=uint32_t(tag.id);
        provider->configuration.tag_types[name]=tag.type;
    }
    if (!access("/data/vendor/camera/x17-camera9/observe-reference",F_OK)) {
        std::string catalog;
        for (const auto &section:sections) for (const auto &tag:section.tags)
            catalog+=std::to_string(uint32_t(tag.id))+" "+std::to_string(tag.type)+" "+section.name+"."+tag.name+"\n";
        x17_reference::save("vendor-tags.txt",catalog.data(),catalog.size());
    }
    provider->ready=load_parameters(provider->configuration);
    auto get_adapter=original_provider_library ? reinterpret_cast<std::shared_ptr<void> (*)()>(dlsym(original_provider_library,"_Z26getAdapterProviderInstancev")) : nullptr;
    if (get_adapter) adapter_provider=get_adapter();
    if (adapter_provider) {
        camera_module=*reinterpret_cast<void **>(static_cast<uint8_t *>(adapter_provider.get())+0x28);
        if (camera_module) {
            auto methods=*reinterpret_cast<void ***>(static_cast<uint8_t *>(camera_module)+0x20);
            if (methods) module_open=reinterpret_cast<ModuleOpen>(methods[0]);
            if (module_open && !access("/data/vendor/camera/x17-camera9/observe-reference",F_OK)) {
                x17_reference::original_open=module_open; x17_reference::metadata=&metadata;
                Dl_info identity{};
                if (dladdr(reinterpret_cast<void *>(module_open),&identity) && uintptr_t(methods)-uintptr_t(identity.dli_fbase)==0xc4c1f0)
                    methods[0]=reinterpret_cast<void *>(&x17_reference::open);
                else X17_LOG("reference module observation ABI guard failed");
            }
        }
    }
    android_dlextinfo namespace_extension{}; namespace_extension.flags=ANDROID_DLEXT_USE_NAMESPACE; namespace_extension.library_namespace=provider_namespace;
    void *backend=android_dlopen_ext("/odm/lib64/camx.device-impl.so",RTLD_NOW|RTLD_LOCAL|RTLD_NOLOAD,&namespace_extension);
    session_factory=backend ? reinterpret_cast<SessionFactory>(dlsym(backend,"_ZN7android8hardware6camera6device14implementation12CameraDevice13createSessionEP14camera3_devicePK15camera_metadataRKNSt3__110shared_ptrIN4aidl7android8hardware6camera6device21ICameraDeviceCallbackEEE")) : nullptr;
    provider->ready=provider->ready && module_open && session_factory;
    Dl_info module_location{}; dladdr(reinterpret_cast<void *>(module_open),&module_location);
    X17_LOG("Camera9 original adapter=%p module=%p open=%p library=%s session_factory=%p",adapter_provider.get(),camera_module,reinterpret_cast<void *>(module_open),module_location.dli_fname ? module_location.dli_fname : "none",reinterpret_cast<void *>(session_factory));
    std::memcpy(provider->table.data(),original-2,sizeof(provider->table));
    {
        std::lock_guard<std::mutex> guard(contexts_mutex); providers[object]=provider;
        if (!patch_methods(original,{{8,reinterpret_cast<uintptr_t>(&get_list)},{9,reinterpret_cast<uintptr_t>(&get_device)}})) { providers.erase(object); return false; }
    }
    X17_LOG("provider shim ready=%d vendor_tags=%zu radiance_per_code=%.9g calibration_accepted=false",int(provider->ready),provider->configuration.tags.size(),provider->configuration.linear.radiance_per_code);
    return true;
}
}
extern "C" __attribute__((visibility("default")))
std::shared_ptr<void> _ZN5micam22AidlCameraProviderIntf14CreateProviderERKNSt3__112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE(const std::string &name) {
    const char *factory="_ZN5micam22AidlCameraProviderIntf14CreateProviderERKNSt3__112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE";
    using CreateNamespace=android_namespace_t *(*)(const char *,const char *,const char *,uint64_t,const char *,android_namespace_t *);
    using GetNamespace=android_namespace_t *(*)(const char *);
    using Factory=std::shared_ptr<void> (*)(const std::string &);
    const Factory original=[factory]() -> Factory {
        auto log_loader_error=[](const char* stage) {
            const char* error=dlerror();
            X17_LOG("Camera9 delegate failed stage=%s detail=%s",stage,error ? error : "unavailable");
        };
        void* namespace_library=dlopen("libdl_android.so",RTLD_NOW|RTLD_LOCAL);
        if (!namespace_library) { log_loader_error("namespace_library"); return nullptr; }
        auto create_namespace=reinterpret_cast<CreateNamespace>(dlsym(namespace_library,"android_create_namespace"));
        if (!create_namespace) { log_loader_error("android_create_namespace"); dlclose(namespace_library); return nullptr; }
        auto get_namespace=reinterpret_cast<GetNamespace>(dlsym(namespace_library,"android_get_exported_namespace"));
        if (!get_namespace) { log_loader_error("android_get_exported_namespace"); dlclose(namespace_library); return nullptr; }
        provider_namespace=create_namespace("x17_camera9_original",nullptr,nullptr,3,payload_root,get_namespace("default"));
        if (!provider_namespace) log_loader_error("namespace_create");
        dlclose(namespace_library);
        if (!provider_namespace) return nullptr;

        constexpr const char* donor="/data/vendor/camera/x17-camera9/original-mivi-provider.so";
        int descriptor=open(donor,O_RDONLY|O_CLOEXEC);
        if (descriptor<0) {
            const int error=errno;
            X17_LOG("Camera9 delegate failed stage=donor_open path=%s errno=%d (%s)",donor,error,strerror(error));
            return nullptr;
        }
        android_dlextinfo extension{};
        extension.flags=ANDROID_DLEXT_USE_LIBRARY_FD|ANDROID_DLEXT_FORCE_LOAD|ANDROID_DLEXT_USE_NAMESPACE;
        extension.library_fd=descriptor;
        extension.library_namespace=provider_namespace;
        void* library=android_dlopen_ext("/odm/lib64/x17-original-mivi-provider.so",RTLD_NOW|RTLD_LOCAL,&extension);
        if (!library) log_loader_error("donor_load");
        close(descriptor);
        if (!library) return nullptr;
        auto resolved=reinterpret_cast<Factory>(dlsym(library,factory));
        if (!resolved || resolved==&_ZN5micam22AidlCameraProviderIntf14CreateProviderERKNSt3__112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE) {
            if (!resolved) log_loader_error("donor_factory_symbol");
            else X17_LOG("Camera9 delegate failed stage=donor_factory_symbol detail=self_resolution");
            dlclose(library);
            return nullptr;
        }
        original_provider_library=library;
        return resolved;
    }();
    if (!original) return {};
    std::shared_ptr<void> object;
    try { object=original(name); }
    catch (...) { X17_LOG("Camera9 delegate failed stage=donor_factory_call detail=exception"); return {}; }
    if (!object) { X17_LOG("Camera9 delegate failed stage=donor_factory_call detail=empty"); return {}; }
    try {
        std::shared_ptr<ProviderContext> provider;
        if (!initialize(object.get(),provider)) X17_LOG("Camera9 initialization failed; original provider retained");
    } catch (...) { X17_LOG("Camera9 initialization exception; original provider retained"); }
    return object;
}
