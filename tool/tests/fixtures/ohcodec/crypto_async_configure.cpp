#include <atomic>
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

template<class T> struct sp {
    T* value = nullptr;
    sp() = default;
    sp(T* p) : value(p) {}
    template<class U> sp(const sp<U>& other) : value(other.get()) {}
    T* get() const { return value; }
    T* operator->() const { return value; }
    operator T*() const { return value; }
};
using status_t = int;
struct AString : std::string {
    using std::string::string;
    bool startsWith(const char* prefix) const { return rfind(prefix, 0) == 0; }
};
constexpr int OK=0, NAME_NOT_FOUND=-2, ERROR_UNSUPPORTED=-1010, ACTION_CODE_FATAL=0;
constexpr int NO_INIT=-19, NO_MEMORY=-12, INVALID_OPERATION=-38, BAD_VALUE=-22;
constexpr int ERROR_IO=-5, DEAD_OBJECT=-32, WOULD_BLOCK=-11, UNKNOWN_ERROR=-1000;
enum OH_AVErrCode {
    AV_ERR_OK, AV_ERR_NO_MEMORY, AV_ERR_INVALID_STATE, AV_ERR_OPERATE_NOT_PERMIT,
    AV_ERR_INVALID_VAL, AV_ERR_IO, AV_ERR_UNSUPPORT, AV_ERR_UNSUPPORTED_FORMAT,
    AV_ERR_SERVICE_DIED, AV_ERR_TRY_AGAIN_LATER
};
constexpr const char* kOhWindowKey="oh-native-window";
constexpr const char* kOhProtectionKey="oh-configure-protection";
struct MediaCodec {
    static constexpr int CONFIGURE_FLAG_ENCODE=1, CONFIGURE_FLAG_USE_BLOCK_MODEL=2;
    static constexpr int CONFIGURE_FLAG_USE_CRYPTO_ASYNC=4, CONFIGURE_FLAG_DETACHED_SURFACE=8;
};
struct OHNativeWindow {};
struct WindowRef {
    int count=0;
    void incRef(WindowRef* ref) { ++ref->count; }
    void decRef(WindowRef* ref) { --ref->count; }
};
struct ANativeWindow { WindowRef common; OHNativeWindow backend; };
using OhAnwGetOhFn = OHNativeWindow* (*)(ANativeWindow*);
OhAnwGetOhFn ohAnwGetOh() { return [](ANativeWindow* win) { return &win->backend; }; }
struct OH_AVFormat {};
struct ICrypto { int getStrongCount() const { return 1; } };
struct IDescrambler {};
struct RefBase {};
struct Surface : RefBase {};
struct AReplyToken {};
struct BufferChannelBase {
    virtual void setCrypto(const sp<ICrypto>&) {}
    virtual void setDescrambler(const sp<IDescrambler>&) {}
};
template <typename... Args> void log(Args&&...) {}
#define ALOGE(...) log(__VA_ARGS__)
#define ALOGI(...) log(__VA_ARGS__)
#define ALOGW(...) log(__VA_ARGS__)
#define ALOGV(...) log(__VA_ARGS__)
#define OH_TRACE(...) log(__VA_ARGS__)
#define CHECK(condition) do { if (!(condition)) std::abort(); } while (0)

struct AMessage {
    int code=0;
    void* target=nullptr;
    std::map<std::string, int32_t> ints;
    std::map<std::string, void*> pointers;
    std::map<std::string, sp<RefBase>> objects;
    std::map<std::string, sp<AMessage>> messages;
    inline static AMessage* posted=nullptr;
    explicit AMessage(int what=0, void* receiver=nullptr) : code(what), target(receiver) {}
    int what() const { return code; }
    void setWhat(int what) { code=what; }
    void setTarget(void* receiver) { target=receiver; }
    void post() { posted=this; }
    bool senderAwaitsResponse(sp<AReplyToken>* out) const {
        static AReplyToken token;
        *out=&token;
        return true;
    }
    template<class Map, class T> static bool lookup(const Map& map, const char* key, T* out) {
        auto found=map.find(key);
        if (found==map.end()) return false;
        *out=found->second;
        return true;
    }
    bool findInt32(const char* key, int32_t* out) const { return lookup(ints,key,out); }
    bool findInt64(const char* key, int64_t* out) const {
        if (std::strcmp(key,"metrics")) return false;
        *out=0;
        return true;
    }
    bool findString(const char*, AString*) const { return false; }
    bool findPointer(const char* key, void** out) const { return lookup(pointers,key,out); }
    bool findObject(const char* key, sp<RefBase>* out) const { return lookup(objects,key,out); }
    bool findMessage(const char* key, sp<AMessage>* out) const { return lookup(messages,key,out); }
    void setInt32(const char* key, int32_t value) { ints[key]=value; }
    void setObject(const char* key, const sp<RefBase>& value) { objects[key]=value; }
    void removeEntryByName(const char* key) { ints.erase(key); pointers.erase(key); }
    std::string debugString(int) const { return {}; }
    AMessage* dup() const { return new AMessage(*this); }
};

