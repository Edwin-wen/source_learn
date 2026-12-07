#!/bin/bash
export USE_CCACHE=1
export CCACHE_EXEC=/usr/bin/ccache
export CCACHE_DIR=$PWD/../ccache
ccache -M 100G

#aosp_barbet-trunk_staging-eng
source build/envsetup.sh
lunch aosp_barbet-trunk_staging-eng
make -j$(nproc --all)
