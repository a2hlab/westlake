/*
 * oh_input_bridge.cpp
 *
 * Native input event bridge implementation.
 *
 * Publishes Android input events into the server side of a real AOSP
 * InputChannel pair via AOSP's own InputPublisher (libinput).  ViewRootImpl's
 * InputConsumer reads the client side on the main Looper.
 *
 * Direction 2 (design Input_Adapter_design_v2 6.6): the adapter owns NO
 * InputMessage wire struct.  Direction 1 hand-marshalled the bytes because
 * both ends of the channel were adapter code and only had to agree with each
 * other; in direction 2 the reading end is the real AOSP InputConsumer, so
 * hand-marshalling would mean permanently tracking AOSP's struct layout with
 * a failure mode that is invisible at build time.  Encoding is handed back to
 * AOSP; this file only converts OH MMI semantics to AOSP call arguments.
 */
#include "oh_input_bridge.h"

#include <android/log.h>
#include <sys/socket.h>
#include <unistd.h>
#include <poll.h>
#include <cerrno>
#include <cstring>
#include <ctime>
#include <algorithm>
#include <variant>
#include <chrono>
#include <vector>

// AOSP input transport: the encoder lives here, not in this file.
// InputTransport.h brings in android-base/result.h for receiveConsumerResponse.
#include <android/keycodes.h>
#include <input/Input.h>
#include <input/InputTransport.h>
#include <ui/Transform.h>

// OH MMI inner_api headers — pulled in here only (forward-decl'd in .h)
#include "axis_event.h"
#include "event_handler.h"
#include "event_runner.h"
#include "i_input_event_consumer.h"
#include "input_manager.h"
#include "key_event.h"
#include "pointer_event.h"

#define LOG_TAG "OH_InputBridge"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

