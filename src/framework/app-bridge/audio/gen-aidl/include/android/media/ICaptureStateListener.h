/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: out/host/linux-x86/bin/aidl --lang=cpp -Weverything -Wno-missing-permission-annotation --min_sdk_version current --ninja -d out/soong/.intermediates/frameworks/av/media/libaudioclient/capture_state_listener-aidl-cpp-source/gen/staging/android/media/ICaptureStateListener.cpp.d -h out/soong/.intermediates/frameworks/av/media/libaudioclient/capture_state_listener-aidl-cpp-source/gen/include/staging -o out/soong/.intermediates/frameworks/av/media/libaudioclient/capture_state_listener-aidl-cpp-source/gen/staging -Nframeworks/av/media/libaudioclient/aidl frameworks/av/media/libaudioclient/aidl/android/media/ICaptureStateListener.aidl
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <binder/IBinder.h>
#include <binder/IInterface.h>
#include <binder/Status.h>
#include <binder/Trace.h>
#include <utils/StrongPointer.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED ICaptureStateListenerDelegator;

class LIBBINDER_EXPORTED ICaptureStateListener : public ::android::IInterface {
public:
  typedef ICaptureStateListenerDelegator DefaultDelegator;
  DECLARE_META_INTERFACE(CaptureStateListener)
  virtual ::android::binder::Status setCaptureState(bool active) = 0;
};  // class ICaptureStateListener

class LIBBINDER_EXPORTED ICaptureStateListenerDefault : public ICaptureStateListener {
public:
  ::android::IBinder* onAsBinder() override {
    return nullptr;
  }
  ::android::binder::Status setCaptureState(bool /*active*/) override {
    return ::android::binder::Status::fromStatusT(::android::UNKNOWN_TRANSACTION);
  }
};  // class ICaptureStateListenerDefault
}  // namespace media
}  // namespace android
