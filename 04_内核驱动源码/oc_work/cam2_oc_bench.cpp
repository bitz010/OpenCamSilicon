#include <dlfcn.h>
#include <camera/NdkCameraManager.h>
#include <media/NdkImageReader.h>

#include <algorithm>
#include <array>
#include <charconv>
#include <chrono>
#include <cinttypes>
#include <cmath>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <limits>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include <string_view>
#include <thread>
#include <unordered_map>
#include <vector>

namespace {

using Clock = std::chrono::steady_clock;
using namespace std::chrono_literals;
constexpr int kRaw = AIMAGE_FORMAT_RAW16;
constexpr int kYuv = AIMAGE_FORMAT_YUV_420_888;
constexpr int64_t kNsPerSecond = 1000000000;
static_assert(kRaw == 0x20 && kYuv == 0x23);

struct Size {
    int32_t w = 0;
    int32_t h = 0;
    bool operator==(Size other) const { return w == other.w && h == other.h; }
    int64_t area() const { return int64_t{w} * h; }
};

struct Options {
    std::string id;
    std::string dump;
    bool list = false;
    bool raw = true;
    bool yuv = false;
    bool manual = true;
    Size size;
    Size secondSize;
    std::array<int32_t, 2> fps{};
    int32_t frames = 120;
    int32_t warmup = 15;
    int32_t timeout = 12;
    int32_t iso = 100;
    int64_t exposureUs = 2000;
    std::optional<ACameraDevice_request_template> requestTemplate;
};

void usage(FILE* out) {
    std::fputs(
        "Usage: cam2_oc_bench --list\n"
        "       cam2_oc_bench --id ID [--fmt raw|yuv|raw+yuv] [--w W --h H]\n"
        "         [--yw YW --yh YH] [--fps MIN,MAX] [--frames N] [--warmup W]\n"
        "         [--ae auto|manual] [--exp-us US] [--iso ISO] [--dump RAW_PATH]\n"
        "         [--timeout-s SEC] [--template preview|record|still]\n"
        "Defaults: raw, 120 measured frames, 15 warmup frames, 12 s, manual, 2000 us, ISO 100.\n"
        "In manual mode --fps uses MAX to request a frame duration. --dump saves the last RAW.\n"
        "A watchdog exits with status 124 if camera work exceeds the timeout plus 5 s.\n",
        out);
}

template <typename T>
bool parseNumber(std::string_view value, T& out, T min = 1) {
    if (value.empty()) return false;
    const auto end = value.data() + value.size();
    const auto result = std::from_chars(value.data(), end, out);
    return result.ec == std::errc{} && result.ptr == end && out >= min;
}

bool parseOption(Options& o, std::string_view key, std::string_view value) {
    if (value.empty() || value.substr(0, 2) == "--") return false;
    if (key == "--id") { o.id = value; return true; }
    if (key == "--dump") { o.dump = value; return true; }
    if (key == "--w") return parseNumber(value, o.size.w);
    if (key == "--h") return parseNumber(value, o.size.h);
    if (key == "--yw") return parseNumber(value, o.secondSize.w);
    if (key == "--yh") return parseNumber(value, o.secondSize.h);
    if (key == "--frames") return parseNumber(value, o.frames);
    if (key == "--warmup") return parseNumber(value, o.warmup, 0);
    if (key == "--timeout-s") return parseNumber(value, o.timeout);
    if (key == "--iso") return parseNumber(value, o.iso);
    if (key == "--exp-us") {
        return parseNumber(value, o.exposureUs) &&
               o.exposureUs <= std::numeric_limits<int64_t>::max() / 1000;
    }
    if (key == "--fps") {
        const auto comma = value.find(',');
        return comma != value.npos && parseNumber(value.substr(0, comma), o.fps[0]) &&
               parseNumber(value.substr(comma + 1), o.fps[1]) && o.fps[0] <= o.fps[1];
    }
    if (key == "--fmt") {
        o.raw = value == "raw" || value == "raw+yuv";
        o.yuv = value == "yuv" || value == "raw+yuv";
        return o.raw || o.yuv;
    }
    if (key == "--ae") {
        o.manual = value == "manual";
        return o.manual || value == "auto";
    }
    if (key == "--template") {
        if (value == "preview") o.requestTemplate = TEMPLATE_PREVIEW;
        else if (value == "record") o.requestTemplate = TEMPLATE_RECORD;
        else if (value == "still") o.requestTemplate = TEMPLATE_STILL_CAPTURE;
        else return false;
        return true;
    }
    return false;
}

bool parseArgs(int argc, char** argv, Options& o) {
    if (argc == 2 && std::string_view(argv[1]) == "--list") {
        o.list = true;
        return true;
    }
    for (int i = 1; i < argc; i += 2) {
        if (i + 1 == argc || !parseOption(o, argv[i], argv[i + 1])) {
            std::fprintf(stderr, "Invalid or missing value for %s\n", argv[i]);
            return false;
        }
    }
    if (o.id.empty() || (o.size.w == 0) != (o.size.h == 0) ||
        (o.secondSize.w == 0) != (o.secondSize.h == 0) ||
        (o.secondSize.w && !(o.raw && o.yuv)) || (!o.dump.empty() && !o.raw)) {
        std::fputs("Supply --id, pair all dimensions, use --yw/--yh only in raw+yuv, "
                   "and use --dump only with RAW.\n", stderr);
        return false;
    }
    return true;
}

bool check(int status, const char* operation) {
    if (status == 0) return true;
    std::fprintf(stderr, "%s failed (%d)\n", operation, status);
    return false;
}

template <class T, auto Free>
using Handle = std::unique_ptr<T, decltype(Free)>;

using Metadata = Handle<ACameraMetadata, ACameraMetadata_free>;
using Image = Handle<AImage, AImage_delete>;

Metadata characteristics(ACameraManager* manager, const char* id) {
    ACameraMetadata* props = nullptr;
    if (!check(ACameraManager_getCameraCharacteristics(manager, id, &props),
               "ACameraManager_getCameraCharacteristics")) {
        std::fprintf(stderr, "Camera ID: %s\n", id);
    }
    return Metadata(props, ACameraMetadata_free);
}

ACameraMetadata_const_entry entry(const ACameraMetadata* props, uint32_t tag) {
    ACameraMetadata_const_entry result{};
    if (ACameraMetadata_getConstEntry(props, tag, &result) != ACAMERA_OK) return {};
    return result;
}

std::vector<Size> sizes(const ACameraMetadata* props, int format) {
    const auto e = entry(props, ACAMERA_SCALER_AVAILABLE_STREAM_CONFIGURATIONS);
    std::vector<Size> out;
    for (uint32_t i = 0; i + 3 < e.count; i += 4) {
        const auto* v = e.data.i32 + i;
        if (v[0] == format && v[3] == ACAMERA_SCALER_AVAILABLE_STREAM_CONFIGURATIONS_OUTPUT &&
            v[1] > 0 && v[2] > 0) {
            out.push_back({v[1], v[2]});
        }
    }
    return out;
}

bool byArea(Size a, Size b) {
    if (a.area() != b.area()) return a.area() < b.area();
    return a.w < b.w;
}

Size largest(const std::vector<Size>& supported) {
    return supported.empty() ? Size{} : *std::max_element(supported.begin(), supported.end(), byArea);
}

bool supports(const std::vector<Size>& supported, Size size) {
    return std::find(supported.begin(), supported.end(), size) != supported.end();
}

Size previewSize(const std::vector<Size>& supported) {
    for (const Size preferred : {Size{1280, 960}, Size{1280, 720}}) {
        if (supports(supported, preferred)) return preferred;
    }
    Size best;
    for (const auto size : supported) {
        if (size.w <= 1280 && size.h <= 960 && byArea(best, size)) best = size;
    }
    if (best.w || supported.empty()) return best;
    return *std::min_element(supported.begin(), supported.end(), byArea);
}

std::optional<int64_t> minDuration(const ACameraMetadata* props, int format, Size size) {
    const auto e = entry(props, ACAMERA_SCALER_AVAILABLE_MIN_FRAME_DURATIONS);
    for (uint32_t i = 0; i + 3 < e.count; i += 4) {
        const auto* v = e.data.i64 + i;
        if (v[0] == format && v[1] == size.w && v[2] == size.h) return v[3];
    }
    return std::nullopt;
}

template <typename T>
std::string field(std::optional<T> value) {
    return value ? std::to_string(*value) : "NA";
}

const char* facingName(const ACameraMetadata* props) {
    const auto e = entry(props, ACAMERA_LENS_FACING);
    if (!e.count) return "UNKNOWN";
    switch (e.data.u8[0]) {
        case ACAMERA_LENS_FACING_FRONT: return "FRONT";
        case ACAMERA_LENS_FACING_BACK: return "BACK";
        case ACAMERA_LENS_FACING_EXTERNAL: return "EXTERNAL";
        default: return "UNKNOWN";
    }
}

int listCameras(ACameraManager* manager) {
    ACameraIdList* ids = nullptr;
    if (!check(ACameraManager_getCameraIdList(manager, &ids), "ACameraManager_getCameraIdList")) {
        return 1;
    }
    Handle<ACameraIdList, ACameraManager_deleteCameraIdList> list(ids,
                                                                  ACameraManager_deleteCameraIdList);
    int status = 0;
    for (int i = 0; i < ids->numCameras; ++i) {
        const char* id = ids->cameraIds[i];
        const auto props = characteristics(manager, id);
        if (!props) {
            std::printf("id=%s facing=UNKNOWN activeArray=0x0 maxRaw16=0x0 maxYuv=0x0 "
                        "fpsRanges=[] minFrameDurationRawNs=NA\n", id);
            status = 1;
            continue;
        }
        const auto active = entry(props.get(), ACAMERA_SENSOR_INFO_ACTIVE_ARRAY_SIZE);
        const Size array = active.count >= 4 ? Size{active.data.i32[2], active.data.i32[3]} : Size{};
        const Size raw = largest(sizes(props.get(), kRaw));
        const Size yuv = largest(sizes(props.get(), kYuv));
        const auto ranges = entry(props.get(), ACAMERA_CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES);
        std::printf("id=%s facing=%s activeArray=%dx%d maxRaw16=%dx%d maxYuv=%dx%d fpsRanges=[",
                    id, facingName(props.get()), array.w, array.h, raw.w, raw.h, yuv.w, yuv.h);
        for (uint32_t j = 0; j + 1 < ranges.count; j += 2) {
            std::printf("%s[%d,%d]", j ? "," : "", ranges.data.i32[j], ranges.data.i32[j + 1]);
        }
        std::printf("] minFrameDurationRawNs=%s\n",
                    field(minDuration(props.get(), kRaw, raw)).c_str());
    }
    return status;
}

struct Plane {
    uint8_t* data = nullptr;
    int length = 0;
    int32_t row = 0;
    int32_t pixel = 0;
};

constexpr bool planeFits(Size size, int bytes, int32_t row, int32_t pixel, int length) {
    if (size.w <= 0 || size.h <= 0 || pixel < bytes || row <= 0 || length <= 0) return false;
    const auto rowBytes = int64_t{size.w - 1} * pixel + bytes;
    return rowBytes <= row && int64_t{size.h - 1} * row + rowBytes <= length;
}

// The Android plane length can exclude padding after the last row or last chroma sample.
static_assert(planeFits({4, 2}, 2, 12, 2, 20));
static_assert(!planeFits({4, 2}, 2, 12, 2, 19));
static_assert(planeFits({4, 2}, 1, 10, 2, 17));
static_assert(!planeFits({4, 2}, 1, 6, 2, 17));

bool readPlane(const AImage* image, int index, Size size, int bytes, Plane& p) {
    return AImage_getPlaneRowStride(image, index, &p.row) == AMEDIA_OK &&
           AImage_getPlanePixelStride(image, index, &p.pixel) == AMEDIA_OK &&
           AImage_getPlaneData(image, index, &p.data, &p.length) == AMEDIA_OK && p.data &&
           planeFits(size, bytes, p.row, p.pixel, p.length);
}

struct Integrity {
    Size size;
    int32_t row = 0;
    int32_t pixel = 0;
    unsigned samples = 0;
    double nonzero = 0;
    unsigned min = 0;
    unsigned max = 0;
    double mean = 0;
    double stddev = 0;
    double edgeH = 0;
    double edgeV = 0;
    std::array<double, 4> bayer{};
    const char* status = "LAYOUT_ERROR";