// Android InputMessage constants (from InputTransport.h)
// These must match the AOSP InputMessage struct layout
namespace {

// Source and action constants now come from AOSP's own headers
// (<input/Input.h> -> <android/input.h>): AINPUT_SOURCE_*, AMOTION_EVENT_*,
// MAX_POINTERS, android::ToolType.  The adapter-local copies that
// used to live here were removed together with the hand-marshalled wire
// structs -- keeping private duplicates of AOSP constants is the same class
// of drift the wire structs had.

// OH MMI InputEvent::SOURCE_TYPE_* -> AOSP AINPUT_SOURCE_*.
// OH values: input_event.h:172-223.  Unmapped sources fall back to
// TOUCHSCREEN (this bridge is only reached for window-targeted pointer
// events) and say so in the log rather than silently claiming a source.
inline int32_t mapOhSourceToAndroid(int32_t ohSource) {
    switch (ohSource) {
        case 1:  return AINPUT_SOURCE_MOUSE;        // SOURCE_TYPE_MOUSE
        case 2:  return AINPUT_SOURCE_TOUCHSCREEN;  // SOURCE_TYPE_TOUCHSCREEN
        case 3:  return AINPUT_SOURCE_TOUCHPAD;     // SOURCE_TYPE_TOUCHPAD
        case 4:  return AINPUT_SOURCE_JOYSTICK;     // SOURCE_TYPE_JOYSTICK
        default: return AINPUT_SOURCE_TOUCHSCREEN;
    }
}

// OH MMI PointerEvent::TOOL_TYPE_* (pointer_event.h:488-559) -> AOSP ToolType
// raw value.  OH has finer-grained stylus variants than AOSP; they all fold
// into STYLUS, which is AOSP's only stylus-class tool type.
inline int32_t mapOhToolTypeToAndroid(int32_t ohToolType) {
    switch (ohToolType) {
        case 0:  return AMOTION_EVENT_TOOL_TYPE_FINGER;  // FINGER
        case 1:                                          // PEN
        case 3:                                          // BRUSH
        case 4:                                          // PENCIL
        case 5:  return AMOTION_EVENT_TOOL_TYPE_STYLUS;  // AIRBRUSH
        case 2:  return AMOTION_EVENT_TOOL_TYPE_ERASER;  // RUBBER
        case 6:  return AMOTION_EVENT_TOOL_TYPE_MOUSE;   // MOUSE
        case 10: return AMOTION_EVENT_TOOL_TYPE_PALM;    // PALM
        default: return AMOTION_EVENT_TOOL_TYPE_FINGER;  // KNUCKLE/LENS/TOUCHPAD/THP
    }
}

// OH MMI keyCode (oh-kit/mmi key_event.cpp) -> Android AKEYCODE_* (<android/keycodes.h>).
// The numeric values differ between OH MMI and Android, so unmapped codes return -1
// and are dropped rather than landing on the wrong Android key.
inline int32_t mapOhKeyCodeToAndroid(int32_t ohKeyCode) {
    // Contiguous ranges verified against OHOS key_event.cpp:
    //   KEYCODE_0..KEYCODE_9 (2000..2009) -> AKEYCODE_0..AKEYCODE_9 (7..16)
    //   KEYCODE_A..KEYCODE_Z (2017..2042) -> AKEYCODE_A..AKEYCODE_Z (29..54)
    //   KEYCODE_F1..KEYCODE_F12 (2090..2101) -> AKEYCODE_F1..AKEYCODE_F12 (131..142)
    //   KEYCODE_NUMPAD_0..KEYCODE_NUMPAD_9 (2103..2112) -> AKEYCODE_NUMPAD_0..AKEYCODE_NUMPAD_9 (144..153)
    if (ohKeyCode >= 2000 && ohKeyCode <= 2009) {
        return AKEYCODE_0 + (ohKeyCode - 2000);
    }
    if (ohKeyCode >= 2017 && ohKeyCode <= 2042) {
        return AKEYCODE_A + (ohKeyCode - 2017);
    }
    if (ohKeyCode >= 2090 && ohKeyCode <= 2101) {
        return AKEYCODE_F1 + (ohKeyCode - 2090);
    }
    if (ohKeyCode >= 2103 && ohKeyCode <= 2112) {
        return AKEYCODE_NUMPAD_0 + (ohKeyCode - 2103);
    }
    switch (ohKeyCode) {
        // System / navigation / call / media / volume (OH 1..23)
        case 1:    return AKEYCODE_HOME;
        case 2:    return AKEYCODE_BACK;
        case 3:    return AKEYCODE_CALL;
        case 4:    return AKEYCODE_ENDCALL;
        case 5:    return AKEYCODE_CLEAR;
        case 6:    return AKEYCODE_HEADSETHOOK;
        case 7:    return AKEYCODE_FOCUS;
        case 8:    return AKEYCODE_NOTIFICATION;
        case 9:    return AKEYCODE_SEARCH;
        case 10:   return AKEYCODE_MEDIA_PLAY_PAUSE;
        case 11:   return AKEYCODE_MEDIA_STOP;
        case 12:   return AKEYCODE_MEDIA_NEXT;
        case 13:   return AKEYCODE_MEDIA_PREVIOUS;
        case 14:   return AKEYCODE_MEDIA_REWIND;
        case 15:   return AKEYCODE_MEDIA_FAST_FORWARD;
        case 16:   return AKEYCODE_VOLUME_UP;
        case 17:   return AKEYCODE_VOLUME_DOWN;
        case 18:   return AKEYCODE_POWER;
        case 19:   return AKEYCODE_CAMERA;
        case 22:   return AKEYCODE_VOLUME_MUTE;
        case 23:   return AKEYCODE_MUTE;
        // D-pad & keypad symbols (OH 2010..2016)
        case 2010: return AKEYCODE_STAR;
        case 2011: return AKEYCODE_POUND;
        case 2012: return AKEYCODE_DPAD_UP;
        case 2013: return AKEYCODE_DPAD_DOWN;
        case 2014: return AKEYCODE_DPAD_LEFT;
        case 2015: return AKEYCODE_DPAD_RIGHT;
        case 2016: return AKEYCODE_DPAD_CENTER;
        // Punctuation, whitespace, editing, modifiers (OH 2043..2089)
        case 2043: return AKEYCODE_COMMA;
        case 2044: return AKEYCODE_PERIOD;
        case 2045: return AKEYCODE_ALT_LEFT;
        case 2046: return AKEYCODE_ALT_RIGHT;
        case 2047: return AKEYCODE_SHIFT_LEFT;
        case 2048: return AKEYCODE_SHIFT_RIGHT;
        case 2049: return AKEYCODE_TAB;
        case 2050: return AKEYCODE_SPACE;
        case 2051: return AKEYCODE_SYM;
        case 2052: return AKEYCODE_EXPLORER;
        case 2053: return AKEYCODE_ENVELOPE;
        case 2054: return AKEYCODE_ENTER;
        case 2055: return AKEYCODE_DEL;
        case 2056: return AKEYCODE_GRAVE;
        case 2057: return AKEYCODE_MINUS;
        case 2058: return AKEYCODE_EQUALS;
        case 2059: return AKEYCODE_LEFT_BRACKET;
        case 2060: return AKEYCODE_RIGHT_BRACKET;
        case 2061: return AKEYCODE_BACKSLASH;
        case 2062: return AKEYCODE_SEMICOLON;
        case 2063: return AKEYCODE_APOSTROPHE;
        case 2064: return AKEYCODE_SLASH;
        case 2065: return AKEYCODE_AT;
        case 2066: return AKEYCODE_PLUS;
        case 2067: return AKEYCODE_MENU;
        case 2068: return AKEYCODE_PAGE_UP;
        case 2069: return AKEYCODE_PAGE_DOWN;
        case 2070: return AKEYCODE_ESCAPE;
        case 2071: return AKEYCODE_FORWARD_DEL;
        case 2072: return AKEYCODE_CTRL_LEFT;
        case 2073: return AKEYCODE_CTRL_RIGHT;
        case 2074: return AKEYCODE_CAPS_LOCK;
        case 2075: return AKEYCODE_SCROLL_LOCK;
        case 2076: return AKEYCODE_META_LEFT;
        case 2077: return AKEYCODE_META_RIGHT;
        case 2078: return AKEYCODE_FUNCTION;
        case 2079: return AKEYCODE_SYSRQ;
        case 2080: return AKEYCODE_BREAK;
        case 2081: return AKEYCODE_MOVE_HOME;
        case 2082: return AKEYCODE_MOVE_END;
        case 2083: return AKEYCODE_INSERT;
        case 2084: return AKEYCODE_FORWARD;
        case 2085: return AKEYCODE_MEDIA_PLAY;
        case 2086: return AKEYCODE_MEDIA_PAUSE;
        case 2087: return AKEYCODE_MEDIA_CLOSE;
        case 2088: return AKEYCODE_MEDIA_EJECT;
        case 2089: return AKEYCODE_MEDIA_RECORD;
        // Numpad & lock keys (OH 2102, 2113..2122)
        case 2102: return AKEYCODE_NUM_LOCK;
        case 2113: return AKEYCODE_NUMPAD_DIVIDE;
        case 2114: return AKEYCODE_NUMPAD_MULTIPLY;
        case 2115: return AKEYCODE_NUMPAD_SUBTRACT;
        case 2116: return AKEYCODE_NUMPAD_ADD;
        case 2117: return AKEYCODE_NUMPAD_DOT;
        case 2118: return AKEYCODE_NUMPAD_COMMA;
        case 2119: return AKEYCODE_NUMPAD_ENTER;
        case 2120: return AKEYCODE_NUMPAD_EQUALS;
        case 2121: return AKEYCODE_NUMPAD_LEFT_PAREN;
        case 2122: return AKEYCODE_NUMPAD_RIGHT_PAREN;
        // Gamepad buttons (OH 2301..2315)
        case 2301: return AKEYCODE_BUTTON_A;
        case 2302: return AKEYCODE_BUTTON_B;
        case 2303: return AKEYCODE_BUTTON_C;
        case 2304: return AKEYCODE_BUTTON_X;
        case 2305: return AKEYCODE_BUTTON_Y;
        case 2306: return AKEYCODE_BUTTON_Z;
        case 2307: return AKEYCODE_BUTTON_L1;
        case 2308: return AKEYCODE_BUTTON_R1;
        case 2309: return AKEYCODE_BUTTON_L2;
        case 2310: return AKEYCODE_BUTTON_R2;
        case 2311: return AKEYCODE_BUTTON_SELECT;
        case 2312: return AKEYCODE_BUTTON_START;
        case 2313: return AKEYCODE_BUTTON_MODE;
        case 2314: return AKEYCODE_BUTTON_THUMBL;
        case 2315: return AKEYCODE_BUTTON_THUMBR;
        default:   return -1;  // unmapped -> drop
    }
}

inline int32_t computeAndroidMetaState(const std::vector<int32_t>& pressedOhKeys) {
    int32_t meta = AMETA_NONE;
    for (int32_t k : pressedOhKeys) {
        switch (k) {
            case 2045: meta |= AMETA_ALT_ON | AMETA_ALT_LEFT_ON; break;
            case 2046: meta |= AMETA_ALT_ON | AMETA_ALT_RIGHT_ON; break;
            case 2047: meta |= AMETA_SHIFT_ON | AMETA_SHIFT_LEFT_ON; break;
            case 2048: meta |= AMETA_SHIFT_ON | AMETA_SHIFT_RIGHT_ON; break;
            case 2072: meta |= AMETA_CTRL_ON | AMETA_CTRL_LEFT_ON; break;
            case 2073: meta |= AMETA_CTRL_ON | AMETA_CTRL_RIGHT_ON; break;
            case 2074: meta |= AMETA_CAPS_LOCK_ON; break;
            case 2075: meta |= AMETA_SCROLL_LOCK_ON; break;
            case 2076: meta |= AMETA_META_ON | AMETA_META_LEFT_ON; break;
            case 2077: meta |= AMETA_META_ON | AMETA_META_RIGHT_ON; break;
            case 2078: meta |= AMETA_FUNCTION_ON; break;
            case 2102: meta |= AMETA_NUM_LOCK_ON; break;
            default: break;
        }
    }
    return meta;
}

// Pure decision helper for OH -> Android KeyEvent DOWN/UP pairing (r5z).
// OHOS 7.0 MMI / SceneBoard frequently intercepts KEY_ACTION_DOWN for
// KEYCODE_BACK (uinput -K -d 2 -u 2 and hardware back) and delivers only
// KEY_ACTION_UP to the window consumer. Android Activity.onKeyUp() fires
// onBackPressed() only when event.isTracking() is true, which requires a
// preceding ACTION_DOWN with matching downTime. When an unpaired BACK UP
// arrives (backDownNs <= 0), synthesize the missing DOWN first; when a real
// DOWN already arrived (backDownNs > 0), consume it cleanly without doubling.
struct KeyPublishPlan {
    bool synthesizeDown;
    int64_t downTimeNs;
};

inline KeyPublishPlan planKeyPublish(int32_t androidKeyCode, int32_t androidAction,
                                     int64_t eventTimeNs, int64_t& keyDownNs,
                                     int64_t& backDownNs) {
    if (androidKeyCode == AKEYCODE_BACK) {
        if (androidAction == 0 /* ACTION_DOWN */) {
            backDownNs = eventTimeNs;
            return {false, eventTimeNs};
        }
        if (backDownNs > 0) {
            int64_t dt = backDownNs;
            backDownNs = 0;
            return {false, dt};
        }
        return {true, eventTimeNs};
    }
    if (androidAction == 0 /* ACTION_DOWN */) {
        keyDownNs = eventTimeNs;
        return {false, eventTimeNs};
    }
    int64_t dt = (keyDownNs > 0) ? keyDownNs : eventTimeNs;
    keyDownNs = 0;
    return {false, dt};
}

inline int64_t monotonicNowNs() {
    struct timespec ts {};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return static_cast<int64_t>(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
}

}  // anonymous namespace

namespace oh_adapter {

static void eraseSessionGestureState(int32_t sessionId);

OHInputBridge& OHInputBridge::getInstance() {
    static OHInputBridge instance;
    return instance;
}

void OHInputBridge::registerInputChannel(int32_t sessionId,
                                        std::unique_ptr<android::InputChannel> channel) {
    std::lock_guard<std::mutex> lock(mutex_);

    if (!channel) {
        LOGE("registerInputChannel: session=%{public}d got a null InputChannel", sessionId);
        return;
    }

    const std::string name = channel->getName();
    const int fd = channel->getFd();   // AOSP 17: plain int
    SessionInput& session = sessions_[sessionId];
    // One publisher per channel.  It owns the channel and the encoding; the
    // adapter never writes to the fd directly (design 6.6.3).
    session.publisher = std::make_shared<android::InputPublisher>(std::move(channel));
    session.seq = 0;

    LOGI("Registered input channel: session=%{public}d name=%{public}s fd=%{public}d",
         sessionId, name.c_str(), fd);
}

void OHInputBridge::unregisterInputChannel(int32_t sessionId) {
    {
        std::lock_guard<std::mutex> lock(mutex_);

        auto it = sessions_.find(sessionId);
        if (it != sessions_.end()) {
            // Dropping the publisher closes the server-side channel it owns (the
            // native channel was extracted from the Java object at registration).
            LOGI("Unregistered input channel: session=%{public}d", sessionId);
            sessions_.erase(it);
        }
    }
    eraseSessionGestureState(sessionId);
}

void OHInputBridge::registerOHInputFd(int32_t sessionId, int ohInputFd) {
    std::lock_guard<std::mutex> lock(mutex_);

    auto it = sessions_.find(sessionId);
    if (it != sessions_.end()) {
        it->second.ohInputFd = ohInputFd;
        LOGI("Registered OH input fd: session=%{public}d, ohFd=%{public}d", sessionId, ohInputFd);
    }

    // Start monitoring thread if not already running
    if (!monitoring_.load()) {
        monitoring_ = true;
        monitorThread_ = std::thread(&OHInputBridge::monitorOHInputEvents, this);
        monitorThread_.detach();
    }
}

// Finished replies kept per session for awaitFinished.
constexpr size_t kMaxKeptFinished = 64;

uint32_t OHInputBridge::nextSeq(SessionInput& session) {
    // AOSP rejects seq == 0 outright (InputTransport.cpp:627-630), so the
    // wrap-around case has to skip it rather than merely being unlikely.
    session.seq++;
    if (session.seq == 0) session.seq = 1;
    return session.seq;
}

void OHInputBridge::drainConsumerResponses(int32_t sessionId, SessionInput& session) {
    if (!session.publisher) return;
    // Read until the socket is empty.  Any error (including EAGAIN when there
    // is nothing left) ends the loop -- receiveConsumerResponse reports it
    // through Result rather than throwing, which suits -fno-exceptions.
    for (;;) {
        android::base::Result<android::InputPublisher::ConsumerResponse> r =
                session.publisher->receiveConsumerResponse();
        if (!r.ok()) break;
        if (const auto* fin = std::get_if<android::InputPublisher::Finished>(&(*r))) {
            LOGD("ACK session=%{public}d seq=%{public}u handled=%{public}d", sessionId, fin->seq, fin->handled ? 1 : 0);
            // Kept for awaitFinished (bounded: seqs grow, so the oldest go first).
            session.finished[fin->seq] = fin->handled;
            while (session.finished.size() > kMaxKeptFinished) {
                session.finished.erase(session.finished.begin());
            }
        } else if (const auto* tl = std::get_if<android::InputPublisher::Timeline>(&(*r))) {
            LOGD("ACK session=%{public}d timeline for eventId=%{public}d", sessionId, tl->inputEventId);
        }
    }
}

bool OHInputBridge::awaitFinished(int32_t sessionId, uint32_t seq, int32_t timeoutMs, bool* handled) {
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::milliseconds(timeoutMs);
    for (;;) {
        int fd = -1;
        {
            std::lock_guard<std::mutex> lock(mutex_);
            auto it = sessions_.find(sessionId);
            if (it == sessions_.end() || !it->second.publisher) {
                LOGE("awaitFinished: session %{public}d not found / no publisher", sessionId);
                return false;
            }
            SessionInput& session = it->second;
            drainConsumerResponses(sessionId, session);
            auto f = session.finished.find(seq);
            if (f != session.finished.end()) {
                if (handled != nullptr) *handled = f->second;
                session.finished.erase(f);
                return true;
            }
            fd = session.publisher->getChannel().getFd();
        }
        const auto now = std::chrono::steady_clock::now();
        if (now >= deadline) {
            return false;
        }
        const int remainMs = static_cast<int>(
            std::chrono::duration_cast<std::chrono::milliseconds>(deadline - now).count()) + 1;
        pollfd pfd { fd, POLLIN, 0 };
        (void)poll(&pfd, 1, remainMs);
    }
}

int32_t OHInputBridge::injectTouchEvent(int32_t sessionId, int32_t action, int32_t source,
                                        const TouchPointer* pointers, uint32_t pointerCount,
                                        int64_t downTime, int64_t eventTime, uint32_t* outSeq) {
    if (outSeq != nullptr) *outSeq = 0;
    std::lock_guard<std::mutex> lock(mutex_);

    auto it = sessions_.find(sessionId);
    if (it == sessions_.end()) {
        LOGE("injectTouchEvent: session %{public}d not found", sessionId);
        return -1;
    }
    SessionInput& session = it->second;
    if (!session.publisher) {
        LOGE("injectTouchEvent: session %{public}d has no publisher", sessionId);
        return -1;
    }
    // AOSP's own precondition (InputTransport.cpp:632-637): reject here with a
    // named reason instead of letting it come back as an opaque BAD_VALUE.
    if (pointers == nullptr || pointerCount < 1 || pointerCount > MAX_POINTERS) {
        LOGE("injectTouchEvent: session %{public}d bad pointerCount=%{public}u", sessionId, pointerCount);
        return -1;
    }

    android::PointerProperties props[MAX_POINTERS];
    android::PointerCoords coords[MAX_POINTERS];
    for (uint32_t i = 0; i < pointerCount; i++) {
        props[i].clear();
        props[i].id = pointers[i].id;
        props[i].toolType = static_cast<android::ToolType>(pointers[i].toolType);

        coords[i].clear();
        coords[i].setAxisValue(AMOTION_EVENT_AXIS_X, pointers[i].x);
        coords[i].setAxisValue(AMOTION_EVENT_AXIS_Y, pointers[i].y);
        coords[i].setAxisValue(AMOTION_EVENT_AXIS_PRESSURE, pointers[i].pressure);
    }

    drainConsumerResponses(sessionId, session);

    // Identity transforms: OH already hands us window-relative coordinates, so
    // a second transform would double-apply.  Argument order and meaning follow
    // AOSP's own caller, InputDispatcher::publishMotionEvent
    // (InputDispatcher.cpp:3535-3548).  hmac stays zeroed -- it is
    // InputDispatcher's signature over the event and this process is not
    // InputDispatcher; the consumer does not require it.
    const android::ui::Transform identity;
    const std::array<uint8_t, 32> hmac{};
    const uint32_t seq = nextSeq(session);

    android::status_t st = session.publisher->publishMotionEvent(
            seq, android::InputEvent::nextId(),
            /*deviceId=*/0, source, android::ui::LogicalDisplayId::DEFAULT, hmac, action,
            /*actionButton=*/0, /*flags=*/0,   // AOSP 17 dropped edgeFlags
            /*metaState=*/0, /*buttonState=*/0,
            android::MotionClassification::NONE, identity,
            /*xPrecision=*/1.0f, /*yPrecision=*/1.0f,
            /*xCursorPosition=*/android::AMOTION_EVENT_INVALID_CURSOR_POSITION,
            /*yCursorPosition=*/android::AMOTION_EVENT_INVALID_CURSOR_POSITION,
            identity, downTime, eventTime, pointerCount, props, coords);

    if (st != android::OK) {
        LOGE("injectTouchEvent: publishMotionEvent session=%{public}d seq=%{public}u action=0x%{public}x rc=%{public}d",
             sessionId, seq, action, st);
        return -1;
    }
    LOGD("injectTouchEvent: session=%{public}d seq=%{public}u action=0x%{public}x pointers=%{public}u",
         sessionId, seq, action, pointerCount);
    if (outSeq != nullptr) *outSeq = seq;
    return 0;
}

int32_t OHInputBridge::injectKeyEvent(int32_t sessionId, int32_t action,
                                       int32_t keyCode, int32_t metaState,
                                       int64_t downTime, int64_t eventTime, uint32_t* outSeq) {
    if (outSeq != nullptr) *outSeq = 0;
    std::lock_guard<std::mutex> lock(mutex_);

    auto it = sessions_.find(sessionId);
    if (it == sessions_.end()) {
        LOGE("injectKeyEvent: session %{public}d not found", sessionId);
        return -1;
    }
    SessionInput& session = it->second;
    if (!session.publisher) {
        LOGE("injectKeyEvent: session %{public}d has no publisher", sessionId);
        return -1;
    }

    drainConsumerResponses(sessionId, session);

    const std::array<uint8_t, 32> hmac{};
    const uint32_t seq = nextSeq(session);

    // deviceId = -1 is KeyCharacterMap.VIRTUAL_KEYBOARD: a synthetic source
    // with a guaranteed built-in keymap, so ViewRootImpl does not try to load
    // a physical device's KeyCharacterMap for a key this bridge synthesised.
    android::status_t st = session.publisher->publishKeyEvent(
            seq, android::InputEvent::nextId(),
            /*deviceId=*/-1, AINPUT_SOURCE_KEYBOARD, android::ui::LogicalDisplayId::DEFAULT, hmac,
            action, /*flags=*/0, keyCode, /*scanCode=*/0, metaState,
            /*repeatCount=*/0, downTime, eventTime);

    if (st != android::OK) {
        LOGE("injectKeyEvent: publishKeyEvent session=%{public}d seq=%{public}u keyCode=%{public}d rc=%{public}d",
             sessionId, seq, keyCode, st);
        return -1;
    }
    LOGI("injectKeyEvent: session=%{public}d seq=%{public}u action=%{public}d keyCode=%{public}d published",
         sessionId, seq, action, keyCode);
    if (outSeq != nullptr) *outSeq = seq;
    return 0;
}

void OHInputBridge::monitorOHInputEvents() {
    LOGI("OH input monitor thread started");

    while (monitoring_.load()) {
        std::vector<pollfd> fds;
        std::vector<int32_t> sessionIds;

        {
            std::lock_guard<std::mutex> lock(mutex_);
            for (auto& pair : sessions_) {
                if (pair.second.ohInputFd >= 0 && pair.second.publisher) {
                    pollfd pfd;
                    pfd.fd = pair.second.ohInputFd;
                    pfd.events = POLLIN;
                    pfd.revents = 0;
                    fds.push_back(pfd);
                    sessionIds.push_back(pair.first);
                }
            }
        }

        if (fds.empty()) {
            // No OH input fds to monitor yet, sleep briefly
            usleep(100000); // 100ms
            continue;
        }

        int ret = poll(fds.data(), fds.size(), 100 /* timeout_ms */);
        if (ret <= 0) continue;

        for (size_t i = 0; i < fds.size(); i++) {
            if (fds[i].revents & POLLIN) {
                /*
                 * Read OH input event and convert to Android MotionEvent.
                 *
                 * OH PointerEvent format (from MultiModal Input framework):
                 * - action: DOWN/UP/MOVE
                 * - pointerId, x, y, pressure
                 * - timestamp
                 *
                 * Phase 2: Parse the actual OH MMI event format here.
                 * Phase 1: The monitoring thread is set up but real OH
                 * event parsing depends on the actual OH MMI binary format.
                 */
                uint8_t buf[4096];
                ssize_t nread = read(fds[i].fd, buf, sizeof(buf));
                if (nread > 0) {
                    LOGD("OH input event received: session=%{public}d, %{public}zd bytes",
                         sessionIds[i], nread);
                    // Phase 2: Parse OH event format and call injectTouchEvent()
                }
            }
        }
    }

    LOGI("OH input monitor thread stopped");
}

// ============================================================
// OhMmiInputConsumer — bridges OH MMI events to Android InputChannel
//
// Implements OHOS::MMI::IInputEventConsumer. The MMI service holds a
// shared_ptr to this object (kept alive on the bridge side via
// OHInputBridge::mmiConsumer_) and dispatches each OH input event to one of
// the three OnInputEvent overloads on the registered EventHandler thread.
//
// Pointer events are converted to Android MotionEvent semantics and forwarded
// to OHInputBridge::injectTouchEvent, which writes a binary Android
// InputMessage to the InputChannel server fd; ViewRootImpl's
// WindowInputEventReceiver reads from the client end and dispatches up the
// View tree (HelloWorld's Button.OnClickListener.onClick eventually fires).
//
// Key / Axis events stay Phase 1 stub for now (see §3.3.5 KeyEvent path).
//
// See doc/Input_Adapter_design.html §3.3.5 for design rationale.
// ============================================================
// Per-session gesture state for the OH -> Android conversion.  It used to be
// thread_local on the MMI runner thread; the SceneBoard event channel now
// feeds the same conversion from binder threads (different thread per call),
// so the state lives per session behind its own mutex.  Lock order:
// g_gestureMutex before OHInputBridge::mutex_ (taken inside inject*).
struct GestureState {
    int64_t keyDownNs = 0;          // DOWN timestamp the matching non-BACK key UP must carry
    int64_t backDownNs = 0;         // DOWN timestamp for KEYCODE_BACK (tracked independently, r5z)
    int64_t gestureDownNs = 0;      // gesture-level downTime (AOSP semantics)
    int32_t slotOhId[32] = {};      // android pointer id -> OH pointer id
    uint32_t slotInUse = 0;         // bit i <=> android id i live
};
std::mutex g_gestureMutex;
std::unordered_map<int32_t, GestureState> g_gesture;

static void eraseSessionGestureState(int32_t sessionId) {
    std::lock_guard<std::mutex> lock(g_gestureMutex);
    g_gesture.erase(sessionId);
}

// OH KeyEvent -> Android KeyEvent published into sessionId's channel.
// Returns 0 when published, 1 when deliberately dropped (non DOWN/UP action,
// unmapped key), negative on publish failure.
int32_t ConvertAndPublishKey(int32_t sessionId, const std::shared_ptr<OHOS::MMI::KeyEvent>& keyEvent,
                             uint32_t* outSeq)
{
    if (outSeq != nullptr) *outSeq = 0;
    const int32_t ohKeyCode = keyEvent->GetKeyCode();
    const int32_t ohAction  = keyEvent->GetKeyAction();

    // OH KeyAction -> Android KeyEvent action.
    //   OH: CANCEL=1, DOWN=2, UP=3      AOSP: ACTION_DOWN=0, ACTION_UP=1
    int32_t androidAction;
    if (ohAction == OHOS::MMI::KeyEvent::KEY_ACTION_DOWN) {
        androidAction = 0;
    } else if (ohAction == OHOS::MMI::KeyEvent::KEY_ACTION_UP) {
        androidAction = 1;
    } else {
        LOGI("KeyEvent: ohKeyCode=%{public}d ohAction=%{public}d not DOWN/UP, drop", ohKeyCode, ohAction);
        return 1;
    }

    const int32_t androidKeyCode = mapOhKeyCodeToAndroid(ohKeyCode);
    if (androidKeyCode < 0) {
        LOGI("KeyEvent: ohKeyCode=%{public}d unmapped, drop", ohKeyCode);
        return 1;
    }

    // OH timestamps are microseconds; Android InputMessage expects ns.
    int64_t eventTimeNs = keyEvent->GetActionTime() * 1000LL;
    if (eventTimeNs <= 0) {
        eventTimeNs = monotonicNowNs();
    }
    KeyPublishPlan plan;
    {
        std::lock_guard<std::mutex> lock(g_gestureMutex);
        GestureState& g = g_gesture[sessionId];
        plan = planKeyPublish(androidKeyCode, androidAction, eventTimeNs, g.keyDownNs, g.backDownNs);
    }

    const int32_t androidMetaState = computeAndroidMetaState(keyEvent->GetPressedKeys());
    if (plan.synthesizeDown) {
        LOGI("KeyEvent: session=%{public}d unpaired KEYCODE_BACK UP -> synthesizing paired DOWN "
             "down=%{public}lldns", sessionId, (long long)plan.downTimeNs);
        int32_t downRc = OHInputBridge::getInstance().injectKeyEvent(
            sessionId, /*action=*/0, androidKeyCode, androidMetaState,
            plan.downTimeNs, plan.downTimeNs, nullptr);
        if (downRc != 0) {
            LOGE("KeyEvent: session=%{public}d synthetic KEYCODE_BACK DOWN failed rc=%{public}d",
                 sessionId, downRc);
            return downRc;
        }
    }
    LOGI("KeyEvent: session=%{public}d ohKey=%{public}d->android=%{public}d "
         "ohAction=%{public}d->%{public}d meta=0x%{public}x down=%{public}lldns evt=%{public}lldns",
         sessionId, ohKeyCode, androidKeyCode, ohAction, androidAction, androidMetaState,
         (long long)plan.downTimeNs, (long long)eventTimeNs);

    return OHInputBridge::getInstance().injectKeyEvent(
        sessionId, androidAction, androidKeyCode, androidMetaState,
        plan.downTimeNs, eventTimeNs, outSeq);
}

// OH PointerEvent -> Android MotionEvent published into sessionId's channel.
// Returns 0 when published, 1 when deliberately dropped, negative on failure.
int32_t ConvertAndPublishPointer(int32_t sessionId, const std::shared_ptr<OHOS::MMI::PointerEvent>& pointerEvent)
{
    // Full pointer set of the gesture.  AOSP identifies a pointer by its
    // INDEX in this array -- ACTION_POINTER_DOWN / ACTION_POINTER_UP carry
    // that index in bits 8..15 -- so the order must stay stable across the
    // events of one gesture.  Sorting by pointer id gives that for free.
    std::vector<int32_t> ids = pointerEvent->GetPointerIds();
    if (ids.empty()) {
        LOGE("PointerEvent: empty pointer set, drop");
        return 1;
    }
    std::sort(ids.begin(), ids.end());
    if (ids.size() > MAX_POINTERS) {
        LOGE("PointerEvent: %{public}zu pointers > AOSP MAX_POINTERS=%{public}zu, truncating",
             ids.size(), static_cast<size_t>(MAX_POINTERS));
        ids.resize(MAX_POINTERS);
    }

    // Which pointer this event is about, expressed as an index into `ids`.
    const int32_t changedId = pointerEvent->GetPointerId();
    size_t changedIndex = 0;
    bool changedFound = false;
    for (size_t i = 0; i < ids.size(); i++) {
        if (ids[i] == changedId) { changedIndex = i; changedFound = true; break; }
    }
    if (!changedFound) {
        // Guessing an index would deliver the action against the wrong
        // finger, which is worse than dropping and saying so.
        LOGE("PointerEvent: changed pointer %{public}d absent from pointer set, drop", changedId);
        return 1;
    }

    // OH MMI PointerEvent::POINTER_ACTION_* -> Android MotionEvent action.
    // OH has no separate multi-pointer action: DOWN/UP describe whichever
    // pointer changed, and the distinction between the first finger and a
    // later one is carried by the pointer count.  AOSP splits them into
    // ACTION_DOWN vs ACTION_POINTER_DOWN (+ index), so the split is made here.
    const int32_t ohAction = pointerEvent->GetPointerAction();
    const bool multi = ids.size() > 1;
    const int32_t indexBits =
            static_cast<int32_t>(changedIndex) << AMOTION_EVENT_ACTION_POINTER_INDEX_SHIFT;
    int32_t androidAction = -1;
    switch (ohAction) {
        case OHOS::MMI::PointerEvent::POINTER_ACTION_DOWN:
            androidAction = multi ? (AMOTION_EVENT_ACTION_POINTER_DOWN | indexBits)
                                  : AMOTION_EVENT_ACTION_DOWN;
            break;
        case OHOS::MMI::PointerEvent::POINTER_ACTION_UP:
            androidAction = multi ? (AMOTION_EVENT_ACTION_POINTER_UP | indexBits)
                                  : AMOTION_EVENT_ACTION_UP;
            break;
        case OHOS::MMI::PointerEvent::POINTER_ACTION_MOVE:
            androidAction = AMOTION_EVENT_ACTION_MOVE;
            break;
        case OHOS::MMI::PointerEvent::POINTER_ACTION_CANCEL:
            androidAction = AMOTION_EVENT_ACTION_CANCEL;
            break;
        default:
            LOGD("PointerEvent: unhandled OH action=%{public}d, drop", ohAction);
            return 1;
    }

    std::lock_guard<std::mutex> gestureLock(g_gestureMutex);
    GestureState& g = g_gesture[sessionId];

    // Android caps MotionEvent pointer ids at MAX_POINTER_ID (31):
    // InputConsumer::updateTouchState tracks them in a BitSet32, and libinput's
    // integer sanitizer aborts the process on the 1<<id shift when an id
    // exceeds 31.  OH is free to pick larger ids (injected touches carry
    // pointerId 10000, observed SIGABRT 2026-08-14), so every OH id is
    // compact-mapped to the lowest free Android id for the lifetime of its
    // contact (Android's contract: an id stays stable while the finger is down).
    auto mapPointerId = [&g](int32_t ohId) -> int32_t {
        for (int32_t s = 0; s < 32; s++) {
            if ((g.slotInUse & (1u << s)) != 0 && g.slotOhId[s] == ohId) return s;
        }
        for (int32_t s = 0; s < 32; s++) {
            if ((g.slotInUse & (1u << s)) == 0) {
                g.slotInUse |= (1u << s);
                g.slotOhId[s] = ohId;
                if (ohId != s) {
                    LOGD("pointer id mapped: oh=%{public}d -> android=%{public}d", ohId, s);
                }
                return s;
            }
        }
        // 33rd concurrent contact cannot happen with MAX_POINTERS-limited
        // events; clamp keeps the value in-range rather than aborting.
        LOGE("pointer id slots exhausted, clamping oh id %{public}d to 31", ohId);
        return 31;
    };
    auto releasePointerId = [&g](int32_t ohId) {
        for (int32_t s = 0; s < 32; s++) {
            if ((g.slotInUse & (1u << s)) != 0 && g.slotOhId[s] == ohId) {
                g.slotInUse &= ~(1u << s);
                return;
            }
        }
    };

    // Per-pointer coordinates.  Window-relative X/Y (aligned with ArkUI
    // mmi_event_convertor.cpp:190-194); the published transform is identity,
    // so AOSP treats MotionEvent.getX/Y as window-relative.
    TouchPointer pts[MAX_POINTERS];
    uint32_t pointerCount = 0;
    for (size_t i = 0; i < ids.size(); i++) {
        OHOS::MMI::PointerEvent::PointerItem item;
        if (!pointerEvent->GetPointerItem(ids[i], item)) {
            // Dropping one pointer would shift every later index and make
            // the action's index bits point at the wrong finger, so the
            // whole event goes.
            LOGE("PointerEvent: GetPointerItem(%{public}d) failed, drop event", ids[i]);
            return 1;
        }
        // GetWindowXPos returns double for sub-pixel precision; fall back
        // to the integer accessor when sub-pixel data is unavailable.
        float x = static_cast<float>(item.GetWindowXPos());
        float y = static_cast<float>(item.GetWindowYPos());
        if (x == 0.0f && y == 0.0f) {
            x = static_cast<float>(item.GetWindowX());
            y = static_cast<float>(item.GetWindowY());
        }
        // Panels without pressure sensing report 0; AOSP expects a touching
        // pointer to carry non-zero pressure, so normalise to full.
        float pressure = static_cast<float>(item.GetPressure());
        if (pressure <= 0.0f) pressure = 1.0f;

        pts[pointerCount].id = mapPointerId(ids[i]);
        pts[pointerCount].toolType = mapOhToolTypeToAndroid(item.GetToolType());
        pts[pointerCount].x = x;
        pts[pointerCount].y = y;
        pts[pointerCount].pressure = pressure;
        pointerCount++;
    }

    // OH timestamps are microseconds; AOSP wants nanoseconds.
    const int64_t eventTimeNs = pointerEvent->GetActionTime() * 1000LL;

    // downTime is a GESTURE-level value in AOSP: the time of the initial
    // ACTION_DOWN, shared by every event of the gesture including later
    // fingers' ACTION_POINTER_DOWN.  OH's per-pointer PointerItem::GetDownTime
    // is only a fallback for a gesture whose opening DOWN was not seen here.
    // It has to be supplied at all: OH reports 0 on this device, and
    // ViewRootImpl compares (eventTime - downTime) against the long-press
    // timeout; a zero downTime makes every tap a long-press.
    int64_t downTimeNs;
    if (androidAction == AMOTION_EVENT_ACTION_DOWN) {
        g.gestureDownNs = eventTimeNs;
        downTimeNs = eventTimeNs;
    } else if (g.gestureDownNs > 0) {
        downTimeNs = g.gestureDownNs;
    } else {
        OHOS::MMI::PointerEvent::PointerItem changedItem;
        int64_t ohDownNs = 0;
        if (pointerEvent->GetPointerItem(changedId, changedItem)) {
            ohDownNs = changedItem.GetDownTime() * 1000LL;
        }
        downTimeNs = (ohDownNs > 0) ? ohDownNs : eventTimeNs;
    }
    // The gesture ends when the LAST pointer lifts or the stream is
    // cancelled; a multi-pointer UP only retires one finger.
    if (!multi && (androidAction == AMOTION_EVENT_ACTION_UP
                   || androidAction == AMOTION_EVENT_ACTION_CANCEL)) {
        g.gestureDownNs = 0;
    }

    const int32_t source = mapOhSourceToAndroid(pointerEvent->GetSourceType());

    LOGI("PointerEvent: session=%{public}d action=0x%{public}x (oh=%{public}d) pointers=%{public}u "
         "changedIdx=%{public}zu x=%{public}.1f y=%{public}.1f down=%{public}lldns evt=%{public}lldns",
         sessionId, androidAction, ohAction, pointerCount, changedIndex,
         pts[changedIndex].x, pts[changedIndex].y,
         (long long)downTimeNs, (long long)eventTimeNs);

    int32_t rc = OHInputBridge::getInstance().injectTouchEvent(
        sessionId, androidAction, source, pts, pointerCount, downTimeNs, eventTimeNs);

    // Retire id-mapping slots AFTER the event ships — the departing
    // pointer must still carry its mapped id inside this event.  One slot
    // on POINTER_UP, the whole table on the gesture-ending UP / CANCEL.
    const int32_t maskedAction = androidAction & AMOTION_EVENT_ACTION_MASK;
    if (maskedAction == AMOTION_EVENT_ACTION_POINTER_UP) {
        releasePointerId(changedId);
    } else if (maskedAction == AMOTION_EVENT_ACTION_UP
               || maskedAction == AMOTION_EVENT_ACTION_CANCEL) {
        g.slotInUse = 0;
    }
    return rc;
}

// Gesture edges of an OH pointer event for the stage T1 route latch: the first
// DOWN opens a gesture, the last pointer's UP or a CANCEL closes it.  OH keeps
// the lifting pointer in the set of its UP event, so "last" is a set of one.
static void PointerGestureEdges(const std::shared_ptr<OHOS::MMI::PointerEvent>& pointerEvent,
                                bool& gestureStart, bool& gestureEnd)
{
    const int32_t ohAction = pointerEvent->GetPointerAction();
    const size_t count = pointerEvent->GetPointerIds().size();
    gestureStart = (ohAction == OHOS::MMI::PointerEvent::POINTER_ACTION_DOWN && count <= 1);
    gestureEnd = (ohAction == OHOS::MMI::PointerEvent::POINTER_ACTION_CANCEL) ||
                 (ohAction == OHOS::MMI::PointerEvent::POINTER_ACTION_UP && count <= 1);
}

// ============================================================
// OhMmiInputConsumer — MMI direct delivery.  Routes each event by OH's own
// target-window decision, mirroring OH InputTransferStation::OnInputEvent
// (input_transfer_station.cpp:68 / :98): GetAgentWindowId() is the window OH
// delivered to, which is the session id (persistentId under SceneBoard).
// Stage T1: the session id then goes through the input route table
// (setInputRoute) to the task window that currently owns the session's input;
// pointer gestures keep the window latched at their first DOWN.
// ============================================================
class OhMmiInputConsumer : public OHOS::MMI::IInputEventConsumer {
public:
    OhMmiInputConsumer() = default;
    ~OhMmiInputConsumer() override = default;

