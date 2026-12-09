/*
 * oh_input_bridge.h
 *
 * Native input event bridge between OH MMI and Android InputChannel.
 *
 * Manages per-session AOSP InputPublisher instances that publish MotionEvents
 * and KeyEvents into the server side of a real AOSP InputChannel pair.
 * ViewRootImpl's InputConsumer reads the client side on the main Looper,
 * completing the touch/key event pipeline.
 *
 * Direction 2 note (design Input_Adapter_design_v2 6.6): the wire encoding is
 * done by AOSP's own InputPublisher, not by hand.  Direction 1 hand-marshalled
 * InputMessage bytes because both ends of the channel were adapter code; in
 * direction 2 the reading end is the real AOSP InputConsumer, so the encoding
 * is handed back to AOSP and this bridge holds no wire structs at all.
 */
#ifndef OH_INPUT_BRIDGE_H
#define OH_INPUT_BRIDGE_H

#include <jni.h>
#include <cstdint>
#include <memory>
#include <mutex>
#include <unordered_map>
#include <map>
#include <thread>
#include <atomic>

// Forward decls (full OH MMI / AOSP input headers pulled in by .cpp only —
// keep .h lean).  Both AOSP handles are shared_ptr rather than unique_ptr so
// that SessionInput's destructor never needs the complete type in a TU that
// only includes this header.
namespace OHOS {
namespace MMI {
struct IInputEventConsumer;
class KeyEvent;
class PointerEvent;
}
namespace AppExecFwk {
class EventHandler;
}
}
namespace android {
class InputChannel;
class InputPublisher;
}

namespace oh_adapter {

/**
 * One pointer of a touch event, in adapter-neutral terms.
 *
 * Deliberately not AOSP's PointerProperties/PointerCoords: this header is
 * included by TUs that do not (and should not) pull in libinput headers.
 * oh_input_bridge.cpp converts to the AOSP types at the publish call.
 */
struct TouchPointer {
    int32_t id = 0;         // pointer id, stable across a gesture
    int32_t toolType = 1;   // AOSP ToolType raw value (1 = FINGER)
    float x = 0.0f;         // window-relative X
    float y = 0.0f;         // window-relative Y
    float pressure = 1.0f;  // 0..1
};

/**
 * Manages input event bridging for all window sessions.
 *
 * For each window session, holds:
 * - The server-side AOSP InputChannel and its InputPublisher
 * - The OH input event fd (from OH session creation)
 * - An event forwarding mechanism between the two
 */
class OHInputBridge {
public:
    static OHInputBridge& getInstance();

    /**
     * Register the server-side Android InputChannel for a session and build
     * its InputPublisher.  Called from Java when InputEventBridge creates a
     * channel pair; the channel is extracted from the real AOSP
     * android.view.InputChannel object (see input_event_bridge.cpp).  AOSP 17:
     * the InputPublisher takes ownership (InputPublisher(unique_ptr)), as
     * InputDispatcher owns the server side natively.
     */
    void registerInputChannel(int32_t sessionId,
                              std::unique_ptr<android::InputChannel> channel);

    /**
     * Unregister and clean up for a session.
     */
    void unregisterInputChannel(int32_t sessionId);

    /**
     * Register the OH-side input event fd for a session.
     * Called when the OH session is created and returns its input channel fd.
     * Starts monitoring for OH input events on this fd.
     */
    void registerOHInputFd(int32_t sessionId, int ohInputFd);

    /**
     * Publish a touch event into the Android InputChannel for a session.
     *
     * Multi-pointer capable: `pointers` carries the full pointer set of the
     * gesture, in a stable index order, and `action` already carries the
     * pointer index in bits 8..15 for ACTION_POINTER_DOWN / ACTION_POINTER_UP
     * (AOSP AMOTION_EVENT_ACTION_POINTER_INDEX_SHIFT).
     *
     * @param sessionId     Window session ID
     * @param action        Android MotionEvent action, index bits included
     * @param source        AOSP AINPUT_SOURCE_* of the device
     * @param pointers      Pointer array, size == pointerCount
     * @param pointerCount  1..MAX_POINTERS (AOSP rejects 0, see design 6.6.2)
     * @param downTime      Gesture ACTION_DOWN timestamp, nanoseconds
     * @param eventTime     This event's timestamp, nanoseconds
     * @param outSeq        Optional: InputPublisher seq of the published event
     * @return 0 on success, negative on error
     */
    int32_t injectTouchEvent(int32_t sessionId, int32_t action, int32_t source,
                             const TouchPointer* pointers, uint32_t pointerCount,
                             int64_t downTime, int64_t eventTime,
                             uint32_t* outSeq = nullptr);

