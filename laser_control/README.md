# Laser Control

`laser_control` is the hardware-independent coordination layer of the laser
engraving module. It combines a GRBL serial connection, the ESP32 auxiliary
controller, G-code generation, preview generation, card handling, and a
thread-safe machine state.

Public operations return `True` when a command was accepted. Long-running
operations execute in one background worker. Failures are preserved in
`LaserSnapshot.has_error` and `LaserSnapshot.error_message` until `reset()` is
called. The OPC UA server publishes this state without duplicating control
logic.

The card movement coordinates and servo angles are machine-specific
parameters. Verify them after any mechanical change to the module.

