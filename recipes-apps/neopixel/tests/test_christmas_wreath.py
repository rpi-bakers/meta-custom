"""Hardware-free tests for Christmas wreath rendering and LED output."""

from contextlib import redirect_stderr
import io
import importlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import types
import unittest
from unittest.mock import patch

from led_pattern_christmas_wreath import (
    DEFAULT_REGIONS,
    PRESETS,
    ChristmasWreathRenderer,
)


class BlinkArgumentTests(unittest.TestCase):
    def test_idle_timeout_zero_disables_timeout_and_default_stays_30_minutes(self):
        stub_modules = {}
        for module_name, symbol_name in (
            ("config", None),
            ("led_strip", "LedStrip"),
            ("config_keybind", "ConfigKeyBind"),
            ("time_keeper", "TimeKeeper"),
            ("ui_display", "NeoPixelDashboard"),
        ):
            module = types.ModuleType(module_name)
            if symbol_name is not None:
                setattr(module, symbol_name, type(symbol_name, (), {}))
            stub_modules[module_name] = module

        sys.modules.pop("blink", None)
        try:
            with patch.dict(sys.modules, stub_modules):
                blink = importlib.import_module("blink")
                self.assertEqual(blink._parse_args([]).idle_timeout, 30 * 60)
                self.assertEqual(blink._parse_args(["--idle-timeout", "0"]).idle_timeout, 0)
                with redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        blink._parse_args(["--idle-timeout", "-1"])
        finally:
            sys.modules.pop("blink", None)