    /**
     * Publish a key event into the Android InputChannel for a session.
     * Symmetric to injectTouchEvent.
     *
     * @param sessionId  Window session ID
     * @param action     Android KeyEvent action (0=ACTION_DOWN, 1=ACTION_UP)
     * @param keyCode    Android keyCode (already mapped from OH, e.g. BACK=4)
     * @param metaState  Android meta state bitmask (0 if none)
     * @param downTime   Timestamp of the ACTION_DOWN in nanoseconds
     * @param eventTime  Timestamp of this event in nanoseconds
     * @param outSeq     Optional: InputPublisher seq of the published event
     * @return 0 on success, negative on error
     */
    int32_t injectKeyEvent(int32_t sessionId, int32_t action,
                            int32_t keyCode, int32_t metaState,
                            int64_t downTime, int64_t eventTime,
                            uint32_t* outSeq = nullptr);

    /**
     * Wait for the consumer's Finished reply to a published event
     * (SceneBoard_Window_Bridge_design 7.9: the "ForConsumed" transfers).
     * Polls the server-side channel fd; replies drained by other callers in
     * the meantime are kept per session, so none is lost.
     *
     * @param handled  Set from Finished.handled when the reply arrives
     * @return true if the reply arrived within timeoutMs
     */
    bool awaitFinished(int32_t sessionId, uint32_t seq, int32_t timeoutMs, bool* handled);

    /**
     * Set JNI context for callbacks to Java layer.
     */
    void setJavaVM(JavaVM* jvm) { jvm_ = jvm; }

    /**
     * Subscribe to OH MMI input events for the given window session.
     *
     * Called once per process from createSession after the window is added.
     * Internally instantiates an MMI::IInputEventConsumer subclass and calls
     * MMI::InputManager::GetInstance()->SetWindowInputEventConsumer to register
     * it with the MMI service. The MMI service then dispatches PointerEvent /
     * KeyEvent / AxisEvent to the consumer in this process; the consumer
     * forwards them to injectTouchEvent / injectKeyEvent, routing each event to
     * the target window session by event->GetAgentWindowId() (OH's focus
     * decision) — mirroring OH InputTransferStation.
     *
     * Idempotent — the process-level consumer is registered only once.
     *
     * @param sessionId  Window session ID that this process's input events
     *                   should be routed to.
     */
    void subscribeMmi(int32_t sessionId);

    /**
     * Whether the given window/session id is a live adapter window session.
     * The MMI consumer uses this to drop events whose OH GetAgentWindowId()
     * does not map to one of our windows (mirrors OH InputTransferStation
     * dropping events for unknown windowIds).
     */
    bool isKnownSession(int32_t sessionId);

    /**
     * Input route of a session (Android task in-process, stage T1): input that
     * OH delivers to sessionId (root window, persistentId) goes to the channel
     * of targetWindowId (a task window alias of the same session) instead.
     * targetWindowId == -1 or == sessionId clears the route.
     */
    void setInputRoute(int32_t sessionId, int32_t targetWindowId);

    /**
     * Route target for id: the routed window when a route is set AND a channel
     * is registered for it (isKnownSession), otherwise id itself.
     */
    int32_t resolveInputTarget(int32_t id);

    /**
     * Gesture-stable route resolution for pointer events: the target is
     * resolved and latched at the first DOWN of a gesture (gestureStart) and
     * kept until the last pointer goes up / the gesture is cancelled
     * (gestureEnd, the latch is dropped after this event), so one gesture
     * never splits across windows.  An event without a latch resolves anew.
     */
    int32_t resolvePointerTarget(int32_t sessionId, bool gestureStart, bool gestureEnd);

private:
    OHInputBridge() = default;
    ~OHInputBridge() = default;

