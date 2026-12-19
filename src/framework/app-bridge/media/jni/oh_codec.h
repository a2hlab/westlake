/*
 * oh_codec.h — the OpenHarmony-backed CodecBase for android::MediaCodec.
 *
 * Design: doc/design/sub-service/video_decode_adapter_design.html ch4 / ch7.
 *
 * MediaCodec::GetCodecBase() (patched) returns this object for every codec
 * whose MediaCodecInfo owner is "oh.av_codec" — i.e. every entry the OH
 * MediaCodecList builder (oh_mediacodec_list_builder.cpp) publishes.  From
 * then on AOSP's own MediaCodec state machine drives it through the CodecBase
 * / BufferChannelBase contract, exactly as it drives ACodec and CCodec, so the
 * Java android.media.MediaCodec face, the NDK AMediaCodec face and every other
 * android::MediaCodec user share this one backend.
 *
 * Placement: compiled INTO libstagefright by the Android.bp patch, next to
 * ACodec; the declaration below is what MediaCodec.cpp's patched GetCodecBase
 * calls.
 */
#pragma once

#include <media/stagefright/CodecBase.h>

namespace android {

// Factory used by MediaCodec::GetCodecBase() for owner "oh.av_codec".
sp<CodecBase> CreateOhCodec();

}  // namespace android
