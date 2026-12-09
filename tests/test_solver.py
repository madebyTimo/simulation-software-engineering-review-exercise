import unittest
from pathlib import Path

from simcirc_core import SolverError, load_circuit, parse_circuit, solve_circuit


def series_circuit(battery_voltage=9.0, ohms=100, vf=2.0, led_kwargs=None):
    led_extra = {"forward_voltage": vf}
    if led_kwargs:
        led_extra.update(led_kwargs)
    led_comp = {"id": "LED1", "type": "led", "pins": {"anode": "n3", "cathode": "GND"}}
    led_comp.update(led_extra)
    return parse_circuit(
        {
            "components": [
                {
                    "id": "BAT1",
                    "type": "battery",
                    "voltage": battery_voltage,
                    "pins": {"plus": "n1", "minus": "GND"},
                },
                {
                    "id": "R1",
                    "type": "resistor",
                    "ohms": ohms,
                    "pins": {"a": "n1", "b": "n3"},
                },
                led_comp,
            ]
        }
    )


class TestSolver(unittest.TestCase):
    def test_series_about_70ma(self):
        circuit = series_circuit()
        result = solve_circuit(circuit)
        current = result.components["LED1"].current
        self.assertGreater(current, 0.060)
        self.assertLess(current, 0.075)
        self.assertTrue(result.components["LED1"].conducting)
        # About 69 mA exceeds the default 20 mA limit, so the default
        # limit overcurrent warning must also fire for this circuit.
        self.assertTrue(result.components["LED1"].overcurrent)
        self.assertTrue(any("overcurrent" in w for w in result.warnings))

    def test_battery_current_positive_supplying(self):
        # Plan convention: battery branch current is positive when
        # supplying current out of plus. A 9 V battery with a 100 ohm
        # load draws about +0.09 A, and the resistor current is positive
        # in the a-to-b direction.
        circuit = parse_circuit(
            {
                "components": [
                    {
                        "id": "BAT1",
                        "type": "battery",
                        "voltage": 9.0,
                        "pins": {"plus": "n1", "minus": "GND"},
                    },
                    {
                        "id": "R1",
                        "type": "resistor",
                        "ohms": 100,
                        "pins": {"a": "n1", "b": "GND"},
                    },
                ]
            }
        )
        result = solve_circuit(circuit)
        self.assertAlmostEqual(result.components["BAT1"].current, 0.09, places=6)
        self.assertAlmostEqual(result.components["R1"].current, 0.09, places=6)
        self.assertGreater(result.components["BAT1"].current, 0.0)
        self.assertGreater(result.components["R1"].current, 0.0)

    def test_singular_parallel_batteries_raises_solver_error(self):
        # Two batteries in parallel at different voltages impose
        # conflicting node voltages, which makes the MNA matrix singular.
        circuit = parse_circuit(
            {
                "components": [
                    {
                        "id": "BAT1",
                        "type": "battery",
                        "voltage": 9.0,
                        "pins": {"plus": "n1", "minus": "GND"},
                    },
                    {
                        "id": "BAT2",
                        "type": "battery",
                        "voltage": 5.0,
                        "pins": {"plus": "n1", "minus": "GND"},
                    },
                    {
                        "id": "R1",
                        "type": "resistor",
                        "ohms": 100,
                        "pins": {"a": "n1", "b": "GND"},
                    },
                ]
            }
        )
        with self.assertRaises(SolverError):
            solve_circuit(circuit)

    def test_reversed_led_zero(self):
        circuit = series_circuit(battery_voltage=-9.0)
        result = solve_circuit(circuit)
        self.assertEqual(result.components["LED1"].current, 0.0)
        self.assertFalse(result.components["LED1"].conducting)

    def test_open_switch_zero(self):
        circuit = parse_circuit(
            {
                "components": [
                    {
                        "id": "BAT1",
                        "type": "battery",
                        "voltage": 9.0,
                        "pins": {"plus": "n1", "minus": "GND"},
                    },
                    {"id": "SW1", "type": "switch", "pins": {"a": "n1", "b": "n2"}},
                    {"id": "R1", "type": "resistor", "ohms": 100, "pins": {"a": "n2", "b": "n3"}},
                    {"id": "LED1", "type": "led", "pins": {"anode": "n3", "cathode": "GND"}},
                ]
            }
        )
        result = solve_circuit(circuit)
        self.assertEqual(result.components["LED1"].current, 0.0)
        self.assertEqual(result.components["R1"].current, 0.0)
        self.assertFalse(result.components["LED1"].conducting)

    def test_closed_switch_resistor_ohm(self):
        circuit = parse_circuit(
            {
                "components": [
                    {
                        "id": "BAT1",
                        "type": "battery",
                        "voltage": 10.0,
                        "pins": {"plus": "n1", "minus": "GND"},
                    },
                    {
                        "id": "SW1",
                        "type": "switch",
                        "initial": "closed",
                        "pins": {"a": "n1", "b": "n2"},
                    },
                    {"id": "R1", "type": "resistor", "ohms": 100, "pins": {"a": "n2", "b": "GND"}},
                ]
            }
        )
        result = solve_circuit(circuit)
        # About 10 V across (R_ON + 100 ohm).
        expected = 10.0 / 100.001
        self.assertAlmostEqual(result.components["R1"].current, expected, places=6)
        self.assertAlmostEqual(result.node_voltages["n1"], 10.0, places=6)
        self.assertEqual(result.node_voltages["GND"], 0.0)

    def test_parallel_leds_equal(self):
        circuit = parse_circuit(
            {
                "components": [
                    {
                        "id": "BAT1",
                        "type": "battery",
                        "voltage": 9.0,
                        "pins": {"plus": "n1", "minus": "GND"},
                    },
                    {"id": "R1", "type": "resistor", "ohms": 220, "pins": {"a": "n1", "b": "n3"}},
                    {"id": "LED1", "type": "led", "pins": {"anode": "n3", "cathode": "GND"}},
                    {"id": "LED2", "type": "led", "pins": {"anode": "n3", "cathode": "GND"}},
                ]
            }
        )
        result = solve_circuit(circuit)
        i1 = result.components["LED1"].current
        i2 = result.components["LED2"].current
        self.assertAlmostEqual(i1, i2, delta=1e-9)
        self.assertGreater(i1, 0.0)
        self.assertTrue(result.components["LED1"].conducting)
        self.assertTrue(result.components["LED2"].conducting)

    def test_no_battery_zeros(self):
        circuit = parse_circuit(
            {
                "components": [
                    {"id": "R1", "type": "resistor", "ohms": 100, "pins": {"a": "x", "b": "y"}},
                    {"id": "LED1", "type": "led", "pins": {"anode": "y", "cathode": "z"}},
                ]
            }
        )
        result = solve_circuit(circuit)
        for value in result.node_voltages.values():
            self.assertAlmostEqual(value, 0.0, places=6)
        self.assertEqual(result.components["R1"].current, 0.0)
        self.assertEqual(result.components["LED1"].current, 0.0)

    def test_battery_short_through_switch(self):
        circuit = parse_circuit(
            {
                "components": [
                    {
                        "id": "BAT1",
                        "type": "battery",
                        "voltage": 9.0,
                        "pins": {"plus": "n1", "minus": "GND"},
                    },
                    {
                        "id": "SW1",
                        "type": "switch",
                        "initial": "closed",
                        "pins": {"a": "n1", "b": "GND"},
                    },
                ]
            }
        )
        result = solve_circuit(circuit)
        current = result.components["BAT1"].current
        self.assertGreater(abs(current), 5.0)
        self.assertTrue(any("high current" in w for w in result.warnings))

    def test_led_overcurrent_flag(self):
        circuit = series_circuit(led_kwargs={"max_current": 0.001})
        result = solve_circuit(circuit)
        self.assertTrue(result.components["LED1"].overcurrent)
        self.assertTrue(any("overcurrent" in w for w in result.warnings))

    def test_led_no_overcurrent_normal(self):
        # 69 mA exceeds the 20 mA default limit, so raise the limit here.
        circuit = series_circuit(led_kwargs={"max_current": 0.5})
        result = solve_circuit(circuit)
        self.assertFalse(result.components["LED1"].overcurrent)

    def test_state_override_opens_default_closed(self):
        circuit = parse_circuit(
            {
                "components": [
                    {
                        "id": "BAT1",
                        "type": "battery",
                        "voltage": 9.0,
                        "pins": {"plus": "n1", "minus": "GND"},
                    },
                    {
                        "id": "SW1",
                        "type": "switch",
                        "initial": "closed",
                        "pins": {"a": "n1", "b": "n2"},
                    },
                    {"id": "R1", "type": "resistor", "ohms": 100, "pins": {"a": "n2", "b": "n3"}},
                    {"id": "LED1", "type": "led", "pins": {"anode": "n3", "cathode": "GND"}},
                ]
            }
        )
        opened = solve_circuit(circuit, {"SW1": False})
        self.assertEqual(opened.components["LED1"].current, 0.0)
        # Unknown ids are ignored.
        ignored = solve_circuit(circuit, {"NOPE": True})
        self.assertGreater(ignored.components["LED1"].current, 0.0)

    def test_button_defaults_open(self):
        circuit = parse_circuit(
            {
                "components": [
                    {
                        "id": "BAT1",
                        "type": "battery",
                        "voltage": 9.0,
                        "pins": {"plus": "n1", "minus": "GND"},
                    },
                    {"id": "BTN1", "type": "button", "pins": {"a": "n1", "b": "n2"}},
                    {"id": "R1", "type": "resistor", "ohms": 100, "pins": {"a": "n2", "b": "n3"}},
                    {"id": "LED1", "type": "led", "pins": {"anode": "n3", "cathode": "GND"}},
                ]
            }
        )
        result = solve_circuit(circuit)
        self.assertEqual(result.components["LED1"].current, 0.0)
        pressed = solve_circuit(circuit, {"BTN1": True})
        self.assertGreater(pressed.components["LED1"].current, 0.0)

    def test_ground_and_node_voltages(self):
        circuit = series_circuit()
        result = solve_circuit(circuit)
        self.assertEqual(result.node_voltages["GND"], 0.0)
        self.assertAlmostEqual(result.node_voltages["n1"], 9.0, places=6)
        # LED voltage is forward voltage plus current * R_LED, about 2.07.
        self.assertAlmostEqual(result.components["LED1"].voltage, 2.069, delta=0.02)


