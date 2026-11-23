#!/usr/bin/env python3

"""
LED blinking application.
"""

import errno
import time
import logging

import config as cfg

from led_strip import LedStrip
from key_input import KeyInput
from config_keybind import ConfigKeyBind, QuitRequested
from time_keeper import TimeKeeper
from neopixel_encoder8 import NeoPixelEncoder, RECOVERABLE_I2C_ERRNOS

logger = logging.getLogger(__name__)


def _handle_encoder_error(error: OSError, encoder: NeoPixelEncoder) -> NeoPixelEncoder | None:
    """
    Handle an encoder read error and return the encoder if it remains usable.
    """
    if error.errno in RECOVERABLE_I2C_ERRNOS:
        reason = (
            "transfer timed out"
            if error.errno == errno.ETIMEDOUT
            else "remote I/O error"
        )
        logger.debug(
            "Unit 8Encoder I2C %s; reopen attempted; will retry while keyboard "
            "controls remain active: %s",
            reason,
            error,
        )
        return encoder

    logger.warning(
        "Unit 8Encoder read failed; keyboard controls remain active: %s",
        error,
    )
    try:
        encoder.close()
    except OSError as close_error:
        logger.error("Could not close Unit 8Encoder device: %s", close_error)
    return None


def _save_settings(cfg, led, timekeeper, settings, keyconfig):
    """
    Save the current LED and pattern settings.
    """
    cfg.save_settings({
        "LED_NUM": led.led_count,
        "LED_ON_NUM": led.led_on_num,
        "START_POSITION": led.start_position,
        "MAX_BRIGHTNESS": led.max_brightness,
        "ON_TIME": led.on_time,
        "OFF_TIME": led.off_time,
        "FADE_IN_RATE": led.fade_in_rate,
        "FADE_OUT_RATE": led.fade_out_rate,
        "CYCLE_SEC": led.interval_sec,
        "TIME_INTERVAL": (
            timekeeper.interval
            if timekeeper is not None
            else settings["TIME_INTERVAL"]
        ),
        "PATTERN_FREQ": led.pattern_freq,
        "MOVE_REVERSE": led.direction == -1,
        "PATTERN": (
            keyconfig.pattern
            if keyconfig is not None
            else settings["PATTERN"]
        ),
    })

# ==================================================================================================
# Main
# ==================================================================================================
def main():
    """
    Main function to run the LED blink demo.
    """
    logging.basicConfig(
        level=logging.WARNING,
        format="%(levelname)s: %(message)s",
    )

    settings = cfg.load_settings()

    # create object instances
    led = LedStrip(
        settings["LED_NUM"],
        settings["LED_ON_NUM"],
        settings["START_POSITION"],
        settings["MAX_BRIGHTNESS"],
        settings["ON_TIME"],
        settings["OFF_TIME"],
        settings["FADE_IN_RATE"],
        settings["FADE_OUT_RATE"],
        settings["CYCLE_SEC"],
        settings["PATTERN_FREQ"],
    )
    led.set_direction(-1 if settings["MOVE_REVERSE"] else 1)
    encoder: NeoPixelEncoder | None = None
    keyboard: KeyInput | None = None
    timekeeper: TimeKeeper | None = None
    keyconfig: ConfigKeyBind | None = None

    try:
        keyconfig = ConfigKeyBind(led, settings["PATTERN"])
        try:
            encoder = NeoPixelEncoder(led, keyconfig.toggle_gradient)
        except OSError as error:
            logger.warning(
                "Unit 8Encoder unavailable; keyboard controls remain active: %s",
                error,
            )
        keyboard = KeyInput()
        timekeeper = TimeKeeper(settings["TIME_INTERVAL"], led.on_time_interval)

        led.clear()
        timekeeper.start()
        led.print_params(0, keyconfig.pattern)

        while True:
            key = keyboard.read()
            if key is None and encoder is not None:
                try:
                    key = encoder.read_encoder_inputs()
                except OSError as error:
                    encoder = _handle_encoder_error(error, encoder)

            function = keyconfig.functions.get(key, None)
            led.print_params(timekeeper.elapsed_time, keyconfig.pattern)
            if function is not None:
                timekeeper.stop()
                function()
                timekeeper.start()
                print(f"{key} ", end="", flush=True)
            time.sleep(0.01)

    except (KeyboardInterrupt, QuitRequested):
        pass

    finally:
        try:
            if timekeeper is not None:
                timekeeper.stop()
        finally:
            try:
                _save_settings(cfg, led, timekeeper, settings, keyconfig)
            finally:
                try:
                    if keyboard is not None:
                        keyboard.restore_terminal()
                finally:
                    try:
                        if encoder is not None:
                            encoder.close()
                    finally:
                        led.clear()

# ==================================================================================================
if __name__ == "__main__":
    main()
