#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <cmath>
#include <atomic>
#include <thread>
#include <chrono>
#include <vector>
#include <string>
#include <set>
#include <tuple>
#include <algorithm>
#include <dlfcn.h>

#include <camera/NdkCameraManager.h>
#include <camera/NdkCameraDevice.h>
#include <camera/NdkCameraCaptureSession.h>
#include <camera/NdkCaptureRequest.h>
#include <camera/NdkCameraMetadataTags.h>
#include <media/NdkImageReader.h>
#include <android/hardware_buffer.h>

// Tag constants for Android 12+ MaximumResolution static metadata
static constexpr uint32_t TAG_STREAM_CONFIGS_MAX_RES = 0x000d0014;
static constexpr uint32_t TAG_MIN_DURATIONS_MAX_RES  = 0x000d0015;
static constexpr uint32_t TAG_PIXEL_ARRAY_MAX_RES    = 0x000f0011;

static void initBinderPool() {
    if (void* bh = dlopen("libbinder_ndk.so", RTLD_NOW)) {
        auto setMax = (bool(*)(uint32_t))dlsym(bh, "ABinderProcess_setThreadPoolMaxThreadCount");
        auto startTp = (void(*)())dlsym(bh, "ABinderProcess_startThreadPool");
        if (setMax) setMax(4);
        if (startTp) startTp();
    }
}

static bool isRawFormat(int32_t fmt) {
    return fmt == 32 || fmt == 37 || fmt == 38; // RAW_SENSOR, RAW10, RAW12
}

struct ModeEntry {
    int32_t fmt, w, h;
    int64_t minDurNs;
    int maxRes;
};

static std::vector<ModeEntry> getRawModes(ACameraMetadata* meta, bool includeMaxRes) {
    std::vector<ModeEntry> out;
    auto collect = [&](uint32_t cfgTag, uint32_t durTag, int isMax) {
        ACameraMetadata_const_entry cfg{}, dur{};
        if (ACameraMetadata_getConstEntry(meta, cfgTag, &cfg) != ACAMERA_OK) return;
        bool hasDur = (ACameraMetadata_getConstEntry(meta, durTag, &dur) == ACAMERA_OK);
        for (uint32_t i = 0; i + 3 < cfg.count; i += 4) {
            int32_t fmt = cfg.data.i32[i];
            int32_t w   = cfg.data.i32[i + 1];
            int32_t h   = cfg.data.i32[i + 2];
            int32_t inp = cfg.data.i32[i + 3];
            if (inp != 0 || !isRawFormat(fmt)) continue;
            int64_t dNs = 33333333;
            if (hasDur) {
                for (uint32_t j = 0; j + 3 < dur.count; j += 4) {
                    if (dur.data.i64[j] == fmt && dur.data.i64[j + 1] == w && dur.data.i64[j + 2] == h) {
                        dNs = dur.data.i64[j + 3];
                        break;
                    }
                }
            }
            out.push_back({fmt, w, h, dNs, isMax});
        }
    };
    collect(ACAMERA_SCALER_AVAILABLE_STREAM_CONFIGURATIONS,
            ACAMERA_SCALER_AVAILABLE_MIN_FRAME_DURATIONS, 0);
    if (includeMaxRes) {
        collect(TAG_STREAM_CONFIGS_MAX_RES, TAG_MIN_DURATIONS_MAX_RES, 1);
    }
    return out;
}

