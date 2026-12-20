"""Statevector simulators for gate lists.

Two exact implementations of the same semantics:

* `apply_gate` / `run` (reference): one gate at a time. The state is viewed as
  a q-dimensional (2, ..., 2) tensor and a gate with k controls touches only
  the 2**(q-k) amplitudes whose controls hold the required values.
* `compile_gates` / `Program` (fused): every maximal run of classical gates
  (X with any controls, which permute basis states, and diagonal Z/S/T with any
  controls, which only add phases) is folded into one gather index and one
  phase vector by tracking basis labels through the run. A run of
  uncontrolled single-qubit gates on distinct low qubits (the H layers on the
  index register) becomes one small dense matrix applied with a matmul; any
  other single-qubit gate is its own step. The tests check both paths agree,
  and against dense matrices.
"""
from __future__ import annotations

import numpy as np

from .circuit import Circuit, Gate

INV_SQRT2 = 1 / np.sqrt(2)
MATRICES = {
    "h": np.array([[1, 1], [1, -1]], dtype=complex) * INV_SQRT2,
    "x": np.array([[0, 1], [1, 0]], dtype=complex),
    "z": np.array([[1, 0], [0, -1]], dtype=complex),
    "s": np.diag([1, 1j]),
    "sdg": np.diag([1, -1j]),
    "t": np.diag([1, np.exp(1j * np.pi / 4)]),
    "tdg": np.diag([1, np.exp(-1j * np.pi / 4)]),
}


def zero_state(num_qubits: int) -> np.ndarray:
    psi = np.zeros(2**num_qubits, dtype=complex)
    psi[0] = 1.0
    return psi


def basis_state(num_qubits: int, index: int) -> np.ndarray:
    psi = np.zeros(2**num_qubits, dtype=complex)
    psi[index] = 1.0
    return psi


DIAGONAL = ("z", "s", "sdg", "t", "tdg")


def _apply_1q(psi: np.ndarray, u: np.ndarray, q: int, num_qubits: int) -> None:
    v = psi.reshape(2 ** (num_qubits - q - 1), 2, 2**q)
    a = v[:, 0, :].copy()
    b = v[:, 1, :].copy()
    v[:, 0, :] = u[0, 0] * a + u[0, 1] * b
    v[:, 1, :] = u[1, 0] * a + u[1, 1] * b


def apply_gate(psi: np.ndarray, gate: Gate, num_qubits: int) -> np.ndarray:
    """Apply one gate in place and return the same array."""
    if not gate.controls:
        _apply_1q(psi, MATRICES[gate.name], gate.target, num_qubits)
        return psi
    t = psi.reshape((2,) * num_qubits)
    axis = lambda q: num_qubits - 1 - q  # noqa: E731  (qubit 0 is the last tensor axis)
    sl = [slice(None)] * num_qubits
    for c, v in zip(gate.controls, gate.ctrl_state):
        sl[axis(c)] = v
    s0, s1 = list(sl), list(sl)
    s0[axis(gate.target)] = 0
    s1[axis(gate.target)] = 1
    s0, s1 = tuple(s0), tuple(s1)
    name = gate.name
    if name == "x":
        a = t[s0].copy()
        t[s0] = t[s1]
        t[s1] = a
    elif name in DIAGONAL:
        t[s1] *= MATRICES[name][1, 1]
    elif name == "h":
        a = t[s0].copy()
        b = t[s1]
        t[s0] = (a + b) * INV_SQRT2
        t[s1] = (a - b) * INV_SQRT2
    else:
        raise ValueError(f"unsupported gate {name}")
    return psi


def run(circuit: Circuit | list[Gate], psi: np.ndarray, num_qubits: int | None = None) -> np.ndarray:
    gates = circuit.gates if isinstance(circuit, Circuit) else circuit
    n = circuit.num_qubits if isinstance(circuit, Circuit) else num_qubits
    for g in gates:
        apply_gate(psi, g, n)
    return psi


def _mask(qubits, values) -> tuple[int, int]:
    mask = val = 0
    for q, v in zip(qubits, values):
        mask |= 1 << q
        val |= v << q
    return mask, val


