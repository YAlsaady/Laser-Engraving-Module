"""Domain-specific errors raised by the laser control package."""


class LaserControlError(RuntimeError):
    """Base error for laser module failures."""


class LaserConnectionError(LaserControlError):
    """Raised when required hardware is not connected."""


class LaserCommandError(LaserControlError):
    """Raised when the motion controller rejects a command."""


class LaserTimeoutError(LaserControlError):
    """Raised when the motion controller does not respond in time."""


class LaserBusyError(LaserControlError):
    """Raised when another protected operation is already active."""


class LaserOperationCancelled(LaserControlError):
    """Raised internally after a requested operation stop."""


class GCodeError(LaserControlError):
    """Raised for invalid, unsafe, or unavailable G-code data."""