static int cmdList(bool allFormats) {
    ACameraManager* mgr = ACameraManager_create();
    std::vector<std::string> ids;
    std::set<std::string> idSet;
    for (int k = 0; k <= 15; ++k) {
        std::string s = std::to_string(k);
        ACameraMetadata* meta = nullptr;
        if (ACameraManager_getCameraCharacteristics(mgr, s.c_str(), &meta) == ACAMERA_OK && meta) {
            ids.push_back(s);
            idSet.insert(s);
            ACameraMetadata_free(meta);
        }
    }
    ACameraIdList* list = nullptr;
    if (ACameraManager_getCameraIdList(mgr, &list) == ACAMERA_OK && list) {
        for (int i = 0; i < list->numCameras; ++i) {
            std::string s = list->cameraIds[i];
            if (!idSet.count(s)) { ids.push_back(s); idSet.insert(s); }
        }
        ACameraManager_deleteCameraIdList(list);
    }
    for (const auto& s : ids) {
        const char* cid = s.c_str();
        ACameraMetadata* meta = nullptr;
        if (ACameraManager_getCameraCharacteristics(mgr, cid, &meta) != ACAMERA_OK || !meta) continue;
        auto modes = getRawModes(meta, true);
        std::set<std::tuple<int,int,int>> has37;
        for (auto& m : modes) if (m.fmt == 37) has37.insert({m.w, m.h, m.maxRes});
        std::set<std::tuple<int,int,int,int>> seen;
        for (auto& m : modes) {
            if (!allFormats) {
                if (m.fmt == 32 && has37.count({m.w, m.h, m.maxRes})) continue;
            }
            auto key = std::make_tuple(m.fmt, m.w, m.h, m.maxRes);
            if (seen.count(key)) continue;
            seen.insert(key);
            int fps = m.minDurNs > 0 ? (int)std::floor(1e9 / (double)m.minDurNs + 0.05) : 30;
            if (fps < 1) fps = 1;
            printf("%s %d %d %d %d %d\n", cid, m.w, m.h, m.fmt, fps, m.maxRes);
        }
        ACameraMetadata_free(meta);
    }
    ACameraManager_delete(mgr);
    return 0;
}

struct ProbeState {
    std::atomic<int> frames{0};
    std::atomic<int> errCode{0};
    std::atomic<int64_t> firstTs{0};
    std::atomic<int64_t> lastTs{0};
    std::atomic<int> bytes{0};
    std::atomic<int> q0{0}, q1{0}, q2{0}, q3{0}; // 4-quadrant nonzero counts (out of 256 samples each)
    std::atomic<uint64_t> sum{0};
    int reqW{0}, reqH{0};
};

static void onImg(void* ctx, AImageReader* reader) {
    auto* st = static_cast<ProbeState*>(ctx);
    AImage* img = nullptr;
    if (AImageReader_acquireNextImage(reader, &img) != AMEDIA_OK || !img) return;
    int64_t ts = 0;
    AImage_getTimestamp(img, &ts);
    uint8_t* data = nullptr;
    int len = 0;
    int32_t rowStride = 0;
    int32_t fmt = 0;
    AImage_getPlaneData(img, 0, &data, &len);
    AImage_getPlaneRowStride(img, 0, &rowStride);
    AImage_getFormat(img, &fmt);
    int32_t w = 0, h = 0;
    AImage_getWidth(img, &w);
    AImage_getHeight(img, &h);

    if (data && len > 0 && h > 4 && rowStride > 4) {
        int qc[4] = {0, 0, 0, 0};
        uint64_t s = 0;
        bool is16 = (fmt == 32 && w > 4 && rowStride >= w * 2);
        // Sample 16x16 grid inside each of the 4 quadrants
        for (int qy = 0; qy < 2; ++qy) {
            for (int qx = 0; qx < 2; ++qx) {
                int qi = qy * 2 + qx;
                int y0 = qy == 0 ? (h / 16) : (h / 2 + h / 16);
                int y1 = qy == 0 ? (h / 2 - h / 16) : (h - h / 16);
                int span = is16 ? w : rowStride;
                int x0 = qx == 0 ? (span / 16) : (span / 2 + span / 16);
                int x1 = qx == 0 ? (span / 2 - span / 16) : (span - span / 16);
                for (int ry = 0; ry < 16; ++ry) {
                    int y = y0 + (y1 - y0) * ry / 16;
                    if (y < 0 || y >= h) continue;
                    size_t rowOff = (size_t)y * (size_t)rowStride;
                    for (int rx = 0; rx < 16; ++rx) {
                        int x = x0 + (x1 - x0) * rx / 16;
                        if (is16) {
                            // Sample both Bayer parities across rx/ry
                            int px = (x & ~1) | (rx & 1);
                            size_t off = rowOff + (size_t)px * 2;
                            if (off + 1 < (size_t)len) {
                                uint16_t v = (uint16_t)data[off] | ((uint16_t)data[off + 1] << 8);
                                if (v != 0) qc[qi]++;
                                s += v;
                            }
                        } else {
                            size_t off = rowOff + (size_t)x;
                            if (off < (size_t)len) {
                                uint8_t v = data[off];
                                if (v != 0) qc[qi]++;
                                s += v;
                            }
                        }
                    }
                }
            }
        }
        st->q0.store(qc[0], std::memory_order_relaxed);
        st->q1.store(qc[1], std::memory_order_relaxed);
        st->q2.store(qc[2], std::memory_order_relaxed);
        st->q3.store(qc[3], std::memory_order_relaxed);
        st->sum.store(s, std::memory_order_relaxed);
        if (st->frames.load(std::memory_order_relaxed) == 2 && getenv("PROBE_DEBUG_BANDS")) {
            printf("DEBUG_IMG w=%d h=%d fmt=%d stride=%d len=%d is16=%d\n", w, h, fmt, rowStride, len, (int)is16);
            for (int b = 0; b < 8; ++b) {
                int y = (h * (b * 2 + 1)) / 16;
                size_t ro = (size_t)y * (size_t)rowStride;
                int nz = 0; uint32_t mn = 65535, mx = 0; uint64_t sm = 0;
                for (int k = 0; k < 256; ++k) {
                    int x = (w * k) / 256;
                    uint32_t v = 0;
                    if (is16) {
                        size_t off = ro + (size_t)x * 2;
                        if (off + 1 < (size_t)len) v = (uint16_t)data[off] | ((uint16_t)data[off + 1] << 8);
                    } else {
                        size_t off = ro + (size_t)x;
                        if (off < (size_t)len) v = data[off];
                    }
                    if (v) nz++;
                    if (v < mn) mn = v;
                    if (v > mx) mx = v;
                    sm += v;
                }
                printf("  BAND y=%4d: nz=%3d/256 min=%5u max=%5u avg=%.1f\n", y, nz, mn, mx, sm / 256.0);
            }
            fflush(stdout);
        }
    }
    st->bytes.store(len, std::memory_order_relaxed);
    if (st->frames.load(std::memory_order_relaxed) == 0) st->firstTs.store(ts, std::memory_order_relaxed);
    st->lastTs.store(ts, std::memory_order_relaxed);
    st->frames.fetch_add(1, std::memory_order_release);
    AImage_delete(img);
}

