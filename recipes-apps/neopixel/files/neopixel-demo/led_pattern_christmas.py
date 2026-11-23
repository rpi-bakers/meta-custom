"""
LED Christmas multi-color gradation pattern generator.
"""

from enum import StrEnum
from led_pattern import LedPattern

class PatternType(StrEnum):
    CLASSIC = "CLASSIC"
    CANDY_CANE = "CANDY_CANE"
    GOLDEN_NIGHT = "GOLDEN_NIGHT"
    WINTER_FROST = "WINTER_FROST"
    HOLLY_BERRY = "HOLLY_BERRY"

# --------------------------------------------------------------------------------------------------
PALETTES = {
    PatternType.CLASSIC: [
        (255, 255, 255),   # White
        (220, 0, 0),       # Christmas red
        (0, 128, 0),       # Green
        (255, 215, 0),     # Gold
    ],

    PatternType.CANDY_CANE: [
        (220, 0, 0),       # Red
        (255, 255, 255),   # White
        (220, 0, 0),       # Red
        (255, 255, 255),   # White
    ],

    PatternType.GOLDEN_NIGHT: [
        (255, 215, 0),     # Gold
        (192, 192, 192),   # Silver
        (255, 100, 0),     # Orange
        (138, 43, 226),    # Blue violet
    ],

    PatternType.WINTER_FROST: [
        (135, 206, 250),   # Ice blue
        (255, 255, 255),   # White
        (192, 192, 192),   # Silver
        (25, 25, 112),     # Midnight blue
    ],

    PatternType.HOLLY_BERRY: [
        (0, 100, 0),       # Dark green
        (34, 139, 34),     # Forest green
        (220, 20, 60),     # Berry red
        (255, 215, 0),     # Gold
    ],
}

def generate(
        led_on_num,
        pattern_freq,
        pattern_type=PatternType.CLASSIC,
        gradient=True,
) -> list[tuple[int, int, int]] | None:
    """
    Generate a Christmas color gradient and repeat it across the LEDs.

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
