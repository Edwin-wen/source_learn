#!/bin/bash
export ANDROID_PRODUCT_OUT=$PWD/out/target/product/barbet
adb reboot bootloader
fastboot flashall -w
