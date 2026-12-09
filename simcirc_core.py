"""Core model, validation, solver and layout for simcirc.

This module imports only the standard library plus PyYAML so it can be
imported and tested headlessly without PySide6.
"""

import math
from dataclasses import dataclass

import yaml

# Pin order per type. First pin is left in the UI, second is right.
PIN_ORDER = {
    "battery": ("plus", "minus"),
    "led": ("anode", "cathode"),
    "resistor": ("a", "b"),
    "switch": ("a", "b"),
    "button": ("a", "b"),
}

# Auto id prefixes per type.
ID_PREFIX = {
    "battery": "BAT",
    "led": "LED",
    "resistor": "R",
    "switch": "SW",
    "button": "BTN",
}

# Extra (non common) fields allowed per type.
EXTRA_FIELDS = {
    "battery": {"voltage"},
    "led": {"forward_voltage", "max_current"},
    "resistor": {"ohms"},
    "switch": {"initial"},
    "button": set(),
}

# Required extra fields per type.
REQUIRED_FIELDS = {
    "battery": {"voltage"},
    "led": set(),
    "resistor": {"ohms"},
    "switch": set(),
    "button": set(),
}


class CircuitError(ValueError):
    """Raised when a circuit definition is invalid."""


class SolverError(Exception):
    """Raised when the DC solver cannot solve the circuit."""


@dataclass(frozen=True)
class Component:
    id: str
    kind: str
    pins: tuple[tuple[str, str], ...]
    voltage: float | None = None
    ohms: float | None = None
    forward_voltage: float = 2.0
    max_current: float = 0.02
    initial_closed: bool = False

    def pin_net(self, pin_name: str) -> str:
        for name, net in self.pins:
            if name == pin_name:
                return net
        raise KeyError(pin_name)

    def nets(self) -> tuple[str, str]:
        return (self.pins[0][1], self.pins[1][1])


@dataclass(frozen=True)
class Circuit:
    title: str | None
    components: tuple[Component, ...]

    def net_names(self) -> list[str]:
        seen: list[str] = []
        for comp in self.components:
            for _pin, net in comp.pins:
                if net not in seen:
                    seen.append(net)
        return seen


def _label(index: int, comp_id: str | None = None) -> str:
    if comp_id:
        return f"component {comp_id}"
    return f"component at index {index}"


def _check_number(value, label: str, field: str) -> float:
    if type(value) is bool or not isinstance(value, (int, float)):
        raise CircuitError(f"{label}: {field} must be a number")
    try:
        result = float(value)
    except OverflowError as exc:
        raise CircuitError(f"{label}: {field} must be finite") from exc
    if not math.isfinite(result):
        raise CircuitError(f"{label}: {field} must be finite")
    return result