    bool ok() const { return std::string_view(status) == "OK"; }
};

struct Moments {
    unsigned count = 0;
    uint64_t sum = 0;
    uint64_t squares = 0;

    void add(unsigned value) {
        ++count;
        sum += value;
        squares += uint64_t{value} * value;
    }
    double mean() const { return count ? double(sum) / count : 0.; }
    double variance() const {
        const double m = mean();
        return count ? std::max(0., double(squares) / count - m * m) : 0.;
    }
};

template <bool Raw>
void samplePixels(const Plane& p, Integrity& stats) {
    constexpr int cell = Raw ? 2 : 1;
    const int cols = stats.size.w / cell;
    const int rows = stats.size.h / cell;
    const int gridX = std::min(64, cols);
    const int gridY = std::min(64, rows);
    const auto pixel = [&](int x, int y) -> unsigned {
        const auto* ptr = p.data + size_t{static_cast<unsigned>(y)} * p.row +
                          size_t{static_cast<unsigned>(x)} * p.pixel;
        if constexpr (Raw) return unsigned(ptr[0]) | (unsigned(ptr[1]) << 8);
        return ptr[0];
    };
    Moments all;
    std::array<Moments, cell * cell> channels{};
    unsigned nonzero = 0;
    unsigned hCount = 0;
    unsigned vCount = 0;
    uint64_t hSquares = 0;
    uint64_t vSquares = 0;
    stats.min = 65535;
    for (int iy = 0; iy < gridY; ++iy) {
        const int y = static_cast<int>((2 * iy + 1) * int64_t{rows} / (2 * gridY)) * cell;
        for (int ix = 0; ix < gridX; ++ix) {
            const int x = static_cast<int>((2 * ix + 1) * int64_t{cols} / (2 * gridX)) * cell;
            for (int dy = 0; dy < cell; ++dy) {
                for (int dx = 0; dx < cell; ++dx) {
                    const int col = x + dx;
                    const int row = y + dy;
                    const unsigned value = pixel(col, row);
                    all.add(value);
                    channels[dy * cell + dx].add(value);
                    nonzero += value != 0;
                    stats.min = std::min(stats.min, value);
                    stats.max = std::max(stats.max, value);
                    // Compare like CFA sites, so a flat Bayer pattern cannot look like an edge.
                    if (stats.size.w - col > cell) {
                        const int64_t diff = int64_t{value} - pixel(col + cell, row);
                        hSquares += diff * diff;
                        ++hCount;
                    }
                    if (stats.size.h - row > cell) {
                        const int64_t diff = int64_t{value} - pixel(col, row + cell);
                        vSquares += diff * diff;
                        ++vCount;
                    }
                }
            }
        }
    }
    if (!all.count) return;
    stats.samples = all.count;
    stats.nonzero = double(nonzero) / all.count;
    stats.mean = all.mean();
    stats.stddev = std::sqrt(all.variance());
    stats.edgeH = hCount ? double(hSquares) / hCount : 0.;
    stats.edgeV = vCount ? double(vSquares) / vCount : 0.;
    double withinChannel = 0.;
    for (size_t i = 0; i < channels.size(); ++i) {
        if constexpr (Raw) stats.bayer[i] = channels[i].mean();
        withinChannel += channels[i].variance() / channels.size();
    }
    const double edgeEnergy = hCount + vCount ? double(hSquares + vSquares) / (hCount + vCount) : 0.;
    if (stats.nonzero < 0.01 || withinChannel == 0. || edgeEnergy == 0.) {
        stats.status = "BLANK_OR_FLAT";
    } else if (edgeEnergy >= 1.9 * withinChannel) {
        // Uncorrelated noise has adjacent squared differences near twice its variance.
        stats.status = "NOISE_OR_PATTERN";
    } else {
        stats.status = "OK";
    }
}

Integrity inspectImage(const AImage* image, Size expected, int format) {
    Integrity stats;
    int32_t actualFormat = 0;
    int32_t planes = 0;
    const bool raw = format == kRaw;
    if (AImage_getWidth(image, &stats.size.w) != AMEDIA_OK ||
        AImage_getHeight(image, &stats.size.h) != AMEDIA_OK || !(stats.size == expected) ||
        AImage_getFormat(image, &actualFormat) != AMEDIA_OK || actualFormat != format ||
        AImage_getNumberOfPlanes(image, &planes) != AMEDIA_OK || planes != (raw ? 1 : 3)) {
        return stats;
    }
    Plane p;
    if (!readPlane(image, 0, stats.size, raw ? 2 : 1, p)) return stats;
    stats.row = p.row;
    stats.pixel = p.pixel;
    if (raw) {
        if (p.pixel == 2) samplePixels<true>(p, stats);
    } else {
        if (p.pixel != 1) return stats;
        const Size chroma{expected.w / 2 + expected.w % 2, expected.h / 2 + expected.h % 2};
        Plane u, v;
        if (readPlane(image, 1, chroma, 1, u) && readPlane(image, 2, chroma, 1, v) &&
            u.row == v.row && u.pixel == v.pixel) {
            samplePixels<false>(p, stats);
        }
    }
    return stats;
}

bool dumpRaw(const AImage* image, Size size, const char* path) {
    Plane p;
    if (!readPlane(image, 0, size, 2, p) || p.pixel != 2) return false;
    auto* file = std::fopen(path, "wb");
    if (!file) {
        std::perror(path);
        return false;
    }
    const size_t bytes = static_cast<size_t>(size.w) * 2;
    bool ok = true;
    for (int y = 0; y < size.h; ++y) {
        const auto* row = p.data + static_cast<size_t>(y) * p.row;
        if (std::fwrite(row, 1, bytes, file) != bytes) {
            ok = false;
            break;
        }
    }
    if (std::fclose(file) != 0) ok = false;
    if (!ok) {
        std::fprintf(stderr, "Failed to write RAW dump: %s\n", path);
    } else {
        std::printf("DUMP_BYTES=%" PRId64 "\n", size.area() * 2);
    }
    return ok;
}

struct Result {
    std::optional<int64_t> durationNs;
    std::optional<int64_t> exposureNs;
    std::optional<int32_t> iso;
    std::optional<int> afState;
};

struct CaptureEvents {
    std::mutex mutex;
    std::condition_variable changed;
    uint64_t generation = 0;
    int deviceError = 0;
    bool sessionClosed = false;
    bool sequenceEnded = false;
    unsigned captureFailures = 0;
    unsigned lostBuffers = 0;
    unsigned resultsWithoutTimestamp = 0;
    std::unordered_map<int64_t, Result> results;

