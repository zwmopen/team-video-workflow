include(FetchContent)

option(IPC_USE_SYSTEM_CODECS "Use system codec libraries for local troubleshooting" OFF)
add_library(ipc_codecs_deps INTERFACE)

if(IPC_USE_SYSTEM_CODECS)
    find_package(JPEG REQUIRED)
    find_package(PNG REQUIRED)
    find_path(IPC_WEBP_INCLUDE_DIR NAMES webp/decode.h REQUIRED)
    find_library(IPC_WEBP_LIBRARY NAMES webp REQUIRED)
    target_include_directories(ipc_codecs_deps SYSTEM INTERFACE "${IPC_WEBP_INCLUDE_DIR}")
    target_link_libraries(ipc_codecs_deps INTERFACE JPEG::JPEG PNG::PNG "${IPC_WEBP_LIBRARY}")
    return()
endif()

# Reference exports use fixed source content and scalar codecs.
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(ZLIB_BUILD_SHARED OFF CACHE BOOL "" FORCE)
set(ZLIB_BUILD_STATIC ON CACHE BOOL "" FORCE)
set(ZLIB_BUILD_TESTING OFF CACHE BOOL "" FORCE)
set(ZLIB_INSTALL OFF CACHE BOOL "" FORCE)
FetchContent_Declare(ipc_zlib
    URL https://codeload.github.com/madler/zlib/tar.gz/dd9d5c2d62b52e8acb0e678de5768087eedce914
    URL_HASH SHA256=f0a63898ed1b51d04c5aae584b128c8e31792bb4adf597575a2f03dddc84e2ac)
FetchContent_MakeAvailable(ipc_zlib)
add_library(ZLIB::ZLIB ALIAS zlibstatic)

function(ipc_add_reference_png)
    # libpng's own find_package must resolve to this exact in-tree zlib.
    set(CMAKE_FIND_PACKAGE_PREFER_CONFIG ON)
    set(ZLIB_DIR "${CMAKE_CURRENT_BINARY_DIR}/ipc-zlib-package")
    file(MAKE_DIRECTORY "${ZLIB_DIR}")
    file(WRITE "${ZLIB_DIR}/ZLIBConfig.cmake" "set(ZLIB_FOUND TRUE)\n")
    set(PNG_SHARED OFF CACHE BOOL "" FORCE)
    set(PNG_STATIC ON CACHE BOOL "" FORCE)
    set(PNG_TESTS OFF CACHE BOOL "" FORCE)
    set(PNG_TOOLS OFF CACHE BOOL "" FORCE)
    set(PNG_HARDWARE_OPTIMIZATIONS OFF CACHE BOOL "" FORCE)
    # Prefer the pinned source's prebuilt configuration on every platform.
    # This also avoids preprocessing target headers with a host-side generator.
    set(AWK FALSE)
    set(SKIP_INSTALL_ALL ON)
    FetchContent_Declare(ipc_png
        URL https://codeload.github.com/pnggroup/libpng/tar.gz/cd952f49f95bb27154ae77dbb103032d95f6e580
        URL_HASH SHA256=ef1bccad2b2a58eb3c09e06ffe3b72b8604abda8b5011e4c4bb5391989040f26)
    FetchContent_MakeAvailable(ipc_png)
endfunction()

ipc_add_reference_png()

function(ipc_add_reference_webp)
    set(BUILD_SHARED_LIBS OFF)
    foreach(option_name IN ITEMS
            WEBP_ENABLE_SIMD WEBP_USE_THREAD WEBP_BUILD_ANIM_UTILS WEBP_BUILD_CWEBP
            WEBP_BUILD_DWEBP WEBP_BUILD_GIF2WEBP WEBP_BUILD_IMG2WEBP WEBP_BUILD_VWEBP
            WEBP_BUILD_WEBPINFO WEBP_BUILD_LIBWEBPMUX WEBP_BUILD_WEBPMUX WEBP_BUILD_EXTRAS)
        set(${option_name} OFF CACHE BOOL "" FORCE)
    endforeach()
    FetchContent_Declare(ipc_webp
        URL https://codeload.github.com/webmproject/libwebp/tar.gz/b7e29b9d75bd31422b00c2a446d49d7af06c328d
        URL_HASH SHA256=76fb89b4454ff2161bb0cca2cf832e19b8b4001b0ef42fbcc2b4a437c945b2b6
        PATCH_COMMAND "${CMAKE_COMMAND}" "-DWEBP_SOURCE=<SOURCE_DIR>" -P "${CMAKE_CURRENT_FUNCTION_LIST_DIR}/WebpScalar.cmake")
    FetchContent_MakeAvailable(ipc_webp)