def parse_circuit(data) -> Circuit:
    """Validate parsed YAML data and return a Circuit.

    Raises CircuitError with messages in the form
    ``component <id or index>: <problem>`` for component problems.
    """
    if not isinstance(data, dict):
        raise CircuitError("circuit: top level must be a mapping")

    allowed_top = {"title", "components"}
    unknown_top = [k for k in data if k not in allowed_top]
    if unknown_top:
        raise CircuitError(f"circuit: unknown top-level key {unknown_top[0]!r}")

    title = data.get("title")
    if "title" in data:
        if not isinstance(title, str) or title.strip() == "":
            raise CircuitError("circuit: title must be a non-empty string")
    else:
        title = None

    if "components" not in data:
        raise CircuitError("circuit: components is required")
    raw_components = data["components"]
    if not isinstance(raw_components, list) or len(raw_components) == 0:
        raise CircuitError("circuit: components must be a non-empty list")

    counters: dict[str, int] = {kind: 0 for kind in PIN_ORDER}
    components: list[Component] = []

    for index, raw in enumerate(raw_components):
        # Determine a label as early as possible for error messages.
        raw_id = raw.get("id") if isinstance(raw, dict) else None
        early_label = _label(index, raw_id if isinstance(raw_id, str) and raw_id.strip() else None)

        if not isinstance(raw, dict):
            raise CircuitError(f"{early_label}: component must be a mapping")

        if "type" not in raw:
            raise CircuitError(f"{early_label}: type is required")
        kind = raw["type"]
        if not isinstance(kind, str) or kind not in PIN_ORDER:
            raise CircuitError(f"{early_label}: unknown type {kind!r}")

        # id handling. Generate when missing.
        if "id" in raw:
            comp_id = raw["id"]
            if not isinstance(comp_id, str) or comp_id.strip() == "":
                raise CircuitError(f"{_label(index)}: id must be a non-empty string")
        else:
            counters[kind] += 1
            comp_id = f"{ID_PREFIX[kind]}{counters[kind]}"
        label = _label(index, comp_id)

        # Field sets are exact.
        allowed_fields = {"id", "type", "pins"} | EXTRA_FIELDS[kind]
        unknown_fields = [k for k in raw if k not in allowed_fields]
        if unknown_fields:
            raise CircuitError(f"{label}: unknown field {unknown_fields[0]!r}")
        missing = [f for f in sorted(REQUIRED_FIELDS[kind]) if f not in raw]
        if missing:
            raise CircuitError(f"{label}: {missing[0]} is required")

        # Pins.
        if "pins" not in raw:
            raise CircuitError(f"{label}: pins is required")
        pins_raw = raw["pins"]
        if not isinstance(pins_raw, dict):
            raise CircuitError(f"{label}: pins must be a mapping")
        expected_pins = PIN_ORDER[kind]
        if set(pins_raw.keys()) != set(expected_pins):
            raise CircuitError(
                f"{label}: pins must be exactly {', '.join(expected_pins)}"
            )
        pin_pairs: list[tuple[str, str]] = []
        for pin_name in expected_pins:
            net = pins_raw[pin_name]
            if not isinstance(net, str) or net.strip() == "":
                raise CircuitError(f"{label}: pin {pin_name} net must be a non-empty string")
            pin_pairs.append((pin_name, net))
        if pin_pairs[0][1] == pin_pairs[1][1]:
            raise CircuitError(f"{label}: pins must name different nets")

        pins = tuple(pin_pairs)

        voltage = None
        ohms = None
        forward_voltage = 2.0
        max_current = 0.02
        initial_closed = False

        if kind == "battery":
            voltage = _check_number(raw["voltage"], label, "voltage")
        elif kind == "led":
            if "forward_voltage" in raw:
                forward_voltage = _check_number(raw["forward_voltage"], label, "forward_voltage")
                if forward_voltage < 0:
                    raise CircuitError(f"{label}: forward_voltage must be at least 0")
            if "max_current" in raw:
                max_current = _check_number(raw["max_current"], label, "max_current")
                if max_current <= 0:
                    raise CircuitError(f"{label}: max_current must be greater than 0")
        elif kind == "resistor":
            ohms = _check_number(raw["ohms"], label, "ohms")
            if ohms <= 0:
                raise CircuitError(f"{label}: ohms must be greater than 0")
        elif kind == "switch":
            if "initial" in raw:
                initial = raw["initial"]
                if initial not in ("open", "closed"):
                    raise CircuitError(f"{label}: initial must be 'open' or 'closed'")
                initial_closed = initial == "closed"

        components.append(
            Component(
                id=comp_id,
                kind=kind,
                pins=pins,
                voltage=voltage,
                ohms=ohms,
                forward_voltage=forward_voltage,
                max_current=max_current,
                initial_closed=initial_closed,
            )
        )

    # Final id uniqueness. Catches explicit duplicates and auto collisions.
    seen_ids: set[str] = set()
    for comp in components:
        if comp.id in seen_ids:
            raise CircuitError(f"component {comp.id}: duplicate id {comp.id!r}")
        seen_ids.add(comp.id)

    return Circuit(title=title, components=tuple(components))