static void onDevDisc(void* ctx, ACameraDevice*) { static_cast<ProbeState*>(ctx)->errCode = -100; }
static void onDevErr(void* ctx, ACameraDevice*, int err) { static_cast<ProbeState*>(ctx)->errCode = err; }
static void onSessClosed(void*, ACameraCaptureSession*) {}
static void onSessReady(void*, ACameraCaptureSession*) {}
static void onSessActive(void*, ACameraCaptureSession*) {}

static int cmdTest(const char* cid, int w, int h, int fmt, int fps, int maxRes) {
    ProbeState st;
    st.reqW = w; st.reqH = h;
    ACameraManager* mgr = ACameraManager_create();
    ACameraDevice* dev = nullptr;
    ACameraDevice_StateCallbacks devCb{&st, onDevDisc, onDevErr};
    camera_status_t cst = ACameraManager_openCamera(mgr, cid, &devCb, &dev);
    if (cst != ACAMERA_OK || !dev) {
        printf("RESULT status=FAIL_OPEN code=%d\n", (int)cst);
        ACameraManager_delete(mgr);
        return 2;
    }

    AImageReader* reader = nullptr;
    media_status_t ms = AImageReader_newWithUsage(
        w, h, fmt, AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN, 6, &reader);
    if (ms != AMEDIA_OK || !reader) {
        printf("RESULT status=FAIL_READER code=%d\n", (int)ms);
        ACameraDevice_close(dev);
        ACameraManager_delete(mgr);
        return 3;
    }
    AImageReader_ImageListener listener{&st, onImg};
    AImageReader_setImageListener(reader, &listener);
    ANativeWindow* win = nullptr;
    AImageReader_getWindow(reader, &win);

    ACaptureSessionOutputContainer* container = nullptr;
    ACaptureSessionOutputContainer_create(&container);
    ACaptureSessionOutput* out = nullptr;
    ACaptureSessionOutput_create(win, &out);
    ACaptureSessionOutputContainer_add(container, out);

    ACaptureRequest* req = nullptr;
    ACameraDevice_createCaptureRequest(dev, maxRes ? TEMPLATE_STILL_CAPTURE : TEMPLATE_PREVIEW, &req);
    ACameraOutputTarget* tgt = nullptr;
    ACameraOutputTarget_create(win, &tgt);
    ACaptureRequest_addTarget(req, tgt);
    if (maxRes) {
        uint8_t pxMode = 1; // ANDROID_SENSOR_PIXEL_MODE_MAXIMUM_RESOLUTION
        ACaptureRequest_setEntry_u8(req, ACAMERA_SENSOR_PIXEL_MODE, 1, &pxMode);
    }
    if (fps > 0) {
        int32_t range[2] = {fps, fps};
        ACaptureRequest_setEntry_i32(req, ACAMERA_CONTROL_AE_TARGET_FPS_RANGE, 2, range);
    }

    ACameraCaptureSession* sess = nullptr;
    ACameraCaptureSession_stateCallbacks sessCb{&st, onSessClosed, onSessReady, onSessActive};
    cst = ACameraDevice_createCaptureSessionWithSessionParameters(dev, container, req, &sessCb, &sess);
    if (cst != ACAMERA_OK || !sess) {
        // Fallback without session params if camera rejects session params
        cst = ACameraDevice_createCaptureSession(dev, container, &sessCb, &sess);
    }
    if (cst != ACAMERA_OK || !sess) {
        printf("RESULT status=FAIL_SESSION code=%d\n", (int)cst);
        ACaptureRequest_free(req);
        ACameraOutputTarget_free(tgt);
        ACaptureSessionOutput_free(out);
        ACaptureSessionOutputContainer_free(container);
        AImageReader_delete(reader);
        ACameraDevice_close(dev);
        ACameraManager_delete(mgr);
        return 4;
    }

    int seqId = 0;
    cst = ACameraCaptureSession_setRepeatingRequest(sess, nullptr, 1, &req, &seqId);
    if (cst != ACAMERA_OK) {
        printf("RESULT status=FAIL_REQ code=%d\n", (int)cst);
    } else {
        // Wait up to 3.0s or until 12 frames (or 5 frames if slow <15fps)
        int targetFrames = (fps >= 45) ? 20 : (fps >= 15 ? 10 : 4);
        for (int i = 0; i < 30; ++i) {
            std::this_thread::sleep_for(std::chrono::milliseconds(100));
            if (st.errCode != 0) break;
            if (st.frames >= targetFrames && (st.lastTs - st.firstTs) > 250000000LL) break;
        }
        ACameraCaptureSession_stopRepeating(sess);
        double measFps = 0.0;
        int f = st.frames.load();
        if (f >= 2 && st.lastTs > st.firstTs) {
            measFps = (double)(f - 1) * 1e9 / (double)(st.lastTs - st.firstTs);
        }
        int q0 = st.q0, q1 = st.q1, q2 = st.q2, q3 = st.q3;
        const char* status = "FAIL_0FRAME";
        if (f > 0) {
            if (q0 > 0 && q1 > 0 && q2 > 0 && q3 > 0) status = "OK_FULL";
            else if (q0 > 0 || q1 > 0 || q2 > 0 || q3 > 0) status = "PARTIAL_QUAD";
            else status = "ALL_ZERO";
        } else if (st.errCode != 0) {
            status = "FAIL_DEVERR";
        }
        printf("RESULT status=%s frames=%d meas_fps=%.1f bytes=%d quad=%d/%d/%d/%d err=%d\n",
               status, f, measFps, st.bytes.load(), q0, q1, q2, q3, st.errCode.load());
    }
    fflush(stdout);

    ACaptureRequest_free(req);
    ACameraOutputTarget_free(tgt);
    ACameraCaptureSession_close(sess);
    ACaptureSessionOutput_free(out);
    ACaptureSessionOutputContainer_free(container);
    AImageReader_delete(reader);
    ACameraDevice_close(dev);
    ACameraManager_delete(mgr);
    return st.frames > 0 ? 0 : 5;
}

