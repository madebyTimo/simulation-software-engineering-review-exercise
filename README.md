# simcirc

A small DC circuit simulator. It loads one circuit from a YAML netlist, draws it auto-laid-out in a PySide6 window, and shows live node voltages and branch currents. Switches latch on click and buttons close while pressed.

## Install

Use a virtual environment and install the two dependencies.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python3 simcirc.py --circuit examples/led.yaml
python3 simcirc.py --circuit examples/switch.yaml
```

Or run it directly with the executable bit set.

```bash
./simcirc.py --circuit examples/led.yaml
./simcirc.py --circuit examples/switch.yaml
```

The LED example needs the button held down to light the LED. The switch example starts closed with both LEDs lit, and a click toggles the switch.

## Circuit file format

Each file is a YAML mapping with an optional `title` and a non-empty `components` list. Each component has a `type`, named `pins` that map to net names, and its type specific fields. See `examples/led.yaml` and `examples/switch.yaml` for the full format. Equal net names are the same electrical node, so plain names like `n1` and `GND` wire components together. No positions are stored in the file.

Supported types are `battery` (needs `voltage`), `led` (optional `forward_voltage` default 2.0 V and `max_current`), `resistor` (needs `ohms`), `switch` (optional `initial` of `open` or `closed`), and `button` (always starts open).

Units are SI throughout. Voltages are in volts, resistances in ohms, and currents in amps. So a 20 mA LED limit is written `max_current: 0.02`, not `20`.

## Tests

Headless tests cover the model, the solver maths, the examples, the layout, and the CLI error handling. They need no display and no PySide6.

```bash
python3 -m unittest discover -s tests -v
```
