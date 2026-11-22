#!/bin/bash

set -u

readonly DEFAULT_ADDRESS=0x41
readonly ENCODER_REG=0x00
readonly INCREMENT_REG=0x20
readonly BUTTON_REG=0x50
readonly SWITCH_REG=0x60
readonly RGB_LED_REG=0x70
readonly FIRMWARE_VERSION_REG=0xFE
readonly I2C_ADDRESS_REG=0xFF

READ_ONLY=0
BUS=1
ADDRESS=$DEFAULT_ADDRESS
ADDRESS_DEC=0
LED_CLEANUP_NEEDED=0
READ_VALUE=0
WORD_VALUE=0
WORD_SIGNED=0
WORD_HEX=
READ_BYTES=()

usage() {
    cat <<EOF
Usage: ${0##*/} [--read-only] [I2C-BUS [ADDRESS]]

ADDRESS must be a hexadecimal 7-bit I2C address (default: ${DEFAULT_ADDRESS}).
The default I2C bus is 1.

The full test reads all documented readable registers, checks encoder,
button and switch operation interactively, and runs an RGB LED visual test.
The LED test changes all LED colors and turns them off afterwards.
Use --read-only to skip all interactive and write tests.
EOF
}

fail() {
    printf 'FAIL: %s\n' "$*" >&2
    exit 1
}

pass() {
    printf 'PASS: %s\n' "$*"
}

if [[ ${1:-} == "-h" || ${1:-} == "--help" ]]; then
    usage
    exit 0
fi

if [[ ${1:-} == "--read-only" ]]; then
    READ_ONLY=1
    shift
fi

if (( $# > 2 )); then
    usage >&2
    exit 2
fi

if (( $# >= 1 )); then
    [[ $1 =~ ^[0-9]+$ ]] || fail "I2C bus must be a non-negative decimal number."
    BUS=$((10#$1))
fi

if (( $# == 2 )); then
    ADDRESS=$2
fi

[[ $ADDRESS =~ ^0[xX][[:xdigit:]]{2}$ ]] ||
    fail "Address must be written as two hexadecimal digits, for example 0x41."
ADDRESS_DEC=$((ADDRESS))
(( ADDRESS_DEC >= 0x03 && ADDRESS_DEC <= 0x77 )) ||
    fail "Address must be in the 7-bit range 0x03-0x77."
printf -v ADDRESS '0x%02x' "$ADDRESS_DEC"

for command_name in i2cdetect i2ctransfer; do
    command -v "$command_name" >/dev/null 2>&1 ||
        fail "$command_name is missing; install the i2c-tools package."
done

read_register_bytes() {
    local register=$1
    local count=$2
    local register_arg output byte
    local -a received=()

    printf -v register_arg '0x%02x' "$register"
    # Separate invocations are required to put STOP between register selection and read.
    if ! output=$(i2ctransfer -y "$BUS" "w1@${ADDRESS}" "$register_arg" 2>&1); then
        fail "i2ctransfer failed while selecting register ${register_arg}: ${output}"
    fi
    if ! output=$(i2ctransfer -y "$BUS" "r${count}@${ADDRESS}" 2>&1); then
        fail "i2ctransfer failed while reading ${count} byte(s) from register ${register_arg}: ${output}"
    fi

    read -r -a received <<<"$output"
    (( ${#received[@]} == count )) ||
        fail "Expected ${count} byte(s) from register ${register_arg}, got: ${output}"
    READ_BYTES=()
    for byte in "${received[@]}"; do
        [[ $byte =~ ^0[xX][[:xdigit:]]{2}$ ]] ||
            fail "Unexpected i2ctransfer output for register ${register_arg}: ${output}"
        READ_BYTES+=("$((16#${byte:2}))")
    done
}

read_byte() {
    local register=$1
    read_register_bytes "$register" 1
    READ_VALUE=${READ_BYTES[0]}
}

read_word() {
    local base_register=$1
    read_register_bytes "$base_register" 4

    WORD_VALUE=$((READ_BYTES[0] | (READ_BYTES[1] << 8) | (READ_BYTES[2] << 16) | (READ_BYTES[3] << 24)))
    WORD_SIGNED=$WORD_VALUE
    if (( WORD_VALUE >= 2147483648 )); then
        WORD_SIGNED=$((WORD_VALUE - 4294967296))
    fi
    printf -v WORD_HEX '%08x' "$WORD_VALUE"
}

read_counter() {
    local channel=$1
    read_word "$((ENCODER_REG + (channel - 1) * 4))"
}

write_led() {
    local channel=$1
    local red=$2
    local green=$3
    local blue=$4
    local register_arg red_arg green_arg blue_arg output
    local base_register=$((RGB_LED_REG + (channel - 1) * 3))

    printf -v register_arg '0x%02x' "$base_register"
    printf -v red_arg '0x%02x' "$red"
    printf -v green_arg '0x%02x' "$green"
    printf -v blue_arg '0x%02x' "$blue"
    if ! output=$(i2ctransfer -y "$BUS" "w4@${ADDRESS}" "$register_arg" "$red_arg" "$green_arg" "$blue_arg" 2>&1); then
        fail "i2ctransfer failed while writing encoder ${channel} LED: ${output}"
    fi
}

write_all_leds_off() {
    local channel failed=0
    for ((channel = 1; channel <= 8; channel++)); do
        if ! write_led "$channel" 0 0 0; then
            failed=1
        fi
    done
    return "$failed"
}

cleanup() {
    local exit_status=$?
    trap - EXIT
    if (( LED_CLEANUP_NEEDED )); then
        printf 'INFO: Turning all encoder LEDs off during cleanup.\n' >&2
        if ! write_all_leds_off; then
            printf 'FAIL: Could not turn off one or more encoder LEDs.\n' >&2
            exit_status=1
        fi
    fi
    exit "$exit_status"
}
trap cleanup EXIT

printf 'M5Stack Unit 8Encoder test (bus %s, address %s)\n' "$BUS" "$ADDRESS"

if ! scan_output=$(i2cdetect -y "$BUS" "$ADDRESS" "$ADDRESS" 2>&1); then
    fail "i2cdetect failed: ${scan_output}"
fi
printf '%s\n' "$scan_output"
address_cell=${ADDRESS#0x}
if ! grep -Eiq "(^|[[:space:]])${address_cell}([[:space:]]|$)" <<<"$scan_output"; then
    if grep -Eiq '(^|[[:space:]])UU([[:space:]]|$)' <<<"$scan_output"; then
        fail "Address ${ADDRESS} is claimed by a kernel driver; direct i2c-tools access is unavailable."
    fi
    fail "No I2C device responded at ${ADDRESS} on bus ${BUS}."
fi
pass "I2C device detected at ${ADDRESS} on bus ${BUS}"

read_byte "$FIRMWARE_VERSION_REG"
firmware_version=$READ_VALUE
pass "Firmware version register 0xFE is readable (0x$(printf '%02x' "$firmware_version"))"

read_byte "$I2C_ADDRESS_REG"
(( READ_VALUE == ADDRESS_DEC )) ||
    fail "Address register returned 0x$(printf '%02x' "$READ_VALUE"), expected ${ADDRESS}."
pass "I2C address register 0xFF matches ${ADDRESS}"

printf 'Reading all 8 encoder counter registers (0x00-0x1f)...\n'
for ((channel = 1; channel <= 8; channel++)); do
    read_counter "$channel"
    printf '  Encoder %d counter: %d (0x%s)\n' "$channel" "$WORD_SIGNED" "$WORD_HEX"
done
pass "All 8 encoder counters (32 bytes) are readable"

printf 'Reading all 8 encoder increment registers (0x20-0x3f)...\n'
for ((channel = 1; channel <= 8; channel++)); do
    read_word "$((INCREMENT_REG + (channel - 1) * 4))"
    printf '  Encoder %d increment: %d (0x%s)\n' "$channel" "$WORD_SIGNED" "$WORD_HEX"
done
pass "All 8 encoder increment values (32 bytes) are readable"

printf 'Reading all 8 encoder button registers (0x50-0x57)...\n'
for ((channel = 1; channel <= 8; channel++)); do
    read_byte "$((BUTTON_REG + channel - 1))"
    (( READ_VALUE <= 1 )) ||
        fail "Button register for encoder ${channel} returned invalid value ${READ_VALUE}."
    printf '  Encoder %d button: %d\n' "$channel" "$READ_VALUE"
done
pass "All 8 encoder button registers return boolean values"

read_byte "$SWITCH_REG"
(( READ_VALUE <= 1 )) || fail "Switch register returned invalid value ${READ_VALUE}."
printf '  Global switch: %d\n' "$READ_VALUE"
pass "Global switch register returns a boolean value"

if (( READ_ONLY )); then
    printf 'INFO: Read-only mode; skipped interactive sensor and LED write tests.\n'
    exit 0
fi

[[ -t 0 ]] || fail "Interactive tests require a terminal; use --read-only for register checks only."

for ((channel = 1; channel <= 8; channel++)); do
    read_counter "$channel"
    before=$WORD_HEX
    read -r -p "Rotate encoder ${channel} once, then press Enter: " response ||
        fail "Could not read interactive input."
    read_counter "$channel"
    [[ $WORD_HEX != "$before" ]] ||
        fail "Encoder ${channel} counter did not change after rotation."
    pass "Encoder ${channel} rotation changed its counter to ${WORD_SIGNED}"
done

for ((channel = 1; channel <= 8; channel++)); do
    register=$((BUTTON_REG + channel - 1))
    read_byte "$register"
    before=$READ_VALUE
    read -r -p "Press and hold encoder ${channel}, then press Enter: " response ||
        fail "Could not read interactive input."
    read_byte "$register"
    pressed=$READ_VALUE
    (( pressed != before )) || fail "Encoder ${channel} button state did not change when pressed."
    read -r -p "Release encoder ${channel}, then press Enter: " response ||
        fail "Could not read interactive input."
    read_byte "$register"
    (( READ_VALUE != pressed )) || fail "Encoder ${channel} button state did not change when released."
    pass "Encoder ${channel} button press and release detected"
done

read_byte "$SWITCH_REG"
before=$READ_VALUE
read -r -p "Toggle the global switch once, then press Enter: " response ||
    fail "Could not read interactive input."
read_byte "$SWITCH_REG"
(( READ_VALUE != before )) || fail "Global switch state did not change."
pass "Global switch toggle detected"

cat <<'EOF'
The RGB LED test changes the current LED colors and cannot restore prior colors.
It tests each encoder LED separately using a color containing red, green and blue.
All LEDs will be turned off when the test finishes.
EOF
read -r -p "Continue with the LED write test? [y/N] " response ||
    fail "Could not read interactive input."
if [[ $response =~ ^[Yy]$ ]]; then
    LED_CLEANUP_NEEDED=1
    if ! write_all_leds_off; then
        fail "Could not initialize all LEDs to off."
    fi

    declare -a colors=(0xff0000 0x00ff00 0x0000ff 0xffff00 0xff00ff 0x00ffff 0xffffff 0xff8000)
    declare -a color_names=(red green blue yellow magenta cyan white orange)
    for ((channel = 1; channel <= 8; channel++)); do
        color=${colors[channel - 1]}
        color_name=${color_names[channel - 1]}
        write_led "$channel" "$(( (color >> 16) & 0xff ))" "$(( (color >> 8) & 0xff ))" "$(( color & 0xff ))"
        read -r -p "Encoder ${channel} LED should be ${color_name}. Is this correct? [y/N] " response ||
            fail "Could not read interactive input."
        [[ $response =~ ^[Yy]$ ]] ||
            fail "Encoder ${channel} LED color or channel mapping was not confirmed."
        write_led "$channel" 0 0 0
    done

    if ! write_all_leds_off; then
        fail "Could not turn all LEDs off after the visual test."
    fi
    LED_CLEANUP_NEEDED=0
    pass "All 8 RGB LED channels were visually confirmed and turned off"
else
    printf 'INFO: LED write test skipped by operator.\n'
fi

printf 'All Unit 8Encoder tests passed.\n'
