PRODUCT_MAKEFILES := \
    $(LOCAL_DIR)/oh_adapter.mk

# AOSP 17 lunch only accepts <product>-<release>-<variant>.
COMMON_LUNCH_CHOICES := \
    oh_adapter-cp2a-eng \
    oh_adapter-cp2a-userdebug
