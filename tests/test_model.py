import math
import tempfile
import unittest
from pathlib import Path

from simcirc_core import CircuitError, load_circuit, parse_circuit


def battery(**kw):
    comp = {"type": "battery", "voltage": 9.0, "pins": {"plus": "n1", "minus": "GND"}}
    comp.update(kw)
    return comp


def led(**kw):
    comp = {"type": "led", "pins": {"anode": "n2", "cathode": "GND"}}
    comp.update(kw)
    return comp


def resistor(**kw):
    comp = {"type": "resistor", "ohms": 100, "pins": {"a": "n1", "b": "n2"}}
    comp.update(kw)
    return comp


class TestParseValid(unittest.TestCase):
    def test_minimal_per_type(self):
        data = {
            "components": [
                battery(id="B1"),
                led(id="L1", pins={"anode": "n1", "cathode": "GND"}),
                resistor(id="R1"),
                {"id": "S1", "type": "switch", "pins": {"a": "n1", "b": "n2"}},
                {"id": "BTN1", "type": "button", "pins": {"a": "n1", "b": "n2"}},
            ]
        }
        circuit = parse_circuit(data)
        self.assertEqual(len(circuit.components), 5)
        self.assertIsNone(circuit.title)

    def test_title_ok(self):
        circuit = parse_circuit({"title": "Hello", "components": [battery()]})
        self.assertEqual(circuit.title, "Hello")

    def test_auto_ids(self):
        data = {"components": [battery(), battery(), resistor(), led(), led()]}
        circuit = parse_circuit(data)
        ids = [c.id for c in circuit.components]
        self.assertEqual(ids, ["BAT1", "BAT2", "R1", "LED1", "LED2"])

    def test_auto_id_switch_button(self):
        data = {
            "components": [
                {"type": "switch", "pins": {"a": "x", "b": "y"}},
                {"type": "button", "pins": {"a": "x", "b": "y"}},
            ]
        }
        circuit = parse_circuit(data)
        self.assertEqual([c.id for c in circuit.components], ["SW1", "BTN1"])

    def test_led_defaults(self):
        circuit = parse_circuit({"components": [led()]})
        comp = circuit.components[0]
        self.assertEqual(comp.forward_voltage, 2.0)
        self.assertEqual(comp.max_current, 0.02)

    def test_switch_initial_default(self):
        circuit = parse_circuit(
            {"components": [{"type": "switch", "pins": {"a": "x", "b": "y"}}]}
        )
        self.assertFalse(circuit.components[0].initial_closed)

    def test_switch_initial_closed(self):
        circuit = parse_circuit(
            {
                "components": [
                    {
                        "type": "switch",
                        "initial": "closed",
                        "pins": {"a": "x", "b": "y"},
                    }
                ]
            }
        )
        self.assertTrue(circuit.components[0].initial_closed)

    def test_net_names_order(self):
        data = {"components": [battery(), resistor(), led()]}
        circuit = parse_circuit(data)
        self.assertEqual(circuit.net_names(), ["n1", "GND", "n2"])

    def test_pin_net_helper(self):
        circuit = parse_circuit({"components": [battery()]})
        comp = circuit.components[0]
        self.assertEqual(comp.pin_net("plus"), "n1")
        self.assertEqual(comp.nets(), ("n1", "GND"))