endfunction()

ipc_add_reference_webp()

# libjpeg-turbo explicitly requires a standalone CMake source directory.
include(ExternalProject)
set(IPC_JPEG_ROOT "${CMAKE_CURRENT_BINARY_DIR}/reference-jpeg")
set(IPC_JPEG_OUTPUT "${IPC_JPEG_ROOT}/lib")
set(IPC_JPEG_NAME jpeg)
if(MSVC OR CMAKE_C_SIMULATE_ID STREQUAL "MSVC")
    set(IPC_JPEG_NAME jpeg-static)
endif()
set(IPC_JPEG_LIBRARY "${IPC_JPEG_OUTPUT}/${CMAKE_STATIC_LIBRARY_PREFIX}${IPC_JPEG_NAME}${CMAKE_STATIC_LIBRARY_SUFFIX}")
set(IPC_JPEG_ARGS
    "-DCMAKE_BUILD_TYPE:STRING=${CMAKE_BUILD_TYPE}"
    "-DCMAKE_POSITION_INDEPENDENT_CODE:BOOL=ON"
    "-DCMAKE_ARCHIVE_OUTPUT_DIRECTORY:PATH=${IPC_JPEG_OUTPUT}"
    -DENABLE_SHARED:BOOL=OFF -DENABLE_STATIC:BOOL=ON -DWITH_SIMD:BOOL=OFF
    -DWITH_TURBOJPEG:BOOL=OFF -DWITH_TOOLS:BOOL=OFF -DWITH_TESTS:BOOL=OFF)
foreach(config IN LISTS CMAKE_CONFIGURATION_TYPES)
    string(TOUPPER "${config}" config_upper)
    list(APPEND IPC_JPEG_ARGS "-DCMAKE_ARCHIVE_OUTPUT_DIRECTORY_${config_upper}:PATH=${IPC_JPEG_OUTPUT}")
endforeach()
foreach(var IN ITEMS
        CMAKE_MAKE_PROGRAM CMAKE_AR CMAKE_RANLIB CMAKE_TRY_COMPILE_TARGET_TYPE
        CMAKE_C_COMPILER CMAKE_C_COMPILER_ARG1 CMAKE_C_COMPILER_TARGET CMAKE_C_FLAGS
        CMAKE_C_FLAGS_RELEASE CMAKE_C_FLAGS_DEBUG CMAKE_MSVC_RUNTIME_LIBRARY
        CMAKE_TOOLCHAIN_FILE CMAKE_SYSTEM_NAME CMAKE_SYSTEM_PROCESSOR CMAKE_SYSROOT
        CMAKE_OSX_SYSROOT CMAKE_OSX_DEPLOYMENT_TARGET CMAKE_OSX_ARCHITECTURES
        ANDROID_PLATFORM ANDROID_ABI ANDROID_NDK ANDROID_STL)
    if(DEFINED ${var} AND NOT "${${var}}" STREQUAL "")
        string(REPLACE ";" "|" value "${${var}}")
        list(APPEND IPC_JPEG_ARGS "-D${var}:STRING=${value}")
    endif()
endforeach()

file(MAKE_DIRECTORY "${IPC_JPEG_ROOT}/source/src" "${IPC_JPEG_ROOT}/build")
ExternalProject_Add(ipc_jpeg_project
    URL https://codeload.github.com/libjpeg-turbo/libjpeg-turbo/tar.gz/7b4993786d856cbccabfc0ed2f923ba000e326cc
    URL_HASH SHA256=e10ff4ce2943a9021f9b0398fe00029915dd4eaf32c7560e36305341ec826735
    SOURCE_DIR "${IPC_JPEG_ROOT}/source"
    BINARY_DIR "${IPC_JPEG_ROOT}/build"
    LIST_SEPARATOR |
    CMAKE_ARGS ${IPC_JPEG_ARGS}
    BUILD_BYPRODUCTS "${IPC_JPEG_LIBRARY}"
    INSTALL_COMMAND "")

add_library(ipc_jpeg STATIC IMPORTED)
set_target_properties(ipc_jpeg PROPERTIES
    IMPORTED_LOCATION "${IPC_JPEG_LIBRARY}"
    INTERFACE_INCLUDE_DIRECTORIES "${IPC_JPEG_ROOT}/source/src;${IPC_JPEG_ROOT}/build")
add_dependencies(ipc_jpeg ipc_jpeg_project)
target_link_libraries(ipc_codecs_deps INTERFACE ipc_jpeg png_static webp ZLIB::ZLIB)
