# Laser Engraving Module

Control software for the laser engraving module of the
**Digital Factory** at the University of Applied Sciences Emden/Leer, a
modular Industry 4.0 research and teaching demonstrator.

The module engraves personalised business cards. A GRBL-compatible laser
engraver does the engraving, and an ESP32 drives the card-handling servos and
the extraction fan. Both are exposed through one OPC UA server. Through
this server the module joins the factory's Asset Administration Shell (AAS)
integration and the Order Execution System (OES).

## Features

- **OPC UA server** with 16 Variables and 20 Methods that match the module's
  AAS `OperationalInterface` Submodel
- **Card handling:** push a card into the engraving position, engrave it, and
  push it out again
- **G-code generation** from stored card templates and a vector character set
  (name, title, division, job title, phone, fax, email)
- **G-code preview** rendered as an image before a job runs
- **Job statistics:** progress, finished-card count, job and machine durations
- **Error handling:** errors are latched in `HasError` / `ErrorMessage` until
  `Reset`. A lost serial connection does not stop the server
- **Dummy mode** for running the server and its clients without hardware
- **Operator GUI** (Tkinter) that controls the module only through OPC UA

## Architecture

```text
             OES / AAS–OPC UA bridge / laser_gui
                           │  OPC UA (opc.tcp://<host>:4840/laser/)
                           ▼
                 ┌──────────────────────┐
                 │  laser_opcua_server  │  address space, methods, state updater
                 └──────────┬───────────┘
                            ▼
                 ┌──────────────────────┐
                 │    laser_control     │  machine state, job worker, G-code,
                 │                      │  preview, card-handling sequences
                 └─────┬──────────┬─────┘
                       │          │
            USB serial │          │ USB serial
                       ▼          ▼
               GRBL laser    laser_auxiliary_control
               controller             │
                                      ▼
                         ESP32 firmware: height servo,
                         push servo, extraction fan
```

Each layer is its own installable Python package. Hardware control, OPC UA
publication, and user interfaces stay separate. Order management is not part
of this module; it belongs to the Order Execution System.

## Repository layout

| Path | Contents |
| --- | --- |
| [`laser_auxiliary_control/`](laser_auxiliary_control/) | Serial client for the ESP32 (servos, fan) |
| [`laser_control/`](laser_control/) | GRBL driver, controller, G-code generation and preview |
| [`laser_opcua_server/`](laser_opcua_server/) | OPC UA server (`laser-opcua-server`) |
| [`laser_opcua_client/`](laser_opcua_client/) | Async and synchronous OPC UA clients |
| [`laser_gui/`](laser_gui/) | Operator GUI (`laser-gui`) |
| [`firmware/laser_aux_controller/`](firmware/laser_aux_controller/) | ESP32 Arduino firmware |
| [`gcode/generation/`](gcode/generation/) | Card templates (`Templates/`) and character G-code (`Letters/`) |
| [`gcode/shared/`](gcode/shared/) | Job directory read by `RunFile` / `ListOfFiles` |
| [`aas/`](aas/) | Asset Administration Shell of the module (AASX and JSON) |
| [`systemd/`](systemd/) | systemd units for the server and the GUI |

## Hardware

| Component | Connection | Default port |
| --- | --- | --- |
| GRBL-compatible laser motion controller | USB serial, 115200 baud | `/dev/ttyUSB2` |
| ESP32 auxiliary controller ([firmware](firmware/laser_aux_controller/)) | USB serial, 115200 baud | `/dev/ttyUSB1` |

USB device numbers can change between boots. On the deployed system, set
both ports to their stable `/dev/serial/by-id/...` paths.

## Installation

Python 3.11 or later is required. Install the packages into one virtual
environment in dependency order:

```bash
python -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ./laser_auxiliary_control
pip install -e ./laser_control
pip install -e ./laser_opcua_server
pip install -e ./laser_opcua_client
pip install -e ./laser_gui        # optional, needs Tk
```

The OPC UA packages require `asyncua>=2.1,<3`. Earlier releases such as 1.1.8
are incompatible with the OPC UA binary encoder under Python 3.14.

## Configuration

The server reads its configuration from environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `LASER_OPCUA_ENDPOINT` | `opc.tcp://0.0.0.0:4840/laser/` | OPC UA endpoint |
| `LASER_OPCUA_NAMESPACE` | `LaserEngravingModule` | Namespace URI |
| `LASER_OPCUA_SERVER_NAME` | `Digital Factory Laser Engraving Module` | Server name |
| `LASER_UPDATE_INTERVAL_S` | `0.25` | Interval for publishing the machine state |
| `LASER_GRBL_PORT` | `/dev/ttyUSB2` | Serial port of the GRBL controller |
| `LASER_AUX_PORT` | `/dev/ttyUSB1` | Serial port of the ESP32 |
| `LASER_SERIAL_BAUDRATE` | `115200` | Baud rate of both serial ports |
| `LASER_GCODE_DIR` | `gcode/shared` | Directory for `RunFile`, `GetGcode`, `ListOfFiles` |
| `LASER_GCODE_ASSET_DIR` | `gcode/generation` | Templates and characters for `GenerateGcode` |
| `LASER_DUMMY` | `false` | Simulate the hardware; no serial port is opened |
| `LASER_AUTO_CONNECT` | `true` | Connect to the hardware at start-up |
| `LASER_POST_JOB_DELAY_S` | `5.0` | Extraction run-on time after a job |

The GUI additionally reads `LASER_GUI_MATERIAL_ENDPOINT`; see
[`laser_gui/`](laser_gui/).

