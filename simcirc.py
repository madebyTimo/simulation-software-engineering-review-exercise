#!/usr/bin/env python3
"""DC circuit simulator. Loads a YAML netlist and opens a PySide6 window showing the auto-laid-out circuit with live voltages and currents."""

import argparse
import sys
from pathlib import Path

import yaml

from simcirc_core import CircuitError, load_circuit


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="simcirc", description="DC circuit simulator. Loads a YAML netlist and shows live voltages and currents.")
    parser.add_argument("--circuit", required=True, metavar="YAML", help="path to the circuit YAML file")
    args = parser.parse_args(argv)

    try:
        circuit = load_circuit(args.circuit)
    except (CircuitError, OSError, UnicodeDecodeError, yaml.YAMLError, ValueError, RecursionError) as exc:
        print(f"simcirc: error: {exc}", file=sys.stderr)
        return 2

    title_text = circuit.title or Path(args.circuit).name or "simcirc"

    try:
        from simcirc_ui import run_ui
    except ImportError:
        print("simcirc: error: PySide6 is not installed, run: pip install -r requirements.txt", file=sys.stderr)
        return 2

    return run_ui(circuit, title_text)


if __name__ == "__main__":
    sys.exit(main())
