cmake_minimum_required(VERSION 3.20)
project(ImageProcessingCore VERSION 1.0.0 LANGUAGES C CXX)

include(FetchContent)
option(IPC_BUILD_CLI "Build the standalone command line tool" ON)
include(cmake/Codecs.cmake)

find_package(nlohmann_json 3.11.3 QUIET)
if(NOT TARGET nlohmann_json::nlohmann_json)
    set(JSON_BuildTests OFF CACHE BOOL "" FORCE)
    FetchContent_Declare(nlohmann_json
        URL https://codeload.github.com/nlohmann/json/tar.gz/refs/tags/v3.11.3
        URL_HASH SHA256=0d8ef5af7f9794e3263480193c491549b2ba6cc74bb018906202ada498a79406)
    FetchContent_MakeAvailable(nlohmann_json)
endif()

add_library(image_processing_core STATIC
    src/core.cpp src/codecs.cpp src/metadata.cpp src/pipeline.cpp src/digest.cpp)
target_compile_features(image_processing_core PUBLIC cxx_std_17)
set_target_properties(image_processing_core PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_include_directories(image_processing_core PUBLIC include)
target_link_libraries(image_processing_core PRIVATE ipc_codecs_deps nlohmann_json::nlohmann_json)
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
        target_link_options(image-process PRIVATE -municode)
    endif()
endif()
