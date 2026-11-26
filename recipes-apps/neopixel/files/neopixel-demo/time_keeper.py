"""Elapsed-time tracker advanced by the Textual application timer."""

import math
import time

class TimeKeeper:
    """
    Track elapsed time and invoke a callback when the UI timer advances.
    """
    def __init__(self, interval, on_time_interval) -> None:
        """
        Initialize the timekeeper.
        Args:
            interval (float): time interval in seconds
            on_time_interval (Callable[]): callback function to invoke when the timer
        """
        if not isinstance(interval, float) or isinstance(interval, bool):
            raise ValueError("interval must be a finite positive number")
        if not math.isfinite(interval) or interval <= 0:
            raise ValueError("interval must be a finite positive number")
        if not callable(on_time_interval):
            raise TypeError("on_time_interval must be callable")

        self.elapsed_time = 0.0
        self.interval = interval
        self.on_time_interval = on_time_interval
        self.running = False
        self._started_at: float | None = None

    def start(self) -> None:
        """Start tracking elapsed time without resetting the accumulated value."""
        if self.running:
            return
        self._started_at = time.monotonic()
        self.running = True

    def stop(self) -> None:
        """Stop tracking while preserving the accumulated elapsed time."""
        if not self.running or self._started_at is None:
            return
        now = time.monotonic()
        self.elapsed_time += now - self._started_at
        self._started_at = None
        self.running = False

    def tick(self) -> None:
        """Advance the LED animation using the current monotonic elapsed time."""
        if not self.running or self._started_at is None:
            return
        now = time.monotonic()
        self.elapsed_time += now - self._started_at
        self._started_at = now
        self.on_time_interval(self.elapsed_time)