    void OnInputEvent(std::shared_ptr<OHOS::MMI::KeyEvent> keyEvent) const override {
        LOGD("OnInputEvent(KeyEvent) ENTERED keyEvent=%{public}p", (void*)keyEvent.get());
        if (!keyEvent) return;
        int32_t sessionId = static_cast<int32_t>(keyEvent->GetAgentWindowId());
        // Key events resolve their route per event.
        const int32_t target = OHInputBridge::getInstance().resolveInputTarget(sessionId);
        if (!OHInputBridge::getInstance().isKnownSession(target)) {
            LOGD("OnInputEvent(KeyEvent): agentWindowId=%{public}d not an adapter window, drop", sessionId);
        } else {
            ConvertAndPublishKey(target, keyEvent, nullptr);
        }
        keyEvent->MarkProcessed();
    }

    void OnInputEvent(std::shared_ptr<OHOS::MMI::PointerEvent> pointerEvent) const override {
        if (!pointerEvent) return;
        int32_t sessionId = static_cast<int32_t>(pointerEvent->GetAgentWindowId());
        bool gestureStart = false;
        bool gestureEnd = false;
        PointerGestureEdges(pointerEvent, gestureStart, gestureEnd);
        const int32_t target =
            OHInputBridge::getInstance().resolvePointerTarget(sessionId, gestureStart, gestureEnd);
        if (!OHInputBridge::getInstance().isKnownSession(target)) {
            LOGD("OnInputEvent(PointerEvent): agentWindowId=%{public}d not an adapter window, drop", sessionId);
        } else {
            ConvertAndPublishPointer(target, pointerEvent);
        }
        pointerEvent->MarkProcessed();
    }