constexpr int ohOnError=0, ohOnStreamChanged=0, ohOnNeedInputBuffer=0, ohOnNewOutputBuffer=0;
struct OH_AVCodecCallback { int error, stream, input, output; };
struct OhApi {
    OH_AVErrCode configureError=AV_ERR_OK, surfaceError=AV_ERR_OK, resetError=AV_ERR_OK;
    bool configured=false, destroyed=false;
    int registered=0, configureCalls=0;
    std::string calls;
    OH_AVErrCode OH_VideoDecoder_RegisterCallback(void*,OH_AVCodecCallback,void*) {
        ++registered; calls += "R"; return AV_ERR_OK;
    }
    OH_AVErrCode OH_VideoDecoder_Configure(void*,OH_AVFormat*) {
        ++configureCalls; calls += "C";
        if (configured || destroyed) return AV_ERR_INVALID_STATE;
        configured=true;
        return configureError;
    }
    OH_AVErrCode OH_VideoDecoder_SetSurface(void*,OHNativeWindow*) {
        calls += "S";
        return configured ? surfaceError : AV_ERR_INVALID_STATE;
    }
    OH_AVErrCode OH_VideoDecoder_Reset(void*) {
        calls += "X";
        if (resetError == AV_ERR_OK) configured=false;
        return resetError;
    }
    OH_AVErrCode OH_VideoDecoder_Destroy(void*) {
        calls += "D"; destroyed=true; configured=false; return AV_ERR_OK;
    }
    void OH_AVFormat_Destroy(OH_AVFormat*) {}
    const char* OH_AVFormat_DumpInfo(OH_AVFormat*) { return ""; }
};
OhApi& ohApi() { static OhApi api; return api; }

struct Callback {
    int errors=0, status=0, action=-1, complete=0;
    bool configuredOnError=false;
    void onError(int s,int a) {
        ++errors; status=s; action=a; configuredOnError=ohApi().configured;
    }
    void onComponentConfigured(const AMessage*,const AMessage*) { ++complete; }
};

#include "codec-under-test.inc"

namespace base {
template<class... Args> std::string StringPrintf(const char*,Args&&...) { return {}; }
}
namespace android::media::codec {
struct Provider { bool null_output_surface_support() const { return false; } };
inline Provider provider;
inline Provider* provider_=&provider;
}
struct CodecInfo {
    const char* owner;
    const char* getOwnerName() const { return owner; }
};
struct CryptoAsyncCallback { explicit CryptoAsyncCallback(AMessage* note) { delete note; } };
struct CryptoAsync {
    CryptoAsync(BufferChannelBase*, int) {}
    void setCallback(std::unique_ptr<CryptoAsyncCallback>) {}
};
struct ALooper {
    void setName(const char*) {}
    void registerHandler(CryptoAsync*) {}
    status_t start() { return OK; }
};
using mediametrics_handle_t=int64_t;
mediametrics_handle_t mediametrics_dup(mediametrics_handle_t h) { return h; }
void mediametrics_setInt32(mediametrics_handle_t,const char*,int) {}
void androidSetThreadPriority(int,int) {}
#define gettid() (0)
constexpr int ANDROID_PRIORITY_BACKGROUND=0;
constexpr const char* KEY_ALLOW_FRAME_DROP="allow-frame-drop";
constexpr const char* KEY_BUFFER_BATCH_MAX_OUTPUT_SIZE="buffer-batch-max-output-size";
constexpr const char* KEY_BUFFER_BATCH_THRESHOLD_OUTPUT_SIZE="buffer-batch-threshold-output-size";
constexpr const char* kCodecTunneled="codec-tunneled";
constexpr const char* LOG_TAG="MediaCodec";

