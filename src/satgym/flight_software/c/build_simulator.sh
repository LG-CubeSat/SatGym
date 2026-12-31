#!/bin/sh
# Build LG's complete ADCS program (Linux, macOS or WSL) to run against this simulator.
#   sh build_simulator.sh path/to/FlightSoftwareV1.1 path/to/new/build/folder
# Then: ADCS_STANDALONE=1 build/folder/apps/adcs/adcs_sim
set -e
here=$(cd "$(dirname "$0")" && pwd)
cmake -S "$1" -B "$2" -DCMAKE_PROJECT_INCLUDE="$here/attach.cmake" -DBUILD_TESTS=OFF
cmake --build "$2" --target adcs_sim -j 8
find "$2" -name adcs_sim -type f
