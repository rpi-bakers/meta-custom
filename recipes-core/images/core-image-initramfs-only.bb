SUMMARY = "Raspberry Pi initramfs only boot image"
DESCRIPTION = "Bootable SD card image with a single FAT boot partition"
LICENSE = "MIT"

inherit core-image

IMAGE_FSTYPES = "wic"
WKS_FILE = "sdimage-initramfs-only.wks"
