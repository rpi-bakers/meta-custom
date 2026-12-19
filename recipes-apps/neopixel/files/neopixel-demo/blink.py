#!/usr/bin/env python3

"""
LED blinking application.
"""

import logging

import config as cfg

from led_strip import LedStrip
from config_keybind import ConfigKeyBind
from time_keeper import TimeKeeper
from ui_display import NeoPixelDashboard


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
        "WREATH_REGIONS": settings["WREATH_REGIONS"],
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
    keyconfig = ConfigKeyBind(
        led,
        settings["PATTERN"],
        settings["WREATH_REGIONS"],
    )
    timekeeper = TimeKeeper(settings["TIME_INTERVAL"], led.on_time_interval)
    dashboard = NeoPixelDashboard(led, keyconfig, timekeeper)

    try:
        dashboard.run()
    finally:
        try:
            timekeeper.stop()
        finally:
            try:
                _save_settings(cfg, led, timekeeper, settings, keyconfig)
            finally:
                try:
                    if dashboard.encoder is not None:
                        dashboard.encoder.close()
                finally:
                    led.clear()

# ==================================================================================================
if __name__ == "__main__":
    main()
