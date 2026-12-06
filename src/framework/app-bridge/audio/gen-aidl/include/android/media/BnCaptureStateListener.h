/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/capture_state_listener-aidl-cpp-source/gen/staging/android/media/ICaptureStateListener.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/capture_state_listener-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/capture_state_listener-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/ICaptureStateListener.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IInterface.h>
#include <android/media/ICaptureStateListener.h>
#include <android/media/BnCaptureStateListener.h>
#include <binder/Delegate.h>


namespace android {
namespace media {
class LIBBINDER_EXPORTED BnCaptureStateListener : public ::android::BnInterface<ICaptureStateListener> {
public:
  static constexpr uint32_t TRANSACTION_setCaptureState = ::android::IBinder::FIRST_CALL_TRANSACTION + 0;
  explicit BnCaptureStateListener();
  ::android::status_t onTransact(uint32_t _aidl_code, const ::android::Parcel& _aidl_data, ::android::Parcel* _aidl_reply, uint32_t _aidl_flags) override;
};  // class BnCaptureStateListener

class LIBBINDER_EXPORTED ICaptureStateListenerDelegator : public BnCaptureStateListener {
public:
  explicit ICaptureStateListenerDelegator(const ::android::sp<ICaptureStateListener> &impl) : _aidl_delegate(impl) {}

  ::android::sp<ICaptureStateListener> getImpl() { return _aidl_delegate; }
  ::android::binder::Status setCaptureState(bool active) override {
    return _aidl_delegate->setCaptureState(active);
  }
private:
  ::android::sp<ICaptureStateListener> _aidl_delegate;
};  // class ICaptureStateListenerDelegator
}  // namespace media
}  // namespace android