    void signal() {
        ++generation;
        changed.notify_one();
    }
};

void imageAvailable(void* context, AImageReader*) {
    auto& e = *static_cast<CaptureEvents*>(context);
    const std::lock_guard<std::mutex> lock(e.mutex);
    e.signal();
}

void deviceError(void* context, ACameraDevice*, int error) {
    auto& e = *static_cast<CaptureEvents*>(context);
    const std::lock_guard<std::mutex> lock(e.mutex);
    e.deviceError = error;
    e.signal();
}

void deviceDisconnected(void* context, ACameraDevice* device) {
    deviceError(context, device, ACAMERA_ERROR_CAMERA_DISCONNECTED);
}

void sessionClosed(void* context, ACameraCaptureSession*) {
    auto& e = *static_cast<CaptureEvents*>(context);
    const std::lock_guard<std::mutex> lock(e.mutex);
    e.sessionClosed = true;
    e.signal();
}

void sequenceAborted(void* context, ACameraCaptureSession*, int) {
    auto& e = *static_cast<CaptureEvents*>(context);
    const std::lock_guard<std::mutex> lock(e.mutex);
    e.sequenceEnded = true;
    e.signal();
}

void sequenceCompleted(void* context, ACameraCaptureSession* session, int id, int64_t) {
    sequenceAborted(context, session, id);
}

void captureFailed(void* context, ACameraCaptureSession*, ACaptureRequest*, ACameraCaptureFailure*) {
    auto& e = *static_cast<CaptureEvents*>(context);
    const std::lock_guard<std::mutex> lock(e.mutex);
    ++e.captureFailures;
    e.signal();
}

void bufferLost(void* context, ACameraCaptureSession*, ACaptureRequest*, ANativeWindow*, int64_t) {
    auto& e = *static_cast<CaptureEvents*>(context);
    const std::lock_guard<std::mutex> lock(e.mutex);
    ++e.lostBuffers;
    e.signal();
}

void captureCompleted(void* context, ACameraCaptureSession*, ACaptureRequest*,
                      const ACameraMetadata* metadata) {
    const auto ts = entry(metadata, ACAMERA_SENSOR_TIMESTAMP);
    const auto dur = entry(metadata, ACAMERA_SENSOR_FRAME_DURATION);
    const auto exp = entry(metadata, ACAMERA_SENSOR_EXPOSURE_TIME);
    const auto iso = entry(metadata, ACAMERA_SENSOR_SENSITIVITY);
    const auto af = entry(metadata, ACAMERA_CONTROL_AF_STATE);
    Result result;
    if (dur.count) result.durationNs = dur.data.i64[0];
    if (exp.count) result.exposureNs = exp.data.i64[0];
    if (iso.count) result.iso = iso.data.i32[0];
    if (af.count) result.afState = af.data.u8[0];
    auto& e = *static_cast<CaptureEvents*>(context);
    const std::lock_guard<std::mutex> lock(e.mutex);
    if (ts.count) e.results.insert_or_assign(ts.data.i64[0], result);
    else ++e.resultsWithoutTimestamp;
    e.signal();
}

// Binder calls and image acquire fences can outlive a stalled HAL's capture deadline.
class Watchdog {
public:
    explicit Watchdog(Clock::time_point limit) : worker_([this, limit] {
        std::unique_lock<std::mutex> lock(mutex_);
        if (!done_.wait_until(lock, limit, [this] { return finished_; })) std::_Exit(124);
    }) {}

