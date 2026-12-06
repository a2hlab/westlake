# Minimal board config for OH Adapter (DAYU600, 64-bit only)
TARGET_ARCH := arm64
TARGET_ARCH_VARIANT := armv8-a
TARGET_CPU_VARIANT := generic
TARGET_CPU_ABI := arm64-v8a

TARGET_SUPPORTS_32_BIT_APPS := false
TARGET_SUPPORTS_64_BIT_APPS := true

# ART compile-time variables: single source of truth for BOTH device libart
# and host dex2oat. GC choice for DAYU600 is still pending (report R2/R3);
# kept identical to the AOSP 14 values until that decision is made.
ART_USE_READ_BARRIER := false
ART_DEFAULT_GC_TYPE := CMS

# Minimal partition sizes
BOARD_SYSTEMIMAGE_PARTITION_SIZE := 2147483648
BOARD_SYSTEMIMAGE_FILE_SYSTEM_TYPE := ext4

# No vendor image
BOARD_VENDORIMAGE_PARTITION_SIZE := 0

TARGET_NO_KERNEL := true
TARGET_NO_BOOTLOADER := true
TARGET_NO_RECOVERY := true

# No SELinux policy needed (OH handles security)
BOARD_SEPOLICY_DIRS :=
