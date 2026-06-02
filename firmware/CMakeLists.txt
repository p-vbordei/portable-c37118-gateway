# Top-level ESP-IDF project file.
cmake_minimum_required(VERSION 3.16)

# Pull in example_connect() for Ethernet/Wi-Fi bring-up (ships with ESP-IDF).
set(EXTRA_COMPONENT_DIRS
    "$ENV{IDF_PATH}/examples/common_components/protocol_examples_common")

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(c37118_gateway)
