#
# SPDX-FileCopyrightText: 2026 The TWRP Open Source Project
# SPDX-License-Identifier: Apache-2.0
#

LOCAL_PATH := device/motorola/eqe

# A/B / Virtual A/B
ENABLE_VIRTUAL_AB := true
$(call inherit-product, $(SRC_TARGET_DIR)/product/virtual_ab_ota/launch_with_vendor_ramdisk.mk)

AB_OTA_UPDATER := true
AB_OTA_PARTITIONS += \
    boot \
    dtbo \
    init_boot \
    product \
    recovery \
    system \
    system_dlkm \
    system_ext \
    vbmeta \
    vbmeta_system \
    vendor \
    vendor_boot \
    vendor_dlkm

# Boot control HAL (uses prebuilt eqe android.hardware.boot@1.0-impl-1.2-qti.so + libboot_control_qti.so)
PRODUCT_PACKAGES += \
    android.hardware.boot@1.2-service

# Dynamic partitions
PRODUCT_USE_DYNAMIC_PARTITIONS := true

# Fastbootd
PRODUCT_PACKAGES += \
    android.hardware.fastboot@1.1-impl-mock \
    fastbootd

# Update engine sideload
PRODUCT_PACKAGES += \
    update_engine_sideload \
    otapreopt_script \
    checkpoint_gc

# Soong namespaces
PRODUCT_SOONG_NAMESPACES += \
    $(LOCAL_PATH)

# Shipping API level
PRODUCT_SHIPPING_API_LEVEL := 34

# Recovery image (GKI ramdisk-only recovery partition, even with TARGET_NO_KERNEL=true)
PRODUCT_BUILD_RECOVERY_IMAGE := true

# Recovery fstab
TARGET_RECOVERY_FSTAB := $(LOCAL_PATH)/recovery/root/system/etc/recovery.fstab

# Extra libraries needed by eqe crypto / touch / health HALs (including transitive recovery & keystore2 deps)
TARGET_RECOVERY_DEVICE_MODULES += \
    libexpat \
    libion \
    libxml2 \
    libhidlbase \
    libhidltransport \
    libhwbinder \
    libvintf \
    libkeymaster4support \
    android.hardware.vibrator-V2-ndk \
    android.system.suspend-V1-ndk \
    android.hardware.security.rkp-V3-ndk \
    android.hardware.confirmationui-V1-ndk \
    android.security.aaid_aidl-cpp

RECOVERY_LIBRARY_SOURCE_FILES += \
    $(TARGET_OUT_SHARED_LIBRARIES)/android.system.suspend-V1-ndk.so \
    $(TARGET_OUT_SHARED_LIBRARIES)/android.hardware.security.rkp-V3-ndk.so \
    $(TARGET_OUT_SHARED_LIBRARIES)/android.hardware.confirmationui-V1-ndk.so \
    $(TARGET_OUT_SHARED_LIBRARIES)/android.security.aaid_aidl-cpp.so