def load_circuit(path) -> Circuit:
    """Load and validate a circuit from a YAML file at path.

    OSError propagates to the caller. Malformed YAML raises CircuitError.
    Invalid UTF-8 also raises CircuitError so the CLI can report it
    without a traceback.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except UnicodeDecodeError as exc:
        raise CircuitError(f"file is not valid UTF-8: {path}") from exc
    try:
        data = yaml.safe_load(text)
    except RecursionError as exc:
        raise CircuitError("invalid YAML: document is nested too deeply") from exc
    except yaml.YAMLError as exc:
        raise CircuitError(f"invalid YAML: {exc}") from exc
    except ValueError as exc:
        # PyYAML raises a plain ValueError for integers with more than
        # 4300 digits. CircuitError is itself a ValueError subclass, but
        # parse_circuit runs below outside this try block, so a
        # CircuitError from validation is never swallowed here.
        raise CircuitError(f"invalid YAML: {exc}") from exc
    return parse_circuit(data)


# ---------------------------------------------------------------------------
# Solver
# ---------------------------------------------------------------------------

R_ON = 0.001
R_LED = 1.0
GMIN = 1e-9
HIGH_CURRENT_A = 5.0


@dataclass(frozen=True)
class ComponentResult:
    component_id: str
    voltage: float
    current: float
    conducting: bool | None
    overcurrent: bool


@dataclass(frozen=True)
class SolveResult:
    node_voltages: dict[str, float]
    components: dict[str, ComponentResult]
    warnings: tuple[str, ...]


def _ground_net(circuit: Circuit) -> str:
    for comp in circuit.components:
        if comp.kind == "battery":
            return comp.pin_net("minus")
    return circuit.net_names()[0]


def _solve_linear(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    n = len(rhs)
    if n == 0:
        return []
    # Augmented copy.
    aug = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        # Partial pivoting.
        pivot_row = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot_row][col]) < 1e-12:
            raise SolverError(
                "circuit cannot be solved (singular matrix), "
                "check for short circuits or floating nets"
            )
        if pivot_row != col:
            aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
        pivot = aug[col][col]
        for r in range(col + 1, n):
            factor = aug[r][col] / pivot
            if factor != 0.0:
                for c in range(col, n + 1):
                    aug[r][c] -= factor * aug[col][c]
    # Back substitution.
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        total = aug[i][n]
        for j in range(i + 1, n):
            total -= aug[i][j] * x[j]
        x[i] = total / aug[i][i]
    return x


def _switch_closed(comp: Component, switch_states) -> bool:
    if switch_states is not None and comp.id in switch_states:
        return bool(switch_states[comp.id])
    if comp.kind == "switch":
        return comp.initial_closed
    return False


def _format_ma(amps: float) -> str:
    return f"{amps * 1000.0:.1f} mA"


def solve_circuit(circuit: Circuit, switch_states=None) -> SolveResult:
    """Solve a circuit with modified nodal analysis.

    switch_states maps switch/button component id to closed-or-open bool.
    Missing ids fall back to defaults. Unknown ids are ignored.
    """
    ground = _ground_net(circuit)
    net_names = circuit.net_names()
    node_index = {}
    for name in net_names:
        if name != ground:
            node_index[name] = len(node_index)
    n_nodes = len(node_index)

    leds = [c for c in circuit.components if c.kind == "led"]
    batteries = [c for c in circuit.components if c.kind == "battery"]

    # LED state iteration.
    led_on: dict[str, bool] = {c.id: True for c in leds}
    seen_states: set[tuple[tuple[str, bool], ...]] = set()
    converged = True
    oscillation_ids: tuple[str, ...] = ()
    solution_nodes: dict[str, float] = {}
    branch_currents: dict[str, float] = {}

    for iteration in range(51):
        state_key = tuple(sorted(led_on.items()))
        if state_key in seen_states:
            converged = False
            oscillation_ids = tuple(c.id for c in leds)
            break
        seen_states.add(state_key)

        # Branch list: batteries always, LEDs when assumed on.
        branches: list[Component] = []
        branches.extend(batteries)
        for comp in leds:
            if led_on[comp.id]:
                branches.append(comp)

        n_branches = len(branches)
        size = n_nodes + n_branches
        matrix = [[0.0] * size for _ in range(size)]
        rhs = [0.0] * size

        # GMIN leakage to ground for every non-ground node.
        for name, idx in node_index.items():
            matrix[idx][idx] += GMIN

        def stamp_conductance(net_a: str, net_b: str, g: float):
            ia = node_index.get(net_a)
            ib = node_index.get(net_b)
            if ia is not None:
                matrix[ia][ia] += g
            if ib is not None:
                matrix[ib][ib] += g
            if ia is not None and ib is not None:
                matrix[ia][ib] -= g
                matrix[ib][ia] -= g

        for comp in circuit.components:
            if comp.kind == "resistor":
                stamp_conductance(comp.pins[0][1], comp.pins[1][1], 1.0 / comp.ohms)
            elif comp.kind in ("switch", "button"):
                if _switch_closed(comp, switch_states):
                    stamp_conductance(comp.pins[0][1], comp.pins[1][1], 1.0 / R_ON)

        # Branch stamps.
        branch_index: dict[str, int] = {}
        for bi, comp in enumerate(branches):
            row = n_nodes + bi
            branch_index[comp.id] = row
            if comp.kind == "battery":
                plus_net = comp.pin_net("plus")
                minus_net = comp.pin_net("minus")
                rhs[row] = comp.voltage
                # Branch unknown is current supplied out of plus. KCL at
                # plus therefore loses that current, so the node column
                # signs are flipped relative to the voltage row, which
                # still reads V(plus) - V(minus) = voltage. This keeps
                # the unknown positive when the battery supplies power.
                node_plus_sign = -1.0
                node_minus_sign = 1.0
                row_plus_sign = 1.0
                row_minus_sign = -1.0
            else:  # LED on
                plus_net = comp.pin_net("anode")
                minus_net = comp.pin_net("cathode")
                rhs[row] = comp.forward_voltage
                matrix[row][row] = -R_LED
                node_plus_sign = 1.0
                node_minus_sign = -1.0
                row_plus_sign = 1.0
                row_minus_sign = -1.0
            ip = node_index.get(plus_net)
            im = node_index.get(minus_net)
            if ip is not None:
                matrix[ip][row] += node_plus_sign
                matrix[row][ip] += row_plus_sign
            if im is not None:
                matrix[im][row] += node_minus_sign
                matrix[row][im] += row_minus_sign

        solution = _solve_linear(matrix, rhs)

        node_volts: dict[str, float] = {ground: 0.0}
        for name, idx in node_index.items():
            node_volts[name] = solution[idx]
        branch_currents = {}
        for comp in branches:
            branch_currents[comp.id] = solution[branch_index[comp.id]]
        solution_nodes = node_volts

        if not leds:
            break

        # Re-evaluate LED states.
        changed = False
        new_on = dict(led_on)
        for comp in leds:
            if led_on[comp.id]:
                current = branch_currents.get(comp.id, 0.0)
                if current <= 1e-12:
                    new_on[comp.id] = False
                    changed = True
            else:
                v_ak = node_volts[comp.pin_net("anode")] - node_volts[comp.pin_net("cathode")]
                if v_ak > comp.forward_voltage + 1e-9:
                    new_on[comp.id] = True
                    changed = True
        if iteration >= 50:
            converged = False
            oscillation_ids = tuple(c.id for c in leds if new_on[c.id] != led_on[c.id]) or tuple(
                c.id for c in leds
            )
            break
        if not changed:
            break
        led_on = new_on
        if iteration == 50:
            converged = False
            oscillation_ids = tuple(c.id for c in leds)

    warnings: list[str] = []
    if not converged:
        ids_text = ", ".join(oscillation_ids) if oscillation_ids else ", ".join(c.id for c in leds)
        warnings.append(f"LED state did not converge ({ids_text})")

    results: dict[str, ComponentResult] = {}
    for comp in circuit.components:
        first_pin, second_pin = PIN_ORDER[comp.kind]
        v_first = solution_nodes.get(comp.pin_net(first_pin), 0.0)
        v_second = solution_nodes.get(comp.pin_net(second_pin), 0.0)
        voltage = v_first - v_second

        conducting: bool | None = None
        overcurrent = False
        current = 0.0

        if comp.kind == "battery":
            current = branch_currents.get(comp.id, 0.0)
            if abs(current) > HIGH_CURRENT_A:
                warnings.append(
                    f"{comp.id} high current: {current:.1f} A, possible short circuit"
                )
        elif comp.kind == "resistor":
            current = voltage / comp.ohms
        elif comp.kind in ("switch", "button"):
            if _switch_closed(comp, switch_states):
                current = voltage / R_ON
            else:
                current = 0.0
        elif comp.kind == "led":
            conducting = bool(led_on.get(comp.id, False))
            if conducting:
                current = branch_currents.get(comp.id, 0.0)
            else:
                current = 0.0
            if conducting and current > comp.max_current:
                overcurrent = True
                warnings.append(
                    f"{comp.id} overcurrent: {_format_ma(current)} exceeds "
                    f"{_format_ma(comp.max_current)} limit"
                )

        results[comp.id] = ComponentResult(
            component_id=comp.id,
            voltage=voltage,
            current=current,
            conducting=conducting,
            overcurrent=overcurrent,
        )

    return SolveResult(
        node_voltages=dict(solution_nodes),
        components=results,
        warnings=tuple(warnings),
    )


# ---------------------------------------------------------------------------
# Auto-layout: BFS ordering on a ring
# ---------------------------------------------------------------------------


def layout_circuit(circuit: Circuit) -> dict[str, tuple[float, float]]:
    comps = list(circuit.components)
    n = len(comps)
    if n == 0:
        return {}
    if n == 1:
        return {comps[0].id: (0.0, 0.0)}

    # Neighbours: components sharing any net, in file order.
    comp_nets = {c.id: {net for _pin, net in c.pins} for c in comps}
    neighbours: dict[str, list[str]] = {}
    for comp in comps:
        lst = []
        for other in comps:
            if other.id == comp.id:
                continue
            if comp_nets[comp.id] & comp_nets[other.id]:
                lst.append(other.id)
        neighbours[comp.id] = lst

    # Start at first battery if any, else first component.
    start_id = comps[0].id
    for comp in comps:
        if comp.kind == "battery":
            start_id = comp.id
            break

    order: list[str] = []
    visited: set[str] = {start_id}
    queue: list[str] = [start_id]
    qi = 0
    while qi < len(queue):
        current = queue[qi]
        qi += 1
        order.append(current)
        for nb in neighbours[current]:
            if nb not in visited:
                visited.add(nb)
                queue.append(nb)
    for comp in comps:
        if comp.id not in visited:
            order.append(comp.id)
            visited.add(comp.id)

    rx = max(300.0, 70.0 * n)
    ry = 0.62 * rx
    result: dict[str, tuple[float, float]] = {}
    for i, comp_id in enumerate(order):
        angle = -math.pi / 2.0 + 2.0 * math.pi * i / n
        result[comp_id] = (rx * math.cos(angle), ry * math.sin(angle))
    return result