struct AospConfigure : MediaCodec {
    enum { INITIALIZED, CONFIGURING, kWhatConfigure, kWhatCodecNotify };
    enum { kFlagIsAsync=1, kFlagUseBlockModel=2, kFlagUseCryptoAsync=4,
           kFlagPushBlankBuffersOnShutdown=8, kFlagIsEncoder=16 };
    explicit AospConfigure(OhCodec& decoder, CodecInfo* info)
        : mCodec(&decoder), mBufferChannel(&decoder.channel), mCodecInfo(info) {}
    OhCodec* mCodec;
    BufferChannelBase* mBufferChannel;
    CodecInfo* mCodecInfo;
    int mState=INITIALIZED, mFlags=kFlagIsAsync, error=OK, mMaxHdcpDecryptRetryInSecs=0;
    uint32_t mSurfaceGeneration=0;
    int32_t mAllowFrameDroppingBySurface=0;
    bool mMetricsToUpload=false, mTunneled=false;
    mediametrics_handle_t mMetricsHandle=0;
    AString mComponentName="OH.decoder";
    sp<ICrypto> mCrypto;
    sp<IDescrambler> mDescrambler;
    sp<AReplyToken> mReplyID;
    std::vector<sp<AMessage>> mDeferredMessages;
    struct ErrorLog {
        template<class... Args> void log(Args&&...) {}
    } mErrorLog;
    struct Usage { bool isUsingOutputSurface=false; } mApiUsageMetrics;
    CryptoAsync* mCryptoAsync=nullptr;
    ALooper* mCryptoLooper=nullptr;
    ~AospConfigure() { delete mCryptoAsync; delete mCryptoLooper; }
    void setState(int state) { mState=state; }
    const std::string& apiStateString() const { return mComponentName; }
    template<class T> void PostReplyWithError(const sp<T>&, int err) { error=err; }
    void flushMediametrics() {}
    void initMediametrics() {}
    sp<Surface> getOrCreateDetachedSurface() { return nullptr; }
    status_t handleSetSurface(Surface*) { return OK; }
    void extractCSD(AMessage*) {}
    void handle(const sp<AMessage>& msg) {
        switch (msg->what()) {
#include "aosp-configure.inc"
        }
    }
};

bool submit(OhCodec& codec, int flags, ICrypto* crypto=nullptr, IDescrambler* descrambler=nullptr,
            ANativeWindow* window=nullptr, bool releaseCrypto=false,
            const char* owner="oh.av_codec", bool expectWorker=false) {
    CodecInfo info{owner};
    AospConfigure aosp(codec,owner ? &info : nullptr);
    AMessage request{AospConfigure::kWhatConfigure};
    AMessage format;
    request.setInt32("flags",flags);
    request.objects["surface"]=nullptr;
    request.messages["format"]=&format;
    request.pointers["crypto"]=crypto;
    request.pointers["descrambler"]=descrambler;
    if (window) format.pointers[kOhWindowKey]=window;
    aosp.handle(&request);
    std::unique_ptr<AMessage> posted(AMessage::posted);
    AMessage::posted=nullptr;
    if (aosp.error != OK || !posted || posted.get()==&format || posted->target!=&codec) return false;
    if (releaseCrypto) codec.channel.setCrypto(nullptr);
    codec.handlePosted(posted.get());
    return (aosp.mCryptoAsync!=nullptr)==expectWorker &&
           ((aosp.mFlags & AospConfigure::kFlagUseCryptoAsync)!=0)==
               (expectWorker || (owner==nullptr && (flags & MediaCodec::CONFIGURE_FLAG_USE_CRYPTO_ASYNC)));
}

bool exercise(OhCodec& codec, int flags, bool allowed, ICrypto* crypto=nullptr,
              IDescrambler* descrambler=nullptr, bool releaseCrypto=false) {
    ohApi()={};
    ohApi().configured=codec.mConfiguredSinceReset;
    const bool expectedReset=codec.mConfiguredSinceReset;
    codec.callback={};
    if (!submit(codec,flags,crypto,descrambler,nullptr,releaseCrypto)) return false;
    if (allowed) {
        return codec.callback.errors==0 && codec.callback.complete==1 &&
            ohApi().registered==1 && ohApi().configureCalls==1 &&
            ohApi().calls==(expectedReset ? "XRC" : "RC");
    }
    return codec.callback.errors==1 && codec.callback.status==ERROR_UNSUPPORTED &&
        codec.callback.action==ACTION_CODE_FATAL && codec.callback.complete==0 &&
        ohApi().calls.empty();
}

