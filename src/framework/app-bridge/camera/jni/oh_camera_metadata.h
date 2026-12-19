/*
 * oh_camera_metadata.h
 *
 * OH camera ability (OHOS_* camera_metadata) -> the JSON that
 * adapter.camera.CameraCharacteristicsBuilder consumes.
 *
 * The tag translation lives here, on the native side, for one reason: the OH
 * ability arrives as a camera_metadata buffer whose entries are typed
 * (META_TYPE_BYTE / INT32 / FLOAT / INT64 / RATIONAL), and reading it needs the
 * OH metadata operator.  Java gets a flat, already-typed JSON object and does
 * the Android-side modelling (which key, which unit, which fallback).
 *
 * Design: doc/design/core-service/camera_adapter_design.html ch5.5 / ch6.1.
 */

#ifndef OH_CAMERA_METADATA_H
#define OH_CAMERA_METADATA_H

#include <memory>
#include <string>

#include "camera_metadata_info.h"

namespace oh_adapter {

/**
 * Flatten one camera's ability into the JSON documented in
 * CameraCharacteristicsBuilder.Ability.  Absent tags are simply left out of
 * the object: the Java side reports each missing key as PARTIAL, so a gap
 * stays visible instead of turning into a silent default here.
 *
 * Returns "{}" when the metadata is null or unusable.
 */
std::string CameraAbilityToJson(const std::shared_ptr<OHOS::Camera::CameraMetadata>& ability);

}  // namespace oh_adapter

#endif  // OH_CAMERA_METADATA_H