    ~Watchdog() {
        {
            const std::lock_guard<std::mutex> lock(mutex_);
            finished_ = true;
        }
        done_.notify_one();
        worker_.join();
    }

private:
    std::mutex mutex_;
    std::condition_variable done_;
    bool finished_ = false;
    std::thread worker_;
};

struct Stream {
    Size size;
    int format = 0;
    Handle<AImageReader, AImageReader_delete> reader{nullptr, AImageReader_delete};
    Handle<ACaptureSessionOutput, ACaptureSessionOutput_free> output{nullptr,
                                                                    ACaptureSessionOutput_free};
    Handle<ACameraOutputTarget, ACameraOutputTarget_free> target{nullptr, ACameraOutputTarget_free};

    bool open(ACaptureSessionOutputContainer* outputs, ACaptureRequest* request, CaptureEvents& e) {
        AImageReader* r = nullptr;
        if (!check(AImageReader_new(size.w, size.h, format, 12, &r), "AImageReader_new")) return false;
        reader.reset(r);
        AImageReader_ImageListener listener{&e, imageAvailable};
        ANativeWindow* window = nullptr;
        ACaptureSessionOutput* out = nullptr;
        ACameraOutputTarget* dest = nullptr;
        if (!check(AImageReader_setImageListener(r, &listener), "AImageReader_setImageListener") ||
            !check(AImageReader_getWindow(r, &window), "AImageReader_getWindow") ||
            !check(ACaptureSessionOutput_create(window, &out), "ACaptureSessionOutput_create")) {
            return false;
        }
        output.reset(out);
        if (!check(ACaptureSessionOutputContainer_add(outputs, out),
                   "ACaptureSessionOutputContainer_add") ||
            !check(ACameraOutputTarget_create(window, &dest), "ACameraOutputTarget_create")) {
            return false;
        }
        target.reset(dest);
        return check(ACaptureRequest_addTarget(request, dest), "ACaptureRequest_addTarget");
    }
};

struct Camera {
    explicit Camera(CaptureEvents& events) : events(events) {}
    CaptureEvents& events;
    Stream primary;
    Stream secondary;
    Handle<ACaptureSessionOutputContainer, ACaptureSessionOutputContainer_free>
        outputs{nullptr, ACaptureSessionOutputContainer_free};
    Handle<ACaptureRequest, ACaptureRequest_free> request{nullptr, ACaptureRequest_free};
    ACameraDevice* device = nullptr;
    ACameraCaptureSession* session = nullptr;
    bool repeating = false;