int main() {
    OhCodec codec;
    if (!exercise(codec,4,true)) return 11;
    ICrypto crypto;
    if (!exercise(codec,4,false,&crypto)) return 12;
    if (!exercise(codec,4,false,&crypto,nullptr,true)) return 27;
    // Exercise the production channel's explicit release before another request.
    codec.channel.setCrypto(&crypto);
    if (!exercise(codec,4,true)) return 15;
    if (!exercise(codec,2,false)) return 13;
    IDescrambler descrambler;
    if (!exercise(codec,4,false,nullptr,&descrambler)) return 24;
    if (!exercise(codec,4,true)) return 25;
    if (!exercise(codec,6,false)) return 14;
    if (!exercise(codec,0,true)) return 19;
    ohApi()={};
    OhCodec ordinary;
    if (!submit(ordinary,4,&crypto,nullptr,nullptr,false,"codec2::mock",true) ||
        !submit(ordinary,4,&crypto,nullptr,nullptr,false,nullptr,true)) return 26;
    int index=0;
    const char* codec2[]={"codec2::mock", "codec2.mock"};
    for (auto test : {owner0,owner1}) {
        bool compatible=true;
        if (test("oh.av_codec",&compatible)!=OK || compatible) return 16+index;
        compatible=true;
        if (test(nullptr,&compatible)!=OK || compatible) return 20;
        compatible=true;
        if (test("default",&compatible)!=OK || compatible) return 21;
        if (test(codec2[index],&compatible)!=1) return 22;
        if (test("unknown",&compatible)!=NAME_NOT_FOUND) return 23;
        ++index;
    }

    ohApi()={};
    OhCodec surface;
    ANativeWindow window;
    ohApi().surfaceError=AV_ERR_INVALID_STATE;
    if (!submit(surface,4,nullptr,nullptr,&window) || ohApi().calls!="RCSX" ||
        surface.callback.status!=INVALID_OPERATION || surface.callback.action!=ACTION_CODE_FATAL ||
        surface.callback.errors!=1 || surface.callback.complete || surface.callback.configuredOnError ||
        ohApi().configured || surface.mConfiguredSinceReset || surface.mState!=OhCodec::kAllocated ||
        surface.mWindow || window.common.count) return 28;
    ohApi().surfaceError=AV_ERR_OK;
    surface.callback={};
    if (!submit(surface,4,nullptr,nullptr,&window) || ohApi().calls!="RCSXRCS" ||
        surface.callback.errors || surface.callback.complete!=1 ||
        surface.mState!=OhCodec::kConfigured || window.common.count!=1) return 29;
    ohApi().resetError=AV_ERR_INVALID_STATE;
    surface.callback={};
    if (!submit(surface,4) || ohApi().calls!="RCSXRCSXD" ||
        surface.callback.status!=INVALID_OPERATION || surface.callback.complete ||
        surface.mCodec || surface.mInputFormat || surface.mOutputFormat ||
        surface.mState!=OhCodec::kUninitialized || window.common.count) return 33;

    ohApi()={};
    OhCodec broken;
    ohApi().surfaceError=ohApi().resetError=AV_ERR_INVALID_STATE;
    if (!submit(broken,4,nullptr,nullptr,&window) || ohApi().calls!="RCSXD" ||
        !ohApi().destroyed || broken.mCodec || broken.callback.status!=INVALID_OPERATION ||
        broken.callback.configuredOnError || broken.mState!=OhCodec::kUninitialized ||
        broken.mConfiguredSinceReset || window.common.count) return 30;
    broken.callback={};
    if (!submit(broken,4) || broken.callback.status!=NO_INIT || ohApi().calls!="RCSXD") return 31;

    ohApi()={};
    OhCodec failedConfigure;
    ohApi().configureError=AV_ERR_INVALID_VAL;
    if (!submit(failedConfigure,4) || ohApi().calls!="RCX" ||
        failedConfigure.callback.status!=BAD_VALUE || failedConfigure.callback.configuredOnError ||
        failedConfigure.mState!=OhCodec::kAllocated || failedConfigure.mConfiguredSinceReset) return 32;
    return 0;
}
