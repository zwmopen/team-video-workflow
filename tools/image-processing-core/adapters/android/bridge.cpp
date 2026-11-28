#include "image_processing_core.h"
#include <jni.h>

#include <limits>

extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_zwm_gallery_ImageProcessing_processNative(JNIEnv* env, jclass, jbyteArray input, jstring preset) {
    if (!input || !preset) return nullptr;
    const auto size = env->GetArrayLength(input);
    const auto* recipe = env->GetStringUTFChars(preset, nullptr);
    if (!recipe) return nullptr;
    auto* bytes = env->GetByteArrayElements(input, nullptr);
    if (!bytes) {
        env->ReleaseStringUTFChars(preset, recipe);
        return nullptr;
    }
    ipc_result result{};
    const ipc_limits limits{13'000'000, 25'000, nullptr, nullptr};
    const auto status = ipc_process(reinterpret_cast<const uint8_t*>(bytes), size, recipe, &limits, &result);
    env->ReleaseByteArrayElements(input, bytes, JNI_ABORT);
    env->ReleaseStringUTFChars(preset, recipe);

    jbyteArray output = nullptr;
    if (status == IPC_OK && result.size <= std::numeric_limits<jsize>::max()) {
        output = env->NewByteArray(static_cast<jsize>(result.size));
        if (output) env->SetByteArrayRegion(output, 0, static_cast<jsize>(result.size),
            reinterpret_cast<const jbyte*>(result.data));
    } else {
        auto* type = env->FindClass("java/io/IOException");
        if (type) {
            env->ThrowNew(type, status == IPC_TIMEOUT ? "图片加工超时" :
                "该图片超出加工限制，或格式、色彩配置及元数据暂不兼容");
        }
    }
    ipc_release_result(&result);
    return output;
}
