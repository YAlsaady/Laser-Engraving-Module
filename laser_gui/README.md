# Laser GUI

Tkinter operator interface for the laser engraving module. It uses the Azure
theme and opens in fullscreen with a status panel and the tabs Control,
Generate Gcode, and NFC. It also has a material selector, preview areas, and
card-handling buttons.

All laser actions go through the OPC UA server. An adapter maps the GUI calls
to the `LaserEngravingModule` namespace and its NodeIds. Status and the file
list are polled in a background thread, so the 100 ms UI update loop never
waits for the network.

Install the packages in the order shown in the root README, then start the
GUI:

```bash
laser-gui --endpoint opc.tcp://localhost:4840/laser/
```

Use `--windowed` to run in a window instead of fullscreen.

The Request Cards and Pick Card buttons talk to a separate material-handling
OPC UA server. They stay inactive unless `LASER_GUI_MATERIAL_ENDPOINT` is set.
They write the NodeIds `pick_from_mod_1`, `place_to_mod_1`, and
`pick_from_mod_5`. The Central Module's ABB 1300 robot integration does not
provide these NodeIds yet.