    bool closed() {
        const std::lock_guard<std::mutex> lock(events.mutex);
        return events.sessionClosed;
    }

    void stop() {
        if (repeating && !closed()) {
            check(ACameraCaptureSession_stopRepeating(session), "ACameraCaptureSession_stopRepeating");
        }
        repeating = false;
    }

    void close() {
        stop();
        if (session && !closed()) ACameraCaptureSession_close(session);
        session = nullptr;
        if (device) {
            check(ACameraDevice_close(device), "ACameraDevice_close");
            device = nullptr;
        }
    }

    ~Camera() { close(); }

    bool open(ACameraManager* manager, const Options& o, const ACameraMetadata* props) {
        ACameraDevice_StateCallbacks deviceCallbacks{&events, deviceDisconnected, deviceError};
        if (!check(ACameraManager_openCamera(manager, o.id.c_str(), &deviceCallbacks, &device),
                   "ACameraManager_openCamera")) return false;
        ACaptureSessionOutputContainer* container = nullptr;
        if (!check(ACaptureSessionOutputContainer_create(&container),
                   "ACaptureSessionOutputContainer_create")) return false;
        outputs.reset(container);
        ACaptureRequest* req = nullptr;
        const auto mode = o.requestTemplate.value_or(o.raw ? TEMPLATE_PREVIEW : TEMPLATE_RECORD);
        if (!check(ACameraDevice_createCaptureRequest(device, mode, &req),
                   "ACameraDevice_createCaptureRequest")) return false;
        request.reset(req);
        if (!primary.open(container, req, events) ||
            (secondary.format && !secondary.open(container, req, events))) return false;

        const uint8_t aeMode = o.manual ? ACAMERA_CONTROL_AE_MODE_OFF : ACAMERA_CONTROL_AE_MODE_ON;
        if (!check(ACaptureRequest_setEntry_u8(req, ACAMERA_CONTROL_AE_MODE, 1, &aeMode),
                   "set AE mode")) return false;
        if (o.manual) {
            const int64_t exposure = o.exposureUs * 1000;
            // A short request lets the HAL apply the current stream floor without imposing the
            // template's default frame duration or a potentially stale advertised floor.
            const int64_t period = o.fps[1] ? (kNsPerSecond + o.fps[1] - 1) / o.fps[1] : 0;
            const int64_t duration = std::max(exposure, period);
            if (!check(ACaptureRequest_setEntry_i64(req, ACAMERA_SENSOR_EXPOSURE_TIME, 1, &exposure),
                       "set exposure time") ||
                !check(ACaptureRequest_setEntry_i32(req, ACAMERA_SENSOR_SENSITIVITY, 1, &o.iso),
                       "set ISO") ||
                !check(ACaptureRequest_setEntry_i64(req, ACAMERA_SENSOR_FRAME_DURATION, 1, &duration),
                       "set frame duration")) return false;
            std::printf("REQUEST_FRAME_DUR_NS=%" PRId64 "\n", duration);
        }
        if (o.fps[1] &&
            !check(ACaptureRequest_setEntry_i32(req, ACAMERA_CONTROL_AE_TARGET_FPS_RANGE, 2,
                                               o.fps.data()), "set FPS range")) return false;

        ACameraCaptureSession_stateCallbacks sessionCallbacks{&events, sessionClosed, nullptr, nullptr};
        const auto sessionKeys = entry(props, ACAMERA_REQUEST_AVAILABLE_SESSION_KEYS);
        bool fpsIsSessionKey = false;
        for (uint32_t i = 0; i < sessionKeys.count; ++i) {
            if (sessionKeys.data.i32[i] == ACAMERA_CONTROL_AE_TARGET_FPS_RANGE) fpsIsSessionKey = true;
        }
        return check(ACameraDevice_createCaptureSessionWithSessionParameters(
                         device, container, o.fps[1] && fpsIsSessionKey ? req : nullptr,
                         &sessionCallbacks, &session), "ACameraDevice_createCaptureSessionWithSessionParameters");
    }

