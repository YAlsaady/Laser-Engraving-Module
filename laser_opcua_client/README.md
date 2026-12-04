# Laser OPC UA Client

This package provides an asynchronous client for service and order-execution
integration and a synchronous client for desktop applications. Both resolve
the namespace URI and use the same PascalCase NodeIds as the Laser AAS
operational interface. The synchronous client is used by `laser_gui/` in a
dedicated background worker.

The example connects, reads the status, and exits without causing hardware
motion:

```bash
python example.py
```

