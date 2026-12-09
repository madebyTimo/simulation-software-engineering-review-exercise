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

## Docker

The image is adapted from the repository-template `docker/container`
template. It needs Docker with Compose v5 or newer and a host X11
session. The window opens on the host display by X11 forwarding. There
are no ports and the container has no network at runtime.

Prerequisite, once per host. Compose bind-mounts `~/.Xauthority`. The
file must exist first, or Docker creates a directory there instead.

```bash
xauth add unix:0 MIT-MAGIC-COOKIE-1 "$(mcookie)"
```

Build and run (default example is `examples/led.yaml`):

```bash
docker compose -f docker-compose-dev.yaml build
docker compose -f docker-compose-dev.yaml up
```

Switch example (window title `Two LEDs with toggle switch`):

```bash
docker compose -f docker-compose-dev.yaml run --rm simcirc --circuit examples/switch.yaml
```

Stop with Ctrl-C, then `docker compose -f docker-compose-dev.yaml down`
for a detached run.

Tests in the container. The image ships `tests/`. The entrypoint is
overridden and the platform is forced offscreen so the compose
`QT_QPA_PLATFORM=xcb` env does not leak into the test run:

```bash
docker compose -f docker-compose-dev.yaml run --rm -e QT_QPA_PLATFORM=offscreen --entrypoint python3 simcirc -m unittest discover -s tests -v
```

Expect 83 tests passed (82 headless plus 1 UI test). The UI test runs
offscreen and needs no display.

Troubleshooting:

- `cannot open display :0` or `Authorization required`: the Xauthority
  step above was skipped, or the host is not X11. Fallback: run
  `xhost +si:localuser:user` on the host, start the container, then
  remove it with `xhost -si:localuser:user`.
- `Could not load the Qt platform plugin "xcb"`: a system library is
  missing in the image. Rebuild after checking the Dockerfile apt list.
- Window opens with circuits but no text: the font package is missing.
  `fonts-dejavu-core` must be in the apt list.
- Container exits with code 137: out of memory. Raise `mem_limit` in
  `docker-compose-dev.yaml` (for example to `1G`).

## Circuit file format

Each file is a YAML mapping with an optional `title` and a non-empty `components` list. Each component has a `type`, named `pins` that map to net names, and its type specific fields. See `examples/led.yaml` and `examples/switch.yaml` for the full format. Equal net names are the same electrical node, so plain names like `n1` and `GND` wire components together. No positions are stored in the file.

Supported types are `battery` (needs `voltage`), `led` (optional `forward_voltage` default 2.0 V and `max_current`), `resistor` (needs `ohms`), `switch` (optional `initial` of `open` or `closed`), and `button` (always starts open).

Units are SI throughout. Voltages are in volts, resistances in ohms, and currents in amps. So a 20 mA LED limit is written `max_current: 0.02`, not `20`.

## Tests

Headless tests cover the model, the solver maths, the examples, the layout, and the CLI error handling. They need no display and no PySide6.

```bash
python3 -m unittest discover -s tests -v
```
