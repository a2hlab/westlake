#include <algorithm>
#include <cstdint>
#include <cstring>
#include <jni.h>
#include <linux/android/binder.h>
#include <memory>
#include <new>

// Optional additions to the AOSP libbinder read-only ABI. Keeping these weak
// lets an older libbinder keep serving the default, disabled adapter path.
extern "C" const uint8_t* D2ParcelData(const void*) __asm__("_ZNK7android6Parcel4dataEv")
        __attribute__((weak));
extern "C" size_t D2ParcelSize(const void*) __asm__("_ZNK7android6Parcel8dataSizeEv")
        __attribute__((weak));
extern "C" uintptr_t D2ParcelObjects(const void*) __asm__("_ZNK7android6Parcel10ipcObjectsEv")
        __attribute__((weak));
extern "C" size_t D2ParcelObjectCount(const void*) __asm__("_ZNK7android6Parcel15ipcObjectsCountEv")
        __attribute__((weak));

namespace {

constexpr size_t MAX_BYTES = 1 << 20;
static_assert(sizeof(flat_binder_object) == 24);
static_assert(sizeof(binder_fd_object) == sizeof(flat_binder_object));

bool Available()
{
    return D2ParcelData && D2ParcelSize && D2ParcelObjects && D2ParcelObjectCount;
}

void Refuse(JNIEnv* env, const char* why)
{
    jclass error = env->FindClass("java/io/IOException");
    if (error) env->ThrowNew(error, why);
}

jobject Snapshot(JNIEnv* env, jobject javaParcel)
{
    if (!Available() || !javaParcel) {
        Refuse(env, "D2 Parcel ABI unavailable");
        return nullptr;
    }
    jclass parcelClass = env->GetObjectClass(javaParcel);
    if (!parcelClass) return nullptr;
    jfieldID pointer = env->GetFieldID(parcelClass, "mNativePtr", "J");
    if (!pointer) return nullptr;
    auto* parcel = reinterpret_cast<const void*>(env->GetLongField(javaParcel, pointer));
    if (!parcel) {
        Refuse(env, "D2 Parcel already recycled");
        return nullptr;
    }
    size_t size = D2ParcelSize(parcel);
    const uint8_t* data = D2ParcelData(parcel);
    size_t count = D2ParcelObjectCount(parcel);
    auto* offsets = reinterpret_cast<const binder_size_t*>(D2ParcelObjects(parcel));
    if (size > MAX_BYTES || (size && !data) || (count && !offsets)
            || count > size / sizeof(flat_binder_object)) {
        Refuse(env, "D2 Parcel data or object table outside limits");
        return nullptr;
    }

    std::unique_ptr<jbyte[]> safe(new (std::nothrow) jbyte[size]);
    std::unique_ptr<jint[]> table(new (std::nothrow) jint[count * 2]);
    std::unique_ptr<binder_size_t[]> sorted(new (std::nothrow) binder_size_t[count]);
    if (!safe || !table || !sorted) {
        Refuse(env, "D2 Parcel snapshot allocation failed");
        return nullptr;
    }
    if (size) memcpy(safe.get(), data, size);
    if (count) {
        std::copy_n(offsets, count, sorted.get());
        std::sort(sorted.get(), sorted.get() + count);
    }
    size_t next = 0;
    for (size_t i = 0; i < count; i++) {
        size_t offset = sorted[i];
        if ((offset & 3) || offset < next || offset > size - sizeof(flat_binder_object)) {
            Refuse(env, "D2 Parcel object offset invalid");
            return nullptr;
        }
        binder_object_header object{};
        memcpy(&object, data + offset, sizeof(object));
        size_t span = sizeof(flat_binder_object);
        switch (object.type) {
            case BINDER_TYPE_BINDER:
            case BINDER_TYPE_HANDLE:
                // Parcel::finishFlattenBinder appends the stability word.
                span += sizeof(int32_t);
                table[i * 2 + 1] = 1;
                break;
            case BINDER_TYPE_FD:
                table[i * 2 + 1] = 2;
                break;
            default:
                Refuse(env, "D2 Parcel object kind unsupported");
                return nullptr;
        }
        if (span > size - offset) {
            Refuse(env, "D2 Parcel object truncated");
            return nullptr;
        }
        table[i * 2] = offset;
        // Never send an address, native Binder handle or local FD integer.
        memset(safe.get() + offset, 0, span);
        next = offset + span;
    }

    jclass snapshot = env->FindClass("adapter/activity/D2ParcelCodec$Snapshot");
    if (!snapshot) return nullptr;
    jmethodID ctor = env->GetMethodID(snapshot, "<init>", "([B[I)V");
    if (!ctor) return nullptr;
    jbyteArray bytes = env->NewByteArray(size);
    if (!bytes) return nullptr;
    jintArray objects = env->NewIntArray(count * 2);
    if (!objects) return nullptr;
    env->SetByteArrayRegion(bytes, 0, size, safe.get());
    env->SetIntArrayRegion(objects, 0, count * 2, table.get());
    if (env->ExceptionCheck()) return nullptr;
    return env->NewObject(snapshot, ctor, bytes, objects);
}

} // namespace

extern "C" JNIEXPORT jboolean JNICALL
Java_adapter_activity_D2ParcelCodec_available(JNIEnv*, jclass)
{
    return Available();
}

extern "C" JNIEXPORT jobject JNICALL
Java_adapter_activity_D2ParcelCodec_snapshot(JNIEnv* env, jclass, jobject parcel)
{
    return Snapshot(env, parcel);
}
