# Laser OPC UA Server

This package exposes `LaserController` at
`opc.tcp://0.0.0.0:4840/laser/` by default. The server is intentionally kept
separate from hardware control, following the structure of the Delta Robot
Module.

The string NodeIds use the PascalCase names in the current Laser
`OperationalInterface` AAS model. Important examples are:

```text
ns=2;s=Status / IsConnected / IsMcuConnected / IsBusy / HasError / ErrorMessage
ns=2;s=Gcode / RunFile / GenerateGcode / RunGeneratedGcode
ns=2;s=Control / Reference / Reset / Connect / Stop / FanControl
ns=2;s=Move / PushCardIn / PushCardOut
```

The namespace index is normally `2`, but clients should resolve the namespace
URI `LaserEngravingModule` rather than assuming a fixed index.

Set `LASER_DUMMY=true` for a hardware-free server test. In normal mode, a
failed serial connection does not terminate the OPC UA server: `HasError` and
`ErrorMessage` report the failure and `Connect` can retry it.

