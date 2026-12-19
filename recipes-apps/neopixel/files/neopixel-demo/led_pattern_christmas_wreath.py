"""Christmas wreath presets and two-region animation rendering."""

from __future__ import annotations

import colorsys
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

Rgb = tuple[int, int, int]
REGION_NAMES = ("outer", "inner")
ANIMATIONS = frozenset({
    "static",
    "twinkle",
    "wave",
    "breathing",
    "chase",
    "gradient",
    "firefly",
    "rainbow",
})


@dataclass(frozen=True)
class WreathPreset:
    label: str
    outer_color: Rgb
    inner_color: Rgb
    accent_color: Rgb
    outer_animation: str
    inner_animation: str
    outer_gradient: tuple[Rgb, ...] = ()
    inner_gradient: tuple[Rgb, ...] = ()
    accent_colors: tuple[Rgb, ...] = ()


PRESETS: dict[str, WreathPreset] = {
    "christmas_wreath_classic": WreathPreset(
        "Classic Christmas", (0, 128, 32), (255, 208, 128), (255, 0, 16),
        "twinkle", "static",
    ),
    "christmas_wreath_snow_crystal": WreathPreset(
        "Snow Crystal", (0, 140, 255), (255, 255, 255), (0, 255, 255),
        "twinkle", "firefly",
    ),
    "christmas_wreath_luxury_gold": WreathPreset(
        "Luxury Gold", (255, 157, 0), (255, 229, 176), (255, 69, 0),
        "breathing", "static",
    ),
    "christmas_wreath_candy_cane": WreathPreset(
        "Candy Cane", (255, 0, 0), (0, 204, 48), (255, 255, 255),
        "chase", "static",
    ),
    "christmas_wreath_aurora": WreathPreset(
        "Aurora", (0, 255, 80), (128, 0, 255), (0, 255, 255),
        "gradient", "gradient",
        ((0, 255, 80), (0, 100, 255)),
        ((128, 0, 255), (255, 80, 180)),
    ),
    "christmas_wreath_rainbow": WreathPreset(
        "Rainbow Christmas", (255, 0, 0), (255, 208, 128), (0, 255, 0),
        "rainbow", "static",
        accent_colors=((255, 0, 0), (0, 255, 0)),
    ),
}

PRESET_NAMES = tuple(PRESETS)

DEFAULT_REGIONS = {
    "outer": {
        "start": 0,
        "count": 48,
        "direction": 1,
        "brightness": 100,
        "color": None,
        "animation": None,
    },
    "inner": {
        "start": 48,
        "count": 31,
        "direction": 1,
        "brightness": 100,
        "color": None,
        "animation": None,
    },
}