    bool start() {
        if (closed()) return false;
        ACameraCaptureSession_captureCallbacks callbacks{};
        callbacks.context = &events;
        callbacks.onCaptureCompleted = captureCompleted;
        callbacks.onCaptureFailed = captureFailed;
        callbacks.onCaptureSequenceCompleted = sequenceCompleted;
        callbacks.onCaptureSequenceAborted = sequenceAborted;
        callbacks.onCaptureBufferLost = bufferLost;
        ACaptureRequest* req = request.get();
        repeating = check(ACameraCaptureSession_setRepeatingRequest(session, &callbacks, 1, &req,
                                                                     nullptr),
                          "ACameraCaptureSession_setRepeatingRequest");
        return repeating;
    }
};

struct Frame {
    int64_t sensorNs = 0;
    int64_t wallNs = 0;
    Integrity pixels;
};

enum class Acquisition { Empty, Frame, Error };

Acquisition nextImage(const Stream& stream, Image& image, Frame& frame) {
    AImage* acquired = nullptr;
    const auto status = AImageReader_acquireNextImage(stream.reader.get(), &acquired);
    if (status == AMEDIA_IMGREADER_NO_BUFFER_AVAILABLE) return Acquisition::Empty;
    if (!check(status, "AImageReader_acquireNextImage")) return Acquisition::Error;
    image.reset(acquired);
    timespec now{};
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) {
        std::perror("clock_gettime");
        return Acquisition::Error;
    }
    frame.wallNs = now.tv_sec * kNsPerSecond + now.tv_nsec;
    if (!check(AImage_getTimestamp(acquired, &frame.sensorNs), "AImage_getTimestamp") ||
        frame.sensorNs <= 0) return Acquisition::Error;
    return Acquisition::Frame;
}

struct Measurements {
    int64_t total = 0;
    std::vector<Frame> primary;
    std::unordered_map<int64_t, Frame> secondary;
    const char* end = "TIMEOUT";
    bool badTimestamps = false;
    bool badLayout = false;

    const Frame* paired(int64_t ts) const {
        const auto it = secondary.find(ts);
        return it == secondary.end() ? nullptr : &it->second;
    }
};

bool readFrames(Camera& camera, const Options& o, Measurements& m, Image& dump,
                bool measuring) {
    bool progress = false;
    Frame frame;
    Image image(nullptr, AImage_delete);
    const auto primary = nextImage(camera.primary, image, frame);
    if (primary == Acquisition::Error) {
        m.end = "IMAGE_ERROR";
    } else if (primary == Acquisition::Frame) {
        progress = true;
        if (measuring && ++m.total > o.warmup) {
            if (!m.primary.empty() && frame.sensorNs <= m.primary.back().sensorNs) {
                m.badTimestamps = true;
            }
            const int64_t idx = static_cast<int64_t>(m.primary.size()) + 1;
            const int64_t midIdx = ((o.frames - 1) / 2) + 1;
            if (idx == midIdx || idx == o.frames) {
                frame.pixels = inspectImage(image.get(), camera.primary.size, camera.primary.format);
                m.badLayout |= frame.pixels.samples == 0;
            }
            m.primary.push_back(frame);
            if (!o.dump.empty()) dump = std::move(image);
        }
    }
    image.reset();
    if (!camera.secondary.format) return progress;
    const auto secondary = nextImage(camera.secondary, image, frame);
    if (secondary == Acquisition::Error) {
        m.end = "IMAGE_ERROR";
    } else if (secondary == Acquisition::Frame) {
        progress = true;
        if ((measuring || (!m.primary.empty() && frame.sensorNs <= m.primary.back().sensorNs)) &&
            (m.primary.empty() || frame.sensorNs >= m.primary.front().sensorNs)) {
            frame.pixels = inspectImage(image.get(), camera.secondary.size, camera.secondary.format);
            m.secondary.try_emplace(frame.sensorNs, frame);
        }
    }
    return progress;
}

void measure(Camera& camera, const Options& o, Clock::time_point deadline, Measurements& m,
             Image& dump) {
    auto& e = camera.events;
    while (Clock::now() < deadline) {
        std::unique_lock<std::mutex> lock(e.mutex);
        if (e.deviceError || e.sessionClosed || e.sequenceEnded) {
            m.end = e.deviceError ? "DEVICE_ERROR" : "SESSION_ENDED";
            break;
        }
        const auto generation = e.generation;
        lock.unlock();
        const bool progress = readFrames(camera, o, m, dump, true);
        if (std::string_view(m.end) == "IMAGE_ERROR") break;
        if (m.primary.size() == static_cast<size_t>(o.frames)) {
            m.end = "TARGET_REACHED";
            break;
        }
        if (progress) continue;
        lock.lock();
        e.changed.wait_until(lock, deadline, [&] { return e.generation != generation; });
    }
    camera.stop();
    if (m.primary.empty()) return;

    // Stop counting frames immediately, but let in-flight matching metadata and YUV arrive.
    const auto tailDeadline = Clock::now() + 350ms;
    const auto last = m.primary.back().sensorNs;
    const auto mid = m.primary[(m.primary.size() - 1) / 2].sensorNs;
    while (Clock::now() < tailDeadline) {
        std::unique_lock<std::mutex> lock(e.mutex);
        const bool paired = !camera.secondary.format || (m.paired(mid) && m.paired(last));
        if ((paired && (e.results.count(last) || e.sequenceEnded)) ||
            e.deviceError || e.sessionClosed) break;
        const auto generation = e.generation;
        lock.unlock();
        if (readFrames(camera, o, m, dump, false)) continue;
        lock.lock();
        e.changed.wait_until(lock, tailDeadline, [&] { return e.generation != generation; });
    }
}

