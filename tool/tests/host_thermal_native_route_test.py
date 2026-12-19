#!/usr/bin/env python3
"""Host test of the native tier-A thermalservice route (thermal_native_route_design_v1.html §8,
hotfix-C minimal surface after the PR #219 simplification -- Copilot ruling 2026-11-23):

ThermalServiceAdapter (src/framework/app-bridge/thermal/jni/thermal_service_adapter.{h,cpp}) serves
the IThermalService QUERY surface Genshin's ADPF path needs and matches AOSP everywhere else:
 - tier-A platformBinder() is NON-NULL (the SIGSEGV fix: checkService("thermalservice") no longer
   returns nullptr, so createAThermalManager / getThermalHeadroom do not deref a null manager);
 - getCurrentThermalStatus -> OH thermal level mapped to THERMAL_STATUS_*; when the OH thermal SA is
   absent/not-ready, OK + NONE (AOSP ThermalManagerService HAL-not-ready parity), never an error;
 - getThermalHeadroom -> NaN (the crash method); getThermalHeadroomThresholds / per-virtual-device
   -> EX_UNSUPPORTED_OPERATION;
 - getCurrentTemperatures* / getCurrentCoolingDevices* -> EX_SECURITY (AOSP gates these on
   DEVICE_POWER (signature|privileged); the in-process app caller never holds it);
 - ALL listener registration an honest non-crashing "unsupported" failure (register/unregister ->
   false); the full listener dispatcher is the follow-up PR #213.

OhThermalBridge::getThermalLevel acquires the OH thermal SA proxy PER CALL (samgr CheckSystemAbility
+ iface_cast<IThermalSrv>), holds a strong local ref across the OH IPC with no lock, and returns
false on absence/failure; there is no cache / death recipient / generation.  The REAL bridge is
compiled; OH is driven by a fake thermal SA (ohfake::g_fakeSa) that can be made absent or made to
die mid-call.

Source audits: kTierANames contains "thermalservice" (oh_native_service_manager.cpp); the
OH_BRIDGE_MOD_THERMAL create branch exists (oh_native_sm_provider.cpp); compile_oh_bridge.sh's
THERMAL case lists THERMAL, adds thermal_service_adapter.cpp + oh_thermal_bridge.cpp + the gen-aidl
srcs, and gates on sha256sum -c files.md5.

--selftest-mutations: each listed mutation, applied to the source, MUST make the test fail.
Run: python3 tool/tests/host_thermal_native_route_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]

TJNI = 'src/framework/app-bridge/thermal/jni/'
TGA = 'src/framework/app-bridge/thermal/gen-aidl/'
ADAPTER_CPP = TJNI + 'thermal_service_adapter.cpp'
ADAPTER_H = TJNI + 'thermal_service_adapter.h'
BRIDGE_H = TJNI + 'oh_thermal_bridge.h'
BRIDGE_CPP = TJNI + 'oh_thermal_bridge.cpp'
TEMP_H = TGA + 'include/android/Temperature.h'
COOL_H = TGA + 'include/android/CoolingDevice.h'
TEMP_CPP = TGA + 'src/android/Temperature.cpp'
COOL_CPP = TGA + 'src/android/CoolingDevice.cpp'
GENAIDL_INC = TGA + 'include'
FILES_MD5 = TGA + 'files.md5'
BN_H = TGA + 'include/android/os/BnThermalService.h'
TIER = 'src/framework/zygote-x/src/oh_native_service_manager.cpp'
PROV = 'src/framework/app-bridge/core/jni/oh_native_sm_provider.cpp'
BUILD = 'build/inner/app-bridge/compile_oh_bridge.sh'

FILES = (ADAPTER_CPP, ADAPTER_H, BRIDGE_H, BRIDGE_CPP, TEMP_H, COOL_H, TEMP_CPP, COOL_CPP, FILES_MD5, BN_H, TIER, PROV, BUILD)

# AOSP IThermalService.aidl declaration order == FIRST_CALL_TRANSACTION + N.
EXPECTED_TX_ORDER = (
    'registerThermalEventListener',
    'registerThermalEventListenerWithType',
    'unregisterThermalEventListener',
    'getCurrentTemperatures',
    'getCurrentTemperaturesWithType',
    'registerThermalStatusListener',
    'registerThermalStatusListenerForDevice',
    'unregisterThermalStatusListener',
    'getCurrentThermalStatus',
    'getCurrentThermalStatusForDevice',
    'getCurrentCoolingDevices',
    'getCurrentCoolingDevicesWithType',
    'getThermalHeadroom',
    'getThermalHeadroomThresholds',
    'registerThermalHeadroomListener',
    'unregisterThermalHeadroomListener',
)


# --------------------------------------------------------------------------- stand-in headers
SHIM = {}

SHIM['utils/Errors.h'] = r'''
#pragma once
namespace android { typedef int status_t; enum { OK = 0, NO_ERROR = 0, BAD_VALUE = -22, UNKNOWN_TRANSACTION = -1, DEAD_OBJECT = -32 }; }
'''

SHIM['utils/String16.h'] = r'''
#pragma once
#include <string>
#include <cstdint>
namespace android {
class String16 {
public:
    String16() {}
    String16(const char* s) { if (s) { while (*s) { data_.push_back((char16_t)(unsigned char)*s); ++s; } } }
    bool operator==(const String16& o) const { return data_ == o.data_; }
    bool operator!=(const String16& o) const { return data_ != o.data_; }
    const std::u16string& u16() const { return data_; }
    std::string utf8() const { std::string r; for (char16_t c : data_) r.push_back((char)c); return r; }
    size_t size() const { return data_.size(); }
private:
    std::u16string data_;
};
}  // namespace android
'''

SHIM['utils/String8.h'] = r'''
#pragma once
#include <string>
namespace android {
class String8 {
public:
    String8() {}
    String8(const char* s) : s_(s ? s : "") {}
    const char* c_str() const { return s_.c_str(); }
private:
    std::string s_;
};
}  // namespace android
'''

SHIM['utils/RefBase.h'] = r'''
#pragma once
#include <atomic>
namespace android {
class RefBase {
public:
    void incStrong(const void*) const { ++mCount; }
    void decStrong(const void*) const { if (--mCount == 0) delete this; }
    virtual ~RefBase() {}
private:
    mutable std::atomic<int> mCount{0};
};
}  // namespace android
'''

SHIM['utils/StrongPointer.h'] = r'''
#pragma once
#include <cstddef>
#include <utility>
namespace android {
template <typename T>
class sp {
public:
    sp() = default;
    sp(T* t) : p_(t) { if (p_) p_->incStrong(this); }
    sp(const sp& o) : p_(o.p_) { if (p_) p_->incStrong(this); }
    template <typename U> sp(const sp<U>& o) : p_(o.get()) { if (p_) p_->incStrong(this); }
    sp& operator=(const sp& o) { if (o.p_) o.p_->incStrong(this); if (p_) p_->decStrong(this); p_ = o.p_; return *this; }
    ~sp() { if (p_) p_->decStrong(this); }
    T* get() const { return p_; }
    T* operator->() const { return p_; }
    T& operator*() const { return *p_; }
    explicit operator bool() const { return p_ != nullptr; }
    bool operator==(const sp& o) const { return p_ == o.p_; }
    bool operator!=(const sp& o) const { return p_ != o.p_; }
    bool operator==(std::nullptr_t) const { return p_ == nullptr; }
    bool operator!=(std::nullptr_t) const { return p_ != nullptr; }
    template <typename... A> static sp make(A&&... a) { return sp(new T(std::forward<A>(a)...)); }
private:
    T* p_ = nullptr;
};
}  // namespace android
'''

SHIM['utils/Log.h'] = r'''
#pragma once
#ifndef ALOGE
#define ALOGE(...) ((void)0)
#endif
#define ALOGW(...) ((void)0)
#define ALOGI(...) ((void)0)
#define ALOGD(...) ((void)0)
#define ALOGV(...) ((void)0)
'''

SHIM['binder/Status.h'] = r'''
#pragma once
#include <cstdint>
#include <utils/Errors.h>
#include <utils/String8.h>
namespace android { namespace binder {
// Stand-in for binder::Status: enough of the exception model for the adapter's
// EX_UNSUPPORTED_OPERATION / EX_SECURITY returns.
class Status {
public:
    enum Exception {
        EX_NONE = 0,
        EX_SECURITY = -1,
        EX_ILLEGAL_ARGUMENT = -3,
        EX_ILLEGAL_STATE = -5,
        EX_UNSUPPORTED_OPERATION = -7,
        EX_TRANSACTION_FAILED = -129,
    };
    Status() {}
    static Status ok() { return Status(); }
    static Status fromExceptionCode(int32_t ex) { Status x; x.mException = ex; return x; }
    static Status fromExceptionCode(int32_t ex, const ::android::String8& msg) {
        Status x; x.mException = ex; x.mMessage = msg.c_str(); return x;
    }
    static Status fromStatusT(status_t s) {
        Status x;
        if (s != OK) { x.mException = EX_TRANSACTION_FAILED; x.mErrorCode = s; }
        return x;
    }
    bool isOk() const { return mException == EX_NONE; }
    int32_t exceptionCode() const { return mException; }
    const char* exceptionMessage() const { return mMessage.c_str(); }
    status_t transactionError() const { return mException == EX_TRANSACTION_FAILED ? mErrorCode : OK; }
private:
    int32_t mException = EX_NONE;
    status_t mErrorCode = OK;
    std::string mMessage;
};
}}  // namespace android::binder
'''

SHIM['binder/Parcelable.h'] = r'''
#pragma once
#include <cstdint>
#include <utils/Errors.h>
#include <utils/String16.h>
namespace android {
class Parcel;
class Parcelable {
public:
    virtual ~Parcelable() {}
    virtual status_t writeToParcel(Parcel* parcel) const = 0;
    virtual status_t readFromParcel(const Parcel* parcel) = 0;
};
}  // namespace android
'''

SHIM['binder/Parcel.h'] = r'''
#pragma once
#include <vector>
#include <string>
#include <cstdint>
#include <utils/Errors.h>
#include <utils/String16.h>
namespace android {
class Parcel {
public:
    enum Tag { F, I32, U32, S16 };
    struct Entry { Tag tag; double num; String16 str; };
    std::vector<Entry> entries;
    std::vector<std::string> ops;
    mutable size_t cursor = 0;
    mutable bool mismatch = false;

    status_t writeFloat(float v) { entries.push_back({F, (double)v, String16()}); ops.push_back("f"); return OK; }
    status_t writeInt32(int32_t v) { entries.push_back({I32, (double)v, String16()}); ops.push_back("i32"); return OK; }
    status_t writeUint32(uint32_t v) { entries.push_back({U32, (double)v, String16()}); ops.push_back("u32"); return OK; }
    status_t writeString16(const String16& s) { Entry e; e.tag = S16; e.num = 0; e.str = s; entries.push_back(e); ops.push_back("s16"); return OK; }

    status_t readFloat(float* v) const { Entry e = next(F); *v = (float)e.num; return OK; }
    status_t readInt32(int32_t* v) const { Entry e = next(I32); *v = (int32_t)e.num; return OK; }
    status_t readUint32(uint32_t* v) const { Entry e = next(U32); *v = (uint32_t)e.num; return OK; }
    status_t readString16(String16* v) const { Entry e = next(S16); *v = e.str; return OK; }
private:
    Entry next(Tag want) const {
        if (cursor >= entries.size()) { mismatch = true; return {want, 0, String16()}; }
        Entry e = entries[cursor++];
        if (e.tag != want) mismatch = true;
        return e;
    }
};
}  // namespace android
'''

SHIM['binder/IInterface.h'] = r'''
#pragma once
#include <utils/RefBase.h>
#include <utils/StrongPointer.h>
namespace android {
class IBinder;
class IInterface : public virtual RefBase {
public:
    virtual IBinder* onAsBinder() = 0;
    static sp<IBinder> asBinder(const sp<IInterface>& i);
};
}  // namespace android
'''

SHIM['binder/IBinder.h'] = r'''
#pragma once
#include <cstdint>
#include <utils/RefBase.h>
#include <utils/StrongPointer.h>
#include <binder/IInterface.h>
namespace android {
class IBinder : public virtual RefBase {
public:
    enum { FIRST_CALL_TRANSACTION = 0x00000001 };
    virtual ~IBinder() {}
};
inline sp<IBinder> IInterface::asBinder(const sp<IInterface>& i) {
    return i != nullptr ? sp<IBinder>(i->onAsBinder()) : sp<IBinder>();
}
}  // namespace android
'''

SHIM['android/os/IThermalStatusListener.h'] = r'''
#pragma once
#include <cstdint>
#include <binder/IInterface.h>
#include <binder/Status.h>
namespace android { namespace os {
class IThermalStatusListener : public ::android::IInterface {
public:
    virtual ::android::binder::Status onStatusChange(int32_t status) = 0;
};
}}  // namespace android::os
'''

SHIM['android/os/IThermalEventListener.h'] = r'''
#pragma once
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <android/Temperature.h>
namespace android { namespace os {
class IThermalEventListener : public ::android::IInterface {
public:
    virtual ::android::binder::Status notifyThrottling(const ::android::os::Temperature& temperature) = 0;
};
}}  // namespace android::os
'''

SHIM['android/os/IThermalHeadroomListener.h'] = r'''
#pragma once
#include <cstdint>
#include <vector>
#include <binder/IInterface.h>
#include <binder/Status.h>
namespace android { namespace os {
class IThermalHeadroomListener : public ::android::IInterface {
public:
    virtual ::android::binder::Status onHeadroomChange(float headroom, float forecastHeadroom,
            int32_t forecastSeconds, const ::std::vector<float>& thresholds) = 0;
};
}}  // namespace android::os
'''

SHIM['android/os/BnThermalService.h'] = r'''
#pragma once
#include <cstdint>
#include <vector>
#include <binder/IInterface.h>
#include <binder/IBinder.h>
#include <binder/Status.h>
#include <utils/StrongPointer.h>
#include <android/Temperature.h>
#include <android/CoolingDevice.h>
#include <android/os/IThermalEventListener.h>
#include <android/os/IThermalStatusListener.h>
#include <android/os/IThermalHeadroomListener.h>
namespace android { namespace os {
class IThermalService : public ::android::IInterface {};
class BnThermalService : public IThermalService, public ::android::IBinder {
public:
    BnThermalService() {}
    ::android::IBinder* onAsBinder() override { return this; }
    virtual ::android::binder::Status registerThermalEventListener(
            const ::android::sp<IThermalEventListener>& listener, bool* _aidl_return) = 0;
    virtual ::android::binder::Status registerThermalEventListenerWithType(
            const ::android::sp<IThermalEventListener>& listener, int32_t type, bool* _aidl_return) = 0;
    virtual ::android::binder::Status unregisterThermalEventListener(
            const ::android::sp<IThermalEventListener>& listener, bool* _aidl_return) = 0;
    virtual ::android::binder::Status getCurrentTemperatures(
            ::std::vector<Temperature>* _aidl_return) = 0;
    virtual ::android::binder::Status getCurrentTemperaturesWithType(
            int32_t type, ::std::vector<Temperature>* _aidl_return) = 0;
    virtual ::android::binder::Status registerThermalStatusListener(
            const ::android::sp<IThermalStatusListener>& listener, bool* _aidl_return) = 0;
    virtual ::android::binder::Status registerThermalStatusListenerForDevice(
            int32_t deviceId, const ::android::sp<IThermalStatusListener>& listener, bool* _aidl_return) = 0;
    virtual ::android::binder::Status unregisterThermalStatusListener(
            const ::android::sp<IThermalStatusListener>& listener, bool* _aidl_return) = 0;
    virtual ::android::binder::Status getCurrentThermalStatus(int32_t* _aidl_return) = 0;
    virtual ::android::binder::Status getCurrentThermalStatusForDevice(
            int32_t deviceId, int32_t* _aidl_return) = 0;
    virtual ::android::binder::Status getCurrentCoolingDevices(
            ::std::vector<CoolingDevice>* _aidl_return) = 0;
    virtual ::android::binder::Status getCurrentCoolingDevicesWithType(
            int32_t type, ::std::vector<CoolingDevice>* _aidl_return) = 0;
    virtual ::android::binder::Status getThermalHeadroom(int32_t forecastSeconds, float* _aidl_return) = 0;
    virtual ::android::binder::Status getThermalHeadroomThresholds(::std::vector<float>* _aidl_return) = 0;
    virtual ::android::binder::Status registerThermalHeadroomListener(
            const ::android::sp<IThermalHeadroomListener>& listener, bool* _aidl_return) = 0;
    virtual ::android::binder::Status unregisterThermalHeadroomListener(
            const ::android::sp<IThermalHeadroomListener>& listener, bool* _aidl_return) = 0;
};
}}  // namespace android::os
'''

SHIM['oh_adapter_log.h'] = r'''
#pragma once
#define OH_ADAPTER_DOMAIN_NATIVE 0
#define OH_ADAPTER_DOMAIN_IPC 1
#undef LOGD
#undef LOGI
#undef LOGW
#undef LOGE
#define LOGD(...) ((void)0)
#define LOGI(...) ((void)0)
#define LOGW(...) ((void)0)
#define LOGE(...) ((void)0)
'''


# --------------------------------------------------------------------------- fake OH SA runtime
# The REAL oh_thermal_bridge.cpp is compiled, so the host provides the OH types it uses: a
# refcounted OHOS::sptr (so "holds a strong ref across the call" is modelled), IRemoteObject,
# samgr CheckSystemAbility, and a typed IThermalSrv proxy -- driven by ohfake::g_fakeSa, a
# test-controlled thermal SA that can be made absent or made to DIE mid-call.  Null-safety teeth:
# ~FakeThermalSrv sets destroyedDuringCall if destroyed while a call is in flight.
SHIM['fake_oh.h'] = r'''
#pragma once
#include <cstdint>
#include <cstddef>
#include <mutex>

namespace OHOS {
using ErrCode = int32_t;
constexpr ErrCode ERR_OK = 0;
constexpr ErrCode ERR_FAIL = 1;        // a LIVE service's business error (unused by the level query)
enum { DEAD_OBJECT = -32 };            // -EPIPE: the transport binder-death code (ipc_types.h)
enum { POWER_MANAGER_THERMAL_SERVICE_ID = 3303 };
#define DECLARE_INTERFACE_DESCRIPTOR(x)

class RefBase {
public:
    virtual ~RefBase() {}
    void IncRef() const { ++refCount_; }
    void DecRef() const { if (--refCount_ == 0) delete this; }
    mutable int refCount_ = 0;
};
template <typename T> class sptr {
public:
    sptr() : p_(nullptr) {}
    sptr(std::nullptr_t) : p_(nullptr) {}
    sptr(T* p) : p_(p) { if (p_) p_->IncRef(); }
    sptr(const sptr& o) : p_(o.p_) { if (p_) p_->IncRef(); }
    sptr& operator=(const sptr& o) { T* q = o.p_; if (q) q->IncRef(); if (p_) p_->DecRef(); p_ = q; return *this; }
    sptr& operator=(T* q) { if (q) q->IncRef(); if (p_) p_->DecRef(); p_ = q; return *this; }
    sptr& operator=(std::nullptr_t) { if (p_) p_->DecRef(); p_ = nullptr; return *this; }
    ~sptr() { if (p_) p_->DecRef(); }
    T* operator->() const { return p_; }
    T* GetRefPtr() const { return p_; }
    explicit operator bool() const { return p_ != nullptr; }
    bool operator==(std::nullptr_t) const { return p_ == nullptr; }
    bool operator!=(std::nullptr_t) const { return p_ != nullptr; }
private:
    T* p_;
};

class IRemoteObject : public RefBase { public: ~IRemoteObject() override {} };
class IRemoteBroker : public RefBase { public: ~IRemoteBroker() override {} };

class ISystemAbilityManager : public RefBase {
public:
    virtual sptr<IRemoteObject> CheckSystemAbility(int32_t said) = 0;
    ~ISystemAbilityManager() override {}
};
class SystemAbilityManagerClient {
public:
    static SystemAbilityManagerClient& GetInstance();
    sptr<ISystemAbilityManager> GetSystemAbilityManager();
};
namespace PowerMgr {
class IThermalSrv : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.PowerMgr.IThermalSrv");
    virtual ErrCode GetThermalLevel(int32_t& level) = 0;
    ~IThermalSrv() override {}
};
}  // namespace PowerMgr
}  // namespace OHOS

// ---- test-controlled fake thermal system ability ----
namespace ohfake {
struct FakeSa {
    std::mutex m;
    bool present = true;
    int level = 0;
    bool dieOnNextCall = false;        // the next GetThermalLevel returns DEAD_OBJECT (SA dies mid-call)
    bool inCall = false;
    bool destroyedDuringCall = false;  // null-safety teeth: set iff the proxy is freed mid-call
    int checkCalls = 0;                // samgr CheckSystemAbility invocations (per-call liveness probe)
    void reset() {
        std::lock_guard<std::mutex> lk(m);
        present = true; level = 0; dieOnNextCall = false; inCall = false;
        destroyedDuringCall = false; checkCalls = 0;
    }
    bool presentNow() { std::lock_guard<std::mutex> lk(m); return present; }
};
extern FakeSa g_fakeSa;

class FakeThermalSrv : public OHOS::PowerMgr::IThermalSrv {
public:
    ~FakeThermalSrv() override { if (g_fakeSa.inCall) g_fakeSa.destroyedDuringCall = true; }
    OHOS::ErrCode GetThermalLevel(int32_t& level) override {
        g_fakeSa.inCall = true;
        bool die = false;
        { std::lock_guard<std::mutex> lk(g_fakeSa.m);
          if (g_fakeSa.dieOnNextCall) { g_fakeSa.dieOnNextCall = false; g_fakeSa.present = false; die = true; } }
        OHOS::ErrCode ec;
        if (die || !g_fakeSa.presentNow()) {
            level = 7;   // transport death: leave GARBAGE (ESCAPE) in the out-param -- the bridge
            ec = OHOS::DEAD_OBJECT;   // MUST ignore level on a failed call (a bug that trusts it -> SHUTDOWN)
        } else { level = g_fakeSa.level; ec = OHOS::ERR_OK; }
        g_fakeSa.inCall = false;
        return ec;
    }
};
class FakeSaMgr : public OHOS::ISystemAbilityManager {
public:
    OHOS::sptr<OHOS::IRemoteObject> CheckSystemAbility(int32_t said) override {
        { std::lock_guard<std::mutex> lk(g_fakeSa.m); ++g_fakeSa.checkCalls; }
        if (said != OHOS::POWER_MANAGER_THERMAL_SERVICE_ID) return nullptr;
        if (!g_fakeSa.presentNow()) return nullptr;
        return OHOS::sptr<OHOS::IRemoteObject>(new OHOS::IRemoteObject());
    }
};
}  // namespace ohfake

namespace OHOS {
inline SystemAbilityManagerClient& SystemAbilityManagerClient::GetInstance() {
    static SystemAbilityManagerClient c; return c;
}
inline sptr<ISystemAbilityManager> SystemAbilityManagerClient::GetSystemAbilityManager() {
    return sptr<ISystemAbilityManager>(new ohfake::FakeSaMgr());
}
template <typename T> sptr<T> iface_cast(const sptr<IRemoteObject>& o);
template <> inline sptr<PowerMgr::IThermalSrv> iface_cast<PowerMgr::IThermalSrv>(const sptr<IRemoteObject>& o) {
    if (o == nullptr) return nullptr;
    return sptr<PowerMgr::IThermalSrv>(new ohfake::FakeThermalSrv());
}
}  // namespace OHOS
'''
SHIM['iremote_object.h'] = '#pragma once\n#include "fake_oh.h"\n'
SHIM['iservice_registry.h'] = '#pragma once\n#include "fake_oh.h"\n'
SHIM['system_ability_definition.h'] = '#pragma once\n#include "fake_oh.h"\n'
SHIM['ithermal_srv.h'] = '#pragma once\n#include "fake_oh.h"\n'

DRIVER = r'''
#include <android/os/BnThermalService.h>
#include "thermal_service_adapter.h"
#include "oh_thermal_bridge.h"
#include "fake_oh.h"   // ohfake::FakeSa / g_fakeSa -- drives the COMPILED real bridge
#include <utils/Errors.h>
#include <utils/String16.h>
#include <binder/Parcel.h>
#include <binder/Status.h>
#include <android/Temperature.h>
#include <android/CoolingDevice.h>
#include <cmath>
#include <cstdio>
#include <string>
#include <utility>
#include <vector>

using namespace android;
using android::binder::Status;
namespace at = adapter::thermal;

namespace ohfake { FakeSa g_fakeSa; }
using ohfake::g_fakeSa;

static void sa_live(int level) { g_fakeSa.reset(); g_fakeSa.present = true; g_fakeSa.level = level; }
static void sa_absent() { g_fakeSa.reset(); g_fakeSa.present = false; }

struct FakeStatus : public os::IThermalStatusListener, public IBinder {
    int calls = 0;
    IBinder* onAsBinder() override { return this; }
    binder::Status onStatusChange(int32_t) override { calls++; return binder::Status::ok(); }
};
struct FakeEvent : public os::IThermalEventListener, public IBinder {
    int count = 0;
    IBinder* onAsBinder() override { return this; }
    binder::Status notifyThrottling(const os::Temperature&) override { count++; return binder::Status::ok(); }
};

static int n = 0, fails = 0;
static void check(bool ok, const char* w) { n++; if (!ok) { fails++; std::printf("FAIL  %s\n", w); } }
static void eqi(long long g, long long w, const char* wh) {
    n++; if (g != w) { fails++; std::printf("FAIL  %s  got=%lld want=%lld\n", wh, g, w); }
}
static void eqf(float g, float w, const char* wh) {
    n++; if (std::fabs(g - w) > 1e-6f) { fails++; std::printf("FAIL  %s  got=%f want=%f\n", wh, (double)g, (double)w); }
}

enum { ST_NONE = 0, ST_LIGHT = 1, ST_MODERATE = 2, ST_SEVERE = 3, ST_CRITICAL = 4, ST_EMERGENCY = 5, ST_SHUTDOWN = 6 };
enum { TYPE_CPU = 0, TYPE_BATTERY = 2, TYPE_SKIN = 3 };
enum { EX_NONE = 0, EX_SECURITY = -1, EX_UNSUPPORTED_OPERATION = -7 };

int main() {
    // 0. tier-A: platformBinder() is non-null and a stable singleton.  This IS the SIGSEGV fix --
    //    checkService("thermalservice") must hand back a real object, so createAThermalManager no
    //    longer returns nullptr and getThermalHeadroom no longer dereferences a null manager.
    {
        sp<IBinder> a = at::ThermalServiceAdapter::platformBinder();
        sp<IBinder> b = at::ThermalServiceAdapter::platformBinder();
        check(a != nullptr, "platformBinder() returns a non-null tier-A binder (no null manager -> no SIGSEGV)");
        check(a.get() == b.get(), "platformBinder() is a process-wide singleton (same object)");
    }
    // 1. OH level -> Android status map (live SA).
    {
        at::ThermalServiceAdapter svc;
        int want[8] = {ST_NONE, ST_NONE, ST_LIGHT, ST_MODERATE, ST_SEVERE, ST_CRITICAL, ST_EMERGENCY, ST_SHUTDOWN};
        for (int lvl = 0; lvl < 8; ++lvl) {
            sa_live(lvl);
            int32_t st = -1; Status s = svc.getCurrentThermalStatus(&st);
            check(s.isOk(), "getCurrentThermalStatus OK for a live OH level");
            eqi(st, want[lvl], "level->status map");
        }
    }
    // 2. unknown OH level -> NONE (documented gap, not guessed).
    {
        at::ThermalServiceAdapter svc; sa_live(99);
        int32_t st = -1; svc.getCurrentThermalStatus(&st);
        eqi(st, ST_NONE, "unknown OH level -> NONE (documented, not a guess)");
    }
    // 3. headroom -> NaN (the exact method whose null deref crashed r11); thresholds unsupported.
    {
        at::ThermalServiceAdapter svc; sa_live(0);
        float hr = 1.0f; Status s = svc.getThermalHeadroom(0, &hr);
        check(s.isOk() && std::isnan(hr), "getThermalHeadroom -> NaN (OH has no forecast; crash-fix value)");
        std::vector<float> th; Status s2 = svc.getThermalHeadroomThresholds(&th);
        eqi(s2.exceptionCode(), EX_UNSUPPORTED_OPERATION, "getThermalHeadroomThresholds -> EX_UNSUPPORTED_OPERATION");
    }
    // 4. OH absent -> AOSP HAL-not-ready parity: OK + NONE on getCurrentThermalStatus (never a crash,
    //    never an error for this API).  CheckSystemAbility returns null -> absent.
    {
        at::ThermalServiceAdapter svc; sa_absent();
        int32_t st = 123; Status s = svc.getCurrentThermalStatus(&st);
        check(s.isOk(), "OH absent: getCurrentThermalStatus -> OK (AOSP HAL-not-ready parity, not an error)");
        eqi(st, ST_NONE, "OH absent: status -> NONE (AOSP default when the HAL is not ready)");
    }
    // 5. live -> dead -> AOSP parity, NO latch: a query maps the live level; after the SA dies the
    //    next query returns OK + NONE (per-call re-acquire, no 'connected' latch).
    {
        at::ThermalServiceAdapter svc; sa_live(3);
        int32_t st = -1; Status s = svc.getCurrentThermalStatus(&st);
        check(s.isOk() && st == ST_MODERATE, "live: getCurrentThermalStatus OK before death");
        g_fakeSa.reset(); g_fakeSa.present = false;   // SA goes away
        int32_t st2 = 123; Status s2 = svc.getCurrentThermalStatus(&st2);
        check(s2.isOk() && st2 == ST_NONE, "after SA death: OK + NONE (no latch, AOSP parity)");
    }
    // 6. death DURING a call is null-safe: the bridge holds a strong local proxy ref across the IPC,
    //    so the proxy is NOT destroyed mid-call; the call returns gracefully (NONE), no crash/UAF.
    {
        at::ThermalServiceAdapter svc; sa_live(2);
        g_fakeSa.dieOnNextCall = true;   // the SA dies in the middle of the next proxy call
        int32_t st = 123; Status s = svc.getCurrentThermalStatus(&st);
        check(s.isOk() && st == ST_NONE, "death-mid-call: graceful OK + NONE (no crash)");
        check(!g_fakeSa.destroyedDuringCall, "death-mid-call: proxy NOT freed during the call (strong local ref held -- null-safe)");
    }
    // 7. temperatures are DEVICE_POWER-gated -> EX_SECURITY (AOSP parity), live or absent, no OH read.
    {
        at::ThermalServiceAdapter svc; sa_live(2);
        std::vector<os::Temperature> out; Status s = svc.getCurrentTemperatures(&out);
        eqi(s.exceptionCode(), EX_SECURITY, "getCurrentTemperatures -> EX_SECURITY (DEVICE_POWER gate)");
        check(out.empty(), "getCurrentTemperatures returns no data on denial");
        std::vector<os::Temperature> out2; Status s2 = svc.getCurrentTemperaturesWithType(TYPE_CPU, &out2);
        eqi(s2.exceptionCode(), EX_SECURITY, "getCurrentTemperaturesWithType -> EX_SECURITY (DEVICE_POWER gate)");
        sa_absent();   // gate does not depend on OH liveness
        std::vector<os::Temperature> out3; Status s3 = svc.getCurrentTemperatures(&out3);
        eqi(s3.exceptionCode(), EX_SECURITY, "getCurrentTemperatures -> EX_SECURITY even when OH absent (gate first)");
    }
    // 8. cooling devices are DEVICE_POWER-gated -> EX_SECURITY (AOSP parity).
    {
        at::ThermalServiceAdapter svc; sa_live(0);
        std::vector<os::CoolingDevice> cd; Status s = svc.getCurrentCoolingDevices(&cd);
        eqi(s.exceptionCode(), EX_SECURITY, "getCurrentCoolingDevices -> EX_SECURITY (DEVICE_POWER gate)");
        std::vector<os::CoolingDevice> cd2; Status s2 = svc.getCurrentCoolingDevicesWithType(0, &cd2);
        eqi(s2.exceptionCode(), EX_SECURITY, "getCurrentCoolingDevicesWithType -> EX_SECURITY (DEVICE_POWER gate)");
    }
    // 9. per-virtual-device -> EX_UNSUPPORTED_OPERATION (AOSP flag-off).
    {
        at::ThermalServiceAdapter svc; sa_live(0);
        int32_t d = 0; Status s = svc.getCurrentThermalStatusForDevice(0, &d);
        eqi(s.exceptionCode(), EX_UNSUPPORTED_OPERATION, "getCurrentThermalStatusForDevice -> EX_UNSUPPORTED_OPERATION");
    }
    // 10. listeners: honest "unsupported", NON-crashing (a real listener object passed), no callback.
    {
        at::ThermalServiceAdapter svc; sa_live(2);
        sp<FakeStatus> ls = sp<FakeStatus>::make();
        bool b = true; Status s = svc.registerThermalStatusListener(ls, &b);
        check(s.isOk() && b == false, "registerThermalStatusListener -> false (unsupported, non-crash)");
        bool u = true; svc.unregisterThermalStatusListener(ls, &u);
        check(u == false, "unregisterThermalStatusListener -> false");
        check(ls->calls == 0, "no callback is ever delivered (no dispatcher)");
        sp<FakeEvent> le = sp<FakeEvent>::make();
        bool b2 = true; Status se = svc.registerThermalEventListener(le, &b2);
        eqi(se.exceptionCode(), EX_SECURITY, "registerThermalEventListener -> EX_SECURITY (DEVICE_POWER; delivers temps)");
        bool b3 = true; Status se2 = svc.registerThermalEventListenerWithType(le, TYPE_CPU, &b3);
        eqi(se2.exceptionCode(), EX_SECURITY, "registerThermalEventListenerWithType -> EX_SECURITY (DEVICE_POWER)");
        bool b3u = true; Status se3 = svc.unregisterThermalEventListener(le, &b3u);
        eqi(se3.exceptionCode(), EX_SECURITY, "unregisterThermalEventListener -> EX_SECURITY (DEVICE_POWER)");
        bool b4 = true; Status s4 = svc.registerThermalStatusListenerForDevice(0, ls, &b4);
        check(b4 == false && s4.exceptionCode() == EX_UNSUPPORTED_OPERATION, "registerForDevice -> EX_UNSUPPORTED_OPERATION");
    }
    // 11. parcelable field order (marshalling teeth) via the tag-checked fake Parcel.
    {
        Parcel p;
        os::Temperature t; t.mValue = 42.5f; t.mType = TYPE_BATTERY; t.mName = String16("battery"); t.mStatus = ST_LIGHT;
        t.writeToParcel(&p);
        os::Temperature r; r.readFromParcel(&p);
        check(!p.mismatch, "Temperature parcel field order matches write<->read (tag-checked)");
        eqf(r.mValue, 42.5f, "Temperature round-trip mValue"); eqi(r.mType, TYPE_BATTERY, "Temperature round-trip mType");
        eqi(r.mStatus, ST_LIGHT, "Temperature round-trip mStatus");
        Parcel p2;
        os::CoolingDevice cd; cd.mValue = 7.0f; cd.mType = 3u; cd.mName = String16("fan");
        cd.writeToParcel(&p2);
        os::CoolingDevice cr; cr.readFromParcel(&p2);
        check(!p2.mismatch, "CoolingDevice parcel field order matches (mType uint32, tag-checked)");
        eqi((long long)cr.mType, 3, "CoolingDevice round-trip mType");
    }

    std::printf("passed=%d failed=%d\n", n - fails, fails);
    return fails ? 1 : 0;
}
'''


# --------------------------------------------------------------------------- source audits
def audit(root):
    out = []
    tier = (root / TIER).read_text()
    m = re.search(r'kTierANames\[\]\s*=\s*\{(.*?)\}', tier, re.S)
    interior = re.sub(r'//[^\n]*', '', m.group(1)) if m else ''
    if not m or '"thermalservice"' not in interior:
        out.append('FAIL audit: kTierANames no longer lists "thermalservice" (as an entry)')
    prov = (root / PROV).read_text()
    bn = (root / BN_H).read_text()
    tx = re.findall(r'TRANSACTION_(\w+)\s*=\s*::android::IBinder::FIRST_CALL_TRANSACTION\s*\+\s*(\d+)', bn)
    got_ids = [(name, int(num)) for name, num in tx]
    want_ids = [(name, i) for i, name in enumerate(EXPECTED_TX_ORDER)]
    if got_ids != want_ids:
        out.append('FAIL audit: BnThermalService TRANSACTION_* ids/order drifted from AOSP AIDL '
                   'order (got %r)' % [name for name, _ in tx])
    tb = re.search(r'strcmp\(name, "thermalservice"\)(.*?)#endif', prov, re.S)
    if not tb or 'incStrong(reinterpret_cast<void*>(&OhNativeSmCreateService))' not in tb.group(1):
        out.append('FAIL audit: THERMAL provider branch no longer takes the factory incStrong on '
                   'the returned singleton')
    checks = [
        ('provider: THERMAL ifdef include', PROV,
         r'#ifdef OH_BRIDGE_MOD_THERMAL\s*\n#include "thermal_service_adapter\.h"'),
        ('provider: THERMAL create branch keyed on "thermalservice"', PROV,
         r'#ifdef OH_BRIDGE_MOD_THERMAL\s*\n\s*if \(raw == nullptr && strcmp\(name, "thermalservice"\) == 0\)'),
        ('provider: THERMAL branch serves ThermalServiceAdapter::platformBinder()', PROV,
         r'adapter::thermal::ThermalServiceAdapter::platformBinder\(\)'),
        ('build: THERMAL in the stage roster', BUILD, r'STAGE_MODULES=\([^)]*\bTHERMAL\b[^)]*\)'),
        ('build: THERMAL case adds the native adapter TU', BUILD,
         r'SRCS\+=\("\$ADAPTER_ROOT/src/framework/app-bridge/thermal/jni/thermal_service_adapter\.cpp"\)'),
        ('build: THERMAL case adds the shared OH bridge TU', BUILD,
         r'SRCS\+=\("\$ADAPTER_ROOT/src/framework/app-bridge/thermal/jni/oh_thermal_bridge\.cpp"\)'),
        ('build: THERMAL case compiles the vendored gen-aidl srcs', BUILD,
         r'find "\$ADAPTER_ROOT/src/framework/app-bridge/thermal/gen-aidl/src" -name "\*\.cpp"'),
        ('build: THERMAL case adds the gen-aidl include dir', BUILD,
         r'-I"\$ADAPTER_ROOT/src/framework/app-bridge/thermal/gen-aidl/include"'),
        ('build: THERMAL gen-aidl integrity gated on sha256sum -c files.md5', BUILD,
         r'sha256sum -c --quiet files\.md5'),
    ]
    count = 3 + len(checks)
    for what, f, pat in checks:
        if not re.search(pat, (root / f).read_text(), re.S):
            out.append('FAIL audit: %s' % what)
    if root == ROOT and shutil.which('sha256sum'):
        count += 1
        r = subprocess.run(['sha256sum', '-c', '--quiet', 'files.md5'],
                           cwd=str(root / TGA), capture_output=True, text=True)
        if r.returncode != 0:
            out.append('FAIL audit: gen-aidl files.md5 integrity (sha256) -- %s' % (r.stdout + r.stderr)[-300:])
    return out, count


# --------------------------------------------------------------------------- compiled harness
def behaviour(root, td):
    cxx = shutil.which('clang++') or shutil.which('g++')
    if not cxx:
        return ['FAIL no C++ compiler (clang++ / g++)'], 0
    shim = td / 'shim'
    for rel, text in SHIM.items():
        p = shim / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    (td / 'driver.cpp').write_text(DRIVER)
    inc = ['-I', str(shim), '-I', str(root / GENAIDL_INC), '-I', str(root / TJNI)]
    srcs = [str(td / 'driver.cpp'), str(root / ADAPTER_CPP), str(root / BRIDGE_CPP),
            str(root / TEMP_CPP), str(root / COOL_CPP)]
    r = subprocess.run([cxx, '-std=c++17', '-w', '-DTHERMAL_ADAPTER_HOST_TEST', '-pthread'] +
                       inc + srcs + ['-o', str(td / 'thermal_test')],
                       capture_output=True, text=True)
    if r.returncode:
        return ['FAIL compile (C++):\n' + r.stderr[-1800:]], 0
    try:
        r = subprocess.run([str(td / 'thermal_test')], capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return ['FAIL C++ driver timed out (hang treated as FAIL)'], 0
    fails = [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
    m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
    # Hardening (false-success class): a NONZERO or SIGNAL exit is a FAIL regardless of any printed
    # summary (a SIGSEGV after "passed=.. failed=0" must NOT pass); a MISSING summary is a FAIL (the
    # driver did not run to completion); and a summary that itself reports failed>0 is a FAIL even if
    # no "FAIL " line was scraped (self-review 6c46f39c finding 4).
    if r.returncode != 0:
        fails.append('FAIL C++ driver exit=%d (nonzero/signal exit = FAIL regardless of summary) %s %s'
                     % (r.returncode, r.stdout[-200:], r.stderr[-300:]))
    if m is None:
        fails.append('FAIL C++ driver printed no passed=/failed= summary (did not run to completion)')
    elif int(m.group(2)) > 0:
        fails.append('FAIL C++ driver summary reports failed=%s' % m.group(2))
    passed = int(m.group(1)) if m else 0
    return fails, passed


def run(root):
    fails, n = audit(root)
    passed = n - len(fails)
    with tempfile.TemporaryDirectory() as td:
        f, p = behaviour(root, Path(td))
    return fails + f, passed + p


# --------------------------------------------------------------------------- real-libbinder variant
REAL_PARCEL = r'''
#include <android/Temperature.h>
#include <android/CoolingDevice.h>
#include <binder/Parcel.h>
#include <utils/String16.h>
#include <cmath>
#include <cstdio>
using namespace android;
int main() {
    int fails = 0;
    os::Temperature t; t.mValue = 42.5f; t.mType = 2; t.mName = String16("battery"); t.mStatus = 3;
    Parcel p; t.writeToParcel(&p); p.setDataPosition(0);
    os::Temperature t2; t2.readFromParcel(&p);
    if (std::fabs(t2.mValue - 42.5f) > 1e-6f || t2.mType != 2 || t2.mStatus != 3 || t2.mName != String16("battery")) {
        std::printf("FAIL  Temperature real-libbinder round-trip\n"); fails++;
    }
    os::CoolingDevice c; c.mValue = 1.0f; c.mType = 7u; c.mName = String16("fan");
    Parcel pc; c.writeToParcel(&pc); pc.setDataPosition(0);
    os::CoolingDevice c2; c2.readFromParcel(&pc);
    if (std::fabs(c2.mValue - 1.0f) > 1e-6f || c2.mType != 7u || c2.mName != String16("fan")) {
        std::printf("FAIL  CoolingDevice real-libbinder round-trip\n"); fails++;
    }
    std::printf("real-parcel passed=%d failed=%d\n", (fails == 0 ? 2 : 0), fails);
    return fails ? 1 : 0;
}
'''


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'),
              '~/aosp'):
        if p and (Path(p) / 'frameworks/native/libs/binder/include/binder/Parcel.h').exists():
            return Path(p)
    return None


def find_host_libbinder(aosp):
    if not aosp:
        return None
    import glob
    for pat in ('out/host/*/lib64/libbinder.so', 'out/soong/host/*/lib64/libbinder.so',
                'out/host/*/lib64/libbinder.dylib'):
        hits = glob.glob(str(aosp / pat))
        if hits:
            return str(Path(hits[0]).parent)
    return None


def run_real_parcel():
    """Best-effort real-libbinder round-trip.  Returns (ran, message).
    Hardening (PR #219 round-2 finding 5): when the libbinder env IS present, a compile/link or
    run failure is a FAIL (ran=True), NOT a silent skip -- only a genuinely absent env skips."""
    cxx = shutil.which('clang++') or shutil.which('g++')
    aosp = aosp_root()
    libdir = find_host_libbinder(aosp)
    if not cxx or not aosp or not libdir:
        where = []
        if not cxx:
            where.append('no compiler')
        if not aosp:
            where.append('no AOSP source')
        if aosp and not libdir:
            where.append('no host libbinder under %s/out (build it on bn1)' % aosp)
        return False, 'skipped real-libbinder Parcel: ' + ', '.join(where)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / 'real.cpp').write_text(REAL_PARCEL)
        inc = ['-I', str(ROOT / GENAIDL_INC),
               '-I', str(aosp / 'frameworks/native/libs/binder/include'),
               '-I', str(aosp / 'system/core/libutils/include'),
               '-I', str(aosp / 'system/core/libsystem/include'),
               '-I', str(aosp / 'system/logging/liblog/include'),
               '-I', str(aosp / 'system/libbase/include'),
               '-I', str(aosp / 'system/core/libcutils/include')]
        srcs = [str(td / 'real.cpp'), str(ROOT / TEMP_CPP), str(ROOT / COOL_CPP)]
        r = subprocess.run([cxx, '-std=c++17', '-w'] + inc + srcs +
                           ['-L', libdir, '-lbinder', '-lutils', '-o', str(td / 'real')],
                           capture_output=True, text=True)
        if r.returncode:
            # The env IS present (libbinder found) but the required check did not build: FAIL, not skip.
            return True, 'real-libbinder Parcel FAIL (env present but build/link failed):\n' + r.stderr[-600:]
        r = subprocess.run([str(td / 'real')], capture_output=True, text=True, timeout=30,
                           env={**os.environ, 'LD_LIBRARY_PATH': libdir, 'DYLD_LIBRARY_PATH': libdir})
        ok = r.returncode == 0 and 'failed=0' in r.stdout
        return True, ('real-libbinder Parcel: ' + ('PASS' if ok else 'FAIL\n' + r.stdout + r.stderr))


# --------------------------------------------------------------------------- mutations
A = ADAPTER_CPP
B = BRIDGE_CPP
MUTATIONS = [
    # level map (status query)
    ('toAndroidStatus: WARM -> NONE', A,
     '        case OH_WARM:       return STATUS_LIGHT;', '        case OH_WARM:       return STATUS_NONE;'),
    ('toAndroidStatus: unknown level guessed LIGHT', A,
     '        default:            return STATUS_NONE;   // unknown OH level: a documented gap, not claimed "safe"',
     '        default:            return STATUS_LIGHT;   // unknown OH level: a documented gap, not claimed "safe"'),
    ('toAndroidStatus: COOL -> LIGHT', A,
     '        case OH_COOL:\n        case OH_NORMAL:     return STATUS_NONE;',
     '        case OH_COOL:       return STATUS_LIGHT;\n        case OH_NORMAL:     return STATUS_NONE;'),
    # headroom gaps
    ('getThermalHeadroom: 0.0f instead of NaN', A,
     '    if (_aidl_return != nullptr) *_aidl_return = nanF();', '    if (_aidl_return != nullptr) *_aidl_return = 0.0f;'),
    ('thresholds: OK instead of EX_UNSUPPORTED_OPERATION', A,
     '    LOGW("getThermalHeadroomThresholds (OH has no headroom model) -> EX_UNSUPPORTED_OPERATION");\n'
     '    return Status::fromExceptionCode(Status::EX_UNSUPPORTED_OPERATION);',
     '    return Status::ok();'),
    # OH-absent -> AOSP HAL-not-ready parity (OK + NONE, not an error, not a latch)
    ('getCurrentThermalStatus: error instead of OK+NONE on absent', A,
     '        status = STATUS_NONE;\n'
     '        LOGW("getCurrentThermalStatus: OH thermal SA not ready -> NONE + OK "\n'
     '             "(AOSP HAL-not-ready parity)");',
     '        return Status::fromExceptionCode(Status::EX_ILLEGAL_STATE);  // MUTANT: error, not AOSP parity'),
    ('getCurrentThermalStatus: fabricate LIGHT instead of NONE on absent', A,
     '        status = STATUS_NONE;\n'
     '        LOGW("getCurrentThermalStatus: OH thermal SA not ready -> NONE + OK "',
     '        status = STATUS_LIGHT;\n'
     '        LOGW("getCurrentThermalStatus: OH thermal SA not ready -> NONE + OK "'),
    # DEVICE_POWER gate (temps / cooling)
    ('getCurrentTemperatures: not gated (claim OK)', A,
     '    if (_aidl_return != nullptr) _aidl_return->clear();\n    return devicePowerDenied("getCurrentTemperatures");',
     '    if (_aidl_return != nullptr) _aidl_return->clear();\n    return Status::ok();  // MUTANT: no DEVICE_POWER gate'),
    ('getCurrentTemperaturesWithType: not gated (claim OK)', A,
     '    if (_aidl_return != nullptr) _aidl_return->clear();\n    return devicePowerDenied("getCurrentTemperaturesWithType");',
     '    if (_aidl_return != nullptr) _aidl_return->clear();\n    return Status::ok();  // MUTANT: no gate'),
    ('getCurrentCoolingDevices: not gated (claim OK)', A,
     '    if (_aidl_return != nullptr) _aidl_return->clear();\n    return devicePowerDenied("getCurrentCoolingDevices");',
     '    if (_aidl_return != nullptr) _aidl_return->clear();\n    return Status::ok();  // MUTANT: no gate'),
    ('getCurrentCoolingDevicesWithType: not gated (claim OK)', A,
     '    if (_aidl_return != nullptr) _aidl_return->clear();\n    return devicePowerDenied("getCurrentCoolingDevicesWithType");',
     '    if (_aidl_return != nullptr) _aidl_return->clear();\n    return Status::ok();  // MUTANT: no gate'),
    ('devicePowerDenied: EX_SECURITY -> ok (gate removed at the source)', A,
     '    return Status::fromExceptionCode(\n'
     '            Status::EX_SECURITY,\n'
     '            String8("Permission Denial: requires android.permission.DEVICE_POWER"));',
     '    return Status::ok();  // MUTANT: deny downgraded to OK'),
    # bridge: per-call null-safety + liveness
    ('bridge: drop the null-check before the proxy call (null-deref on absent)', B,
     '    sptr<IThermalSrv> p = acquire();   // strong local ref held across the IPC (null-safe)\n'
     '    if (p == nullptr) return false;    // SA absent -> adapter: AOSP HAL-not-ready (OK+NONE)',
     '    sptr<IThermalSrv> p = acquire();   // strong local ref held across the IPC (null-safe)'),
    ('bridge: drop the ErrCode check (use garbage level on a failed/dead call)', B,
     '    if (ec != OHOS::ERR_OK) {',
     '    if (false) {  // MUTANT: ErrCode check dropped -> a dead/failed call\'s garbage level is used'),
    # tier-A provider / crash-fix object (compiled behaviour: platformBinder()->null is killed by case 0)
    ('adapter: platformBinder() returns null (the SIGSEGV regression)', A,
     '    return ::android::sp<::android::IBinder>(sService);',
     '    return ::android::sp<::android::IBinder>(nullptr);  // MUTANT: null tier-A object -> SIGSEGV'),
    # per-virtual-device + listeners
    ('getCurrentThermalStatusForDevice: answer instead of reject', A,
     '    if (_aidl_return != nullptr) *_aidl_return = STATUS_NONE;\n'
     '    LOGW("getCurrentThermalStatusForDevice(deviceId=%{public}d): per-device thermal state "\n'
     '         "unsupported (AOSP flag off) -> EX_UNSUPPORTED_OPERATION", deviceId);\n'
     '    return Status::fromExceptionCode(Status::EX_UNSUPPORTED_OPERATION);',
     '    if (_aidl_return != nullptr) *_aidl_return = STATUS_NONE;\n    return Status::ok();'),
    ('registerThermalStatusListener: claim supported (return true)', A,
     '    if (_aidl_return != nullptr) *_aidl_return = false;\n'
     '    LOGW("[PARTIAL] registerThermalStatusListener unsupported in the hotfix-C minimal route "',
     '    if (_aidl_return != nullptr) *_aidl_return = true;\n'
     '    LOGW("[PARTIAL] registerThermalStatusListener unsupported in the hotfix-C minimal route "'),
    ('registerThermalEventListener: not DEVICE_POWER-gated (claim OK)', A,
     '    if (_aidl_return != nullptr) *_aidl_return = false;\n    return devicePowerDenied("registerThermalEventListener");',
     '    if (_aidl_return != nullptr) *_aidl_return = false;\n    return Status::ok();  // MUTANT: event listener not gated'),
    # marshalling field layout
    ('Temperature marshalling: swap value/type order', TEMP_CPP,
     '    parcel->writeFloat(mValue);\n    parcel->writeInt32(mType);\n    parcel->writeString16(mName);',
     '    parcel->writeInt32(mType);\n    parcel->writeFloat(mValue);\n    parcel->writeString16(mName);'),
    ('CoolingDevice marshalling: type as int32 not uint32', COOL_CPP,
     '    parcel->writeUint32(mType);', '    parcel->writeInt32(mType);'),
    # audits (tier-A route wiring + build)
    ('factory: THERMAL branch drops the singleton incStrong', PROV,
     '                adapter::thermal::ThermalServiceAdapter::platformBinder();\n'
     '        if (s != nullptr) {\n'
     '            s->incStrong(reinterpret_cast<void*>(&OhNativeSmCreateService));\n'
     '            raw = s.get();',
     '                adapter::thermal::ThermalServiceAdapter::platformBinder();\n'
     '        if (s != nullptr) {\n'
     '            raw = s.get();'),
    ('gen-aidl: swap getThermalHeadroom / Thresholds transaction ids', BN_H,
     '  static constexpr uint32_t TRANSACTION_getThermalHeadroom = ::android::IBinder::FIRST_CALL_TRANSACTION + 12;\n'
     '  static constexpr uint32_t TRANSACTION_getThermalHeadroomThresholds = ::android::IBinder::FIRST_CALL_TRANSACTION + 13;',
     '  static constexpr uint32_t TRANSACTION_getThermalHeadroom = ::android::IBinder::FIRST_CALL_TRANSACTION + 13;\n'
     '  static constexpr uint32_t TRANSACTION_getThermalHeadroomThresholds = ::android::IBinder::FIRST_CALL_TRANSACTION + 12;'),
    ('tier A: drop "thermalservice"', TIER, '        "thermalservice",\n};', '};'),
    ('provider: THERMAL branch no platformBinder', PROV,
     'adapter::thermal::ThermalServiceAdapter::platformBinder();', 'nullptr;  // removed'),
    ('build: THERMAL case drops the adapter TU', BUILD,
     'SRCS+=("$ADAPTER_ROOT/src/framework/app-bridge/thermal/jni/thermal_service_adapter.cpp")', ''),
    ('build: THERMAL case drops the gen-aidl srcs', BUILD,
     'thermal/gen-aidl/src" -name "*.cpp"', 'thermal/gen-aidl/srcX" -name "*.cpp"'),
    ('build: THERMAL sha256 gate weakened to md5', BUILD,
     'sha256sum -c --quiet files.md5', 'md5sum -c --quiet files.md5'),
]


def main():
    cxx = shutil.which('clang++') or shutil.which('g++')
    if not cxx:
        print('host_thermal_native_route_test: no C++ compiler (clang++ / g++)')
        return 3

    fails, passed = run(ROOT)
    for f in fails:
        print(f)
    print('passed=%d failed=%d' % (passed, len(fails)))

    ran, msg = run_real_parcel()
    print('[real-parcel] ' + msg.splitlines()[0])
    for extra in msg.splitlines()[1:]:
        print('[real-parcel] ' + extra)
    if ran and 'FAIL' in msg:
        fails = fails + ['real-parcel FAIL']

    if '--selftest-mutations' in sys.argv:
        survived = 0
        for name, f, a, b in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                for p in FILES:
                    (td / p).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, td / p)
                s = (td / f).read_text()
                if s.count(a) != 1:
                    print('MUTATION BADPAT %s (found %d)' % (name, s.count(a)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(a, b))
                f2, _ = run(td)
                if any(x.startswith('FAIL compile') for x in f2):
                    print('MUTATION COMPILE-ERROR %s (counted as a survivor)' % name)
                    survived += 1
                    continue
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name,
                                            ('  <- ' + f2[0].splitlines()[0][:100]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails = fails + ['survivor'] * survived

    print('host_thermal_native_route_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
