#pragma once

#include <jni.h>
#include <cstdint>
#include <vector>

#define LOGD(...) ((void)0)
#define LOGI(...) ((void)0)
#define LOGW(...) ((void)0)
#define LOGE(...) ((void)0)

namespace OHOS {
template <class T> using sptr = T*;

namespace Rosen {
using DisplayId = uint64_t;
enum class DMError { DM_OK, DM_FAILURE };
enum class DisplayState { UNKNOWN, ON, OFF, DOZE, DOZE_SUSPEND, VR, ON_SUSPEND };
enum class CornerType { TOP_LEFT, TOP_RIGHT, BOTTOM_LEFT, BOTTOM_RIGHT };
struct RoundedCorner { int radius; CornerType type; };
struct DMRect { int32_t posX_; int32_t posY_; uint32_t width_; uint32_t height_; };
struct DisplayInfo {
    int width, height, dpi, rotation;
    int GetWidth() const { return width; }
    int GetHeight() const { return height; }
    int GetDpi() const { return dpi; }
    int GetRotation() const { return rotation; }
    int GetRefreshRate() const { return 60; }
    DisplayId GetDisplayId() const { return 0; }
    float GetXDpi() const { return dpi; }
    float GetYDpi() const { return dpi; }
    float GetVirtualPixelRatio() const { return dpi / 160.f; }
    DisplayState GetDisplayState() const { return DisplayState::ON; }
    std::vector<uint32_t> GetSupportedRefreshRate() const { return {60}; }
    std::vector<uint32_t> GetColorSpaces() const { return {0}; }
    std::vector<uint32_t> GetHdrFormats() const { return {0}; }
};

inline DisplayInfo portrait{1080, 2400, 480, 0};
inline DisplayInfo landscape{2400, 1080, 400, 1};
inline DisplayInfo upsideDown{1080, 2400, 480, 2};
inline int reads = 0;
inline bool invert = false;

struct CutoutInfo { std::vector<DMRect> GetBoundingRects() const { return {}; } };
struct Display {
    DisplayInfo* info = nullptr;
    DisplayInfo* GetDisplayInfoWithCache() const { return info; }
    DisplayInfo* GetDisplayInfo() const { return info; }
    CutoutInfo* GetCutoutInfo(DisplayInfo*) const { return nullptr; }
    DMError GetSupportedColorSpaces(std::vector<uint32_t>&) { return DMError::DM_FAILURE; }
    DMError GetSupportedHDRFormats(std::vector<uint32_t>&) { return DMError::DM_FAILURE; }
    DMError GetAvailableArea(DMRect&) { return DMError::DM_FAILURE; }
    DMError GetRoundedCorner(std::vector<RoundedCorner>&) { return DMError::DM_FAILURE; }
};

class DisplayManager {
public:
    class IDisplayListener {
    public:
        virtual ~IDisplayListener() = default;
        virtual void OnCreate(DisplayId) = 0;
        virtual void OnChange(DisplayId) = 0;
        virtual void OnDestroy(DisplayId) = 0;
    };
    static DisplayManager& GetInstance() {
        static DisplayManager instance;
        return instance;
    }
    DMError RegisterDisplayListener(IDisplayListener*) { return DMError::DM_FAILURE; }
    Display* GetDefaultDisplaySync() {
        // Listener failure enables production's bypass. Rotate between two OH
        // requests, preserving the first DisplayInfo object's published values.
        ++reads;
        display.info = reads == 1 ? &portrait : (invert ? &upsideDown : &landscape);
        return &display;
    }
private:
    Display display;
};
}

}

namespace oh_adapter {
class AdapterBridge {
public:
    static AdapterBridge& getInstance() {
        static AdapterBridge instance;
        return instance;
    }
    JNIEnv* getEnv() { return nullptr; }
};
inline void AdapterNonceBump(const char*, const char*) {}
inline void AdapterNonceDisable(const char*, const char*) {}
}
