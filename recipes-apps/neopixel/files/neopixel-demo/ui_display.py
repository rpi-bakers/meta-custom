#!/usr/bin/env python3
"""Textual terminal UI for the NeoPixel demo."""

from __future__ import annotations

import errno
import logging
import math
import queue
import subprocess
import threading
import time
from typing import TYPE_CHECKING, Callable

from textual import events
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Static
from textual.worker import Worker, WorkerCancelled, get_current_worker
from rich.text import Text

from config_keybind import QuitRequested
from led_pattern_christmas_wreath import PRESETS
from neopixel_encoder8 import NeoPixelEncoder, RECOVERABLE_I2C_ERRNOS


#
#TextUserInterface for the NeoPixel demo application.
#width:100 and height:30 are recommended for the DSI monitor.
#
#|==============================++===================================+===========+=================|
#| Runtime status               || value                             | key board | controler       |
#|------------------------------++-----------------------------------+-----------+-----------------|
#| Position                     || 123 / 200                         | o/l       | [ch.3]          |
#| Time [second]                || 123.4                             |           |                 |
#|=================================================================================================|
#| LED device control           || value                             | key board | controler       |
#|==============================++===================================+===========+=================|
#| Number available / total     || 160 / 200                         | w,s / [,] | [ch.2] / [ch.1] |
#| Brightness [%]               || 010 / 100                         | e,d       | [ch.4]          |
#|==============================++===================================+===========+=================|
#| Lighting & fade time control || value                             | key board | controler       |
#|------------------------------++-----------------------------------+-----------+-----------------|
#| On  duration [second]        || 1.5                               | r,f       | [ch.1]          |
#| Off duration [second]        || 1.5                               | t,g       | [ch.2]          |
#| Fade-in  rate during on  [%] || 010 / 100                         | y,h       | [ch.3]          |
#| Fade-out rate during off [%] || 010 / 100                         | u,j       | [ch.4]          |
#|------------------------------++-----------------------------------+-----------+-----------------|
#|==============================++===================================+===========+=================|
#| LED color control            || value                             | key board | controler       |
#|------------------------------++-----------------------------------+-----------+-----------------|
#| Switching speed [sec]        || 0.11                              | i,k       | [ch.5]          |
#| Cycle number of patterns     || 3                                 | p,;       | [ch.6]          |
#| Mode                         || [1/4] halloween                   | 1,2       | [ch.7]          |
#| Pattern                      || [4/4] halloween_black_cat         | 3,4       | [ch.8]          |
#| Smooth gradations [On/Off]   || On                                | z         | [ch.8]-Push     |
#| Direction [Forward/Reverse]  || Reverse                           | x         | SW 1/0          |
#|------------------------------++-----------------------------------+-----------+-----------------|
#

if TYPE_CHECKING:
    from config_keybind import ConfigKeyBind
    from led_strip import LedStrip
    from time_keeper import TimeKeeper

logger = logging.getLogger(__name__)

ControlAction = tuple[Callable[[], None], tuple[str, ...]]
ControlBatch = tuple[tuple[ControlAction, ...], str]

KEY_HIGHLIGHT_TARGETS = {
    "o": ("position",),
    "l": ("position",),
    "w": ("led_count",),
    "s": ("led_count",),
    "[": ("led_count",),
    "]": ("led_count",),
    "e": ("brightness",),
    "d": ("brightness",),
    "r": ("on_time",),
    "f": ("on_time",),
    "t": ("off_time",),
    "g": ("off_time",),
    "y": ("fade_in",),
    "h": ("fade_in",),
    "u": ("fade_out",),
    "j": ("fade_out",),
    "i": ("speed",),
    "k": ("speed",),
    "p": ("frequency",),
    ";": ("frequency",),
    "1": ("mode", "pattern"),
    "2": ("mode", "pattern"),
    "3": ("pattern",),
    "4": ("pattern",),
    "z": ("gradient",),
    "x": ("direction",),
    " ": ("animation",),
}


