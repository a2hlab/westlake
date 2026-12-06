#!/usr/bin/env python3
"""Exercise OhCodec's unmodified entry-point bodies with host looper and NDK boundaries."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None
ROOT = Path(__file__).resolve().parents[2]
CODEC = ROOT / "src/framework/app-bridge/media/jni/oh_codec.cpp"
KIT = ROOT / "src/framework/oh-kit"
HEADERS = (KIT / "avcodec/pristine/foundation/multimedia/av_codec/interfaces/kits/c",
           KIT / "media_foundation/pristine/foundation/multimedia/media_foundation/interface/kits/c")
MUTANTS = [
    ("onOhInput", "mcb = makeInputBufferLocked(index, base, cap);",
     "mcb = mInBufs.count(index) ? mInBufs[index] : makeInputBufferLocked(index, base, cap);"),
    ("onMessageReceived", "mcb = makeInputBufferLocked(index, it->second->mBase, it->second->mCapacity);",
     "mcb = it->second;"),
    ("onOhOutput", "mcb = new OhCodecBuffer(mOutputFormat, data, false, index);",
     "mcb = mOutBufs.count(index) ? mOutBufs[index] : new OhCodecBuffer(mOutputFormat, data, false, index);"),
    ("queueInput", "soft && csd && !eos && (annexB || vpx)", "csd && !eos && (annexB || vpx)"),
    ("queueInput", "if (soft && (size || eos)) mPendingCsd.clear();", ""),
    ("queueInput", "size > cap - pending", "size > cap"),
    ("queueInput", "attr.flags |= AVCODEC_BUFFER_FLAGS_EOS;",
     "attr.flags |= AVCODEC_BUFFER_FLAGS_EOS | AVCODEC_BUFFER_FLAGS_DISCARD;"),
    ("queueInput", "memmove(dst + prefix, dst + offset, size);", ""),
    ("onMessageReceived", "stale(msg) || mState != kRunning", "mState != kRunning"),
    ("formatToOh", "oh.OH_AVFormat_SetIntValue(of, oh.kPixelFormat, AV_PIXEL_FORMAT_NV12)", "true"),
    ("queueInput", "size && annexB", "size"),
    ("onOhOutput", "(!eos || !isOhSoftwareDecoder(mName))", "!eos"),
    ("formatToOh", "pixelFmtSet = pf >= 0 &&", "pixelFmtSet = pf < 0 ||"),
    ("onOhInput", "if (rc != AV_ERR_OK) mCallback->onError(translateOh(rc), ACTION_CODE_FATAL);", ""),
    ("onOhInput", "l.unlock();", ""),
    ("queueInput", "mPendingCsd.resize(pending);", ""),
    ("onConfigure", "rc = resetOhLocked();", "if (resetOhLocked() == AV_ERR_OK) rc = AV_ERR_OK;"),
    ("queueInput", "if (!saved.empty()) memcpy(dst, saved.data(), saved.size());", ""),
]
METHODS = ("onMessageReceived", "onConfigure", "onStart", "onFlush", "onResume", "onOhInput",
           "onOhOutput", "queueInput", "formatToOh", "dropBuffersLocked", "resetOhLocked",
           "ohOnNeedInputBuffer", "ohOnNewOutputBuffer", "queueInputBuffer")
MAKE_INPUT = "makeInputBufferLocked"

def method(source, name):
    qualified = "OhBufferChannel::queueInputBuffer" if name == "queueInputBuffer" else (
        "OhCodec::" + name if name in (*METHODS, MAKE_INPUT) else name)
    return re.search(r"^\w[\w*<> ]+ " + qualified + r"\([^\n]*\) \{.*?^\}", source, re.M | re.S)[0]

def program(source, selected):
    section = source[source.index("class OhCodec :"):source.index("sp<CodecBase> CreateOhCodec() {")]
    names = (*METHODS, MAKE_INPUT) if f"OhCodec::{MAKE_INPUT}(" in source else METHODS
    parts = {name: method(source, name) for name in names}
    if selected:
        name, old, new = selected
        parts[name] = parts[name].replace(old, new, 1)
    entries = []
    for name, body in parts.items():
        if name == "queueInputBuffer":
            continue
        declaration = body.split(" {", 1)[0].replace("OhCodec::", "", 1)
        entries.append(("static " if name.startswith("ohOn") else "") + declaration + ";")
    enums = re.search(r"    enum \{.*?enum State \{[^}]+\};", section, re.S)[0]
    fields = section[section.index("    std::shared_ptr<OhBufferChannel> mChannel;"):section.rindex("};")]
    stale = section[section.index("    bool stale("):section.index("    OH_AVFormat* formatToOh(")]
    api = source[source.index("#define OH_FN_LIST"):source.index("const char* ohKey(")]
    api = api.replace("decltype(&name)", "decltype(&::name)")
    helpers = method(source, "flagsFromOh") + method(source, "colorFormatToOh") + source[
        source.index("struct OhCodecBuffer"):source.index("}  // namespace\n\nclass OhCodec;")]
    policy = source[source.index("enum class OhConfigureDecision"):source.index("// OH backend binding")]
    return BOUNDARIES + policy + api + helpers + CHANNEL + "\n".join(entries) + enums + stale + fields + CODEC_END + \
        "\n".join(parts.values()) + CASES

BOUNDARIES = r'''
#include <algorithm>
#include <atomic>
#include <cstring>
#include <iostream>
#include <limits>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include "native_avcodec_videodecoder.h"
using status_t = int;
using AString = std::string;
constexpr int OK = 0, NO_MEMORY = -12, BAD_VALUE = -22, NO_INIT = -19,
        INVALID_OPERATION = -38, ERROR_UNSUPPORTED = -1010, ACTION_CODE_FATAL = 1;
constexpr int COLOR_FormatYUV420Planar = 19, COLOR_FormatYUV420SemiPlanar = 21,
        COLOR_Format32bitABGR8888 = 0x7f00a000, COLOR_FormatYUV420Flexible = 0x7f420888;
struct MediaCodec {
    enum { BUFFER_FLAG_SYNCFRAME=1, BUFFER_FLAG_CODECCONFIG=2, BUFFER_FLAG_EOS=4,
           BUFFER_FLAG_PARTIAL_FRAME=8, CONFIGURE_FLAG_USE_BLOCK_MODEL=2,
           CONFIGURE_FLAG_USE_CRYPTO_ASYNC=4 };
};
#define ALOGI(...) ((void)0)
#define ALOGW(...) ((void)0)
#define ALOGE(...) ((void)0)
#define OH_TRACE(...) ((void)0)
template<class T> struct sp : std::shared_ptr<T> {
    sp() = default;
    sp(T* newValue) : std::shared_ptr<T>(newValue) {}
    template<class U> sp(const sp<U>& value) : std::shared_ptr<T>(value) {}
};
struct OhCodec;
struct AMessage {
    int code;
    AString mime;
    std::map<std::string, int64_t> ints;
    std::map<std::string, void*> pointers;
    inline static std::vector<sp<AMessage>> events;
    inline static int postError = 0;
    AMessage(int what=0, OhCodec* =nullptr) : code(what) {}
    int what() const { return code; }
    status_t post() {
        if (postError) return postError;
        events.push_back(dup());
        return OK;
    }
    AMessage* dup() const { return new AMessage(*this); }
    void clear() { ints.clear(); pointers.clear(); }
    void setInt32(const char* key, int32_t value) { ints[key] = value; }
    void setInt64(const char* key, int64_t value) { ints[key] = value; }
    void setPointer(const char* key, void* value) { pointers[key] = value; }
    template<class T, class Map> bool get(const Map& entries, const char* key, T* value) const {
        auto it = entries.find(key);
        if (it == entries.end()) return false;
        *value = static_cast<T>(it->second);
        return true;
    }
    bool findInt32(const char* k, int32_t* out) const { return get(ints,k,out); }
    bool findInt64(const char* k, int64_t* out) const { return get(ints,k,out); }
    bool findPointer(const char* k, void** out) const { return get(pointers,k,out); }
    bool findFloat(const char*, float*) const { return false; }
    bool findString(const char* k, AString* out) const {
        if (std::strcmp(k, "mime") || mime.empty()) return false;
        *out = mime;
        return true;
    }
    bool findMessage(const char*, sp<AMessage>*) const { return false; }
    void removeEntryByName(const char* key) { ints.erase(key); pointers.erase(key); }
};
struct ABuffer {
    std::vector<uint8_t> own;
    uint8_t* address;
    size_t cap;
    ABuffer(uint8_t* data,size_t size) : address(data), cap(size) {}
    explicit ABuffer(size_t size) : own(size), address(own.data()), cap(size) {}
    uint8_t* base() const { return address; }
    size_t capacity() const { return cap; }
};
struct MediaCodecBuffer {
    MediaCodecBuffer(const sp<AMessage>&, const sp<ABuffer>&) {}
    AMessage metadata;
    size_t off = 0, len = 0;
    AMessage* meta() { return &metadata; }
    size_t offset() const { return off; }
    size_t size() const { return len; }
    void setRange(size_t start, size_t length) { off = start; len = length; }
};
struct OH_AVCodec {};
struct OH_AVBuffer { std::vector<uint8_t> bytes; OH_AVCodecBufferAttr attr{}; };
struct OH_AVFormat { std::map<std::string, int> ints; };
struct ANativeWindow {};
status_t translateOh(OH_AVErrCode rc) { return rc == AV_ERR_NO_MEMORY ? NO_MEMORY : int(rc); }
'''
CHANNEL = r'''
struct Callback {
    int error = 0, action = 0;
    void onError(int rc,int mode) { error = rc; action = mode; }
    void onComponentConfigured(const sp<AMessage>&,const sp<AMessage>&) {}
    void onStartCompleted() {}
    void onFlushCompleted() {}
    void onEos(int) {}
};
struct OhBufferChannel {
    OhCodec* mCodec;
    std::mutex mLock;
    sp<MediaCodecBuffer> input, output;
    int offers = 0;
    explicit OhBufferChannel(OhCodec* owner) : mCodec(owner) {}
    void deliverInput(uint32_t,const sp<MediaCodecBuffer>& buffer) { input=buffer; ++offers; }
    void deliverOutput(uint32_t,const sp<MediaCodecBuffer>& buffer) { output=buffer; }
    status_t queueInputBuffer(const sp<MediaCodecBuffer>&);
};
struct OhCodec {
'''
CODEC_END = r'''
    Callback callback;
    Callback* mCallback = &callback;
    OH_AVCodec backend;
    OhCodec() : mChannel(std::make_shared<OhBufferChannel>(this)) { mCodec = &backend; }
    void onAllocate(const sp<AMessage>&) {}
    void onShutdown(bool) {}
    void onSetParameters(const sp<AMessage>&) {}
    void onOhError(int32_t) {}
    static void ohOnError(OH_AVCodec*, int32_t, void*) {}
    static void ohOnStreamChanged(OH_AVCodec*, OH_AVFormat*, void*) {}
    status_t bindWindowLocked(ANativeWindow*) { mOhWindow = reinterpret_cast<OHNativeWindow*>(1); return OK; }
    void releaseWindowLocked() { mOhWindow = nullptr; }
    sp<AMessage> outputFormatFromOh(OH_AVFormat*) { return new AMessage; }
};
struct Push { OH_AVCodecBufferAttr attr; std::vector<uint8_t> bytes; };
OH_AVBuffer* inputSlot;
std::vector<Push> pushes;
std::vector<int> formats;
bool rejectRgba, rejectAttr, rejectPush, invalidConfig, rejectDrain, drainUnlocked, rejectReset;
std::mutex* codecLock;
OhApi& ohApi() {
    static OhApi api = [] {
        OhApi stub;
        stub.kWidth="width"; stub.kHeight="height"; stub.kPixelFormat="pixel";
        stub.OH_AVFormat_Create=[]() { return new OH_AVFormat; };
        stub.OH_AVFormat_Destroy=[](OH_AVFormat* f) { delete f; };
        stub.OH_AVFormat_SetIntValue=[](OH_AVFormat* f,const char* k,int32_t v) { f->ints[k]=v; return true; };
        stub.OH_AVFormat_DumpInfo=[](OH_AVFormat*) -> const char* { return ""; };
        stub.OH_VideoDecoder_RegisterCallback=[](OH_AVCodec*,OH_AVCodecCallback,void*) { return AV_ERR_OK; };
        stub.OH_VideoDecoder_Configure=[](OH_AVCodec*,OH_AVFormat* f) {
            const int pixel = f->ints.count("pixel") ? f->ints.at("pixel") : -1;
            formats.push_back(pixel);
            if (invalidConfig) return AV_ERR_INVALID_STATE;
            if (pixel==5 && rejectRgba) { invalidConfig=true; return AV_ERR_INVALID_VAL; }
            return AV_ERR_OK;
        };
        stub.OH_VideoDecoder_Start=stub.OH_VideoDecoder_Flush=[](OH_AVCodec*) { return AV_ERR_OK; };
        stub.OH_VideoDecoder_Reset=[](OH_AVCodec*) { invalidConfig=false; return rejectReset ? AV_ERR_NO_MEMORY : AV_ERR_OK; };
        stub.OH_VideoDecoder_Destroy=[](OH_AVCodec*) { return AV_ERR_OK; };
        stub.OH_AVBuffer_GetAddr=[](OH_AVBuffer* b) { return b->bytes.data(); };
        stub.OH_AVBuffer_GetCapacity=[](OH_AVBuffer* b) -> int32_t { return b->bytes.size(); };
        stub.OH_AVBuffer_GetBufferAttr=[](OH_AVBuffer* b,OH_AVCodecBufferAttr* a) { *a=b->attr; return AV_ERR_OK; };
        stub.OH_AVBuffer_SetBufferAttr=[](OH_AVBuffer* b,const OH_AVCodecBufferAttr* a) {
            if (rejectAttr) return AV_ERR_INVALID_VAL;
            b->attr=*a;
            return AV_ERR_OK;
        };
        stub.OH_VideoDecoder_FreeOutputBuffer=[](OH_AVCodec*,uint32_t) { return AV_ERR_OK; };
        stub.OH_VideoDecoder_PushInputBuffer=[](OH_AVCodec*,uint32_t) {
            const auto a=inputSlot->attr;
            pushes.push_back({a,std::vector<uint8_t>(inputSlot->bytes.begin(),inputSlot->bytes.begin()+a.size)});
            if (rejectDrain && a.flags == AVCODEC_BUFFER_FLAGS_EOS && a.size == 0) {
                std::thread observer([] {
                    std::unique_lock<std::mutex> lock(*codecLock, std::try_to_lock);
                    drainUnlocked = lock.owns_lock();
                });
                observer.join();
                return AV_ERR_INVALID_VAL;
            }
            return rejectPush ? AV_ERR_INVALID_VAL : AV_ERR_OK;
        };
        return stub;
    }();
    return api;
}
'''
CASES = r'''
void check(bool ok, int id, const char* detail) {
    if (!ok) { std::cerr << "OC" << id << ": " << detail << std::endl; std::exit(42); }
}
struct Fixture {
    OhCodec codec;
    OH_AVBuffer slot{std::vector<uint8_t>(70000)};
    ANativeWindow window;
    Fixture(const char* name="OH.Media.Codec.Decoder.Video.AVC", bool surface=false, bool reject=false, bool resetFails=false) {
        pushes.clear(); formats.clear(); AMessage::events.clear(); AMessage::postError=0;
        rejectRgba=reject; rejectReset=resetFails; rejectAttr=rejectPush=invalidConfig=rejectDrain=drainUnlocked=false;
        codecLock=&codec.mLock;
        codec.mName=name; inputSlot=&slot;
        configure(surface);
    }
    void configure(bool surface, int pixel=-1, const char* mime="video/avc") {
        sp<AMessage> msg=new AMessage(codec.kWhatConfigure,&codec);
        msg->setInt32("width",8); msg->setInt32("height",8); msg->setInt32(kOhProtectionKey,0);
        msg->mime=mime;
        if (pixel >= 0) msg->setInt32("color-format",pixel);
        if (surface) msg->setPointer(kOhWindowKey,&window);
        codec.onMessageReceived(msg);
        if (!codec.callback.error) codec.onMessageReceived(new AMessage(codec.kWhatStart,&codec));
    }
    void dispatch() {
        auto msg=AMessage::events.at(0);
        AMessage::events.erase(AMessage::events.begin()); codec.onMessageReceived(msg);
    }
    void offer() { codec.ohOnNeedInputBuffer(nullptr,0,&slot,&codec); dispatch(); }
    void output() { codec.ohOnNewOutputBuffer(nullptr,0,&slot,&codec); dispatch(); }
    status_t send(size_t offset,size_t length,const char* key=nullptr) {
        auto b=codec.mChannel->input;
        if (key) b->meta()->setInt32(key,1);
        b->setRange(offset,length);
        return codec.mChannel->queueInputBuffer(b);
    }
};
void run(int id) {
    Fixture f;
    f.offer();
    auto meta=[&] { return f.codec.mChannel->input->meta(); };
    auto csd=[&](size_t off,size_t size) { check(f.send(off,size,"csd")==OK,id,"local CSD"); f.dispatch(); };
    using Bytes=std::vector<uint8_t>;
    switch (id) {
        case 1: {
            auto old=f.codec.mChannel->input;
            check(f.send(0,1)==OK,id,"first input");
            old->meta()->setInt32("csd",1);
            f.offer();
            check(old!=f.codec.mChannel->input && old->size()==1 && old->meta()->ints.count("csd") &&
                  !meta()->ints.count("csd"),id,"input wrapper replaced");
            check(f.send(0,1)==OK && pushes.size()==2 && pushes[1].attr.flags==0,id,"second input");
            break;
        }
        case 2: {
            auto old=f.codec.mChannel->input;
            csd(0,4);
            check(old!=f.codec.mChannel->input && old->size()==4 && old->meta()->ints.count("csd") &&
                  !meta()->ints.count("csd"),id,"redelivery wrapper replaced");
            check(f.send(0,0,"eos")==OK && pushes.size()==1 && pushes[0].attr.flags==1,id,"pure EOS");
            break;
        }
        case 3: {
            f.output(); auto old=f.codec.mChannel->output; old->meta()->setInt32("old",1); f.output();
            check(old!=f.codec.mChannel->output && old->meta()->ints.count("old") &&
                  !f.codec.mChannel->output->meta()->ints.count("old"),id,"output wrapper replaced");
            break;
        }
        case 16: case 4: {
            AMessage::postError=NO_INIT;
            check(f.send(0,1,"csd")==NO_INIT && AMessage::events.empty() && pushes.empty() &&
                  f.codec.mPendingCsd.empty(),id,"post failure rolls back CSD");
            AMessage::postError=0; csd(0,4); csd(2,3);
            check(f.send(0,0,"eos")==OK && pushes.size()==1 && pushes[0].attr.flags==1 &&
                  pushes[0].bytes.empty(),id,"empty EOS after CSD");
            Fixture hw("OMX.qcom.video.decoder.avc"); hw.offer();
            check(hw.send(0,4,"csd")==OK && AMessage::events.empty() && pushes.size()==1 &&
                  pushes[0].attr.flags==8,id,"hardware CSD");
            hw.offer();
            check(hw.send(0,70000)==OK && pushes[1].attr.size==70000,id,"full hardware frame");
            break;
        }
        case 5: {
            for (size_t i=0;i<20;++i) f.slot.bytes[i]=i+1;
            csd(0,4); csd(1,3);
            check(f.send(5,10)==OK && pushes[0].attr.flags==0 && pushes[0].attr.offset==0 &&
                  pushes[0].bytes==Bytes({1,2,3,4,2,3,4,6,7,8,9,10,11,12,13,14,15}),id,"CSD plus payload");
            f.offer();
            check(f.send(0,10,"eos")==OK && pushes[1].bytes.size()==10 &&
                  pushes[1].attr.flags==0,id,"final payload without repeated CSD or EOS");
            const int offers=f.codec.mChannel->offers;
            f.offer();
            check(pushes.size()==3 && pushes[2].bytes.empty() && pushes[2].attr.flags==1 &&
                  f.codec.mChannel->offers==offers,id,"deferred EOS consumes input slot");
            break;
        }
        case 6: {
            const auto original=f.slot.bytes;
            csd(0,65537);
            check(f.send(0,4464,"csd")==NO_MEMORY && pushes.empty() && AMessage::events.empty(),id,"CSD cap");
            check(f.send(0,4464)==NO_MEMORY && pushes.empty() && f.slot.bytes==original,id,"merged frame cap");
            check(f.send(69999,2)==NO_MEMORY && pushes.empty() && f.slot.bytes==original,id,"source range");
            check(f.send(0,1)==OK && pushes[0].bytes.size()==65538,id,"retry keeps prior CSD only");
            break;
        }
        case 7:
            meta()->setInt32("decode-only",1); meta()->setInt32("csd",1);
            check(f.send(0,0,"eos")==OK && pushes.size()==1 && pushes[0].attr.flags==1,id,"EOS flags");
            break;
        case 18: case 8: {
            f.slot.bytes[16]=99;
            check(f.send(16,32)==OK && pushes[0].attr.offset==0 &&
                  pushes[0].bytes.size()==32 && pushes[0].bytes[0]==99,id,"offset normalization");
            f.offer();
            std::fill_n(f.slot.bytes.begin(),16,88);
            const auto original=f.slot.bytes;
            rejectPush=true;
            check(f.send(16,32)==AV_ERR_INVALID_VAL && pushes.size()==2 && f.slot.bytes==original,id,"push rejection restores slot bytes");
            rejectPush=false; rejectAttr=true;
            check(f.send(16,32)!=OK && pushes.size()==2 && f.slot.bytes==original,id,"attribute failure restores slot bytes");
            rejectAttr=false;
            check(f.send(0,16)==OK && pushes.back().bytes==Bytes(16,88),id,"same slot retries with original prefix");
            break;
        }
        case 9: {
            check(f.send(0,1,"csd")==OK,id,"CSD before flush");
            auto stale=AMessage::events.at(0); AMessage::events.clear();
            f.codec.onMessageReceived(new AMessage(f.codec.kWhatFlush,&f.codec));
            f.codec.onMessageReceived(new AMessage(f.codec.kWhatResume,&f.codec));
            f.offer(); const int before=f.codec.mChannel->offers; f.codec.onMessageReceived(stale);
            check(f.codec.mChannel->offers==before,id,"stale message accepted");
            check(f.send(0,1)==OK && pushes[0].bytes.size()==1,id,"CSD crossed flush");
            f.offer(); check(f.send(0,1,"eos")==OK,id,"queue terminal frame");
            f.codec.onMessageReceived(new AMessage(f.codec.kWhatFlush,&f.codec));
            f.codec.onMessageReceived(new AMessage(f.codec.kWhatResume,&f.codec));
            f.offer(); check(pushes.size()==2,id,"deferred EOS crossed flush");
            break;
        }
        case 17: case 10: {
            Fixture sw("OH.Media.Codec.Decoder.Video.AVC",true); sw.output();
            check(formats==std::vector<int>{5} && sw.codec.mChannel->output->size()==256,id,"software RGBA");
            sw.configure(false);
            check(formats==std::vector<int>({5,2}),id,"reset explicitly selects NV12");
            Fixture hw("OMX.qcom.video.decoder.avc",true);
            check(formats==std::vector<int>{-1},id,"hardware pixel format");
            Fixture buffer;
            check(formats==std::vector<int>{-1},id,"buffer output format");
            Fixture fallback("OH.Media.Codec.Decoder.Video.AVC",true,true); fallback.output();
            check(formats==std::vector<int>({5,2}) && fallback.codec.mChannel->output->size()==96,id,"RGBA fallback");
            fallback.slot.attr.flags=1; fallback.output();
            check(fallback.codec.mChannel->output->size()==0,id,"empty surface EOS");
            Fixture noMemory("OH.Media.Codec.Decoder.Video.AVC",true,true,true);
            check(noMemory.codec.callback.error==NO_MEMORY && formats==std::vector<int>{5},id,"report failed Reset");
            break;
        }
        case 11: {
            f.configure(false,-1,"video/x-vnd.on2.vp9"); f.offer();
            f.slot.bytes[0]=1; f.slot.bytes[1]=1; csd(0,3);
            check(pushes.empty(),id,"VP9 metadata absorbed");
            f.slot.bytes[0]=0x82;
            check(f.send(0,1)==OK && pushes[0].bytes==Bytes{0x82},id,"VP9 keyframe unchanged");
            Fixture mpeg("OH.Media.Codec.Decoder.Video.MPEG4");
            mpeg.configure(false,-1,"video/mp4v-es"); mpeg.offer();
            check(mpeg.send(0,4,"csd")==OK && pushes.size()==1 && pushes[0].attr.flags==8,id,"MPEG-4 VOL");
            break;
        }
        case 12: {
            Fixture hw("OMX.qcom.video.decoder.avc",true);
            hw.slot.attr.flags=1; hw.output();
            check(hw.codec.mChannel->output->size()==96,id,"hardware final picture");
            break;
        }
        case 13: {
            Fixture sw("OH.Media.Codec.Decoder.Video.AVC",true);
            sw.configure(false,COLOR_FormatYUV420Flexible);
            check(formats==std::vector<int>({5,2}),id,"flexible YUV restores NV12");
            break;
        }
        case 14:
        case 15:
            check(f.send(0,1,"eos")==OK,id,"final payload queued");
            rejectDrain=true; f.offer();
            if (id==14) check(f.codec.callback.error==AV_ERR_INVALID_VAL &&
                             f.codec.callback.action==ACTION_CODE_FATAL,id,"drain failure is fatal");
            else check(drainUnlocked,id,"drain IPC leaves the codec mutex free");
            break;
    }
}
int main(int argc,char** argv) {
    if (argc==2) run(std::stoi(argv[1]));
    else for (int id=1;id<=18;++id) { run(id); std::cout << "PASS OC" << id << "\n"; }
}
'''

def main():
    source = Path(sys.argv[sys.argv.index("--codec-source") + 1]).read_text() \
        if "--codec-source" in sys.argv else CODEC.read_text()
    mutate = "--selftest-mutations" in sys.argv
    if mutate:
        if mutanchors is None:
            raise RuntimeError("mutation checks require mutanchors.py")
        anchors_only = mutanchors.only()
        for number, (name, old, _) in enumerate(MUTANTS, 1):
            if not mutanchors.check(f"OC{number}", method(source, name), old) and not anchors_only:
                raise RuntimeError(f"OC{number}: mutation anchor changed")
        if anchors_only:
            return mutanchors.done(len(MUTANTS))
    compiler = shutil.which("clang++") or shutil.which("c++")
    if compiler is None:
        hostreq.skip(Path(__file__).name, "no C++ compiler")
    with tempfile.TemporaryDirectory() as temp:
        binary, fixture = Path(temp) / "run", Path(temp) / "fixture.cpp"
        def execute(selected=None, *args):
            fixture.write_text(program(source, selected))
            includes = [f"-I{folder}" for folder in HEADERS]
            subprocess.run([compiler, "-std=c++17", "-pthread", "-Werror", "-Wno-multichar", *includes,
                            str(fixture), "-o", str(binary)], check=True, timeout=45)
            return subprocess.run([str(binary), *args], timeout=10, text=True, capture_output=True)
        cases = (sys.argv[sys.argv.index("--case") + 1],) if "--case" in sys.argv else ()
        control = execute(None, *cases)
        print(control.stdout, end="")
        print(control.stderr, end="", file=sys.stderr)
        control.check_returncode()
        if mutate:
            for number, selected in enumerate(MUTANTS, 1):
                result = execute(selected, str(number))
                if result.returncode != 42 or not result.stderr.startswith(f"OC{number}: "):
                    raise RuntimeError(f"OC{number} survived or did not reach its assertion: {result}")
                print(f"KILLED {result.stderr.strip()}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