class ChristmasWreathRendererTests(unittest.TestCase):
    def test_default_regions_are_disjoint_and_leave_other_leds_unlit(self):
        renderer = ChristmasWreathRenderer(164)
        frame = renderer.render(0, 100)

        self.assertEqual(len(frame), 164)
        self.assertTrue(all(color != (0, 0, 0) for color in frame[:79]))
        self.assertTrue(all(color == (0, 0, 0) for color in frame[79:]))

    def test_region_bounds_and_overlap_are_validated(self):
        overlapping = {
            "outer": {"start": 0, "count": 5},
            "inner": {"start": 4, "count": 3},
        }
        out_of_bounds = {
            "outer": {"start": 0, "count": 5},
            "inner": {"start": 8, "count": 3},
        }

        with self.assertRaisesRegex(ValueError, "must not overlap"):
            ChristmasWreathRenderer(10, overlapping)
        with self.assertRaisesRegex(ValueError, "exceed led_count"):
            ChristmasWreathRenderer(10, out_of_bounds)

    def test_all_presets_use_the_requested_base_colors(self):
        expected = {
            "christmas_wreath_classic": (
                (0, 128, 32), (255, 208, 128), (255, 0, 16),
            ),
            "christmas_wreath_snow_crystal": (
                (0, 140, 255), (255, 255, 255), (0, 255, 255),
            ),
            "christmas_wreath_luxury_gold": (
                (255, 157, 0), (255, 229, 176), (255, 69, 0),
            ),
            "christmas_wreath_candy_cane": (
                (255, 0, 0), (0, 204, 48), (255, 255, 255),
            ),
            "christmas_wreath_aurora": (
                (0, 255, 80), (128, 0, 255), (0, 255, 255),
            ),
            "christmas_wreath_rainbow": (
                (255, 0, 0), (255, 208, 128), (0, 255, 0),
            ),
        }
        regions = {
            "outer": {"start": 0, "count": 1, "animation": "static"},
            "inner": {"start": 1, "count": 1, "animation": "static"},
        }

        self.assertEqual(set(expected), set(PRESETS))
        for name, (outer_color, inner_color, accent_color) in expected.items():
            with self.subTest(preset=name):
                renderer = ChristmasWreathRenderer(2, regions)
                renderer.set_preset(name)
                self.assertEqual(
                    renderer.render(0, 100),
                    [outer_color, inner_color],
                )
                self.assertEqual(PRESETS[name].accent_color, accent_color)
        self.assertEqual(
            PRESETS["christmas_wreath_rainbow"].accent_colors,
            ((255, 0, 0), (0, 255, 0)),
        )

    def test_independent_animations_and_direction(self):
        regions = {
            "outer": {
                "start": 0,
                "count": 6,
                "direction": -1,
                "animation": "chase",
            },
            "inner": {
                "start": 6,
                "count": 3,
                "animation": "static",
            },
        }
        renderer = ChristmasWreathRenderer(9, regions)
        renderer.set_preset("christmas_wreath_candy_cane")
        first = renderer.render(0, 100).copy()
        second = renderer.render(0.5, 100).copy()
        forward_regions = {
            **regions,
            "outer": {**regions["outer"], "direction": 1},
        }
        forward_renderer = ChristmasWreathRenderer(9, forward_regions)
        forward_renderer.set_preset("christmas_wreath_candy_cane")
        forward = forward_renderer.render(0, 100).copy()

        self.assertNotEqual(first[:6], second[:6])
        self.assertEqual(first[6:], second[6:])
        self.assertEqual(first[:6], forward[:6][::-1])

    def test_brightness_is_applied_per_region(self):
        regions = {
            "outer": {"start": 0, "count": 1, "brightness": 50, "animation": "static"},
            "inner": {"start": 1, "count": 1, "brightness": 100, "animation": "static"},
        }
        renderer = ChristmasWreathRenderer(2, regions)
        frame = renderer.render(0, 100)

        self.assertEqual(frame[0], (0, 64, 16))
        self.assertEqual(frame[1], (255, 208, 128))

    def test_timing_parameters_control_wreath_fade_and_off_cycle(self):
        regions = {
            "outer": {"start": 0, "count": 1, "animation": "static"},
            "inner": {"start": 1, "count": 1, "animation": "static"},
        }
        renderer = ChristmasWreathRenderer(2, regions)
        renderer.set_preset("christmas_wreath_classic")

        fade_in = renderer.render(
            0.25, on_time=1.0, off_time=1.0, fade_in_rate=50, fade_out_rate=50,
        ).copy()
        fully_lit = renderer.render(
            0.75, on_time=1.0, off_time=1.0, fade_in_rate=50, fade_out_rate=50,
        ).copy()
        fade_out = renderer.render(
            1.25, on_time=1.0, off_time=1.0, fade_in_rate=50, fade_out_rate=50,
        ).copy()
        off = renderer.render(
            1.75, on_time=1.0, off_time=1.0, fade_in_rate=50, fade_out_rate=50,
        ).copy()

        self.assertEqual(fade_in[0], (0, 64, 16))
        self.assertEqual(fully_lit[0], (0, 128, 32))
        self.assertEqual(fade_out[0], (0, 64, 16))
        self.assertEqual(off[0], (0, 0, 0))

        short_on_time = renderer.render(
            0.75, on_time=0.5, off_time=1.0, fade_in_rate=0, fade_out_rate=0,
        ).copy()
        self.assertEqual(short_on_time[0], (0, 0, 0))

    def test_switching_speed_and_direction_change_moving_animation(self):
        regions = {
            "outer": {"start": 0, "count": 6, "animation": "chase"},
            "inner": {"start": 6, "count": 1, "animation": "static"},
        }
        renderer = ChristmasWreathRenderer(7, regions)
        renderer.set_preset("christmas_wreath_candy_cane")

        forward = renderer.render(0.25, switching_speed=0.5, direction=1).copy()
        reverse = renderer.render(0.25, switching_speed=0.5, direction=-1).copy()
        faster = renderer.render(0.25, switching_speed=0.2, direction=1).copy()

        self.assertNotEqual(forward[0], reverse[0])
        self.assertNotEqual(forward[:6], faster[:6])

    def test_encoder_ch2_push_toggles_only_on_press_edges(self):
        demo_path = Path(__file__).resolve().parents[1] / "files/neopixel-demo"
        sys.path.insert(0, str(demo_path))

        class FakeEncoder:
            def __init__(self):
                self.inputs = []

            def read_inputs(self):
                return self.inputs.pop(0)

            def close(self):
                pass

        class FakeLed:
            direction = 1

            def set_direction(self, direction):
                self.direction = direction

        fake_encoder = FakeEncoder()
        encoder8 = types.ModuleType("encoder8")
        encoder8.Encoder8 = lambda: fake_encoder
        states = (False, True, True, False, True)
        fake_encoder.inputs = [
            (
                (1,) + (0,) * 7,
                (False, False, False, False, False, False, False, False),
                False,
            ),
        ]
        fake_encoder.inputs.extend(
            (
                (0,) * 8,
                (False, state, False, False, False, False, False, False),
                False,
            )
            for state in states
        )
        toggles = []
        activities = []

        try:
            with patch.dict(sys.modules, {"encoder8": encoder8}):
                encoder_module = importlib.import_module("neopixel_encoder8")
                encoder = encoder_module.NeoPixelEncoder(
                    FakeLed(),
                    on_animation_toggle=lambda: toggles.append(True),
                    on_activity=lambda: activities.append(True),
                )
                for _ in fake_encoder.inputs.copy():
                    encoder._next_encoder_poll = 0
                    encoder.read_encoder_inputs()
        finally:
            sys.path.pop(0)
            sys.modules.pop("neopixel_encoder8", None)

        self.assertEqual(len(toggles), 2)
        self.assertEqual(len(activities), 3)

    def test_settings_validate_old_files_and_wreath_geometry(self):
        demo_path = Path(__file__).resolve().parents[1] / "files/neopixel-demo"
        sys.path.insert(0, str(demo_path))
        try:
            with patch.object(Path, "mkdir"):
                config = importlib.import_module("config")
            loaded = config._validate_settings({
                "PATTERN": "gradation",
                "LED_ON_NUM": config.LED_NUM,
            })
            self.assertEqual(loaded["WREATH_REGIONS"], DEFAULT_REGIONS)
            with TemporaryDirectory() as directory:
                config.SETTINGS_PATH = Path(directory) / "settings.json"
                config.save_settings(loaded)
                self.assertEqual(
                    config.load_settings()["WREATH_REGIONS"],
                    DEFAULT_REGIONS,
                )
            with self.assertRaisesRegex(ValueError, "Invalid WREATH_REGIONS"):
                config._validate_settings({
                    "LED_ON_NUM": config.LED_NUM,
                    "WREATH_REGIONS": {
                        "outer": {"start": 0, "count": 80},
                        "inner": {"start": 40, "count": 10},
                    },
                })
        finally:
            sys.path.pop(0)
            sys.modules.pop("config", None)


class LedStripIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pixels = []
        board = types.ModuleType("board")
        board.SPI = object
        neopixel_spi = types.ModuleType("neopixel_spi")
        neopixel_spi.GRB = "GRB"

        class FakePixels:
            def __init__(self, n, **kwargs):
                self.colors = [(0, 0, 0)] * n
                self.show_count = 0
                LedStripIntegrationTests.pixels.append(self)

            def fill(self, color):
                if color == 0:
                    color = (0, 0, 0)
                self.colors[:] = [color] * len(self.colors)

            def __setitem__(self, index, color):
                self.colors[index] = color

            def __getitem__(self, index):
                return self.colors[index]

            def show(self):
                self.show_count += 1

        neopixel_spi.NeoPixel_SPI = FakePixels
        with patch.dict(sys.modules, {"board": board, "neopixel_spi": neopixel_spi}):
            cls.led_strip = importlib.import_module("led_strip")
        sys.modules["led_strip"] = cls.led_strip

    def test_wreath_and_linear_patterns_share_output_and_switch_cleanly(self):
        led = self.led_strip.LedStrip(
            164, 10, 0, 100, 1.0, 1.0, 0, 0, 0.5, 1,
        )
        led.set_wreath_preset("christmas_wreath_classic", DEFAULT_REGIONS)
        led.on_time_interval(0.5)
        self.assertEqual(len(led.pixels.colors), 164)
        self.assertTrue(all(color == (0, 0, 0) for color in led.pixels.colors[79:]))

        led.set_pattern(led.generator, led.pattern_type, led.gradient_enabled)
        self.assertIsNone(led.wreath_renderer)
        led.on_time_interval(0.5)
        self.assertTrue(any(color != (0, 0, 0) for color in led.pixels.colors))

    def test_wreath_updates_receive_all_animation_parameters(self):
        led = self.led_strip.LedStrip(
            164, 10, 0, 100, 1.0, 2.0, 30, 40, 0.25, -1,
        )
        led.set_direction(-1)
        led.set_wreath_preset("christmas_wreath_classic", DEFAULT_REGIONS)

        with patch.object(
            led.wreath_renderer,
            "render",
            wraps=led.wreath_renderer.render,
        ) as render:
            led.on_time_interval(0.75)

        render.assert_called_with(
            0.75,
            100,
            on_time=1.0,
            off_time=2.0,
            fade_in_rate=30,
            fade_out_rate=40,
            switching_speed=0.25,
            direction=-1,
        )

    def test_existing_mode_keys_select_and_leave_wreath_presets(self):
        led = self.led_strip.LedStrip(
            164, 10, 0, 100, 1.0, 1.0, 0, 0, 0.5, 1,
        )
        keybind_module = importlib.import_module("config_keybind")
        keyconfig = keybind_module.ConfigKeyBind(
            led,
            "christmas_wreath_classic",
            DEFAULT_REGIONS,
        )

        self.assertEqual(keyconfig.mode, "christmas_wreath")
        keyconfig.cycle_pattern(1)
        self.assertEqual(keyconfig.pattern, "christmas_wreath_snow_crystal")
        keyconfig.cycle_mode(1)
        self.assertEqual(keyconfig.mode, "gradation")
        self.assertIsNone(led.wreath_renderer)

    def test_stopped_timekeeper_does_not_update_led_callback(self):
        from time_keeper import TimeKeeper

        updates = []
        timer = TimeKeeper(0.01, updates.append)
        timer.start()
        timer.tick()
        timer.stop()
        update_count = len(updates)
        time.sleep(0.02)
        timer.tick()

        self.assertEqual(len(updates), update_count)


if __name__ == "__main__":
    unittest.main()
