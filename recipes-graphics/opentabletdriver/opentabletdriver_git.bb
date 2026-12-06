SUMMARY = "OpenTabletDriver - Open source user mode tablet driver"
HOMEPAGE = "https://opentabletdriver.net/"
LICENSE = "LGPL-3.0-only"
LIC_FILES_CHKSUM = "file://LICENSE;md5=3000208d539ec061b899bce1d9ce9404"

SRC_URI = " \
    git://github.com/OpenTabletDriver/OpenTabletDriver;protocol=https;branch=0.6.x \
    file://otd-daemon.service \
"

PV = "1.0+git"
SRCREV = "a755839ad738a58224fc40b855de59d497d3f2ad"

S = "${WORKDIR}/git"

inherit systemd

SYSTEMD_SERVICE:${PN} = "otd-daemon.service"
SYSTEMD_AUTO_ENABLE:${PN} = "enable"

DEPENDS = " libx11 libxrandr libevdev gtk+3 jq"

RDEPENDS:${PN} = " \
    dotnet \
"

OTD_RUNTIME:aarch64 = "linux-arm64"
OTD_RUNTIME:arm = "linux-arm"
OTD_RUNTIME ?= "linux-arm"

# Install dependencies and build
do_compile() {
    export PATH="/usr/bin:$PATH"
    ./eng/bash/package.sh --package BinaryTarBall --runtime ${OTD_RUNTIME}
}

do_install:append() {
    cp -r ${S}/dist/opentabletdriver/* ${D}
    install -d ${D}${systemd_system_unitdir}
    install -m 0644 ${WORKDIR}/otd-daemon.service ${D}${systemd_system_unitdir}/otd-daemon.service
}

FILES:${PN} += " \
	/usr/local/ \
	/etc/udev/70-opentabletdriver.rules \
"

# Skip QA check for already-stripped binaries
INSANE_SKIP:${PN} += "already-stripped"
