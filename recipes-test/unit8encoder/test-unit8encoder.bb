SUMMARY = "M5Stack Unit 8Encoder hardware test"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COREBASE}/meta/COPYING.MIT;md5=3da9cfbcb788c80a0384361b4de20420"

FILESEXTRAPATHS:prepend := "${THISDIR}/${PN}:"
SRC_URI = "file://test-unit8encoder.sh"

RDEPENDS:${PN} += "bash i2c-tools"

do_install() {
    install -d ${D}${bindir}
    install -m 0755 ${WORKDIR}/test-unit8encoder.sh ${D}${bindir}/test-unit8encoder
}