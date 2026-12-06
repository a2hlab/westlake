// Host substitutes for AOSP's message loop and buffer/callback interfaces.
// Decoder, CodecBase implementation and buffer channel under test are production sources.
#pragma once

#include <algorithm>
#include <any>
#include <cstdint>
#include <deque>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

#define ALOGW(...) ((void)0)

namespace android {
using status_t = int;
constexpr status_t OK = 0, BAD_VALUE = -22, NO_MEMORY = -12, NO_INIT = -19,
                   NAME_NOT_FOUND = -2, INVALID_OPERATION = -38,
                   ERROR_UNSUPPORTED = -1010, ERROR_MALFORMED = -1007, UNKNOWN_ERROR = -1;
constexpr int ACTION_CODE_FATAL = 2;

struct RefBase : std::enable_shared_from_this<RefBase> {
    virtual ~RefBase() = default;
};
template<class T> struct sp : std::shared_ptr<T> {
    using std::shared_ptr<T>::shared_ptr;
    sp() = default;
    sp(std::nullptr_t) {}
    sp(std::shared_ptr<T> p) : std::shared_ptr<T>(std::move(p)) {}
    sp(T* p) : std::shared_ptr<T>(p ? cast(p) : std::shared_ptr<T>{}) {}
    template<class U> sp(const sp<U>& p) : std::shared_ptr<T>(p) {}
    void clear() { this->reset(); }
private:
    static std::shared_ptr<T> cast(T* p) {
        if (auto owner = p->weak_from_this().lock()) return std::static_pointer_cast<T>(owner);
        return std::shared_ptr<T>(p);
    }
};
template<class T> struct wp : std::weak_ptr<T> {
    using std::weak_ptr<T>::operator=;
    sp<T> promote() const { return this->lock(); }
};
template<class T> struct Vector : std::vector<T> {
    void push(const T& value) { this->push_back(value); }
};
using AString = std::string;
struct ICrypto : RefBase {};
struct IDescrambler : RefBase {};
struct PersistentSurface : RefBase {};
struct CryptoPlugin {
    enum Mode { Unencrypted };
    struct Pattern {};
    struct SubSample {};
};
struct MediaCodec {
    enum { CONFIGURE_FLAG_ENCODE = 1, CONFIGURE_FLAG_USE_BLOCK_MODEL = 2,
           CONFIGURE_FLAG_USE_CRYPTO_ASYNC = 4, CONFIGURE_FLAG_DETACHED_SURFACE = 8,
           BUFFER_FLAG_EOS = 4 };
};
struct ABuffer : RefBase {
    explicit ABuffer(size_t n) : bytes(n) {}
    uint8_t* data() { return bytes.data(); }
    size_t capacity() const { return bytes.size(); }
    size_t size() const { return bytes.size(); }
    std::vector<uint8_t> bytes;
};
class CodecBase;
class AMessage : public RefBase {
public:
    AMessage() = default;
    template<class T> AMessage(uint32_t what, T* target) : mWhat(what), target(target) {}
    template<class T> AMessage(uint32_t what, const sp<T>& target) : AMessage(what, target.get()) {}
    sp<AMessage> dup() const {
        sp<AMessage> copy = new AMessage;
        copy->values = values;
        return copy;
    }
    uint32_t what() const { return mWhat; }
    void setWhat(uint32_t what) { mWhat = what; }
    void setTarget(CodecBase* handler) { target = handler; }
    void clear() { values.clear(); }
    status_t post();
    static void drain();
    void setString(const char* k, const char* v) { values[k] = std::string(v); }
    void setObject(const char* k, const sp<RefBase>& v) { values[k] = v; }
    void setBuffer(const char* k, const sp<ABuffer>& v) { values[k] = v; }
    void setInt32(const char* k, int32_t v) { values[k] = v; }
    void setInt64(const char* k, int64_t v) { values[k] = v; }
    void setSize(const char* k, size_t v) { values[k] = v; }
    bool findString(const char* k, AString* v) const { return find(k, v); }
    bool findObject(const char* k, sp<RefBase>* v) const { return find(k, v); }
    bool findBuffer(const char* k, sp<ABuffer>* v) const { return find(k, v); }
    bool findInt32(const char* k, int32_t* v) const { return find(k, v); }
    bool findInt64(const char* k, int64_t* v) const { return find(k, v); }
    bool findSize(const char* k, size_t* v) const { return find(k, v); }
    bool findPointer(const char* k, void** v) const { return find(k, v); }
private:
    template<class T> bool find(const char* key, T* value) const {
        const auto it = values.find(key);
        if (it == values.end()) return false;
        *value = std::any_cast<T>(it->second);
        return true;
    }
    static inline std::deque<sp<AMessage>> pending;
    uint32_t mWhat = 0;
    CodecBase* target = nullptr;
    std::unordered_map<std::string, std::any> values;
};
class MediaCodecBuffer : public RefBase {
public:
    MediaCodecBuffer(const sp<AMessage>& format, const sp<ABuffer>& data)
        : mFormat(format), dataBuffer(data), mSize(data->size()) {}
    void setFormat(const sp<AMessage>& format) { mFormat = format; }
    const sp<AMessage>& format() const { return mFormat; }
    AMessage* meta() { return &metadata; }
    uint8_t* base() { return dataBuffer->data(); }
    uint8_t* data() { return base() + offset; }
    size_t capacity() const { return dataBuffer->capacity(); }
    size_t size() const { return mSize; }
    void setRange(size_t start, size_t size) { offset = start; mSize = size; }
private:
    sp<AMessage> mFormat;
    sp<ABuffer> dataBuffer;
    AMessage metadata;
    size_t offset = 0;
    size_t mSize;
};
struct BufferChannelBase {
    struct Callback {
        virtual ~Callback() = default;
        virtual void onInputBufferAvailable(size_t, const sp<MediaCodecBuffer>&) = 0;
        virtual void onOutputBufferAvailable(size_t, const sp<MediaCodecBuffer>&) = 0;
    };
    virtual ~BufferChannelBase() = default;
    virtual void setCrypto(const sp<ICrypto>&) = 0;
    virtual void setDescrambler(const sp<IDescrambler>&) = 0;
    virtual status_t queueInputBuffer(const sp<MediaCodecBuffer>&) = 0;
    virtual status_t queueSecureInputBuffer(const sp<MediaCodecBuffer>&, bool, const uint8_t*,
            const uint8_t*, CryptoPlugin::Mode, CryptoPlugin::Pattern, const CryptoPlugin::SubSample*,
            size_t, AString*) = 0;
    virtual status_t renderOutputBuffer(const sp<MediaCodecBuffer>&, int64_t) = 0;
    virtual void pollForRenderedBuffers() = 0;
    virtual status_t discardBuffer(const sp<MediaCodecBuffer>&) = 0;
    virtual void getInputBufferArray(Vector<sp<MediaCodecBuffer>>*) = 0;
    virtual void getOutputBufferArray(Vector<sp<MediaCodecBuffer>>*) = 0;
    Callback* mCallback = nullptr;
};
struct CodecBase : RefBase {
    struct Callback {
        virtual ~Callback() = default;
        virtual void onComponentAllocated(const char*) {}
        virtual void onComponentConfigured(const sp<AMessage>&, const sp<AMessage>&) {}
        virtual void onStartCompleted() {}
        virtual void onStopCompleted() {}
        virtual void onReleaseCompleted() {}
        virtual void onFlushCompleted() {}
        virtual void onError(status_t, int) {}
        virtual void onEos(status_t) {}
        virtual void onInputSurfaceCreationFailed(status_t) {}
        virtual void onInputSurfaceDeclined(status_t) {}
        virtual void onSignaledInputEOS(status_t) {}
    };
    virtual std::shared_ptr<BufferChannelBase> getBufferChannel() = 0;
    virtual void initiateAllocateComponent(const sp<AMessage>&) = 0;
    virtual void initiateConfigureComponent(const sp<AMessage>&) = 0;
    virtual void initiateStart() = 0;
    virtual void initiateShutdown(bool) = 0;
    virtual void signalFlush() = 0;
    virtual void signalResume() = 0;
    virtual void signalRequestIDRFrame() = 0;
    virtual void signalSetParameters(const sp<AMessage>&) = 0;
    virtual void initiateCreateInputSurface() = 0;
    virtual void initiateSetInputSurface(const sp<PersistentSurface>&) = 0;
    virtual void signalEndOfInputStream() = 0;
    virtual void onMessageReceived(const sp<AMessage>&) = 0;
    Callback* mCallback = nullptr;
};
inline status_t AMessage::post() {
    pending.emplace_back(this);
    return OK;
}
inline void AMessage::drain() {
    while (!pending.empty()) {
        auto message = std::move(pending.front());
        pending.pop_front();
        message->target->onMessageReceived(message);
    }
}
}  // namespace android