def _fuse(block: list[Gate], num_qubits: int):
    """Fold a run of X-type and diagonal gates into (gather index, phase or None).

    Applying the run maps psi to phase * psi[lab]: walking the gates backwards,
    `lab` follows each output basis label to the input label it came from.
    """
    if num_qubits > 30:
        raise ValueError("fused simulator supports at most 30 qubits")
    lab = np.arange(2**num_qubits, dtype=np.int32)
    tmp = np.empty_like(lab)
    phase = None
    for g in reversed(block):
        if g.name == "x":
            mask, val = _mask(g.controls, g.ctrl_state)
            np.bitwise_and(lab, mask, out=tmp)
            lab[tmp == val] ^= 1 << g.target
        else:
            mask, val = _mask(g.controls + (g.target,), g.ctrl_state + (1,))
            if phase is None:
                phase = np.ones(2**num_qubits, dtype=complex)
            phase[(lab & mask) == val] *= MATRICES[g.name][1, 1]
    return lab, phase


LOW_LAYER_MAX = 7  # fuse 1-qubit layers acting only on qubits < 7


def _layer_matrix(layer: list[Gate]) -> tuple[np.ndarray, int]:
    width = max(g.target for g in layer) + 1
    u = np.ones((1, 1), dtype=complex)
    mats = {g.target: MATRICES[g.name] for g in layer}
    for q in reversed(range(width)):  # kron order: most significant qubit first
        u = np.kron(u, mats.get(q, np.eye(2)))
    return u, width


class Program:
    """A gate list compiled for repeated fused simulation."""

    def __init__(self, gates: list[Gate], num_qubits: int):
        self.num_qubits = num_qubits
        self.steps = []
        block: list[Gate] = []
        layer: list[Gate] = []

        def flush_block():
            if block:
                self.steps.append(("fused", *_fuse(block, num_qubits)))
                block.clear()

        def flush_layer():
            if layer:
                u, width = _layer_matrix(layer)
                self.steps.append(("low", u.T.copy(), width))
                layer.clear()

        for g in gates:
            if g.name == "x" or g.name in DIAGONAL:
                flush_layer()
                block.append(g)
                continue
            if g.controls:
                raise ValueError(f"fused simulator has no controlled {g.name}")
            flush_block()
            if g.target < LOW_LAYER_MAX:
                if any(h.target == g.target for h in layer):
                    flush_layer()
                layer.append(g)
            else:
                flush_layer()
                self.steps.append(("1q", MATRICES[g.name], g.target))
        flush_block()
        flush_layer()

    def run(self, psi: np.ndarray) -> np.ndarray:
        for step in self.steps:
            kind = step[0]
            if kind == "fused":
                psi = psi[step[1]]
                if step[2] is not None:
                    psi *= step[2]
            elif kind == "low":
                psi = (psi.reshape(-1, 2 ** step[2]) @ step[1]).reshape(-1)
            else:
                _apply_1q(psi, step[1], step[2], self.num_qubits)
        return psi


def compile_gates(circuit: Circuit) -> Program:
    return Program(circuit.gates, circuit.num_qubits)


def dense_unitary(gates: list[Gate], num_qubits: int) -> np.ndarray:
    """Full 2**q x 2**q matrix of a gate list, column j = circuit applied to |j>."""
    dim = 2**num_qubits
    u = np.zeros((dim, dim), dtype=complex)
    for j in range(dim):
        u[:, j] = run(gates, basis_state(num_qubits, j), num_qubits)
    return u


def register_probabilities(psi: np.ndarray, n_low: int) -> tuple[np.ndarray, float]:
    """Probabilities of the low `n_low` qubits given every other qubit is |0>.

    Returns (p, leak) where leak is the total probability found with any
    higher (ancilla) qubit not equal to 0; for a correct uncomputation it is ~0.
    """
    probs = np.abs(psi) ** 2
    p = probs[: 2**n_low].copy()
    return p, float(max(probs.sum() - p.sum(), 0.0))
