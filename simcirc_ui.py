"""PySide6 UI for simcirc. This is the only module that imports PySide6."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QLabel,
    QMainWindow,
    QVBoxLayout,
    QWidget,
)

from simcirc_core import (
    PIN_ORDER,
    ComponentResult,
    SolverError,
    layout_circuit,
    solve_circuit,
)

# Palette and geometry constants.
INK = QColor(0x2B, 0x2B, 0x2B)
WIRE_COLOR = QColor(0x44, 0x44, 0x44)
BODY_FILL = QColor(0xFA, 0xFA, 0xF7)
BODY_STROKE = QColor(0x55, 0x55, 0x55)
GLOW_COLOR = QColor(0xFF, 0xD9, 0x4D)
ALERT_RED = QColor(0xC0, 0x00, 0x00)
CLOSED_GREEN = QColor(0x1E, 0x7A, 0x34)

ITEM_W = 88.0
ITEM_H = 52.0
HALF_W = ITEM_W / 2.0
HALF_H = ITEM_H / 2.0


def _format_current(amps: float) -> str:
    if abs(amps) < 1e-12:
        return "0.0 mA"
    if abs(amps) < 1.0:
        return f"{amps * 1000.0:.1f} mA"
    return f"{amps:.2f} A"


def _format_value(component, result: ComponentResult | None, closed: bool) -> str:
    if result is None:
        return "--"
    voltage_text = f"{abs(result.voltage):.2f} V"
    current_text = _format_current(result.current)
    if component.kind == "battery":
        set_text = f"{component.voltage:.2f} V"
        return f"{set_text}, {current_text}"
    if component.kind == "led":
        text = f"{voltage_text}, {current_text}"
        if result.overcurrent:
            text += " OVER"
        return text
    if component.kind in ("switch", "button"):
        state_text = "closed" if closed else "open"
        return f"{state_text}, {current_text}"
    return f"{voltage_text}, {current_text}"


class ComponentItem(QGraphicsItem):
    def __init__(self, component, centre, window):
        super().__init__()
        self.component = component
        self.window = window
        self.setPos(centre[0], centre[1])
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        self.setAcceptHoverEvents(True)
        self.result: ComponentResult | None = None
        self.closed = False
        self.pressed = False
        self.error_state = False

        font = QFont("SansSerif")
        font.setPointSize(9)

        self.id_label = QGraphicsTextItem(component.id, self)
        self.id_label.setFont(font)
        self.id_label.setDefaultTextColor(INK)
        # Above the body.
        self.id_label.setPos(-HALF_W, -HALF_H - 18)

        self.value_label = QGraphicsTextItem("--", self)
        self.value_label.setFont(font)
        self.value_label.setDefaultTextColor(INK)
        # Below the body.
        self.value_label.setPos(-HALF_W, HALF_H + 2)
        self.value_label.setTextWidth(ITEM_W + 40)

    def boundingRect(self) -> QRectF:
        # Include labels (id above, value below) in the hit/bounding area.
        return QRectF(-HALF_W, -HALF_H - 20, ITEM_W, ITEM_H + 52)

    def shape(self):
        from PySide6.QtGui import QPainterPath as _PP

        path = _PP()
        path.addRect(QRectF(-HALF_W, -HALF_H, ITEM_W, ITEM_H))
        return path

    def pin_anchor(self, pin_name: str) -> QPointF:
        order = PIN_ORDER[self.component.kind]
        if order[0] == pin_name:
            offset_x = -HALF_W
        else:
            offset_x = HALF_W
        return self.pos() + QPointF(offset_x, 0.0)

    def is_closed(self) -> bool:
        return self.window.states.get(self.component.id, self.closed)

    def set_result(self, result: ComponentResult | None, closed: bool, error: bool = False):
        self.result = result
        self.closed = closed
        self.error_state = error
        if error or result is None:
            self.value_label.setPlainText("--")
        else:
            self.value_label.setPlainText(_format_value(self.component, result, closed))
        self.update()

    # -- painting -------------------------------------------------------

    def paint(self, painter: QPainter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        comp = self.component
        rect = QRectF(-HALF_W, -HALF_H, ITEM_W, ITEM_H)

        # LED glow behind the body.
        if comp.kind == "led" and self.result is not None and not self.error_state:
            if self.result.conducting and self.result.current > 1e-4:
                fraction = 0.0
                if comp.max_current > 0:
                    fraction = self.result.current / comp.max_current
                fraction = max(0.0, min(1.0, fraction))
                glow = QColor(GLOW_COLOR)
                glow.setAlphaF(0.15 + 0.55 * fraction)
                painter.setBrush(glow)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(QRectF(-HALF_W - 14, -HALF_H - 14, ITEM_W + 28, ITEM_H + 28))

        # Body.
        body_pen = QPen(BODY_STROKE, 1.2)
        if comp.kind == "led" and self.result is not None and self.result.overcurrent:
            body_pen = QPen(ALERT_RED, 2.0)
        painter.setPen(body_pen)
        painter.setBrush(BODY_FILL)
        painter.drawRoundedRect(rect, 6, 6)

        pen = QPen(INK, 1.8)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        if comp.kind == "battery":
            self._paint_battery(painter, pen)
        elif comp.kind == "resistor":
            self._paint_resistor(painter, pen)
        elif comp.kind == "led":
            self._paint_led(painter, pen)
        elif comp.kind == "switch":
            self._paint_switch(painter, pen)
        elif comp.kind == "button":
            self._paint_button(painter, pen)

        # Pin terminal dots.
        painter.setBrush(INK)
        painter.setPen(INK)
        painter.drawEllipse(QPointF(-HALF_W, 0), 3.0, 3.0)
        painter.drawEllipse(QPointF(HALF_W, 0), 3.0, 3.0)

    def _paint_battery(self, painter, pen):
        # Long thin plate for plus (left), short thick plate for minus (right).
        painter.setBrush(INK)
        painter.drawLine(QPointF(-HALF_W, 0), QPointF(-8, 0))
        painter.drawLine(QPointF(8, 0), QPointF(HALF_W, 0))
        painter.setPen(QPen(INK, 2.0))
        painter.drawLine(QPointF(-6, -16), QPointF(-6, 16))
        painter.setPen(QPen(INK, 5.0))
        painter.drawLine(QPointF(6, -8), QPointF(6, 8))
        # + marker near the plus side.
        painter.setPen(QPen(INK, 1.6))
        painter.drawLine(QPointF(-20, -10), QPointF(-20, -2))
        painter.drawLine(QPointF(-24, -6), QPointF(-16, -6))
        # Set voltage text inside the body.
        font = QFont("SansSerif")
        font.setPointSize(9)
        painter.setFont(font)
        painter.setPen(INK)
        label = f"{self.component.voltage:g} V" if self.component.voltage is not None else ""
        painter.drawText(QRectF(-HALF_W, -10, ITEM_W, 20), Qt.AlignmentFlag.AlignCenter, label)

    def _paint_resistor(self, painter, pen):
        # Zigzag with three peaks between -24 and +24.
        xs = [-30.0, -22.0, -14.0, -6.0, 2.0, 10.0, 18.0, 26.0]
        ys = [0.0, -9.0, 9.0, -9.0, 9.0, -9.0, 9.0, 0.0]
        path = QPainterPath(QPointF(-HALF_W, 0))
        path.lineTo(QPointF(-30, 0))
        for x, y in zip(xs[1:], ys[1:]):
            path.lineTo(QPointF(x, y))
        path.lineTo(QPointF(HALF_W, 0))
        painter.setPen(pen)
        painter.drawPath(path)

    def _paint_led(self, painter, pen):
        # Wire stubs.
        painter.drawLine(QPointF(-HALF_W, 0), QPointF(-18, 0))
        painter.drawLine(QPointF(10, 0), QPointF(HALF_W, 0))
        # Triangle pointing right.
        triangle = QPolygonF([QPointF(-18, -12), QPointF(-18, 12), QPointF(4, 0)])
        painter.drawPolygon(triangle)
        # Vertical bar.
        painter.drawLine(QPointF(10, -12), QPointF(10, 12))
        # Two light arrows angled up-right.
        for base_y in (-8.0, -2.0):
            painter.drawLine(QPointF(14, base_y + 6), QPointF(26, base_y - 4))
            painter.drawLine(QPointF(26, base_y - 4), QPointF(22, base_y - 3))
            painter.drawLine(QPointF(26, base_y - 4), QPointF(25, base_y + 1))

    def _paint_switch(self, painter, pen):
        closed = self.is_closed()
        blade_pen = QPen(CLOSED_GREEN if closed else INK, 2.0)
        painter.setPen(blade_pen)
        left = QPointF(-HALF_W + 4, 0)
        if closed:
            painter.drawLine(left, QPointF(HALF_W - 4, 0))
        else:
            end = left + QPointF(48.0 * math.cos(math.radians(-30)), 48.0 * math.sin(math.radians(-30)))
            painter.drawLine(left, end)

    def _paint_button(self, painter, pen):
        painter.drawLine(QPointF(-HALF_W, 0), QPointF(-10, 0))
        painter.drawLine(QPointF(10, 0), QPointF(HALF_W, 0))
        drop = 6.0 if self.pressed else 0.0
        bar_y = -12.0 + drop
        painter.setPen(QPen(INK, 3.0))
        painter.drawLine(QPointF(-14, bar_y), QPointF(14, bar_y))
        painter.setPen(pen)
        painter.drawLine(QPointF(0, bar_y), QPointF(0, 0))

    # -- interaction ----------------------------------------------------

    def hoverEnterEvent(self, event):
        if self.component.kind in ("switch", "button"):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self.unsetCursor()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event):
        comp = self.component
        if comp.kind == "switch":
            self.window.states[comp.id] = not self.window.states.get(
                comp.id, comp.initial_closed
            )
            self.window.refresh()
            event.accept()
            return
        if comp.kind == "button":
            self.pressed = True
            self.window.states[comp.id] = True
            self.window.refresh()
            event.accept()
            return
        event.ignore()

    def mouseReleaseEvent(self, event):
        comp = self.component
        if comp.kind == "button" and self.pressed:
            self.pressed = False
            self.window.states[comp.id] = False
            self.window.refresh()
            event.accept()
            return
        event.ignore()


class MainWindow(QMainWindow):
    def __init__(self, circuit, title_text: str):
        super().__init__()
        self.circuit = circuit
        self.states: dict[str, bool] = {}
        for comp in circuit.components:
            if comp.kind == "switch":
                self.states[comp.id] = comp.initial_closed
            elif comp.kind == "button":
                self.states[comp.id] = False

        self.setWindowTitle(title_text or "simcirc")
        self.resize(960, 680)

        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(6, 6, 6, 6)

        self.scene = QGraphicsScene(self)
        self.view = QGraphicsView(self.scene, central)
        self.view.setRenderHint(QPainter.RenderHint.Antialiasing)
        layout.addWidget(self.view, 1)

        self.status_label = QLabel("OK", central)
        layout.addWidget(self.status_label)

        self.setCentralWidget(central)

        positions = layout_circuit(circuit)
        self.items: dict[str, ComponentItem] = {}
        for comp in circuit.components:
            item = ComponentItem(comp, positions[comp.id], self)
            item.setZValue(3)
            self.scene.addItem(item)
            self.items[comp.id] = item

        self._draw_wires()

        # Fit the scene rectangle once at startup. Defer the actual
        # fitInView call to showEvent because the viewport is still
        # tiny before the window is shown.
        rect = self.scene.itemsBoundingRect()
        if rect.isNull() or rect.width() == 0:
            rect = QRectF(-400, -300, 800, 600)
        margin = 60.0
        fit_rect = rect.adjusted(-margin, -margin, margin, margin)
        self.scene.setSceneRect(fit_rect)
        self._fit_rect = fit_rect
        self._fitted = False

        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._fitted:
            self._fitted = True
            self.view.fitInView(self._fit_rect, Qt.AspectRatioMode.KeepAspectRatio)

    def _draw_wires(self):
        # Group pin anchors by net name.
        net_anchors: dict[str, list[QPointF]] = {}
        for comp in self.circuit.components:
            item = self.items[comp.id]
            for pin_name, _net in comp.pins:
                net = comp.pin_net(pin_name)
                net_anchors.setdefault(net, []).append(item.pin_anchor(pin_name))

        wire_pen = QPen(WIRE_COLOR, 1.6)
        for net, anchors in net_anchors.items():
            if len(anchors) == 1:
                dot = QGraphicsEllipseItem(-4, -4, 8, 8)
                dot.setPos(anchors[0])
                dot.setBrush(WIRE_COLOR)
                dot.setPen(Qt.PenStyle.NoPen)
                dot.setZValue(2)
                self.scene.addItem(dot)
            elif len(anchors) == 2:
                line = QGraphicsLineItem(anchors[0].x(), anchors[0].y(), anchors[1].x(), anchors[1].y())
                line.setPen(wire_pen)
                line.setZValue(1)
                self.scene.addItem(line)
            else:
                cx = sum(a.x() for a in anchors) / len(anchors)
                cy = sum(a.y() for a in anchors) / len(anchors)
                centre = QPointF(cx, cy)
                for anchor in anchors:
                    line = QGraphicsLineItem(anchor.x(), anchor.y(), cx, cy)
                    line.setPen(wire_pen)
                    line.setZValue(1)
                    self.scene.addItem(line)
                dot = QGraphicsEllipseItem(-4, -4, 8, 8)
                dot.setPos(centre)
                dot.setBrush(WIRE_COLOR)
                dot.setPen(Qt.PenStyle.NoPen)
                dot.setZValue(2)
                self.scene.addItem(dot)

    def refresh(self):
        try:
            result = solve_circuit(self.circuit, self.states)
        except SolverError as exc:
            for comp in self.circuit.components:
                item = self.items[comp.id]
                closed = self.states.get(comp.id, False)
                item.set_result(None, closed, error=True)
            self.status_label.setText(f"Error: {exc}")
            self.status_label.setStyleSheet(f"color: {ALERT_RED.name()};")
            return

        for comp in self.circuit.components:
            item = self.items[comp.id]
            comp_result = result.components.get(comp.id)
            closed = self.states.get(comp.id, False)
            item.set_result(comp_result, closed, error=False)

        if result.warnings:
            self.status_label.setText("; ".join(result.warnings))
            self.status_label.setStyleSheet(f"color: {ALERT_RED.name()};")
        else:
            self.status_label.setText("OK")
            self.status_label.setStyleSheet("")

    def mouseReleaseEvent(self, event):
        # Window-level safety: release any pressed button even if the
        # pointer was dragged off the item before releasing. The item
        # handler normally clears the button first through the mouse
        # grab, so this only fires for releases the item did not get.
        changed = False
        for comp in self.circuit.components:
            if comp.kind != "button":
                continue
            item = self.items.get(comp.id)
            if item is not None and item.pressed:
                item.pressed = False
                self.states[comp.id] = False
                changed = True
        if changed:
            self.refresh()
            event.accept()
            return
        super().mouseReleaseEvent(event)


def run_ui(circuit, title_text: str = "") -> int:
    app = QApplication.instance() or QApplication([])
    window = MainWindow(circuit, title_text)
    window.show()
    return app.exec()
