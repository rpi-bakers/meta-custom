"""
LED multi-color gradation pattern generator.
"""

from enum import StrEnum
from led_pattern import LedPattern

class PatternType(StrEnum):
    JACK_O_LANTERN = "JACK_O_LANTERN"
    WITCH_PORTION = "WITCH_PORTION"
    VAMPIRE_NIGHT = "VAMPIRE_NIGHT"
    GHOSTLY_MOON = "GHOSTLY_MOON"
    BLACK_CAT = "BLACK_CAT"

# --------------------------------------------------------------------------------------------------
PALETTES = {
    PatternType.JACK_O_LANTERN: [
        (255, 69, 0),      # Orange Red
        (255, 215, 0),     # Gold / Yellow
        (255, 69, 0),      # Red Orange
        (139, 0, 139),     # Dark Magenta / Purple
    ],

    PatternType.WITCH_PORTION: [
        (173, 255, 47),    # Lime Green
        (0, 200, 100),     # Emerald Green
        (0, 255, 255),     # Cyan
        (128, 0, 128),     # Purple
    ],

    PatternType.VAMPIRE_NIGHT: [
        (255, 0, 0),       # Red
        (255, 0, 255),     # Magenta
        (128, 0, 128),     # Purple
        (25, 25, 112),     # Midnight Blue
    ],

    PatternType.GHOSTLY_MOON: [
        (255, 255, 255),   # White
        (0, 255, 255),     # Cyan
        (0, 0, 255),       # Blue
        (128, 0, 128),     # Purple
    ],

    PatternType.BLACK_CAT: [
        (0, 0, 0),         # Black
        (48, 0, 80),       # Dark Purple
        (255, 102, 0),     # Orange
        (255, 255, 0),     # Yellow
    ],
}

def generate(
        led_on_num,
        pattern_freq,
        pattern_type=PatternType.JACK_O_LANTERN,
        gradient=True,
) -> list[tuple[int, int, int]] | None:
    """
    Generate a linear RGB gradient through multiple colors and repeat it.

    Args:
        led_on_num (int): Number of LEDs in the returned pattern.
        pattern_freq (int): Number of gradient repetitions across the LEDs.
        pattern_type (PatternType): LED pattern type.
        gradient (bool): Whether to interpolate between the palette colors.

    Returns:
        A list of RGB tuples interpolated between color stops.
    """
    return LedPattern.generate_palette_pattern(
        led_on_num,
        pattern_freq,
        PALETTES[pattern_type],
        gradient,
    )
