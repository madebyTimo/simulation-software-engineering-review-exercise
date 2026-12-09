"""Regression test for the blank-window bug in MainWindow.

MainWindow used to call fitInView before the window was shown, when
the viewport was the tiny default size. That produced a transform
scale near 0.04 and rendered the circuit invisibly small. The fix
defers the fit to showEvent.
"""

import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import PySide6  # noqa: F401
except ImportError:
    PySide6 = None


@unittest.skipUnless(PySide6 is not None, "PySide6 is not available")
class TestUIVisibility(unittest.TestCase):
    def test_window_not_blank_after_show(self):
        from PySide6.QtWidgets import QApplication

        from simcirc_core import load_circuit
        from simcirc_ui import MainWindow

        app = QApplication.instance() or QApplication([])
        example = Path(__file__).parent.parent / "examples" / "led.yaml"
        circuit = load_circuit(example)
        window = MainWindow(circuit, circuit.title or "simcirc")
        try:
            window.show()
            app.processEvents()

            scale = window.view.transform().m11()
            self.assertGreater(
                scale,
                0.5,
                f"view scale is {scale}, expected above 0.5 after show",
            )

            pixmap = window.view.viewport().grab()
            image = pixmap.toImage()
            width = image.width()
            height = image.height()
            self.assertGreater(width, 0)
            self.assertGreater(height, 0)

            step_x = max(1, width // 120)
            step_y = max(1, height // 120)
            colors = set()
            for y in range(0, height, step_y):
                for x in range(0, width, step_x):
                    colors.add(image.pixelColor(x, y).rgba())

            self.assertGreater(
                len(colors),
                20,
                f"viewport looks blank, only {len(colors)} distinct sampled colors",
            )
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
