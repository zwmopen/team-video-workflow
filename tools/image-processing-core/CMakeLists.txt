cmake_minimum_required(VERSION 3.20)
project(ImageProcessingCore VERSION 1.0.0 LANGUAGES C CXX)

include(FetchContent)
option(IPC_BUILD_CLI "Build the standalone command line tool" ON)
include(cmake/Codecs.cmake)

FetchContent_Declare(ipc_lcms
    URL https://codeload.github.com/mm2/Little-CMS/tar.gz/refs/tags/lcms2.17
    URL_HASH SHA256=6e6f6411db50e85ae8ff7777f01b2da0614aac13b7b9fcbea66dc56a1bc71418)
FetchContent_MakeAvailable(ipc_lcms)
file(GLOB IPC_LCMS_SOURCES CONFIGURE_DEPENDS "${ipc_lcms_SOURCE_DIR}/src/*.c")
add_library(ipc_lcms STATIC ${IPC_LCMS_SOURCES})
target_include_directories(ipc_lcms PUBLIC "${ipc_lcms_SOURCE_DIR}/include")
target_compile_definitions(ipc_lcms PRIVATE CMS_NO_REGISTER_KEYWORD)
set_target_properties(ipc_lcms PROPERTIES POSITION_INDEPENDENT_CODE ON)
if(MSVC)
    target_compile_options(ipc_lcms PRIVATE /fp:precise)
else()
    target_compile_options(ipc_lcms PRIVATE -fno-fast-math -ffp-contract=off)
endif()

set(JSON_BuildTests OFF CACHE BOOL "" FORCE)
FetchContent_Declare(nlohmann_json
    URL https://codeload.github.com/nlohmann/json/tar.gz/refs/tags/v3.11.3
    URL_HASH SHA256=0d8ef5af7f9794e3263480193c491549b2ba6cc74bb018906202ada498a79406)
FetchContent_MakeAvailable(nlohmann_json)

add_library(image_processing_core STATIC
    src/core.cpp src/codecs.cpp src/metadata.cpp src/pipeline.cpp src/digest.cpp src/color.cpp)
target_compile_features(image_processing_core PUBLIC cxx_std_17)
set_target_properties(image_processing_core PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_include_directories(image_processing_core PUBLIC include)
target_link_libraries(image_processing_core PRIVATE ipc_codecs_deps ipc_lcms nlohmann_json::nlohmann_json)
if(NOT IPC_USE_SYSTEM_CODECS)
    FetchContent_GetProperties(ipc_png)
    FetchContent_GetProperties(ipc_webp)
    set(IPC_NOTICES "${CMAKE_CURRENT_BINARY_DIR}/third-party-notices")
    add_custom_target(ipc_notices
        COMMAND "${CMAKE_COMMAND}" -E make_directory "${IPC_NOTICES}"
        COMMAND "${CMAKE_COMMAND}" -E copy "${IPC_JPEG_ROOT}/source/LICENSE.md" "${IPC_NOTICES}/libjpeg-turbo.txt"
        COMMAND "${CMAKE_COMMAND}" -E copy "${IPC_JPEG_ROOT}/source/README.ijg" "${IPC_NOTICES}/libjpeg-turbo-IJG.txt"
        COMMAND "${CMAKE_COMMAND}" -E copy "${ipc_png_SOURCE_DIR}/LICENSE" "${IPC_NOTICES}/libpng.txt"
        COMMAND "${CMAKE_COMMAND}" -E copy "${ipc_zlib_SOURCE_DIR}/LICENSE" "${IPC_NOTICES}/zlib.txt"
        COMMAND "${CMAKE_COMMAND}" -E copy "${ipc_webp_SOURCE_DIR}/COPYING" "${IPC_NOTICES}/libwebp.txt"
        COMMAND "${CMAKE_COMMAND}" -E copy "${ipc_webp_SOURCE_DIR}/PATENTS" "${IPC_NOTICES}/libwebp-patents.txt"
        COMMAND "${CMAKE_COMMAND}" -E copy "${ipc_lcms_SOURCE_DIR}/LICENSE" "${IPC_NOTICES}/little-cms.txt"
        COMMAND "${CMAKE_COMMAND}" -E copy "${nlohmann_json_SOURCE_DIR}/LICENSE.MIT" "${IPC_NOTICES}/nlohmann-json.txt"
        VERBATIM)
    add_dependencies(ipc_notices ipc_jpeg_project)
endif()
if(MSVC)
    target_compile_options(image_processing_core PRIVATE /utf-8 /fp:strict)
else()
    target_compile_options(image_processing_core PRIVATE -fno-fast-math -ffp-contract=off)
endif()

if(IPC_BUILD_CLI)
    add_executable(image-process cli/main.cpp)
    target_include_directories(image-process PRIVATE src)
    target_link_libraries(image-process PRIVATE image_processing_core nlohmann_json::nlohmann_json)
    if(MINGW)
        target_link_options(image-process PRIVATE -municode -static)
    endif()
endif()