static int cmdTestStill(const char* cid, int w, int h, int fmt, int maxRes) {
    ProbeState stPrev, stRaw;
    stRaw.reqW = w; stRaw.reqH = h;
    ACameraManager* mgr = ACameraManager_create();
    ACameraDevice* dev = nullptr;
    ACameraDevice_StateCallbacks devCb{&stRaw, onDevDisc, onDevErr};
    camera_status_t cst = ACameraManager_openCamera(mgr, cid, &devCb, &dev);
    if (cst != ACAMERA_OK || !dev) {
        printf("RESULT status=FAIL_OPEN code=%d\n", (int)cst);
        ACameraManager_delete(mgr);
        return 2;
    }

    AImageReader *rPrev = nullptr, *rRaw = nullptr;
    AImageReader_newWithUsage(1440, 1080, AIMAGE_FORMAT_YUV_420_888, AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN, 4, &rPrev);
    media_status_t ms = AImageReader_newWithUsage(w, h, fmt, AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN, 3, &rRaw);
    if (!rPrev || ms != AMEDIA_OK || !rRaw) {
        printf("RESULT status=FAIL_READER code=%d\n", (int)ms);
        if (rPrev) AImageReader_delete(rPrev);
        if (rRaw) AImageReader_delete(rRaw);
        ACameraDevice_close(dev);
        ACameraManager_delete(mgr);
        return 3;
    }
    AImageReader_ImageListener lPrev{&stPrev, onImg}, lRaw{&stRaw, onImg};
    AImageReader_setImageListener(rPrev, &lPrev);
    AImageReader_setImageListener(rRaw, &lRaw);
    ANativeWindow *wPrev = nullptr, *wRaw = nullptr;
    AImageReader_getWindow(rPrev, &wPrev);
    AImageReader_getWindow(rRaw, &wRaw);

    ACaptureSessionOutputContainer* container = nullptr;
    ACaptureSessionOutputContainer_create(&container);
    ACaptureSessionOutput *oPrev = nullptr, *oRaw = nullptr;
    ACaptureSessionOutput_create(wPrev, &oPrev);
    ACaptureSessionOutput_create(wRaw, &oRaw);
    ACaptureSessionOutputContainer_add(container, oPrev);
    ACaptureSessionOutputContainer_add(container, oRaw);

    ACameraCaptureSession* sess = nullptr;
    ACameraCaptureSession_stateCallbacks sessCb{&stRaw, onSessClosed, onSessReady, onSessActive};
    cst = ACameraDevice_createCaptureSession(dev, container, &sessCb, &sess);
    if (cst != ACAMERA_OK || !sess) {
        printf("RESULT status=FAIL_SESSION code=%d\n", (int)cst);
    } else {
        ACaptureRequest *reqP = nullptr, *reqS = nullptr;
        ACameraDevice_createCaptureRequest(dev, TEMPLATE_PREVIEW, &reqP);
        ACameraDevice_createCaptureRequest(dev, TEMPLATE_STILL_CAPTURE, &reqS);
        ACameraOutputTarget *tP = nullptr, *tR = nullptr;
        ACameraOutputTarget_create(wPrev, &tP);
        ACameraOutputTarget_create(wRaw, &tR);
        ACaptureRequest_addTarget(reqP, tP);
        if (!maxRes) ACaptureRequest_addTarget(reqS, tP);
        ACaptureRequest_addTarget(reqS, tR);
        if (maxRes) {
            uint8_t pxMode = 1;
            ACaptureRequest_setEntry_u8(reqS, ACAMERA_SENSOR_PIXEL_MODE, 1, &pxMode);
        }
        int seqId = 0;
        ACameraCaptureSession_setRepeatingRequest(sess, nullptr, 1, &reqP, &seqId);
        std::this_thread::sleep_for(std::chrono::milliseconds(400));
        cst = ACameraCaptureSession_capture(sess, nullptr, 1, &reqS, &seqId);
        if (cst == ACAMERA_OK) {
            for (int i = 0; i < 40; ++i) {
                std::this_thread::sleep_for(std::chrono::milliseconds(100));
                if (stRaw.frames > 0 || stRaw.errCode != 0) break;
            }
        }
        ACameraCaptureSession_stopRepeating(sess);
        int f = stRaw.frames.load();
        int q0 = stRaw.q0, q1 = stRaw.q1, q2 = stRaw.q2, q3 = stRaw.q3;
        const char* status = f > 0 ? ((q0 > 0 && q1 > 0 && q2 > 0 && q3 > 0) ? "OK_FULL" : "PARTIAL_QUAD") : (stRaw.errCode != 0 ? "FAIL_DEVERR" : "FAIL_0FRAME");
        printf("RESULT status=%s prev_frames=%d raw_frames=%d bytes=%d quad=%d/%d/%d/%d err=%d cap_ret=%d\n",
               status, stPrev.frames.load(), f, stRaw.bytes.load(), q0, q1, q2, q3, stRaw.errCode.load(), (int)cst);
        ACaptureRequest_free(reqP);
        ACaptureRequest_free(reqS);
        ACameraOutputTarget_free(tP);
        ACameraOutputTarget_free(tR);
        ACameraCaptureSession_close(sess);
    }
    fflush(stdout);
    ACaptureSessionOutput_free(oPrev);
    ACaptureSessionOutput_free(oRaw);
    ACaptureSessionOutputContainer_free(container);
    AImageReader_delete(rPrev);
    AImageReader_delete(rRaw);
    ACameraDevice_close(dev);
    ACameraManager_delete(mgr);
    return stRaw.frames > 0 ? 0 : 5;
}