double percentile(const std::vector<double>& sorted, double p) {
    const double rank = p * (sorted.size() - 1);
    const auto lo = static_cast<size_t>(rank);
    const auto hi = std::min(lo + 1, sorted.size() - 1);
    return sorted[lo] + (rank - lo) * (sorted[hi] - sorted[lo]);
}

void metric(const char* key, std::optional<double> value) {
    if (value) std::printf("%s=%.6f\n", key, *value);
    else std::printf("%s=NA\n", key);
}

void medianMetric(const char* key, std::vector<double>& values) {
    std::sort(values.begin(), values.end());
    metric(key, values.empty() ? std::nullopt : std::optional<double>(percentile(values, 0.5)));
}

bool timingSummary(const Measurements& m) {
    const auto& frames = m.primary;
    const size_t n = frames.size();
    std::printf("FRAMES_TOTAL=%" PRId64 "\nFRAMES_MEASURED=%zu\n", m.total, n);
    const double wall = n > 1 ? double(frames.back().wallNs - frames.front().wallNs) / kNsPerSecond : 0.;
    metric("ELAPSED_S", wall);
    metric("WALL_FPS", wall > 0. ? std::optional<double>((n - 1) / wall) : std::nullopt);
    if (n < 2 || m.badTimestamps) {
        for (const auto* key : {"HW_FPS", "DT_MS_MIN", "DT_MS_P50", "DT_MS_P95", "DT_MS_MAX",
                                "JITTER_STD_MS", "DROPS_GT150PCT"}) metric(key, std::nullopt);
        return false;
    }
    const double hw = double(frames.back().sensorNs - frames.front().sensorNs) / kNsPerSecond;
    metric("HW_FPS", (n - 1) / hw);
    std::vector<double> intervals;
    intervals.reserve(n - 1);
    double sum = 0.;
    for (size_t i = 1; i < n; ++i) {
        const double dt = double(frames[i].sensorNs - frames[i - 1].sensorNs) / 1e6;
        intervals.push_back(dt);
        sum += dt;
    }
    std::sort(intervals.begin(), intervals.end());
    const double median = percentile(intervals, 0.50);
    metric("DT_MS_MIN", intervals.front());
    metric("DT_MS_P50", median);
    metric("DT_MS_P95", percentile(intervals, 0.95));
    metric("DT_MS_MAX", intervals.back());
    const double mean = sum / intervals.size();
    double squares = 0.;
    for (const auto dt : intervals) squares += (dt - mean) * (dt - mean);
    metric("JITTER_STD_MS", std::sqrt(squares / intervals.size()));
    std::printf("DROPS_GT150PCT=%zu\n", static_cast<size_t>(
        intervals.end() - std::upper_bound(intervals.begin(), intervals.end(), 1.5 * median)));
    return true;
}

void resultSummary(const Measurements& m, CaptureEvents& e, bool dual) {
    std::unordered_map<int64_t, Result> results;
    {
        const std::lock_guard<std::mutex> lock(e.mutex);
        results.swap(e.results);
        std::printf("CAPTURE_FAILURES=%u\nBUFFERS_LOST=%u\nRESULTS_WITHOUT_TIMESTAMP=%u\n"
                    "DEVICE_ERROR=%d\n", e.captureFailures, e.lostBuffers,
                    e.resultsWithoutTimestamp, e.deviceError);
    }
    std::vector<double> durations, exposures, sensitivities;
    std::optional<int> lastAf;
    size_t matched = 0;
    size_t paired = 0;
    std::puts("FRAME_COLUMNS=index,image_timestamp_ns,wall_timestamp_ns,result_timestamp_ns,"
              "result_frame_duration_ns,result_exposure_ns,result_iso,af_state,"
              "secondary_image_timestamp_ns,secondary_wall_timestamp_ns");
    for (size_t i = 0; i < m.primary.size(); ++i) {
        const auto& frame = m.primary[i];
        const auto it = results.find(frame.sensorNs);
        const bool found = it != results.end();
        const Result r = found ? it->second : Result{};
        matched += found;
        if (r.durationNs) durations.push_back(*r.durationNs / 1e6);
        if (r.exposureNs) exposures.push_back(*r.exposureNs / 1e6);
        if (r.iso) sensitivities.push_back(*r.iso);
        if (r.afState) lastAf = r.afState;
        const auto* second = dual ? m.paired(frame.sensorNs) : nullptr;
        paired += second != nullptr;
        std::printf("FRAME=%zu,%" PRId64 ",%" PRId64 ",%s,%s,%s,%s,%s,%s,%s\n",
                    i + 1, frame.sensorNs, frame.wallNs,
                    found ? std::to_string(it->first).c_str() : "NA", field(r.durationNs).c_str(),
                    field(r.exposureNs).c_str(), field(r.iso).c_str(), field(r.afState).c_str(),
                    second ? std::to_string(second->sensorNs).c_str() : "NA",
                    second ? std::to_string(second->wallNs).c_str() : "NA");
    }
    std::printf("RESULTS_MATCHED=%zu\n", matched);
    if (dual) std::printf("YUV_FRAMES_MATCHED=%zu\n", paired);
    medianMetric("RESULT_FRAME_DUR_MS", durations);
    medianMetric("RESULT_EXP_MS", exposures);
    medianMetric("RESULT_ISO", sensitivities);
    std::printf("AF_STATE=%s\n", field(lastAf).c_str());
}

