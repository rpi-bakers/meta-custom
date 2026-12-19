"""
Key bindings for NeoPixel demo.
"""

from led_strip import LedStrip
from typing import Callable

from led_pattern_rainbow import generate as rbw_generator
from led_pattern_random import generate as rdm_generator
from led_pattern_gradation import generate as grd_generator
from led_pattern_halloween import PatternType as Hw
from led_pattern_halloween import generate as hlw_generator
from led_pattern_christmas import PatternType as Xmas
from led_pattern_christmas import generate as xmas_generator
from led_pattern_christmas_wreath import PRESET_NAMES

class QuitRequested(Exception):
    """Raised when the user presses q."""

class ConfigKeyBind:
    """
    key bindings for NeoPixel demo.
    """

    def __init__(self, led: LedStrip, pattern="gradation", wreath_regions=None):
        """
        init class.
        """
        self._led = led
        self._wreath_regions = wreath_regions
        self._led.configure_wreath_regions(wreath_regions)
        self._patterns = {
            "gradation": (grd_generator, "DEFAULT"),
            "rainbow": (rbw_generator, "DEFAULT"),
            "random": (rdm_generator, "DEFAULT"),
            "halloween_jack_o_lantern": (hlw_generator, Hw.JACK_O_LANTERN),
            "halloween_witch_portion": (hlw_generator, Hw.WITCH_PORTION),
            "halloween_vampire_night": (hlw_generator, Hw.VAMPIRE_NIGHT),
            "halloween_ghostly_moon": (hlw_generator, Hw.GHOSTLY_MOON),
            "halloween_black_cat": (hlw_generator, Hw.BLACK_CAT),
            "christmas_classic": (xmas_generator, Xmas.CLASSIC),
            "christmas_candy_cane": (xmas_generator, Xmas.CANDY_CANE),
            "christmas_golden_night": (xmas_generator, Xmas.GOLDEN_NIGHT),
            "christmas_winter_frost": (xmas_generator, Xmas.WINTER_FROST),
            "christmas_holly_berry": (xmas_generator, Xmas.HOLLY_BERRY),
        }
        self._wreath_patterns = PRESET_NAMES
        self._mode_patterns = {
            "gradation": ("gradation",),
            "rainbow": ("rainbow",),
            "random": ("random",),
            "halloween": (
                "halloween_jack_o_lantern",
                "halloween_witch_portion",
                "halloween_vampire_night",
                "halloween_ghostly_moon",
                "halloween_black_cat",
            ),
            "christmas": (
                "christmas_classic",
                "christmas_candy_cane",
                "christmas_golden_night",
                "christmas_winter_frost",
                "christmas_holly_berry",
            ),
            "christmas_wreath": self._wreath_patterns,
        }
        self._modes = tuple(self._mode_patterns)
        self._gradient_patterns = frozenset(
            pattern
            for mode in ("gradation", "rainbow", "halloween", "christmas")
            for pattern in self._mode_patterns[mode]
        )
        self.gradient_enabled = True
        self.pattern = "gradation"
        self.mode = "gradation"
        self._select_pattern(pattern)
        self.functions: dict[str, Callable[[], None]] = {
            "q": lambda: self._quit_apps(),
            "1": lambda: self.cycle_mode(1),
            "2": lambda: self.cycle_mode(-1),
            "3": lambda: self.cycle_pattern(1),
            "4": lambda: self.cycle_pattern(-1),
            "w": lambda: led.inc_led_on_num(1),
            "s": lambda: led.inc_led_on_num(-1),
            "e": lambda: led.change_parameter("max_brightness", 1),
            "d": lambda: led.change_parameter("max_brightness", -1),
            "r": lambda: led.change_parameter("on_time", 1),
            "f": lambda: led.change_parameter("on_time", -1),
            "t": lambda: led.change_parameter("off_time", 1),
            "g": lambda: led.change_parameter("off_time", -1),
            "y": lambda: led.change_parameter("fade_in_rate", 1),
            "h": lambda: led.change_parameter("fade_in_rate", -1),
            "u": lambda: led.change_parameter("fade_out_rate", 1),
            "j": lambda: led.change_parameter("fade_out_rate", -1),
            "i": lambda: led.change_parameter("interval_sec", 1),
            "k": lambda: led.change_parameter("interval_sec", -1),
            "o": lambda: led.change_parameter("start_position", 1),
            "l": lambda: led.change_parameter("start_position", -1),
            "p": lambda: led.inc_freq_count(1),
            ";": lambda: led.inc_freq_count(-1),
            "[": lambda: led.inc_led_count(1),
            "]": lambda: led.inc_led_count(-1),
            "z": self.toggle_gradient,
            "x": lambda: led.reverse_direction(),
        }

    @property
    def mode_position(self) -> tuple[int, int]:
        """Return the one-based current mode position and total mode count."""
        return self._modes.index(self.mode) + 1, len(self._modes)

    @property
    def pattern_position(self) -> tuple[int, int]:
        """Return the one-based pattern position and count within the mode."""
        patterns = self._mode_patterns[self.mode]
        return patterns.index(self.pattern) + 1, len(patterns)

    ###############################################################################################
    # private
    ###############################################################################################
    def _select_pattern(self, pattern):
        if pattern in self._wreath_patterns:
            self._led.set_wreath_preset(pattern, self._wreath_regions)
            self.pattern = pattern
            self.mode = "christmas_wreath"
            return

        generator, pattern_type = self._patterns[pattern]
        gradient_enabled = (
            self.gradient_enabled
            if pattern in self._gradient_patterns
            else None
        )
        self._led.set_pattern(generator, pattern_type, gradient_enabled)
        self.pattern = pattern
        self.mode = next(
            mode
            for mode, patterns in self._mode_patterns.items()
            if pattern in patterns
        )

    def cycle_pattern(self, direction):
        patterns = self._mode_patterns[self.mode]
        if len(patterns) < 2:
            return

        index = patterns.index(self.pattern)
        next_index = (index + direction) % len(patterns)
        self._select_pattern(patterns[next_index])

    def cycle_mode(self, direction):
        index = self._modes.index(self.mode)
        next_index = (index + direction) % len(self._modes)
        next_mode = self._modes[next_index]
        self._select_pattern(self._mode_patterns[next_mode][0])

    def toggle_gradient(self):
        self.gradient_enabled = not self.gradient_enabled
        if self.pattern in self._gradient_patterns:
            self._select_pattern(self.pattern)

    @staticmethod
    def _quit_apps():
        raise QuitRequested
