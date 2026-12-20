"""Minimal gate-list circuit representation with named registers.

A gate is a single-qubit operation `name` on `target`, optionally controlled on
`controls`, each control firing when its qubit equals the matching entry of
`ctrl_state` (1 = filled dot, 0 = open dot). So CX, Toffoli and every
multi-controlled X/Z are all `Gate("x" | "z", ...)` with 1, 2 or k controls.
Qubit 0 is the least significant bit of a basis-state index.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

SELF_INVERSE = {"h", "x", "z"}
INVERSE_NAME = {"t": "tdg", "tdg": "t", "s": "sdg", "sdg": "s"}


@dataclass(frozen=True)
class Gate:
    name: str
    target: int
    controls: tuple[int, ...] = ()
    ctrl_state: tuple[int, ...] = ()

    def __post_init__(self):
        if not self.ctrl_state and self.controls:
            object.__setattr__(self, "ctrl_state", (1,) * len(self.controls))
        if len(self.ctrl_state) != len(self.controls):
            raise ValueError("ctrl_state length must match controls")
        if self.target in self.controls or len(set(self.controls)) != len(self.controls):
            raise ValueError(f"repeated qubit in gate {self}")

    @property
    def qubits(self) -> tuple[int, ...]:
        return self.controls + (self.target,)

    def inverse(self) -> "Gate":
        if self.name in SELF_INVERSE:
            return self
        return Gate(INVERSE_NAME[self.name], self.target, self.controls, self.ctrl_state)

    def kind(self) -> str:
        """Type label used for gate counts: h, x, cx, ccx, mcx3, cz, mcz4, t, ..."""
        k = len(self.controls)
        if k == 0:
            return self.name
        if k == 1:
            return "c" + self.name
        if k == 2:
            return "cc" + self.name
        return f"mc{self.name}{k}"

    def key(self):
        return (self.name, self.target, tuple(sorted(zip(self.controls, self.ctrl_state))))


@dataclass
class Circuit:
    num_qubits: int = 0
    gates: list[Gate] = field(default_factory=list)
    registers: dict[str, list[int]] = field(default_factory=dict)
    sections: list[tuple[int, str]] = field(default_factory=list)  # (first gate index, label)

    # -- construction ---------------------------------------------------
    def add_register(self, name: str, size: int) -> list[int]:
        qs = list(range(self.num_qubits, self.num_qubits + size))
        self.registers[name] = qs
        self.num_qubits += size
        return qs

    def append(self, gate: Gate) -> None:
        for q in gate.qubits:
            if not 0 <= q < self.num_qubits:
                raise ValueError(f"qubit {q} outside circuit of {self.num_qubits} qubits")
        self.gates.append(gate)

    def h(self, q):
        self.append(Gate("h", q))

    def x(self, q, controls=(), ctrl_state=()):
        self.append(Gate("x", q, tuple(controls), tuple(ctrl_state)))

    def z(self, q, controls=(), ctrl_state=()):
        self.append(Gate("z", q, tuple(controls), tuple(ctrl_state)))

    def section(self, label: str) -> None:
        self.sections.append((len(self.gates), label))

    def extend(self, gates) -> None:
        for g in gates:
            self.append(g)

    def copy_empty(self) -> "Circuit":
        return Circuit(self.num_qubits, [], {k: list(v) for k, v in self.registers.items()}, [])

    def qubit_labels(self) -> list[str]:
        labels = [f"q{i}" for i in range(self.num_qubits)]
        for name, qs in self.registers.items():
            for j, q in enumerate(qs):
                labels[q] = f"{name}{j}" if len(qs) > 1 else name
        return labels

    # -- analysis -------------------------------------------------------
    def counts(self) -> Counter:
        return Counter(g.kind() for g in self.gates)

    def depth(self) -> int:
        level = [0] * self.num_qubits
        for g in self.gates:
            d = max(level[q] for q in g.qubits) + 1
            for q in g.qubits:
                level[q] = d
        return max(level, default=0)


def inverse_gates(gates: list[Gate]) -> list[Gate]:
    return [g.inverse() for g in reversed(gates)]
