#!/usr/bin/env python3

"""
Translate Unit 8Encoder rotations into existing NeoPixel key bindings.
"""

from __future__ import annotations

import errno
import logging
import time
from collections import deque
from typing import TYPE_CHECKING, Callable

from encoder8 import Encoder8

if TYPE_CHECKING:
    from led_strip import LedStrip

ENCODER_POLL_INTERVAL = 0.05
ENCODER_TIMEOUT_RETRY_INTERVAL = 1.0
ENCODER_REMOTE_IO_RETRY_INTERVAL = 0.25
I2C_REMOTE_IO_ERRNO = getattr(errno, "EREMOTEIO", 121)
RECOVERABLE_I2C_ERRNOS = (errno.ETIMEDOUT, I2C_REMOTE_IO_ERRNO)

LED_DEVICE_SETTINGS = (
    # R / L rotate
    "[", "]",  # ch.1
    "w", "s",  # ch.2
    "o", "l",  # ch.3
    "e", "d",  # ch.4
    "i", "k",  # ch.5
    "p", ";",  # ch.6
    "1", "2",  # ch.7: cycle modes
    "3", "4",  # ch.8: cycle patterns in the current mode
)

TIMING_FADE_SETTINGS = (
    # R / L rotate
    "r", "f",  # ch.1
    "t", "g",  # ch.2
    "y", "h",  # ch.3
    "u", "j",  # ch.4
    "i", "k",  # ch.5
    "p", ";",  # ch.6
    "1", "2",  # ch.7: cycle modes
    "3", "4",  # ch.8: cycle patterns in the current mode
)

ENCODER_PAGES = (
    ("LED_DEVICE", LED_DEVICE_SETTINGS),
    ("TIMING_FADE", TIMING_FADE_SETTINGS),
)

logger = logging.getLogger(__name__)


class NeoPixelEncoder:
    """
    Convert rotary movements to keyboard-equivalent input characters.
    """

    def __init__(
        self,
        led: LedStrip,
        on_gradient_toggle: Callable[[], None] | None = None,
        on_direction_change: Callable[[int], None] | None = None,
        on_animation_toggle: Callable[[], None] | None = None,
        on_activity: Callable[[], None] | None = None,
    ):
        self._led = led
        self._encoder = Encoder8()
        self._on_gradient_toggle = on_gradient_toggle
        self._on_direction_change = on_direction_change
        self._on_animation_toggle = on_animation_toggle
        self._on_activity = on_activity
        self._pending_keys = deque()
        self._increment_remainders = [0] * 8
        self._page_index = 0
        self._previous_buttons = None
        self._previous_button_1 = None
        self._previous_button_2 = None
        self._previous_button_8 = None
        self._previous_switch = None
        self._next_encoder_poll = 0.0
        self._last_poll_succeeded = False

    @property
    def page_name(self) -> str:
        """Return the active encoder page name."""
        return ENCODER_PAGES[self._page_index][0]

    @property
    def last_poll_succeeded(self) -> bool:
        """Return whether the most recent I2C poll completed successfully."""
        return self._last_poll_succeeded

    def drain_pending_keys(self) -> tuple[str, ...]:
        """Return and remove all queued keys in their original order."""
        keys = tuple(self._pending_keys)
        self._pending_keys.clear()
        return keys

    def read_encoder_inputs(self):
        """
        Return one mapped key for a rotation, or None when no input is ready.
        """

        if self._pending_keys:
            return self._pending_keys.popleft()

        current_time = time.monotonic()
        if current_time < self._next_encoder_poll:
            return None

        try:
            increments, buttons, switch = self._encoder.read_inputs()
        except OSError as error:
            self._last_poll_succeeded = False
            retry_interval = (
                ENCODER_TIMEOUT_RETRY_INTERVAL
                if error.errno == errno.ETIMEDOUT
                else ENCODER_REMOTE_IO_RETRY_INTERVAL
                if error.errno == I2C_REMOTE_IO_ERRNO
                else ENCODER_POLL_INTERVAL
            )
            self._next_encoder_poll = time.monotonic() + retry_interval
            if error.errno in RECOVERABLE_I2C_ERRNOS:
                try:
                    self._encoder.reopen()
                except OSError as reopen_error:
                    raise OSError(
                        error.errno,
                        f"{error.strerror}; could not reopen Unit 8Encoder I2C "
                        f"device: {reopen_error}",
                    ) from error
            raise

        self._last_poll_succeeded = True
        button_1_pressed = self._previous_button_1 is False and buttons[0]
        button_2_pressed = self._previous_button_2 is False and buttons[1]
        button_8_pressed = self._previous_button_8 is False and buttons[7]
        button_pressed = self._previous_buttons is not None and any(
            not previous and current
            for previous, current in zip(self._previous_buttons, buttons)
        )
        switch_changed = self._previous_switch is not None and switch != self._previous_switch
        switch_initialized = self._previous_switch is None
        input_activity = any(increments) or button_pressed or switch_changed
        self._previous_buttons = tuple(buttons)
        self._previous_button_1 = buttons[0]
        self._previous_button_2 = buttons[1]
        self._previous_button_8 = buttons[7]
        self._previous_switch = switch
        self._next_encoder_poll = time.monotonic() + ENCODER_POLL_INTERVAL

        if input_activity and self._on_activity is not None:
            self._on_activity()

        if button_1_pressed:
            self._page_index = (self._page_index + 1) % len(ENCODER_PAGES)
            logger.debug("Encoder page changed to %s", self.page_name)

        if button_8_pressed and self._on_gradient_toggle is not None:
            self._on_gradient_toggle()

        if button_2_pressed and self._on_animation_toggle is not None:
            self._on_animation_toggle()

        if switch_initialized or switch_changed:
            direction = -1 if switch else 1
            if self._led.direction != direction:
                if self._on_direction_change is None:
                    self._led.set_direction(direction)
                else:
                    self._on_direction_change(direction)
                logger.debug(
                    "Encoder direction changed to %s",
                    "reverse" if switch else "forward",
                )

        current_keymap = ENCODER_PAGES[self._page_index][1]
        for channel, increment in enumerate(increments):
            accumulated_increment = self._increment_remainders[channel] + increment
            notch_count = abs(accumulated_increment) // 2
            if accumulated_increment < 0:
                notch_count = -notch_count
            self._increment_remainders[channel] = accumulated_increment - notch_count * 2

            if notch_count == 0:
                continue

            direction = 0 if notch_count > 0 else 1
            key_index = channel * 2 + direction
            key = current_keymap[key_index]

            if key != "_":
                self._pending_keys.extend(key for _ in range(abs(notch_count)))

        if self._pending_keys:
            return self._pending_keys.popleft()

        return None

    def close(self):
        """Close the encoder device."""
        self._encoder.close()