class TestParseInvalid(unittest.TestCase):
    def assertCircuitError(self, data):
        with self.assertRaises(CircuitError):
            parse_circuit(data)

    def test_duplicate_id(self):
        self.assertCircuitError({"components": [battery(id="DUP"), resistor(id="DUP")]})

    def test_auto_id_collision_with_explicit(self):
        # Explicit BAT1 first, then auto-generated BAT1 collides.
        data = {"components": [battery(id="BAT1"), battery()]}
        self.assertCircuitError(data)

    def test_unknown_type(self):
        self.assertCircuitError(
            {"components": [{"type": "motor", "pins": {"a": "x", "b": "y"}}]}
        )

    def test_unknown_field(self):
        self.assertCircuitError({"components": [led(ohms=100)]})

    def test_unknown_field_other_type(self):
        self.assertCircuitError({"components": [resistor(voltage=9)]})

    def test_button_initial_is_unknown(self):
        self.assertCircuitError(
            {
                "components": [
                    {
                        "type": "button",
                        "initial": "closed",
                        "pins": {"a": "x", "b": "y"},
                    }
                ]
            }
        )

    def test_missing_voltage(self):
        self.assertCircuitError(
            {"components": [{"type": "battery", "pins": {"plus": "a", "minus": "b"}}]}
        )

    def test_missing_ohms(self):
        self.assertCircuitError(
            {"components": [{"type": "resistor", "pins": {"a": "a", "b": "b"}}]}
        )

    def test_missing_type(self):
        self.assertCircuitError({"components": [{"pins": {"a": "a", "b": "b"}}]})

    def test_missing_pins(self):
        self.assertCircuitError({"components": [{"type": "battery", "voltage": 9}]})

    def test_exact_pin_sets_missing(self):
        self.assertCircuitError(
            {"components": [battery(pins={"plus": "n1"})]}
        )

    def test_exact_pin_sets_extra(self):
        self.assertCircuitError(
            {"components": [battery(pins={"plus": "n1", "minus": "GND", "mid": "n9"})]}
        )

    def test_wrong_pin_names(self):
        self.assertCircuitError(
            {"components": [battery(pins={"pos": "n1", "neg": "GND"})]}
        )

    def test_same_net_pins(self):
        self.assertCircuitError(
            {"components": [battery(pins={"plus": "n1", "minus": "n1"})]}
        )

    def test_same_net_led(self):
        self.assertCircuitError(
            {"components": [led(pins={"anode": "n1", "cathode": "n1"})]}
        )

    def test_bool_rejected_as_number(self):
        self.assertCircuitError({"components": [battery(voltage=True)]})
        self.assertCircuitError({"components": [resistor(ohms=False)]})
        self.assertCircuitError({"components": [led(forward_voltage=True)]})

    def test_inf_rejected(self):
        self.assertCircuitError({"components": [battery(voltage=math.inf)]})
        self.assertCircuitError({"components": [resistor(ohms=math.inf)]})

    def test_nan_rejected(self):
        self.assertCircuitError({"components": [battery(voltage=math.nan)]})
        self.assertCircuitError({"components": [led(max_current=math.nan)]})

    def test_zero_ohms(self):
        self.assertCircuitError({"components": [resistor(ohms=0)]})

    def test_negative_ohms(self):
        self.assertCircuitError({"components": [resistor(ohms=-5)]})

    def test_bad_initial(self):
        self.assertCircuitError(
            {
                "components": [
                    {"type": "switch", "initial": "half", "pins": {"a": "x", "b": "y"}}
                ]
            }
        )

    def test_negative_forward_voltage(self):
        self.assertCircuitError({"components": [led(forward_voltage=-1)]})

    def test_zero_max_current(self):
        self.assertCircuitError({"components": [led(max_current=0)]})

    def test_non_mapping_top(self):
        self.assertCircuitError(["not", "a", "mapping"])
        self.assertCircuitError("hello")
        self.assertCircuitError(None)

    def test_empty_components(self):
        self.assertCircuitError({"components": []})

    def test_unknown_top_level_key(self):
        self.assertCircuitError({"component": [battery()]})

    def test_empty_title(self):
        self.assertCircuitError({"title": "", "components": [battery()]})

    def test_empty_id(self):
        self.assertCircuitError({"components": [battery(id="")]})

    def test_empty_net_name(self):
        self.assertCircuitError(
            {"components": [battery(pins={"plus": "", "minus": "GND"})]}
        )

    def test_whitespace_only_title_rejected(self):
        self.assertCircuitError({"title": "   ", "components": [battery()]})

    def test_whitespace_only_id_rejected(self):
        self.assertCircuitError({"components": [battery(id="   ")]})

    def test_whitespace_only_net_name_rejected(self):
        self.assertCircuitError(
            {"components": [battery(pins={"plus": "   ", "minus": "GND"})]}
        )
        self.assertCircuitError(
            {"components": [resistor(pins={"a": "n1", "b": " "})]}
        )

    def test_huge_int_voltage_rejected(self):
        self.assertCircuitError({"components": [battery(voltage=10**400)]})

    def test_huge_int_ohms_rejected(self):
        self.assertCircuitError({"components": [resistor(ohms=10**400)]})

    def test_load_yaml_int_over_4300_digits_raises_circuit_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "huge.yaml"
            path.write_text(
                "components:\n"
                f"  - type: battery\n    voltage: {'1' + '0' * 4999}\n    pins: {{plus: n1, minus: GND}}\n",
                encoding="utf-8",
            )
            with self.assertRaises(CircuitError):
                load_circuit(path)

    def test_load_deeply_nested_yaml_raises_circuit_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested.yaml"
            path.write_text(
                "components: " + "[" * 1500 + "]" * 1500 + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(CircuitError):
                load_circuit(path)


if __name__ == "__main__":
    unittest.main()