    void OnInputEvent(std::shared_ptr<OHOS::MMI::AxisEvent> axisEvent) const override {
        // Axis events (wheel / pinch / etc.) — not used by HelloWorld; Phase 1 noop.
        // Nothing is published, so there is no route to resolve; once they are
        // bridged they resolve per event through resolveInputTarget like keys.
        if (axisEvent) axisEvent->MarkProcessed();
    }
};
bool OHInputBridge::isKnownSession(int32_t sessionId) {
    std::lock_guard<std::mutex> lock(mutex_);
    return sessions_.find(sessionId) != sessions_.end();
}

void OHInputBridge::setInputRoute(int32_t sessionId, int32_t targetWindowId) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (targetWindowId < 0 || targetWindowId == sessionId) {
        inputRoutes_.erase(sessionId);
        LOGI("setInputRoute: session=%{public}d route cleared (input to the session's own window)", sessionId);
        return;
    }
    inputRoutes_[sessionId] = targetWindowId;
    LOGI("setInputRoute: session=%{public}d -> window=%{public}d (channel %{public}s)", sessionId,
         targetWindowId, sessions_.find(targetWindowId) != sessions_.end() ? "registered" : "not registered yet");
}

int32_t OHInputBridge::resolveInputTarget(int32_t id) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto r = inputRoutes_.find(id);
    if (r == inputRoutes_.end()) {
        return id;
    }
    // A route whose window has no channel (not yet registered / already gone)
    // falls back to the session's own window.
    return sessions_.find(r->second) != sessions_.end() ? r->second : id;
}

