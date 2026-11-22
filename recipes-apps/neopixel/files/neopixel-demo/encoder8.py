"""
I2C interface for the M5Stack Unit 8Encoder.
"""

import fcntl
import os


I2C_ADDRESS = 0x41
I2C_SLAVE = 0x0703
ENCODER_INCREMENT_REGISTER = 0x20
BUTTON_REGISTER = 0x50
SWITCH_REGISTER = 0x60


class Encoder8:
    """
    Read rotary increments and switch states from an M5Stack Unit 8Encoder.
    """

    def __init__(self, device_path="/dev/i2c-1"):
        self._device_path = device_path
        self._file_descriptor = None
        self.reopen()

    def reopen(self):
        """Reopen the I2C device and reselect the encoder address."""
        file_descriptor = os.open(
            self._device_path,
            os.O_RDWR | os.O_CLOEXEC,
        )
        try:
            fcntl.ioctl(file_descriptor, I2C_SLAVE, I2C_ADDRESS)
        except OSError:
            os.close(file_descriptor)
            raise

        previous_descriptor = self._file_descriptor
        self._file_descriptor = file_descriptor
        if previous_descriptor is not None:
            os.close(previous_descriptor)

    def read_inputs(self):
        """
        Return eight signed encoder increments, button states, and switch state.
        """
        increments = tuple(
            int.from_bytes(
                self._read_register(ENCODER_INCREMENT_REGISTER + index * 4, 4),
                "little",
                signed=True,
            )
            for index in range(8)
        )

        buttons = tuple(
            bool(self._read_register(BUTTON_REGISTER + index, 1)[0])
            for index in range(8)
        )
        switch = bool(self._read_register(SWITCH_REGISTER, 1)[0])

        return increments, buttons, switch

    def close(self):
        """
        Close the I2C device file.
        """
        if self._file_descriptor is not None:
            file_descriptor = self._file_descriptor
            self._file_descriptor = None
            os.close(file_descriptor)

    def _read_register(self, register, length):
        """Select a register, then read it in a separate STOP-delimited transfer."""
        if self._file_descriptor is None:
            raise OSError("Unit 8Encoder I2C device is closed")

        register_data = bytes((register,))
        try:
            written = os.write(self._file_descriptor, register_data)
        except OSError as error:
            raise OSError(
                error.errno,
                f"Failed to select Unit 8Encoder register 0x{register:02x}: "
                f"{error.strerror}",
            ) from error
        if written != len(register_data):
            raise OSError("Could not select Unit 8Encoder I2C register")

        try:
            data = os.read(self._file_descriptor, length)
        except OSError as error:
            raise OSError(
                error.errno,
                f"Failed to read {length} bytes from Unit 8Encoder register "
                f"0x{register:02x}: {error.strerror}",
            ) from error
        if len(data) != length:
            raise OSError(
                f"Short read from Unit 8Encoder register 0x{register:02x}: "
                f"expected {length} bytes, got {len(data)}"
            )
        return data
