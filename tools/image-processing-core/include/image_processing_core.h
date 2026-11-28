#ifndef IMAGE_PROCESSING_CORE_H
#define IMAGE_PROCESSING_CORE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define IPC_ABI_VERSION 1

typedef enum ipc_status {
    IPC_OK = 0,
    IPC_INVALID_ARGUMENT = 1,
    IPC_CANCELLED = 2,
    IPC_TIMEOUT = 3,
    IPC_PROCESSING_ERROR = 4
} ipc_status;

typedef int (*ipc_is_cancelled)(void* context);

typedef struct ipc_limits {
    uint64_t max_pixels;
    uint32_t timeout_ms;
    ipc_is_cancelled is_cancelled;
    void* context;
} ipc_limits;

typedef struct ipc_result {
    uint8_t* data;
    size_t size;
    char* manifest_json;
    char* error;
} ipc_result;

uint32_t ipc_abi_version(void);

/* Input and preset are borrowed for the duration of this call.
 * Release the result once with ipc_release_result, regardless of status.
 * The cancellation callback may run on the calling thread during processing.
 */
ipc_status ipc_process(const uint8_t* input, size_t size, const char* preset_json,
                       const ipc_limits* limits, ipc_result* result);
void ipc_release_result(ipc_result* result);

#ifdef __cplusplus
}
#endif
#endif