class ChristmasWreathRenderer:
    """Render a wreath into one full-length RGB frame without hardware access."""

    def __init__(
        self,
        led_count: int,
        regions: Mapping[str, Mapping[str, object]] | None = None,
    ) -> None:
        if not isinstance(led_count, int) or isinstance(led_count, bool) or led_count < 1:
            raise ValueError("led_count must be a positive integer")
        self.led_count = led_count
        region_config = DEFAULT_REGIONS if regions is None else regions
        self.regions = self._validate_regions(region_config)
        self._frame: list[Rgb] = [(0, 0, 0)] * led_count
        self.preset_name = PRESET_NAMES[0]

    @property
    def preset(self) -> WreathPreset:
        return PRESETS[self.preset_name]

    @property
    def minimum_led_count(self) -> int:
        return max(
            region["start"] + region["count"]
            for region in self.regions.values()
        )

    def set_preset(self, preset_name: str) -> None:
        if not isinstance(preset_name, str) or preset_name not in PRESETS:
            raise ValueError(f"Unknown Christmas wreath preset: {preset_name}")
        self.preset_name = preset_name

    def render(
        self,
        elapsed_time: float,
        brightness: int = 100,
        *,
        on_time: float | None = None,
        off_time: float = 0.0,
        fade_in_rate: int = 0,
        fade_out_rate: int = 0,
        switching_speed: float = 0.5,
        direction: int = 1,
    ) -> list[Rgb]:
        if (
            not isinstance(elapsed_time, (int, float))
            or isinstance(elapsed_time, bool)
            or not math.isfinite(elapsed_time)
            or elapsed_time < 0
        ):
            raise ValueError("elapsed_time must be finite and non-negative")
        if not isinstance(brightness, int) or isinstance(brightness, bool) or not 0 <= brightness <= 100:
            raise ValueError("brightness must be an integer from 0 to 100")
        if (
            not isinstance(switching_speed, (int, float))
            or isinstance(switching_speed, bool)
            or not math.isfinite(switching_speed)
            or switching_speed <= 0
        ):
            raise ValueError("switching_speed must be finite and positive")
        if isinstance(direction, bool) or direction not in (-1, 1):
            raise ValueError("direction must be either -1 or 1")
        if on_time is None:
            envelope = 1.0
        else:
            envelope = self._cycle_envelope(
                elapsed_time,
                on_time,
                off_time,
                fade_in_rate,
                fade_out_rate,
            )

        for index in range(self.led_count):
            self._frame[index] = (0, 0, 0)
        animation_time = elapsed_time * 0.5 / switching_speed
        for name in REGION_NAMES:
            self._render_region(name, animation_time, brightness, envelope, direction)
        return self._frame

    def _render_region(
        self,
        name: str,
        elapsed_time: float,
        brightness: int,
        envelope: float,
        direction: int,
    ) -> None:
        region = self.regions[name]
        preset = self.preset
        base_color = region["color"] or getattr(preset, f"{name}_color")
        animation = region["animation"] or getattr(preset, f"{name}_animation")
        gradient = getattr(preset, f"{name}_gradient")
        count = region["count"]
        start = region["start"]
        region_direction = region["direction"]
        level = brightness * region["brightness"] * envelope / 10000
        accent = preset.accent_color

        for offset in range(count):
            position = (
                offset
                if region_direction == 1
                else count - 1 - offset
            )
            color = self._animated_color(
                animation,
                base_color,
                accent,
                gradient,
                position,
                count,
                elapsed_time,
                direction,
            )
            self._frame[start + offset] = self._scale(color, level)

    @classmethod
    def _animated_color(
        cls,
        animation: str,
        base: Rgb,
        accent: Rgb,
        gradient: Sequence[Rgb],
        index: int,
        count: int,
        elapsed: float,
        direction: int,
    ) -> Rgb:
        position = index / max(1, count - 1)

        if animation == "static":
            return base
        if animation == "twinkle":
            noise = cls._noise(index, int(elapsed * 2))
            if noise < 0.09 and math.sin(elapsed * math.tau) > 0:
                return accent
            return base
        if animation == "breathing":
            level = 0.2 + 0.8 * (0.5 + 0.5 * math.sin(elapsed * 0.8))
            return cls._scale(base, level)
        if animation == "wave":
            level = 0.15 + 0.85 * (
                0.5 + 0.5 * math.sin(
                    math.tau * (position * 2 - elapsed * 0.15 * direction)
                )
            )
            return cls._scale(base, level)
        if animation == "chase":
            stripe = math.floor(index / 3 - elapsed * 2 * direction)
            return base if stripe % 2 == 0 else accent
        if animation == "gradient":
            stops = gradient or (base, accent)
            shifted = (position + elapsed * 0.025 * direction) % 1.0
            return cls._interpolate(stops, shifted)
        if animation == "rainbow":
            hue = (position + elapsed * 0.04 * direction) % 1.0
            return tuple(round(channel * 255) for channel in colorsys.hsv_to_rgb(hue, 1, 1))
        if animation == "firefly":
            phase = cls._noise(index, 0)
            glow = max(0.0, math.sin(math.tau * (elapsed * 0.12 + phase))) ** 3
            if glow > 0.7 and cls._noise(index, 7) < 0.12:
                return cls._scale(accent, glow)
            return cls._scale(base, 0.04 + glow * 0.96)
        raise ValueError(f"Unsupported wreath animation: {animation}")

    @staticmethod
    def _cycle_envelope(
        elapsed: float,
        on_time: float,
        off_time: float,
        fade_in_rate: int,
        fade_out_rate: int,
    ) -> float:
        for value, name in ((on_time, "on_time"), (off_time, "off_time")):
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(value)
                or value < 0
            ):
                raise ValueError(f"{name} must be finite and non-negative")
        for value, name in (
            (fade_in_rate, "fade_in_rate"),
            (fade_out_rate, "fade_out_rate"),
        ):
            if (
                not isinstance(value, int)
                or isinstance(value, bool)
                or not 0 <= value <= 100
            ):
                raise ValueError(f"{name} must be an integer from 0 to 100")

        if on_time == 0:
            return 0.0
        if off_time == 0:
            fade_in_duration = on_time * fade_in_rate / 100
            return (
                1.0
                if fade_in_duration == 0
                else min(1.0, elapsed / fade_in_duration)
            )

        cycle_duration = on_time + off_time
        cycle_position = elapsed % cycle_duration
        if cycle_position < on_time:
            fade_in_duration = on_time * fade_in_rate / 100
            return (
                1.0
                if fade_in_duration == 0
                else min(1.0, cycle_position / fade_in_duration)
            )

        fade_out_duration = off_time * fade_out_rate / 100
        off_elapsed = cycle_position - on_time
        return (
            0.0
            if fade_out_duration == 0
            else max(0.0, 1.0 - off_elapsed / fade_out_duration)
        )

    @staticmethod
    def _interpolate(stops: Sequence[Rgb], fraction: float) -> Rgb:
        if len(stops) == 1:
            return stops[0]
        position = fraction * (len(stops) - 1)
        segment = min(int(position), len(stops) - 2)
        mix = position - segment
        return tuple(
            round(left + (right - left) * mix)
            for left, right in zip(stops[segment], stops[segment + 1])
        )

    @staticmethod
    def _scale(color: Rgb, level: float) -> Rgb:
        return tuple(round(channel * level) for channel in color)

    @staticmethod
    def _noise(index: int, step: int) -> float:
        value = math.sin((index + 1) * 12.9898 + step * 78.233) * 43758.5453
        return value % 1.0

    def _validate_regions(
        self,
        regions: Mapping[str, Mapping[str, object]],
    ) -> dict[str, dict[str, object]]:
        if not isinstance(regions, Mapping):
            raise ValueError("wreath regions must be a mapping")
        if set(regions) != set(REGION_NAMES):
            raise ValueError("wreath regions must contain exactly outer and inner")

        normalized: dict[str, dict[str, object]] = {}
        used_leds: set[int] = set()
        defaults = DEFAULT_REGIONS
        for name in REGION_NAMES:
            source = regions[name]
            if not isinstance(source, Mapping):
                raise ValueError(f"{name} region must be a mapping")
            unknown_fields = source.keys() - defaults[name].keys()
            if unknown_fields:
                raise ValueError(
                    f"Unknown {name} region settings: {', '.join(sorted(unknown_fields))}"
                )
            region = {**defaults[name], **source}
            for field in ("start", "count", "direction", "brightness"):
                value = region[field]
                if not isinstance(value, int) or isinstance(value, bool):
                    raise ValueError(f"{name}.{field} must be an integer")
            if region["start"] < 0 or region["count"] < 1:
                raise ValueError(f"{name} start and count are out of range")
            if region["start"] + region["count"] > self.led_count:
                raise ValueError(f"{name} LEDs exceed led_count")
            if region["direction"] not in (-1, 1):
                raise ValueError(f"{name}.direction must be 1 or -1")
            if not 0 <= region["brightness"] <= 100:
                raise ValueError(f"{name}.brightness must be between 0 and 100")
            color = region["color"]
            if color is not None:
                if (
                    not isinstance(color, (list, tuple))
                    or len(color) != 3
                    or any(
                        not isinstance(channel, int)
                        or isinstance(channel, bool)
                        or not 0 <= channel <= 255
                        for channel in color
                    )
                ):
                    raise ValueError(f"{name}.color must be null or an RGB triplet")
                region["color"] = tuple(color)
            animation = region["animation"]
            if animation is not None and (
                not isinstance(animation, str) or animation not in ANIMATIONS
            ):
                raise ValueError(f"{name}.animation is not supported")

            indices = set(range(region["start"], region["start"] + region["count"]))
            if used_leds.intersection(indices):
                raise ValueError("outer and inner LED regions must not overlap")
            used_leds.update(indices)
            normalized[name] = region
        return normalized
