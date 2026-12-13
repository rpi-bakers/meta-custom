#!/bin/sh

export PATH=/sbin:/bin:/usr/sbin:/usr/bin

# Mount essential filesystems
mount -t devtmpfs devtmpfs /dev
mount -t proc proc /proc
mount -t sysfs sysfs /sys

# Mount sd card boot partiton
mount /dev/mmcblk0p1 /mnt

###############################################################################
# Set backlight brightness to maximum

# The backlight device name may vary depending on the Raspberry Pi model and the connected display.
BACKLIGHT=/sys/class/backlight/10-0045

# Wait for the backlight device to be available
COUNT=0
while [ ! -e "$BACKLIGHT/brightness" ]; do
    sleep 0.1
    COUNT=$((COUNT + 1))

    # Find the backlight device
    for BACKLIGHT_DIR in /sys/class/backlight/*; do
        [ -e "$BACKLIGHT_DIR/brightness" ] || continue
        BACKLIGHT="$BACKLIGHT_DIR"
    done

    if [ "$COUNT" -ge 50 ]; then
        echo "Backlight device not found"
        break
    fi
done

# Set brightness
if [ -e "$BACKLIGHT/brightness" ]; then
    echo 255 > "$BACKLIGHT/brightness"
    echo 0 > "$BACKLIGHT/bl_power"
fi
###############################################################################

echo
echo "============================================================================="
echo "Raspberry Pi 3 FIT initramfs"
uname -a
echo "-----------------------------------------------------------------------------"
echo "Environment variables:"
env
echo "============================================================================="
echo

# Set terminal size to Raspberry Pi DSI monitor 100x30 for UART console.
stty cols 100 rows 30

# UART :login skip
setsid getty -L -n -l /bin/sh ttyS0 115200 xterm-256color &

RECT=$(cat /sys/class/graphics/fb0/virtual_size)

# 800,480 DSI monitor
if [ "$RECT" != "800,480" ]; then
    setfont -d
fi

# DSI: run the LED demo on the monitor, then provide an interactive shell.
setsid getty -L -n -l /usr/bin/neopixel/tty1-shell tty1 0 xterm-256color &

# PID 1 must stay alive
while true
do
    sleep 3600
done