    struct SessionInput {
        // Owns the server-side channel (AOSP 17 InputPublisher(unique_ptr));
        // the channel is reached through publisher->getChannel().
        std::shared_ptr<android::InputPublisher> publisher;
        int ohInputFd = -1;     // OH input event fd
        uint32_t seq = 0;       // InputPublisher sequence number (never 0)
        // Finished replies (seq -> handled) kept for awaitFinished; bounded,
        // oldest dropped first (seq order).
        std::map<uint32_t, bool> finished;
    };

    JavaVM* jvm_ = nullptr;
    std::mutex mutex_;
    std::unordered_map<int32_t, SessionInput> sessions_;

    // OH input event monitoring
    std::atomic<bool> monitoring_{false};
    std::thread monitorThread_;

    // MMI consumer subscription state (single per process), mirroring OH's
    // InputTransferStation: ONE process-level SetWindowInputEventConsumer; the
    // consumer routes each event to the per-window InputChannel by reading
    // event->GetAgentWindowId() (== our sessionId, since sessionId==windowId).
    // No cached "active session" — input follows OH's own focus decision, so
    // resume / multi-Activity back-stack pop are handled automatically.
    std::shared_ptr<OHOS::MMI::IInputEventConsumer> mmiConsumer_;
    std::shared_ptr<OHOS::AppExecFwk::EventHandler> mmiEventHandler_;
    std::atomic<bool> mmiSubscribed_{false};

    // Stage T1 input routes, guarded by mutex_: session id -> target window id.
    std::map<int32_t, int32_t> inputRoutes_;
    // Pointer gesture latches, guarded by mutex_: session id -> target window
    // id chosen at the gesture's first DOWN.
    std::map<int32_t, int32_t> pointerLatch_;

    /**
     * Next sequence number for a session.  AOSP rejects seq == 0
     * (InputTransport.cpp:627-630), so wrap-around skips it.
     * Caller must hold mutex_.
     */
    static uint32_t nextSeq(SessionInput& session);

    /**
     * Drain the consumer's replies (Finished / Timeline) for one session.
     *
     * Publishing and draining touch the same fd and InputPublisher is not
     * thread-safe, so both happen on the MMI consumer thread: this is called
     * right before each publish.  Leaving replies unread eventually fills the
     * SEQPACKET buffer and turns publish into WOULD_BLOCK (design 6.6.4).
     * Caller must hold mutex_.
     */
    void drainConsumerResponses(int32_t sessionId, SessionInput& session);

    /**
     * Monitor thread: polls OH input fds and forwards events.
     */
    void monitorOHInputEvents();
};

// ---- OH event -> Android InputChannel, shared by the MMI consumer and the
// SceneBoard event channel (OhWindowEventChannel / OhSessionStage).  Free
// functions so callers need neither this class nor the AOSP input headers.
// Return 0 on success; outSeq (optional) gets the published event's seq,
// 0 when nothing was published (unmapped key, dropped action).
int32_t OhInputDispatchOhKeyEvent(int32_t sessionId, const std::shared_ptr<OHOS::MMI::KeyEvent>& keyEvent,
                                  uint32_t* outSeq);
int32_t OhInputDispatchOhPointerEvent(int32_t sessionId,
                                      const std::shared_ptr<OHOS::MMI::PointerEvent>& pointerEvent);
int32_t OhInputInjectKey(int32_t sessionId, int32_t action, int32_t keyCode,
                         int64_t downTime, int64_t eventTime, uint32_t* outSeq);
bool OhInputAwaitFinished(int32_t sessionId, uint32_t seq, int32_t timeoutMs, bool* handled);
// Stage T1: the window that input addressed to sessionId currently goes to
// (OHInputBridge::resolveInputTarget).  Callers that inject and then await a
// reply resolve once and use the result for both.
int32_t OhInputResolveTarget(int32_t sessionId);

}  // namespace oh_adapter

#endif  // OH_INPUT_BRIDGE_H