int32_t OHInputBridge::resolvePointerTarget(int32_t sessionId, bool gestureStart, bool gestureEnd) {
    std::lock_guard<std::mutex> lock(mutex_);
    int32_t target = sessionId;
    auto l = pointerLatch_.find(sessionId);
    if (!gestureStart && l != pointerLatch_.end()) {
        // Mid-gesture: stay on the latched window even if the route changed or
        // its channel went away (the rest of the gesture then fails loudly in
        // inject* instead of landing half on another window).
        target = l->second;
    } else {
        auto r = inputRoutes_.find(sessionId);
        if (r != inputRoutes_.end() && sessions_.find(r->second) != sessions_.end()) {
            target = r->second;
        }
        if (!gestureEnd) {
            // Latched at the first DOWN; a gesture whose DOWN was not seen here
            // is latched at its first event so it stays on one window as well.
            pointerLatch_[sessionId] = target;
        }
    }
    if (gestureEnd) {
        pointerLatch_.erase(sessionId);
    }
    return target;
}

void OHInputBridge::subscribeMmi(int32_t sessionId) {
    // Single-shot process-level consumer registration, mirroring OH
    // InputTransferStation: ONE SetWindowInputEventConsumer for the process.
    // The consumer routes each event by GetAgentWindowId() (OH's focus
    // decision) — no per-session "active" state is tracked here.
    bool expected = false;
    if (!mmiSubscribed_.compare_exchange_strong(expected, true)) {
        LOGI("subscribeMmi: consumer already registered (latest session=%{public}d)", sessionId);
        return;
    }

    // EventHandler running on the current thread's runner; if we're on a
    // worker thread without a runner, fall back to creating a dedicated runner
    // so MMI callbacks have somewhere to land. HelloWorld createSession is
    // called from JNI on a binder/worker thread, so we explicitly Create() a
    // new runner thread for MMI delivery — this matches how OH native
    // InputTransferStation creates its INPUT_AND_VSYNC_THREAD runner.
    auto runner = OHOS::AppExecFwk::EventRunner::Create("AdapterMmiConsumer");
    if (!runner) {
        LOGE("subscribeMmi: EventRunner::Create failed");
        mmiSubscribed_.store(false);
        return;
    }
    mmiEventHandler_ = std::make_shared<OHOS::AppExecFwk::EventHandler>(runner);
    mmiConsumer_ = std::make_shared<OhMmiInputConsumer>();

    int32_t rc = OHOS::MMI::InputManager::GetInstance()->SetWindowInputEventConsumer(
        mmiConsumer_, mmiEventHandler_);
    if (rc != 0) {
        LOGE("subscribeMmi: SetWindowInputEventConsumer rc=%{public}d (session=%{public}d)", rc, sessionId);
        // Don't roll back state — MMI may have partially registered; future
        // calls just no-op.
        return;
    }
    LOGI("subscribeMmi: MMI consumer registered for session=%{public}d (Input_Adapter_design §3.3.5)",
         sessionId);
}

