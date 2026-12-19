/*
 * InputChannelCore.h — FIXATED AOSP 17 BUILD-TREE HEADER (verbatim copy below this banner).
 *
 * Provenance
 * ----------
 *   Source         : frameworks/native/libs/input/android/os/InputChannelCore.aidl
 *   Source of copy : ~/aosp/out/soong/.intermediates/frameworks/native/libs/input/iinputflinger_aidl_lib_static/android_arm64_armv8-a_static/gen/aidl/android/os/InputChannelCore.h
 *   Soong module   : iinputflinger_aidl_lib_static
 *   AOSP baseline  : AOSP 17 (~/aosp on ECS, product oh_adapter), the tree that
 *                    builds the libinput / libsensor / libandroid_runtime this
 *                    bridge links against.  Copy md5: d7baa86eb819d567005d813e82c98d9b (2026-11-05)
 *   Regenerate by  : building the module above in ~/aosp, then copying the file
 *                    over this one (keep this banner, update the md5).
 *
 * Why a copy instead of -I into out/: out/ is wiped by clean / repo sync, which
 * would break single-command recovery (memory feedback_no_out_gen_include).
 *
 * DO NOT EDIT BY HAND — replace wholesale from a regenerated copy.
 * ------------------------------------------------------------------------- */
/*
 * This file is auto-generated.  DO NOT MODIFY.
 * Using: ./tools/out/bin/aidl-cpp -d./out/android/os/InputChannelCore.cpp.d --ninja -Iframeworks/native/libs/input -Iframeworks/native/libs/gui -Iframeworks/native/libs/input -t --min_sdk_version=platform_apis -Iframeworks/native/libs/input/ frameworks/native/libs/input/android/os/InputChannelCore.aidl ./out ./out/android/os/InputChannelCore.cpp
 *
 * DO NOT CHECK THIS FILE INTO A CODE TREE (e.g. git, etc..).
 * ALWAYS GENERATE THIS FILE FROM UPDATED AIDL COMPILER
 * AS A BUILD INTERMEDIATE ONLY. THIS IS NOT SOURCE CODE.
 */
#pragma once

#include <android/binder_to_string.h>
#include <binder/IBinder.h>
#include <binder/Parcel.h>
#include <binder/ParcelFileDescriptor.h>
#include <binder/Status.h>
#include <string>
#include <tuple>
#include <utils/String16.h>

namespace android {
namespace os {
class LIBBINDER_EXPORTED InputChannelCore : public ::android::Parcelable {
public:
  ::std::string name;
  ::android::os::ParcelFileDescriptor fd;
  ::android::sp<::android::IBinder> token;
  inline bool operator==(const InputChannelCore& _rhs) const {
    return std::tie(name, fd, token) == std::tie(_rhs.name, _rhs.fd, _rhs.token);
  }
  inline bool operator<(const InputChannelCore& _rhs) const {
    return std::tie(name, fd, token) < std::tie(_rhs.name, _rhs.fd, _rhs.token);
  }
  inline bool operator!=(const InputChannelCore& _rhs) const {
    return !(*this == _rhs);
  }
  inline bool operator>(const InputChannelCore& _rhs) const {
    return _rhs < *this;
  }
  inline bool operator>=(const InputChannelCore& _rhs) const {
    return !(*this < _rhs);
  }
  inline bool operator<=(const InputChannelCore& _rhs) const {
    return !(_rhs < *this);
  }

  ::android::status_t readFromParcel(const ::android::Parcel* _aidl_parcel) final;
  ::android::status_t writeToParcel(::android::Parcel* _aidl_parcel) const final;
  static const ::android::String16& getParcelableDescriptor() {
    [[clang::no_destroy]] static const ::android::StaticString16 DESCRIPTOR (u"android.os.InputChannelCore");
    return DESCRIPTOR;
  }
  inline std::string toString() const {
    std::ostringstream _aidl_os;
    _aidl_os << "InputChannelCore{";
    _aidl_os << "name: " << ::android::internal::ToString(name);
    _aidl_os << ", fd: " << ::android::internal::ToString(fd);
    _aidl_os << ", token: " << ::android::internal::ToString(token);
    _aidl_os << "}";
    return _aidl_os.str();
  }
};  // class InputChannelCore
}  // namespace os
}  // namespace android