class TestExamples(unittest.TestCase):
    def setUp(self):
        self.examples = Path(__file__).parent.parent / "examples"

    def test_led_example_button_closed(self):
        circuit = load_circuit(self.examples / "led.yaml")
        result = solve_circuit(circuit, {"BTN1": True})
        current = result.components["LED1"].current
        self.assertGreater(current, 0.010)
        self.assertLess(current, 0.020)
        self.assertFalse(result.components["LED1"].overcurrent)
        self.assertTrue(result.components["LED1"].conducting)
        # Battery supplies the same current out of plus, so it is positive.
        battery_current = result.components["BAT1"].current
        self.assertGreater(battery_current, 0.010)
        self.assertLess(battery_current, 0.020)
        self.assertAlmostEqual(battery_current, current, delta=1e-6)

    def test_led_example_button_open(self):
        circuit = load_circuit(self.examples / "led.yaml")
        result = solve_circuit(circuit)
        self.assertEqual(result.components["LED1"].current, 0.0)

    def test_switch_example_default_closed(self):
        circuit = load_circuit(self.examples / "switch.yaml")
        result = solve_circuit(circuit)
        for led_id in ("LED1", "LED2"):
            current = result.components[led_id].current
            self.assertGreater(current, 0.010)
            self.assertLess(current, 0.020)
            self.assertTrue(result.components[led_id].conducting)
            self.assertFalse(result.components[led_id].overcurrent)
        self.assertAlmostEqual(
            result.components["LED1"].current,
            result.components["LED2"].current,
            delta=1e-9,
        )

    def test_switch_example_override_open(self):
        circuit = load_circuit(self.examples / "switch.yaml")
        result = solve_circuit(circuit, {"SW1": False})
        self.assertEqual(result.components["LED1"].current, 0.0)
        self.assertEqual(result.components["LED2"].current, 0.0)


if __name__ == "__main__":
    unittest.main()
