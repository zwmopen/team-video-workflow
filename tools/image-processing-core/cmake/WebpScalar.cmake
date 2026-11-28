# The pinned libwebp config excludes optimized source files when SIMD is off.
# Avoid also disabling baseline CPU instructions required by the x64 ABI.
set(cpu "${WEBP_SOURCE}/cmake/cpu.cmake")
file(READ "${cpu}" source)
if(source MATCHES "if\\(SIMD_DISABLE_FLAGS AND WEBP_ENABLE_SIMD\\)")
    return()
endif()
if(NOT source MATCHES "if\\(SIMD_DISABLE_FLAGS\\)")
    message(FATAL_ERROR "Pinned libwebp CPU configuration changed")
endif()
string(REPLACE "if(SIMD_DISABLE_FLAGS)" "if(SIMD_DISABLE_FLAGS AND WEBP_ENABLE_SIMD)" source "${source}")
file(WRITE "${cpu}" "${source}")
