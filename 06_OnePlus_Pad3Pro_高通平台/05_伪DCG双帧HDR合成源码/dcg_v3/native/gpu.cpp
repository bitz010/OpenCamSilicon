#include "gpu.h"
#include "gpu_spv.h"
#include <cstring>
#include <ctime>
#include <limits>
#include <mutex>
#include <stdexcept>
#include <vector>
#include <vulkan/vulkan.h>
namespace dcg {
namespace {
void check(VkResult r, const char *what) {
  if (r != VK_SUCCESS)
    throw std::runtime_error(std::string(what) + " (VkResult " +
                             std::to_string(r) + ")");
}
double now() {
  timespec t{};
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec * 1000.0 + t.tv_nsec / 1e6;
}
struct Engine {
  bool poisoned=false;
  VkInstance instance{};
  VkPhysicalDevice physical{};
  VkDevice device{};
  VkQueue queue{};
  uint32_t family{};
  VkDescriptorSetLayout setLayout{};
  VkPipelineLayout layout{};
  VkPipeline pipeline{};
  VkDescriptorPool descriptors{};
  VkDescriptorSet set{};
  VkCommandPool commands{};
  VkCommandBuffer command{};
  VkFence fence{};
  VkBuffer buffers[3]{};
  VkDeviceMemory memory[3]{};
  void *mapped[3]{};
  uint32_t width{}, height{};
  VkPhysicalDeviceProperties props{};
  ~Engine() { reset(); }
  void dropBuffers() {
    if (!device)
      return;
    for (int i = 0; i < 3; i++) {
      if (mapped[i])
        vkUnmapMemory(device, memory[i]);
      if (buffers[i])
        vkDestroyBuffer(device, buffers[i], nullptr);
      if (memory[i])
        vkFreeMemory(device, memory[i], nullptr);
      mapped[i] = nullptr;
      buffers[i] = VK_NULL_HANDLE;
      memory[i] = VK_NULL_HANDLE;
    }
    width = height = 0;
  }
  void reset() {
    // A timed-out submission may still access these private allocations.
    // Quarantine them until process teardown; never free/reuse pending work.
    if(poisoned)return;
    if (device) {
      vkDeviceWaitIdle(device);
      dropBuffers();
      if (fence)
        vkDestroyFence(device, fence, nullptr);
      if (commands)
        vkDestroyCommandPool(device, commands, nullptr);
      if (descriptors)
        vkDestroyDescriptorPool(device, descriptors, nullptr);
      if (pipeline)
        vkDestroyPipeline(device, pipeline, nullptr);
      if (layout)
        vkDestroyPipelineLayout(device, layout, nullptr);
      if (setLayout)
        vkDestroyDescriptorSetLayout(device, setLayout, nullptr);
      vkDestroyDevice(device, nullptr);
    }
    if (instance)
      vkDestroyInstance(instance, nullptr);
    device = VK_NULL_HANDLE;
    instance = VK_NULL_HANDLE;
    fence = VK_NULL_HANDLE;
    commands = VK_NULL_HANDLE;
    descriptors = VK_NULL_HANDLE;
    pipeline = VK_NULL_HANDLE;
    layout = VK_NULL_HANDLE;
    setLayout = VK_NULL_HANDLE;
  }
  void init() {
    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
    app.pApplicationName = "DCG HAL RAW fusion";
    app.apiVersion = VK_API_VERSION_1_0;
    VkInstanceCreateInfo ic{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    ic.pApplicationInfo = &app;
    check(vkCreateInstance(&ic, nullptr, &instance), "vkCreateInstance");
    uint32_t n = 0;
    check(vkEnumeratePhysicalDevices(instance, &n, nullptr),
          "enumerate devices");
    if (!n)
      throw std::runtime_error("No Vulkan devices");
    std::vector<VkPhysicalDevice> devices(n);
    check(vkEnumeratePhysicalDevices(instance, &n, devices.data()),
          "enumerate devices");
    int best = -1;
    for (auto d : devices) {
      VkPhysicalDeviceProperties pr{};
      vkGetPhysicalDeviceProperties(d, &pr);
      uint32_t m = 0;
      vkGetPhysicalDeviceQueueFamilyProperties(d, &m, nullptr);
      std::vector<VkQueueFamilyProperties> families(m);
      vkGetPhysicalDeviceQueueFamilyProperties(d, &m, families.data());
      for (uint32_t j = 0; j < m; j++)
        if (families[j].queueCount &&
            (families[j].queueFlags & VK_QUEUE_COMPUTE_BIT)) {
          int score = pr.deviceType == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU ? 3
                      : pr.deviceType == VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU
                          ? 2
                          : 1;
          if (score > best) {
            best = score;
            physical = d;
            family = j;
            props = pr;
          }
          break;
        }
    }
    if (best < 0)
      throw std::runtime_error("No Vulkan compute queue");
    if (props.limits.maxComputeWorkGroupInvocations < 256 ||
        props.limits.maxComputeWorkGroupSize[0] < 256)
      throw std::runtime_error("Vulkan compute workgroup limit below 256");
    float priority = 1;
    VkDeviceQueueCreateInfo qi{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
    qi.queueFamilyIndex = family;
    qi.queueCount = 1;
    qi.pQueuePriorities = &priority;
    VkDeviceCreateInfo di{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
    di.queueCreateInfoCount = 1;
    di.pQueueCreateInfos = &qi;
    check(vkCreateDevice(physical, &di, nullptr, &device), "vkCreateDevice");
    vkGetDeviceQueue(device, family, 0, &queue);
    VkDescriptorSetLayoutBinding bindings[3]{};
    for (int i = 0; i < 3; i++) {
      bindings[i].binding = i;
      bindings[i].descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
      bindings[i].descriptorCount = 1;
      bindings[i].stageFlags = VK_SHADER_STAGE_COMPUTE_BIT;
    }
    VkDescriptorSetLayoutCreateInfo si{
        VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    si.bindingCount = 3;
    si.pBindings = bindings;
    check(vkCreateDescriptorSetLayout(device, &si, nullptr, &setLayout),
          "descriptor layout");
    VkPushConstantRange range{VK_SHADER_STAGE_COMPUTE_BIT, 0, 64};
    VkPipelineLayoutCreateInfo li{
        VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    li.setLayoutCount = 1;
    li.pSetLayouts = &setLayout;
    li.pushConstantRangeCount = 1;
    li.pPushConstantRanges = &range;
    check(vkCreatePipelineLayout(device, &li, nullptr, &layout),
          "pipeline layout");
    VkShaderModule shader{};
    VkShaderModuleCreateInfo sh{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
    sh.codeSize = sizeof(dcg_shader);
    sh.pCode = dcg_shader;
    check(vkCreateShaderModule(device, &sh, nullptr, &shader), "shader module");
    VkComputePipelineCreateInfo pi{
        VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
    pi.stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    pi.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT;
    pi.stage.module = shader;
    pi.stage.pName = "main";
    pi.layout = layout;
    auto r = vkCreateComputePipelines(device, VK_NULL_HANDLE, 1, &pi, nullptr,
                                      &pipeline);
    vkDestroyShaderModule(device, shader, nullptr);
    check(r, "compute pipeline");
    VkDescriptorPoolSize size{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 3};
    VkDescriptorPoolCreateInfo dp{
        VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    dp.maxSets = 1;
    dp.poolSizeCount = 1;
    dp.pPoolSizes = &size;
    check(vkCreateDescriptorPool(device, &dp, nullptr, &descriptors),
          "descriptor pool");
    VkDescriptorSetAllocateInfo da{
        VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
    da.descriptorPool = descriptors;
    da.descriptorSetCount = 1;
    da.pSetLayouts = &setLayout;
    check(vkAllocateDescriptorSets(device, &da, &set), "descriptor set");
    VkCommandPoolCreateInfo cp{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
    cp.queueFamilyIndex = family;
    cp.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
    check(vkCreateCommandPool(device, &cp, nullptr, &commands), "command pool");
    VkCommandBufferAllocateInfo ca{
        VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
    ca.commandPool = commands;
    ca.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
    ca.commandBufferCount = 1;
    check(vkAllocateCommandBuffers(device, &ca, &command), "command buffer");
    VkFenceCreateInfo fi{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    check(vkCreateFence(device, &fi, nullptr, &fence), "fence");
  }
  void resize(uint32_t w, uint32_t h) {
    if (width == w && height == h)
      return;
    dropBuffers();
    VkDeviceSize bytes = VkDeviceSize(w) * h * 4;
    if (bytes > props.limits.maxStorageBufferRange ||
        ((uint64_t(w) * h + 255) / 256) >
            props.limits.maxComputeWorkGroupCount[0])
      throw std::runtime_error(
          "RAW resolution exceeds Vulkan storage/dispatch limits");
    VkPhysicalDeviceMemoryProperties mp{};
    vkGetPhysicalDeviceMemoryProperties(physical, &mp);
    for (int i = 0; i < 3; i++) {
      VkBufferCreateInfo bi{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
      bi.size = bytes;
      bi.usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
      bi.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
      check(vkCreateBuffer(device, &bi, nullptr, &buffers[i]),
            "create RAW buffer");
      VkMemoryRequirements req{};
      vkGetBufferMemoryRequirements(device, buffers[i], &req);
      uint32_t type = UINT32_MAX;
      for (uint32_t j = 0; j < mp.memoryTypeCount; j++)
        if ((req.memoryTypeBits & (1u << j)) &&
            ((mp.memoryTypes[j].propertyFlags &
              (VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT |
               VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) ==
             (VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT |
              VK_MEMORY_PROPERTY_HOST_COHERENT_BIT))) {
          type = j;
          break;
        }
      if (type == UINT32_MAX)
        throw std::runtime_error("No host-visible coherent Vulkan memory");
      VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
      ai.allocationSize = req.size;
      ai.memoryTypeIndex = type;
      check(vkAllocateMemory(device, &ai, nullptr, &memory[i]),
            "allocate RAW memory");
      check(vkBindBufferMemory(device, buffers[i], memory[i], 0),
            "bind RAW memory");
      check(vkMapMemory(device, memory[i], 0, bytes, 0, &mapped[i]),
            "map RAW memory");
      VkDescriptorBufferInfo db{buffers[i], 0, bytes};
      VkWriteDescriptorSet write{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET};
      write.dstSet = set;
      write.dstBinding = i;
      write.descriptorCount = 1;
      write.descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
      write.pBufferInfo = &db;
      vkUpdateDescriptorSets(device, 1, &write, 0, nullptr);
    }
    width = w;
    height = h;
  }
};
Engine engine;
std::mutex lock;
} // namespace
bool fuseGpu(const uint16_t *low, const uint16_t *high, uint16_t *out,
             uint32_t width, uint32_t height, float black[4], float white,
             Exposure a, Exposure b, double *ms, std::string *error,
             const float *highBlack, float highWhite) {
  if(!highBlack){highBlack=black;highWhite=white;}
  std::lock_guard<std::mutex> guard(lock);
  if (ms)
    *ms = 0;
  if (error)
    error->clear();
  try {
    if(engine.poisoned)throw std::runtime_error("GPU quarantined after timeout; camera provider restart required");
    double multiplier = exposureMultiplier(a, b);
    uint64_t count = uint64_t(width) * height;
    if (!low || !high || !out || !black || !width || !height ||
        count > UINT32_MAX || !std::isfinite(multiplier) || multiplier <= 0 ||
        multiplier > std::numeric_limits<float>::max() ||
        float(multiplier) <= 0 || !std::isfinite(white) || white > 65535 || !std::isfinite(highWhite) || highWhite > 65535)
      throw std::runtime_error(
          "Invalid RAW buffers, dimensions, exposure or white level");
    for (int i = 0; i < 4; i++)
      if (!std::isfinite(black[i]) || black[i] < 0 || black[i] >= white || !std::isfinite(highBlack[i]) || highBlack[i]<0 || highBlack[i]>=highWhite)
        throw std::runtime_error("Invalid per-CFA black/white levels");
    if (!engine.device)
      engine.init();
    engine.resize(width, height);
    double start = now();
    auto l = static_cast<uint32_t *>(engine.mapped[0]),
         h = static_cast<uint32_t *>(engine.mapped[1]);
    for (uint32_t i = 0; i < count; i++) {
      l[i] = low[i];
      h[i] = high[i];
    }
    check(vkResetCommandBuffer(engine.command, 0), "reset command buffer");
    VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    begin.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    check(vkBeginCommandBuffer(engine.command, &begin), "begin command buffer");
    VkMemoryBarrier barrier{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
    barrier.srcAccessMask = VK_ACCESS_HOST_WRITE_BIT;
    barrier.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
    vkCmdPipelineBarrier(engine.command, VK_PIPELINE_STAGE_HOST_BIT,
                         VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 1, &barrier,
                         0, nullptr, 0, nullptr);
    struct Params {
      uint32_t width, count;
      float multiplier, white, black[4], highBlack[4], highWhite, padding[3];
    } p{width,
        uint32_t(count),
        float(multiplier),
        white,
        {black[0], black[1], black[2], black[3]},
        {highBlack[0],highBlack[1],highBlack[2],highBlack[3]},highWhite,{0,0,0}};
    static_assert(sizeof(Params) == 64, "shader push constant ABI");
    vkCmdBindPipeline(engine.command, VK_PIPELINE_BIND_POINT_COMPUTE,
                      engine.pipeline);
    vkCmdBindDescriptorSets(engine.command, VK_PIPELINE_BIND_POINT_COMPUTE,
                            engine.layout, 0, 1, &engine.set, 0, nullptr);
    vkCmdPushConstants(engine.command, engine.layout,
                       VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(p), &p);
    vkCmdDispatch(engine.command, uint32_t((count + 255) / 256), 1, 1);
    barrier.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT;
    barrier.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
    vkCmdPipelineBarrier(engine.command, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                         VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &barrier, 0, nullptr,
                         0, nullptr);
    check(vkEndCommandBuffer(engine.command), "end command buffer");
    check(vkResetFences(engine.device, 1, &engine.fence), "reset fence");
    VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
    submit.commandBufferCount = 1;
    submit.pCommandBuffers = &engine.command;
    VkResult submitted=vkQueueSubmit(engine.queue,1,&submit,engine.fence);
    if(submitted!=VK_SUCCESS){engine.poisoned=true;check(submitted,"submit RAW fusion; GPU quarantined");}
    VkResult waited=vkWaitForFences(engine.device,1,&engine.fence,VK_TRUE,3000000000ULL);
    if(waited!=VK_SUCCESS){engine.poisoned=true;check(waited,"wait RAW fusion; GPU quarantined");}
    auto result = static_cast<const uint32_t *>(engine.mapped[2]);
    for (uint32_t i = 0; i < count; i++)
      out[i] = uint16_t(result[i]);
    if (ms)
      *ms = now() - start;
    return true;
  } catch (const std::exception &e) {
    if (error)
      *error = e.what();
    engine.reset();
    return false;
  }
}
} // namespace dcg
