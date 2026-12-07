#!/bin/bash
export USE_CCACHE=1
export CCACHE_EXEC=/usr/bin/ccache
export CCACHE_DIR=$PWD/../ccache
ccache -M 100G

#aosp_x86_64-trunk_staging-eng
source build/envsetup.sh
lunch sdk_phone64_x86_64-trunk_staging-eng
make -j$(nproc --all)