static int cmdTestRaw200(const char* cid, int pw, int ph, int w, int h, int fmt, int maxRes, int fps) {
    ProbeState stPrev, stRaw;
    stRaw.reqW = w; stRaw.reqH = h;
    ACameraManager* mgr = ACameraManager_create();
    ACameraDevice* dev = nullptr;
    ACameraDevice_StateCallbacks devCb{&stRaw, onDevDisc, onDevErr};
    camera_status_t cst = ACameraManager_openCamera(mgr, cid, &devCb, &dev);
    if (cst != ACAMERA_OK || !dev) {
        printf("RESULT status=FAIL_OPEN code=%d\n", (int)cst);
        ACameraManager_delete(mgr);
        return 2;
    }

    AImageReader *rPrev = nullptr, *rRaw = nullptr;
    media_status_t mp = AImageReader_newWithUsage(pw, ph, fmt, AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN, 4, &rPrev);
    media_status_t ms = AImageReader_newWithUsage(w, h, fmt, AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN, 2, &rRaw);
    if (mp != AMEDIA_OK || !rPrev || ms != AMEDIA_OK || !rRaw) {
        printf("RESULT status=FAIL_READER mp=%d ms=%d\n", (int)mp, (int)ms);
        if (rPrev) AImageReader_delete(rPrev);
        if (rRaw) AImageReader_delete(rRaw);
        ACameraDevice_close(dev);
        ACameraManager_delete(mgr);
        return 3;
    }
    AImageReader_ImageListener lPrev{&stPrev, onImg}, lRaw{&stRaw, onImg};
    AImageReader_setImageListener(rPrev, &lPrev);
    AImageReader_setImageListener(rRaw, &lRaw);
    ANativeWindow *wPrev = nullptr, *wRaw = nullptr;
    AImageReader_getWindow(rPrev, &wPrev);
    AImageReader_getWindow(rRaw, &wRaw);

    ACaptureSessionOutputContainer* container = nullptr;
    ACaptureSessionOutputContainer_create(&container);
    ACaptureSessionOutput *oPrev = nullptr, *oRaw = nullptr;
    ACaptureSessionOutput_create(wPrev, &oPrev);
    ACaptureSessionOutput_create(wRaw, &oRaw);
    ACaptureSessionOutputContainer_add(container, oPrev);
    ACaptureSessionOutputContainer_add(container, oRaw);

    ACaptureRequest *reqP = nullptr, *reqS = nullptr;
    ACameraDevice_createCaptureRequest(dev, TEMPLATE_PREVIEW, &reqP);
    ACameraDevice_createCaptureRequest(dev, TEMPLATE_STILL_CAPTURE, &reqS);
    if (fps > 0) {
        int32_t range[2] = {fps, fps};
        ACaptureRequest_setEntry_i32(reqP, ACAMERA_CONTROL_AE_TARGET_FPS_RANGE, 2, range);
        ACaptureRequest_setEntry_i32(reqS, ACAMERA_CONTROL_AE_TARGET_FPS_RANGE, 2, range);
    }

    ACameraCaptureSession* sess = nullptr;
    ACameraCaptureSession_stateCallbacks sessCb{&stRaw, onSessClosed, onSessReady, onSessActive};
    cst = (fps > 0)
        ? ACameraDevice_createCaptureSessionWithSessionParameters(dev, container, reqP, &sessCb, &sess)
        : ACameraDevice_createCaptureSession(dev, container, &sessCb, &sess);
    if (cst != ACAMERA_OK || !sess) {
        cst = ACameraDevice_createCaptureSession(dev, container, &sessCb, &sess);
    }
    if (cst != ACAMERA_OK || !sess) {
        printf("RESULT status=FAIL_SESSION code=%d\n", (int)cst);
    } else {
        ACameraOutputTarget *tP = nullptr, *tR = nullptr;
        ACameraOutputTarget_create(wPrev, &tP);
        ACameraOutputTarget_create(wRaw, &tR);
        ACaptureRequest_addTarget(reqP, tP);
        ACaptureRequest_addTarget(reqS, tR);
        if (maxRes) {
            uint8_t pxMode = 1;
            ACaptureRequest_setEntry_u8(reqS, ACAMERA_SENSOR_PIXEL_MODE, 1, &pxMode);
        }
        int seqId = 0;
        ACameraCaptureSession_setRepeatingRequest(sess, nullptr, 1, &reqP, &seqId);
        std::this_thread::sleep_for(std::chrono::milliseconds(500));
        cst = ACameraCaptureSession_capture(sess, nullptr, 1, &reqS, &seqId);
        if (cst == ACAMERA_OK) {
            for (int i = 0; i < 60; ++i) {
                std::this_thread::sleep_for(std::chrono::milliseconds(100));
                if (stRaw.frames > 0 || stRaw.errCode != 0) break;
            }
        }
        ACameraCaptureSession_stopRepeating(sess);
        int f = stRaw.frames.load();
        int q0 = stRaw.q0, q1 = stRaw.q1, q2 = stRaw.q2, q3 = stRaw.q3;
        const char* status = f > 0 ? ((q0 > 0 && q1 > 0 && q2 > 0 && q3 > 0) ? "OK_FULL" : "PARTIAL_QUAD") : (stRaw.errCode != 0 ? "FAIL_DEVERR" : "FAIL_0FRAME");
        printf("RESULT status=%s prev_frames=%d raw_frames=%d bytes=%d quad=%d/%d/%d/%d err=%d cap_ret=%d\n",
               status, stPrev.frames.load(), f, stRaw.bytes.load(), q0, q1, q2, q3, stRaw.errCode.load(), (int)cst);
        ACameraOutputTarget_free(tP);
        ACameraOutputTarget_free(tR);
        ACameraCaptureSession_close(sess);
    }
    ACaptureRequest_free(reqP);
    ACaptureRequest_free(reqS);
    fflush(stdout);
    ACaptureSessionOutput_free(oPrev);
    ACaptureSessionOutput_free(oRaw);
    ACaptureSessionOutputContainer_free(container);
    AImageReader_delete(rPrev);
    AImageReader_delete(rRaw);
    ACameraDevice_close(dev);
    ACameraManager_delete(mgr);
    return stRaw.frames > 0 ? 0 : 5;
}