class NeoPixelDashboard(App[None]):
    """Display LED state and route keyboard and encoder input."""

    TITLE = "NeoPixel LED Lighting Control"
    BINDINGS = [("ctrl+q", "quit", "Quit")]
    CSS = """
    Screen {
        background: $surface;
    }

    #app-title {
        height: 1;
        text-style: bold;
        color: $text;
        background: $primary;
        padding: 0 1;
    }

    #dashboard {
        height: 1fr;
        overflow-y: auto;
        padding: 0 1;
    }

    #column-header {
        height: 1;
        text-style: bold;
        color: $text;
        background: $panel;
        margin-bottom: 1;
    }

    .section {
        width: 100%;
        height: auto;
    }

    .section-title {
        height: 1;
        margin-top: 1;
        text-style: bold;
        color: $accent;
        background: $panel;
        padding: 0 1;
    }

    .row {
        width: 100%;
        height: 1;
    }

    .row.highlighted {
        background: #00ffff;
    }

    .row.highlighted Static {
        background: #00ffff;
        color: #000000;
    }

    .label {
        width: 31;
        padding-left: 1;
    }

    .divider {
        width: 2;
        color: $primary;
        text-align: center;
    }

    .value {
        width: 1fr;
        color: $success;
        overflow: hidden;
    }

    .keyboard {
        width: 13;
        color: $warning;
        text-align: center;
        overflow: hidden;
    }

    .controller {
        width: 18;
        color: $secondary;
        text-align: center;
        overflow: hidden;
    }

    #status-line {
        height: 1;
        color: $text-muted;
        background: $panel;
        padding: 0 1;
    }

    #footer-line {
        height: 1;
        color: $text-muted;
        padding: 0 1;
    }
    """

    def __init__(
        self,
        led: LedStrip,
        keyconfig: ConfigKeyBind,
        timekeeper: TimeKeeper,
        idle_timeout: float = 30 * 60,
    ) -> None:
        super().__init__()
        if (
            not isinstance(idle_timeout, (int, float))
            or isinstance(idle_timeout, bool)
            or not math.isfinite(idle_timeout)
            or idle_timeout < 0
        ):
            raise ValueError("idle_timeout must be finite and non-negative")
        self.led = led
        self.keyconfig = keyconfig
        self.timekeeper = timekeeper
        self._idle_timeout = idle_timeout
        self._last_user_activity = 0.0
        self.encoder: NeoPixelEncoder | None = None
        self._encoder_worker: Worker[None] | None = None
        self._animation_worker: Worker[None] | None = None
        self._animation_stop = threading.Event()
        self._animation_wake = threading.Event()
        self._animation_paused = False
        self._control_queue: queue.Queue[ControlBatch] = queue.Queue()
        self._displayed_values: dict[str, str] = {}
        self._displayed_wreath_preview: tuple[str, ...] | None = None
        self._highlighted_until: dict[str, float] = {}
        self._controller_page: str | None = None
        self._encoder_status = "Starting"
        self._status_message = "Keyboard ready"

    def compose(self) -> ComposeResult:
        yield Static(Text(self.TITLE), id="app-title")
        with VerticalScroll(id="dashboard"):
            yield Horizontal(
                Static("Parameter", classes="label"),
                Static("Value", classes="value"),
                Static("Keyboard", classes="keyboard"),
                Static("Controller", classes="controller"),
                id="column-header",
            )
            yield self._section(
                "Runtime status",
                (
                    ("Position", "position", "o / l"),
                    ("Time [second]", "elapsed", "--"),
                    ("Animation", "animation", "Space"),
                ),
            )
            yield self._section(
                "LED device control",
                (
                    ("Number available / total", "led_count", "w,s / [,]"),
                    ("Brightness [%]", "brightness", "e / d"),
                ),
            )
            yield self._section(
                "Lighting & fade time control",
                (
                    ("On duration [second]", "on_time", "r / f"),
                    ("Off duration [second]", "off_time", "t / g"),
                    ("Fade-in rate during on [%]", "fade_in", "y / h"),
                    ("Fade-out rate during off [%]", "fade_out", "u / j"),
                ),
            )
            yield self._section(
                "LED color control",
                (
                    ("Switching speed [second]", "speed", "i / k"),
                    ("Cycle number of patterns", "frequency", "p / ;"),
                    ("Mode", "mode", "1 / 2"),
                    ("Pattern", "pattern", "3 / 4"),
                    ("Wreath colors", "wreath_colors", ""),
                    ("Smooth gradations [On/Off]", "gradient", "z"),
                    ("Direction [Forward/Reverse]", "direction", "x"),
                ),
            )
            yield Static(Text(""), id="status-line", markup=False)
            yield Static(
                Text("q / Ctrl+Q: quit"),
                id="footer-line",
                markup=False,
            )

    def on_mount(self) -> None:
        self._last_user_activity = time.monotonic()
        self.timekeeper.start()
        self._animation_worker = self.run_worker(
            self._run_animation,
            name="led-animation",
            group="led-animation",
            thread=True,
        )
        self.set_interval(0.1, self.refresh_dashboard)
        if self._idle_timeout > 0:
            self.set_interval(1.0, self._check_idle_timeout)

        try:
            self.encoder = NeoPixelEncoder(
                self.led,
                self._toggle_gradient_from_worker,
                self._set_direction_from_worker,
                self._toggle_animation_from_worker,
                self._record_user_activity_from_worker,
            )
        except OSError as error:
            self._encoder_status = "Unavailable"
            self._status_message = "Encoder unavailable; keyboard controls active"
            logger.warning(
                "Unit 8Encoder unavailable; keyboard controls remain active: %s",
                error,
            )
        else:
            self._encoder_status = "Ready"
            self._encoder_worker = self.run_worker(
                self._poll_encoder,
                name="encoder",
                group="encoder",
                thread=True,
            )

        self.refresh_dashboard()

    async def on_unmount(self) -> None:
        self._animation_stop.set()
        self._animation_wake.set()
        workers = (self._encoder_worker, self._animation_worker)
        for worker in workers:
            if worker is not None and not worker.is_finished:
                worker.cancel()
        for worker in workers:
            if worker is not None and not worker.is_finished:
                try:
                    await worker.wait()
                except WorkerCancelled:
                    pass
        self.timekeeper.stop()

    def _run_animation(self) -> None:
        worker = get_current_worker()
        next_tick = time.monotonic() + self.timekeeper.interval
        while not worker.is_cancelled and not self._animation_stop.is_set():
            timeout = max(0.0, next_tick - time.monotonic())
            self._animation_wake.wait(timeout)
            self._animation_wake.clear()
            if worker.is_cancelled or self._animation_stop.is_set():
                return

            applied = False
            status_message = ""
            highlighted_values: list[str] = []
            while True:
                try:
                    actions, status_message = self._control_queue.get_nowait()
                except queue.Empty:
                    break
                for action, targets in actions:
                    previous_values = tuple(
                        self._parameter_value(target) for target in targets
                    )
                    try:
                        action()
                    except QuitRequested:
                        self.call_from_thread(self.exit)
                        return
                    for target, previous_value in zip(targets, previous_values):
                        if previous_value != self._parameter_value(target):
                            if target not in highlighted_values:
                                highlighted_values.append(target)
                applied = True

            if applied:
                self.call_from_thread(
                    self._handle_controls_applied,
                    status_message,
                    tuple(highlighted_values),
                )

            now = time.monotonic()
            if now >= next_tick:
                if not self._animation_paused:
                    self.timekeeper.tick()
                next_tick = now + self.timekeeper.interval

    def on_key(self, event: events.Key) -> None:
        self._record_user_activity()
        key = event.character.lower() if event.character else event.key.lower()
        key = {
            "semicolon": ";",
            "left_square_bracket": "[",
            "right_square_bracket": "]",
            "left_bracket": "[",
            "right_bracket": "]",
        }.get(key, key)
        if key in (" ", "space"):
            event.stop()
            self._queue_controls(
                ((self._toggle_animation, ("animation",)),),
                "Keyboard: Space",
            )
            return
        if key not in self.keyconfig.functions:
            return

        event.stop()
        self._dispatch_key(key, "Keyboard")

    def refresh_dashboard(self) -> None:
        """Refresh all displayed values from the current controller state."""
        self._expire_highlights()
        self._update("position", f"{self.led.start_position} / {self.led.led_count}")
        self._update("elapsed", f"{self.timekeeper.elapsed_time:.1f}")
        self._update("animation", "Paused" if self._animation_paused else "Running")
        self._update(
            "led_count",
            f"{self.led.led_on_num:03d} / {self.led.led_count:03d}",
        )
        self._update("brightness", f"{self.led.max_brightness:03d} / 100")
        self._update("on_time", f"{self.led.on_time:.1f}")
        self._update("off_time", f"{self.led.off_time:.1f}")
        self._update("fade_in", f"{self.led.fade_in_rate:03d} / 100")
        self._update("fade_out", f"{self.led.fade_out_rate:03d} / 100")
        self._update("speed", f"{self.led.interval_sec:.2f}")
        self._update("frequency", str(self.led.pattern_freq))

        mode_position, mode_count = self.keyconfig.mode_position
        self._update(
            "mode",
            f"[{mode_position}/{mode_count}] {self.keyconfig.mode}",
        )
        pattern_position, pattern_count = self.keyconfig.pattern_position
        preset = PRESETS.get(self.keyconfig.pattern)
        pattern_label = self.keyconfig.pattern if preset is None else preset.label
        self._update(
            "pattern",
            f"[{pattern_position}/{pattern_count}] {pattern_label}",
        )
        self._refresh_wreath_preview()
        self._update(
            "gradient",
            "On" if self.keyconfig.gradient_enabled else "Off",
        )
        self._update(
            "direction",
            "Reverse" if self.led.direction == -1 else "Forward",
        )
        self._refresh_controller_bindings()

        page = self.encoder.page_name if self.encoder is not None else "Unavailable"
        self._update_widget(
            "status-line",
            f"Encoder: {self._encoder_status} | Page: {page} | {self._status_message}",
        )

    def _section(
        self,
        title: str,
        rows: tuple[tuple[str, str, str], ...],
    ) -> Vertical:
        return Vertical(
            Static(title, classes="section-title"),
            *(self._row(label, value_id, keyboard) for label, value_id, keyboard in rows),
            classes="section",
        )

    @staticmethod
    def _row(label: str, value_id: str, keyboard: str) -> Horizontal:
        return Horizontal(
            Static(Text(label), classes="label", markup=False),
            Static(Text("--"), id=f"value-{value_id}", classes="value", markup=False),
            Static(
                Text(keyboard),
                id=f"keyboard-{value_id}",
                classes="keyboard",
                markup=False,
            ),
            Static(
                Text("--"),
                id=f"control-{value_id}",
                classes="controller",
                markup=False,
            ),
            classes="row",
            id=f"row-{value_id}",
        )

    def _update(self, value_id: str, value: str) -> None:
        self._update_widget(f"value-{value_id}", value)

    def _update_widget(self, widget_id: str, value: str) -> None:
        if self._displayed_values.get(widget_id) == value:
            return
        self.query_one(f"#{widget_id}", Static).update(Text(value))
        self._displayed_values[widget_id] = value

    def _refresh_controller_bindings(self) -> None:
        page = self.encoder.page_name if self.encoder is not None else "LED_DEVICE"
        if page == self._controller_page:
            return
        self._controller_page = page
        bindings = {
            value_id: "--"
            for value_id in (
                "position",
                "led_count",
                "brightness",
                "on_time",
                "off_time",
                "fade_in",
                "fade_out",
                "animation",
            )
        }
        device_bindings = {
            "position": "[ch.3]",
            "led_count": "[ch.2] / [ch.1]",
            "brightness": "[ch.4]",
        }
        timing_bindings = {
            "on_time": "[ch.1]",
            "off_time": "[ch.2]",
            "fade_in": "[ch.3]",
            "fade_out": "[ch.4]",
        }
        common_bindings = {
            "speed": "[ch.5]",
            "frequency": "[ch.6]",
            "mode": "[ch.7]",
            "pattern": "[ch.8]",
            "gradient": "[ch.8]-Push",
            "direction": "SW 1/0",
            "animation": "Ch2.Push",
        }
        bindings.update(common_bindings)
        bindings.update(device_bindings if page == "LED_DEVICE" else timing_bindings)
        for value_id, controller in bindings.items():
            self._update_widget(f"control-{value_id}", controller)

    def _refresh_wreath_preview(self) -> None:
        preset = PRESETS.get(self.keyconfig.pattern)
        if preset is None:
            preview = ()
            text = Text("Not a wreath preset", style="dim")
        else:
            colors = (
                "#" + "".join(f"{channel:02X}" for channel in preset.outer_color),
                "#" + "".join(f"{channel:02X}" for channel in preset.inner_color),
            )
            accents = tuple(
                "#" + "".join(f"{channel:02X}" for channel in color)
                for color in preset.accent_colors or (preset.accent_color,)
            )
            preview = (*colors, *accents)
            parts = [
                ("Outer ", "bold"),
                (colors[0], f"bold {colors[0]}"),
                ("  Inner ", "bold"),
                (colors[1], f"bold {colors[1]}"),
                ("  Accent ", "bold"),
            ]
            for index, color in enumerate(accents):
                if index:
                    parts.append((", ", "bold"))
                parts.append((color, f"bold {color}"))
            text = Text.assemble(*parts)

        if self._displayed_wreath_preview == preview:
            return
        self.query_one("#value-wreath_colors", Static).update(text)
        self._displayed_wreath_preview = preview

    def _toggle_animation(self) -> None:
        if self._animation_paused:
            self.timekeeper.start()
            self._animation_paused = False
            return
        self.timekeeper.stop()
        self._animation_paused = True

    def _dispatch_key(self, key: str, source: str) -> None:
        self._dispatch_keys((key,), source)

    def _dispatch_keys(self, keys: tuple[str, ...], source: str) -> None:
        actions: list[ControlAction] = []
        for key in keys:
            function = self.keyconfig.functions.get(key)
            if function is not None:
                actions.append((function, KEY_HIGHLIGHT_TARGETS.get(key, ())))
        if not actions:
            return
        self._queue_controls(tuple(actions), f"{source}: {keys[-1]}")

    def _queue_controls(
        self,
        actions: tuple[ControlAction, ...],
        status_message: str,
    ) -> None:
        self._control_queue.put((actions, status_message))
        self._animation_wake.set()

    def _handle_encoder_input(
        self,
        keys: tuple[str, ...],
        page_changed: bool,
        recovered: bool,
    ) -> None:
        if recovered:
            self._encoder_status = "Ready"
            self._status_message = "Encoder recovered"
        if keys:
            self._dispatch_keys(keys, "Encoder")
            return
        if page_changed:
            page = self.encoder.page_name if self.encoder is not None else "Unavailable"
            self._status_message = f"Encoder page: {page}"
        if page_changed or recovered:
            self.refresh_dashboard()

    def _toggle_gradient_from_worker(self) -> None:
        self._queue_controls(
            ((self.keyconfig.toggle_gradient, ("gradient",)),),
            "Encoder button",
        )

    def _toggle_animation_from_worker(self) -> None:
        self._queue_controls(
            ((self._toggle_animation, ("animation",)),),
            "Encoder animation button",
        )

    def _record_user_activity_from_worker(self) -> None:
        self.call_from_thread(self._record_user_activity)

    def _record_user_activity(self) -> None:
        self._last_user_activity = time.monotonic()

    def _check_idle_timeout(self) -> None:
        if self._idle_timeout == 0:
            return
        if time.monotonic() - self._last_user_activity < self._idle_timeout:
            return

        try:
            with self.suspend():
                subprocess.run(["sl"], check=True)
        except OSError:
            logger.exception("Could not run sl after the display idle timeout")
        except subprocess.CalledProcessError:
            logger.exception("sl exited unsuccessfully after the display idle timeout")
        finally:
            self._record_user_activity()

    def _set_direction_from_worker(self, direction: int) -> None:
        self._queue_controls(
            ((lambda: self.led.set_direction(direction), ("direction",)),),
            "Encoder switch",
        )

    def _handle_controls_applied(
        self,
        status_message: str,
        highlighted_values: tuple[str, ...],
    ) -> None:
        if status_message == "Encoder button":
            state = "On" if self.keyconfig.gradient_enabled else "Off"
            self._status_message = f"Encoder button: gradations {state}"
        elif status_message == "Encoder animation button":
            state = "Paused" if self._animation_paused else "Running"
            self._status_message = f"Ch2.Push: animation {state}"
        elif status_message == "Encoder switch":
            state = "Reverse" if self.led.direction == -1 else "Forward"
            self._status_message = f"Encoder switch: {state}"
        else:
            self._status_message = status_message
        self.refresh_dashboard()
        for value_id in highlighted_values:
            self._highlight_parameter(value_id)

    def _parameter_value(self, value_id: str) -> object:
        if value_id == "position":
            return self.led.start_position
        if value_id == "led_count":
            return self.led.led_on_num, self.led.led_count
        if value_id == "brightness":
            return self.led.max_brightness
        if value_id == "on_time":
            return self.led.on_time
        if value_id == "off_time":
            return self.led.off_time
        if value_id == "fade_in":
            return self.led.fade_in_rate
        if value_id == "fade_out":
            return self.led.fade_out_rate
        if value_id == "speed":
            return self.led.interval_sec
        if value_id == "frequency":
            return self.led.pattern_freq
        if value_id == "mode":
            return self.keyconfig.mode
        if value_id == "pattern":
            return self.keyconfig.pattern
        if value_id == "gradient":
            return self.keyconfig.gradient_enabled
        if value_id == "direction":
            return self.led.direction
        if value_id == "animation":
            return self._animation_paused
        raise KeyError(f"Unknown parameter highlight target: {value_id}")

    def _highlight_parameter(self, value_id: str) -> None:
        self.query_one(f"#row-{value_id}", Horizontal).add_class("highlighted")
        self._highlighted_until[value_id] = time.monotonic() + 1.0

    def _expire_highlights(self) -> None:
        now = time.monotonic()
        expired = tuple(
            value_id
            for value_id, expires_at in self._highlighted_until.items()
            if now >= expires_at
        )
        for value_id in expired:
            self.query_one(f"#row-{value_id}", Horizontal).remove_class("highlighted")
            del self._highlighted_until[value_id]

    def _handle_encoder_error(self, error: OSError) -> None:
        if error.errno in RECOVERABLE_I2C_ERRNOS:
            reason = (
                "transfer timed out"
                if error.errno == errno.ETIMEDOUT
                else "remote I/O error"
            )
            logger.debug(
                "Unit 8Encoder I2C %s; reopen attempted; will retry: %s",
                reason,
                error,
            )
            self._encoder_status = "Retrying"
            self._status_message = "Encoder I2C error; keyboard controls active"
            self.refresh_dashboard()
            return

        logger.warning(
            "Unit 8Encoder read failed; keyboard controls remain active: %s",
            error,
        )
        if self.encoder is not None:
            try:
                self.encoder.close()
            except OSError as close_error:
                logger.error("Could not close Unit 8Encoder device: %s", close_error)
        self.encoder = None
        self._encoder_status = "Unavailable"
        self._status_message = "Encoder read failed; keyboard controls active"
        self.refresh_dashboard()

    def _poll_encoder(self) -> None:
        worker = get_current_worker()
        while not worker.is_cancelled:
            encoder = self.encoder
            if encoder is None:
                return

            previous_page = encoder.page_name
            try:
                key = encoder.read_encoder_inputs()
            except OSError as error:
                self.call_from_thread(self._handle_encoder_error, error)
                if error.errno not in RECOVERABLE_I2C_ERRNOS:
                    return
            else:
                keys = (() if key is None else (key,)) + encoder.drain_pending_keys()
                page_changed = encoder.page_name != previous_page
                recovered = (
                    self._encoder_status != "Ready"
                    and encoder.last_poll_succeeded
                )
                if keys or page_changed or recovered:
                    self.call_from_thread(
                        self._handle_encoder_input,
                        keys,
                        page_changed,
                        recovered,
                    )

            time.sleep(0.01)
