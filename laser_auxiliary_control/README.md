# Laser Auxiliary Control

This package controls the laser module's height servo, push servo, and
extraction fan through an ESP32 connected over USB serial.

The protocol is line based. Commands and successful responses are:

```text
PING          -> OK PONG
HEIGHT 230    -> OK HEIGHT 230
PUSH 0        -> OK PUSH 0
FAN 1         -> OK FAN 1
STATUS        -> OK STATUS HEIGHT=230 PUSH=0 FAN=0
```

The controller validates all values, serialises access from multiple threads,
waits for an acknowledgement, and raises a typed exception for connection,
timeout, or protocol errors.

