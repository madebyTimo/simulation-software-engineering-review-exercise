import math
import unittest
from pathlib import Path

from simcirc_core import layout_circuit, load_circuit, parse_circuit


class TestLayout(unittest.TestCase):
    def setUp(self):
        self.examples = Path(__file__).parent.parent / "examples"

    def test_single_component(self):
        circuit = parse_circuit(
            {
                "components": [
                    {
                        "id": "BAT1",
                        "type": "battery",
                        "voltage": 9.0,
                        "pins": {"plus": "n1", "minus": "GND"},
                    }
                ]
            }
        )
        positions = layout_circuit(circuit)
        self.assertEqual(set(positions), {"BAT1"})
        x, y = positions["BAT1"]
        self.assertTrue(math.isfinite(x))
        self.assertTrue(math.isfinite(y))

    def test_example_circuits_all_ids_finite(self):
        for name in ("led.yaml", "switch.yaml"):
            circuit = load_circuit(self.examples / name)
            positions = layout_circuit(circuit)
            self.assertEqual(set(positions), {c.id for c in circuit.components})
            for x, y in positions.values():
                self.assertTrue(math.isfinite(x))
                self.assertTrue(math.isfinite(y))

    def test_deterministic(self):
        circuit = load_circuit(self.examples / "switch.yaml")
        first = layout_circuit(circuit)
        second = layout_circuit(circuit)
        self.assertEqual(first, second)

    def test_no_coincident_centres(self):
        for name in ("led.yaml", "switch.yaml"):
            circuit = load_circuit(self.examples / name)
            positions = layout_circuit(circuit)
            values = list(positions.values())
            self.assertEqual(len(values), len(set(values)))

    def test_symmetric_about_origin(self):
        for name in ("led.yaml", "switch.yaml"):
            circuit = load_circuit(self.examples / name)
            positions = layout_circuit(circuit)
            xs = [p[0] for p in positions.values()]
            ys = [p[1] for p in positions.values()]
            self.assertAlmostEqual(sum(xs) / len(xs), 0.0, delta=1e-9)
            self.assertAlmostEqual(sum(ys) / len(ys), 0.0, delta=1e-9)

    def test_starts_at_first_battery_top_centre(self):
        # BFS ordering starts at the first battery, placed at the top
        # centre of the ring (angle -90 degrees, so x near 0 and y is
        # the minimum). This pins the start-at-battery order against a
        # plain file-order layout.
        for name in ("led.yaml", "switch.yaml"):
            circuit = load_circuit(self.examples / name)
            positions = layout_circuit(circuit)
            first_battery = next(c.id for c in circuit.components if c.kind == "battery")
            x, y = positions[first_battery]
            self.assertAlmostEqual(x, 0.0, delta=1e-9)
            self.assertEqual(y, min(p[1] for p in positions.values()))

    def test_battery_not_first_in_file_still_starts_at_top(self):
        # File order is R1, BAT1, LED1. BFS starts at BAT1, so BAT1 sits
        # at the top centre and R1 takes the next ring slot. A file-order
        # layout would put R1 at the top instead.
        circuit = parse_circuit(
            {
                "components": [
                    {"id": "R1", "type": "resistor", "ohms": 100, "pins": {"a": "n1", "b": "GND"}},
                    {"id": "BAT1", "type": "battery", "voltage": 9.0, "pins": {"plus": "n1", "minus": "GND"}},
                    {"id": "LED1", "type": "led", "pins": {"anode": "n1", "cathode": "GND"}},
                ]
            }
        )
        positions = layout_circuit(circuit)
        x, y = positions["BAT1"]
        self.assertAlmostEqual(x, 0.0, delta=1e-9)
        self.assertEqual(y, min(p[1] for p in positions.values()))
        # BFS visits neighbours of BAT1 in file order, so R1 is the
        # second slot (right, positive x), not LED1.
        self.assertGreater(positions["R1"][0], 0.0)
        self.assertLess(positions["LED1"][0], 0.0)

    def test_led_example_bfs_order_differs_from_file_order(self):
        # led.yaml file order is BAT1, BTN1, R1, LED1. BFS order is
        # BAT1, BTN1, LED1, R1 because LED1 shares GND with BAT1 and is
        # reached before R1. Ring slots in order are top, right, bottom,
        # left, so LED1 is at the bottom and R1 on the left.
        circuit = load_circuit(self.examples / "led.yaml")
        positions = layout_circuit(circuit)
        self.assertGreater(positions["LED1"][1], 0.0)
        self.assertAlmostEqual(positions["LED1"][0], 0.0, delta=1e-9)
        self.assertLess(positions["R1"][0], 0.0)
        self.assertAlmostEqual(positions["R1"][1], 0.0, delta=1e-9)

    def test_two_component_symmetric(self):
        circuit = parse_circuit(
            {
                "components": [
                    {"id": "R1", "type": "resistor", "ohms": 10, "pins": {"a": "x", "b": "y"}},
                    {"id": "R2", "type": "resistor", "ohms": 10, "pins": {"a": "y", "b": "z"}},
                ]
            }
        )
        positions = layout_circuit(circuit)
        xs = [p[0] for p in positions.values()]
        ys = [p[1] for p in positions.values()]
        self.assertAlmostEqual(sum(xs) / len(xs), 0.0, delta=1e-9)
        self.assertAlmostEqual(sum(ys) / len(ys), 0.0, delta=1e-9)


if __name__ == "__main__":
    unittest.main()