## Usage

Start the server without hardware:

```bash
LASER_DUMMY=true laser-opcua-server
```

Start it on the real module:

```bash
export LASER_GRBL_PORT=/dev/serial/by-id/<grbl-device>
export LASER_AUX_PORT=/dev/serial/by-id/<esp32-device>
laser-opcua-server
```

If a serial connection fails, the server keeps running, reports the failure
in `HasError` / `ErrorMessage`, and retries on `Connect`.

Start the operator GUI in a graphical session (`--windowed` for development):

```bash
laser-gui --endpoint opc.tcp://localhost:4840/laser/
```

Read the module state with the example client (no motion):

```bash
python laser_opcua_client/example.py
```

## Autostart

[`systemd/`](systemd/) contains two units for the computer of the module:

| Unit | Starts |
| --- | --- |
| `laser-opcua-server.service` | `laser-opcua-server` at boot, restarted after a failure |
| `laser-gui.service` | `laser-gui` in full screen on display `:0`, 5 s after the graphical target and the server |

Both read their configuration from `.env` in the module directory (one
`NAME=value` per line, see [Configuration](#configuration)); the file is
optional. The user `technikum` must be allowed to open the serial ports
(`dialout`). The GUI needs a desktop session that is logged in automatically
on display `:0`; if it is not up yet, the GUI is restarted every 5 s. It
connects to `opc.tcp://localhost:4840/laser/`; adapt `ExecStart` if the server
uses another endpoint.

The units run as the user `technikum` and expect the module in
`/home/technikum/src/Laser-Engraving-Module` with its virtual environment in
`.venv`; adapt `User=` and the paths for another installation. Install them
from the module directory:

```bash
sudo cp systemd/*.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now laser-opcua-server.service laser-gui.service
```

```bash
systemctl status laser-opcua-server laser-gui
journalctl -u laser-opcua-server -f
sudo systemctl stop laser-gui laser-opcua-server
```

Stopping the server sends `SIGINT`: it cancels a running job, stops GRBL
motion, switches the extraction fan off and closes both serial ports.

## OPC UA interface

Clients should resolve the namespace URI `LaserEngravingModule` instead of
assuming namespace index 2. All NodeIds are strings, for example
`ns=2;s=IsBusy`.

| Folder | Variables | Methods |
| --- | --- | --- |
| `Status` | `IsConnected`, `IsMcuConnected`, `IsBusy`, `IsFanOn`, `HasError`, `ErrorMessage`, `Progress`, `CountFinishedCard`, `CardReadyForEngraving`, `CardReadyForRemoval`, `LastJobDurationS`, `MachineOnDurationS`, `TotalEngravingDurationS` | — |
| `Gcode` | `ListOfFiles`, `CurrentJobName`, `CurrentJobSource` | `RunFile`, `GetGcode`, `RunCode`, `GenerateGcode`, `GetGeneratedGcode`, `RunGeneratedGcode` |
| `Control` | — | `Connect`, `Reference`, `Reset`, `Stop`, `SendCommand`, `SetCardOffset`, `Pointer`, `FanControl` |
| `Move` | — | `MoveActuatorHeight`, `MoveActuatorPush`, `MoveRelative`, `MoveAbsolute`, `PushCardIn`, `PushCardOut` |

Long-running methods return `True` once the command is accepted and then run
in a background worker. Track their completion through `IsBusy` and
`HasError`; the Order Execution System relies on these two Variables.

`GenerateGcode` supports the templates `hs`, `blank`, `zdin`, `icps2025`,
`icps2025V2`, `icps2025Blank`, and `icps2025Logo`.

## AAS integration

[`aas/`](aas/) contains the module's Asset Administration Shell (AAS):

| File | Contents |
| --- | --- |
| [`AAS_LaserEngravingModule.aasx`](aas/AAS_LaserEngravingModule.aasx) | AASX package for the AASX Package Explorer and Eclipse BaSyx |
| [`AAS_LaserEngravingModule.json`](aas/AAS_LaserEngravingModule.json) | The package's AAS environment as JSON, for reading and review |

The shell `https://digfab.hs-emden-leer.de/digitalfactory/aas/lasermodule`
has the Submodels Nameplate, SoftwareNameplate, TechnicalData,
HandoverDocumentation, HierarchicalStructures, Gallery, UAServerDataSheet and
OperationalInterface. The `OperationalInterface` Submodel maps every Variable
and Method above through the qualifiers `NODE_OPCUA` and `NODE_OPCUA_OBJECT`;
the AAS–OPC UA bridge reads it, and the OPC UA endpoint from the
UAServerDataSheet's `EndpointUri`, from the BaSyx AAS repository. Adding,
removing or renaming a Variable or Method therefore also requires an update
of that Submodel.

Both files must describe the same environment. The bridge does not read them:
the model takes effect only after it has been uploaded to BaSyx. Values marked
`To be verified` in the model have not been checked on the installation.

## Safety

The laser is a safety-relevant machine. Before any live operation:

- the enclosure, interlocks, extraction system, and emergency stop must be
  working
- the work area and the card path must be clear
- both serial ports must point to the correct devices

Do not bypass interlocks or the extraction system. `Stop` cancels the current
job, stops GRBL motion, and switches the extraction fan off.

The OPC UA endpoint uses `SecurityPolicy=None` for the isolated laboratory
network. Do not expose it to an untrusted network without OPC UA
certificates, authentication, and a suitable security policy.

## License

[MIT](LICENSE)