// ---- free face (oh_input_bridge.h) ------------------------------------------

int32_t OhInputDispatchOhKeyEvent(int32_t sessionId, const std::shared_ptr<OHOS::MMI::KeyEvent>& keyEvent,
                                  uint32_t* outSeq)
{
    if (outSeq != nullptr) *outSeq = 0;
    if (!keyEvent) return -1;
    if (!OHInputBridge::getInstance().isKnownSession(sessionId)) {
        LOGE("OhInputDispatchOhKeyEvent: session %{public}d has no input channel", sessionId);
        return -1;
    }
    int32_t rc = ConvertAndPublishKey(sessionId, keyEvent, outSeq);
    return rc > 0 ? 0 : rc;   // deliberate drop is not an error; *outSeq stays 0
}

int32_t OhInputDispatchOhPointerEvent(int32_t sessionId,
                                      const std::shared_ptr<OHOS::MMI::PointerEvent>& pointerEvent)
{
    if (!pointerEvent) return -1;
    // Pointer events resolve the stage T1 route here, gesture-latched and
    // shared with the MMI consumer (same session key), so callers pass the
    // session's own id rather than a pre-resolved target.
    bool gestureStart = false;
    bool gestureEnd = false;
    PointerGestureEdges(pointerEvent, gestureStart, gestureEnd);
    const int32_t target =
        OHInputBridge::getInstance().resolvePointerTarget(sessionId, gestureStart, gestureEnd);
    if (!OHInputBridge::getInstance().isKnownSession(target)) {
        LOGE("OhInputDispatchOhPointerEvent: session %{public}d has no input channel", target);
        return -1;
    }
    int32_t rc = ConvertAndPublishPointer(target, pointerEvent);
    return rc > 0 ? 0 : rc;
}

int32_t OhInputInjectKey(int32_t sessionId, int32_t action, int32_t keyCode,
                         int64_t downTime, int64_t eventTime, uint32_t* outSeq)
{
    return OHInputBridge::getInstance().injectKeyEvent(sessionId, action, keyCode, /*metaState=*/0,
                                                       downTime, eventTime, outSeq);
}

bool OhInputAwaitFinished(int32_t sessionId, uint32_t seq, int32_t timeoutMs, bool* handled)
{
    return OHInputBridge::getInstance().awaitFinished(sessionId, seq, timeoutMs, handled);
}

int32_t OhInputResolveTarget(int32_t sessionId)
{
    return OHInputBridge::getInstance().resolveInputTarget(sessionId);
}

}  // namespace oh_adapter