int main(int argc, char** argv) {
    initBinderPool();
    if (argc >= 2 && strcmp(argv[1], "--list") == 0) {
        bool allFmt = (argc >= 3 && strcmp(argv[2], "--all") == 0);
        return cmdList(allFmt);
    }
    if (argc >= 8 && strcmp(argv[1], "--test") == 0) {
        return cmdTest(argv[2], atoi(argv[3]), atoi(argv[4]), atoi(argv[5]), atoi(argv[6]), atoi(argv[7]));
    }
    if (argc >= 7 && strcmp(argv[1], "--test-still") == 0) {
        return cmdTestStill(argv[2], atoi(argv[3]), atoi(argv[4]), atoi(argv[5]), atoi(argv[6]));
    }
    if (argc >= 9 && strcmp(argv[1], "--test-raw200") == 0) {
        int fps = (argc >= 10) ? atoi(argv[9]) : 0;
        return cmdTestRaw200(argv[2], atoi(argv[3]), atoi(argv[4]), atoi(argv[5]), atoi(argv[6]), atoi(argv[7]), atoi(argv[8]), fps);
    }
    fprintf(stderr, "Usage:\n  %s --list [--all]\n  %s --test <camId> <w> <h> <fmt> <fps> <maxRes:0|1>\n  %s --test-still <camId> <w> <h> <fmt> <maxRes:0|1>\n  %s --test-raw200 <camId> <pw> <ph> <w> <h> <fmt> <maxRes:0|1> [fps]\n", argv[0], argv[0], argv[0], argv[0]);
    return 1;
}