bool printIntegrity(const char* stream, const char* position, size_t index, const Frame* frame) {
    if (!frame) {
        std::printf("PIXEL_CHECK=%s,%s,index=%zu,status=MISSING\n", stream, position, index);
        return false;
    }
    const auto& p = frame->pixels;
    std::printf("PIXEL_CHECK=%s,%s,index=%zu,status=%s,actual_w=%d,actual_h=%d,rowStride=%d,"
                "pixelStride=%d,samples=%u,nonzero_fraction=%.6f,min=%u,max=%u,mean=%.6f,"
                "std=%.6f,edge_energy_h=%.6f,edge_energy_v=%.6f",
                stream, position, index, p.status, p.size.w, p.size.h, p.row, p.pixel, p.samples,
                p.nonzero, p.min, p.max, p.mean, p.stddev, p.edgeH, p.edgeV);
    if (std::string_view(stream) == "RAW") {
        std::printf(",bayer_00=%.6f,bayer_01=%.6f,bayer_10=%.6f,bayer_11=%.6f",
                    p.bayer[0], p.bayer[1], p.bayer[2], p.bayer[3]);
    }
    std::putchar('\n');
    return p.ok();
}

bool integritySummary(const Measurements& m, const Options& o) {
    if (m.primary.empty()) return false;
    const auto last = m.primary.size() - 1;
    const auto mid = last / 2;
    const char* stream = o.raw ? "RAW" : "YUV";
    bool ok = printIntegrity(stream, "MID", mid + 1, &m.primary[mid]);
    ok &= printIntegrity(stream, "LAST", last + 1, &m.primary[last]);
    if (o.raw && o.yuv) {
        ok &= printIntegrity("YUV", "MID", mid + 1, m.paired(m.primary[mid].sensorNs));
        ok &= printIntegrity("YUV", "LAST", last + 1, m.paired(m.primary[last].sensorNs));
    }
    return ok && !m.badLayout;
}

int benchmark(ACameraManager* manager, const Options& o, Clock::time_point deadline) {
    const auto props = characteristics(manager, o.id.c_str());
    if (!props) return 1;

    // The NDK can still dispatch queued callbacks during teardown. Keep their context alive
    // until process exit. The CLI opens at most one capture session.
    auto& events = *new CaptureEvents;
    Camera camera(events);
    camera.primary.format = o.raw ? kRaw : kYuv;
    const auto primary = sizes(props.get(), camera.primary.format);
    camera.primary.size = o.size.w ? o.size : largest(primary);
    if (!supports(primary, camera.primary.size)) {
        std::fprintf(stderr, "Unsupported %s output size %dx%d for camera %s\n",
                     o.raw ? "RAW16" : "YUV", camera.primary.size.w, camera.primary.size.h, o.id.c_str());
        return 1;
    }
    if (o.raw && o.yuv) {
        camera.secondary.format = kYuv;
        const auto yuv = sizes(props.get(), kYuv);
        camera.secondary.size = o.secondSize.w ? o.secondSize : previewSize(yuv);
        if (!supports(yuv, camera.secondary.size)) {
            std::fprintf(stderr, "Unsupported secondary YUV size %dx%d for camera %s\n",
                         camera.secondary.size.w, camera.secondary.size.h, o.id.c_str());
            return 1;
        }
    }

    std::printf("CAMERA_ID=%s\nFORMAT=%s\nPRIMARY_SIZE=%dx%d\n", o.id.c_str(),
                o.raw ? (o.yuv ? "raw+yuv" : "raw") : "yuv",
                camera.primary.size.w, camera.primary.size.h);
    if (camera.secondary.format) {
        std::printf("SECONDARY_SIZE=%dx%d\n", camera.secondary.size.w, camera.secondary.size.h);
    }
    if (!camera.open(manager, o, props.get()) || !camera.start()) return 1;
    Measurements m;
    Image dump(nullptr, AImage_delete);
    measure(camera, o, deadline, m, dump);
    camera.close();
    std::printf("END_REASON=%s\n", m.end);
    const bool timing = timingSummary(m);
    resultSummary(m, events, o.raw && o.yuv);
    const bool integrity = integritySummary(m, o);
    std::printf("PIXEL_INTEGRITY=%s\n", integrity ? "PASS" : "FAIL");
    const bool ok = timing && m.primary.size() >= 5 && integrity;
    if (ok && !o.dump.empty() && (!dump || !dumpRaw(dump.get(), camera.primary.size, o.dump.c_str()))) {
        return 1;
    }
    return ok ? 0 : 1;
}

}  // namespace

int main(int argc, char** argv) {
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    std::setvbuf(stderr, nullptr, _IONBF, 0);
    if (void* bh = dlopen("libbinder_ndk.so", RTLD_NOW)) {
        using SetMaxFn = bool (*)(uint32_t);
        using StartFn = void (*)();
        if (auto f = reinterpret_cast<SetMaxFn>(dlsym(bh, "ABinderProcess_setThreadPoolMaxThreadCount"))) f(4);
        if (auto f = reinterpret_cast<StartFn>(dlsym(bh, "ABinderProcess_startThreadPool"))) f();
    }
    if (argc == 2 && (std::string_view(argv[1]) == "--help" || std::string_view(argv[1]) == "-h")) {
        usage(stdout);
        return 0;
    }
    Options o;
    if (!parseArgs(argc, argv, o)) {
        usage(stderr);
        return 2;
    }
    const auto deadline = Clock::now() + std::chrono::seconds(o.timeout);
    Watchdog watchdog(deadline + 5s);
    Handle<ACameraManager, ACameraManager_delete> manager(ACameraManager_create(), ACameraManager_delete);
    if (!manager) {
        std::fputs("ACameraManager_create failed\n", stderr);
        return 1;
    }
    const int status = o.list ? listCameras(manager.get()) : benchmark(manager.get(), o, deadline);
    return std::fflush(stdout) == 0 ? status : 1;
}

