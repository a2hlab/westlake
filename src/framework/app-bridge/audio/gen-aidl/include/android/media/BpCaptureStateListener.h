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
#include <utils/Errors.h>
#include <android/media/ICaptureStateListener.h>

namespace android {
namespace media {
class LIBBINDER_EXPORTED BpCaptureStateListener : public ::android::BpInterface<ICaptureStateListener> {
public:
  explicit BpCaptureStateListener(const ::android::sp<::android::IBinder>& _aidl_impl);
  virtual ~BpCaptureStateListener() = default;
  ::android::binder::Status setCaptureState(bool active) override;
};  // class BpCaptureStateListener
}  // namespace media
}  // namespace android
