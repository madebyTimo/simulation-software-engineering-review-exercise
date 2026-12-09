import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "simcirc.py"


def run_cli(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
        timeout=60,
    )


class TestCli(unittest.TestCase):
    def assertNoTraceback(self, proc):
        self.assertNotIn("Traceback", proc.stdout)
        self.assertNotIn("Traceback", proc.stderr)

    def test_help(self):
        proc = run_cli("--help")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("--circuit", proc.stdout)
        self.assertNoTraceback(proc)

    def test_missing_file(self):
        proc = run_cli("--circuit", "/nonexistent.yaml")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("/nonexistent.yaml", proc.stderr)
        self.assertNoTraceback(proc)

    def test_missing_argument(self):
        proc = run_cli()
        self.assertNotEqual(proc.returncode, 0)
        self.assertNoTraceback(proc)

    def test_malformed_yaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text("components: [\n", encoding="utf-8")
            proc = run_cli("--circuit", str(path))
            self.assertNotEqual(proc.returncode, 0)
            self.assertNoTraceback(proc)

    def test_unknown_component_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "badtype.yaml"
            path.write_text(
                "components:\n  - type: motor\n    pins: {a: x, b: y}\n",
                encoding="utf-8",
            )
            proc = run_cli("--circuit", str(path))
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("motor", proc.stderr)
            self.assertNoTraceback(proc)

    def test_invalid_utf8_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "badutf8.yaml"
            path.write_bytes(b"components:\n  - type: battery\n    voltage: \xff\xfe\n")
            proc = run_cli("--circuit", str(path))
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("simcirc: error:", proc.stderr)
            self.assertNoTraceback(proc)

    def test_huge_integer_voltage(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "huge.yaml"
            huge = "1" + "0" * 400
            path.write_text(
                "components:\n"
                f"  - type: battery\n    voltage: {huge}\n    pins: {{plus: n1, minus: GND}}\n",
                encoding="utf-8",
            )
            proc = run_cli("--circuit", str(path))
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("simcirc: error:", proc.stderr)
            self.assertNoTraceback(proc)

    def test_yaml_int_over_4300_digits_exits_2_no_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "huge5000.yaml"
            huge = "1" + "0" * 4999
            path.write_text(
                "components:\n"
                f"  - type: battery\n    voltage: {huge}\n    pins: {{plus: n1, minus: GND}}\n",
                encoding="utf-8",
            )
            proc = run_cli("--circuit", str(path))
            self.assertEqual(proc.returncode, 2)
            self.assertIn("simcirc: error:", proc.stderr)
            self.assertEqual(len(proc.stderr.strip().splitlines()), 1)
            self.assertNoTraceback(proc)

    def test_deeply_nested_yaml_exits_2_no_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested.yaml"
            nested = "[" * 1500 + "]" * 1500
            path.write_text(f"components: {nested}\n", encoding="utf-8")
            proc = run_cli("--circuit", str(path))
            self.assertEqual(proc.returncode, 2)
            self.assertIn("simcirc: error:", proc.stderr)
            self.assertEqual(len(proc.stderr.strip().splitlines()), 1)
            self.assertNoTraceback(proc)

    def test_huge_integer_ohms(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "hugeohms.yaml"
            huge = "1" + "0" * 400
            path.write_text(
                "components:\n"
                f"  - type: resistor\n    ohms: {huge}\n    pins: {{a: n1, b: GND}}\n",
                encoding="utf-8",
            )
            proc = run_cli("--circuit", str(path))
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("simcirc: error:", proc.stderr)
            self.assertNoTraceback(proc)


if __name__ == "__main__":
    unittest.main()
