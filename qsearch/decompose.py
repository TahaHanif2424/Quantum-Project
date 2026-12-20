"""Decomposition of multi-controlled gates and resource counting.

Two lowering steps, both exact:

* `to_toffoli`: every multi-controlled X/Z becomes X conjugations for open
  (value-0) controls, H conjugation for Z, and a V-chain of Toffolis using
  k-2 clean ancillas (Nielsen and Chuang, Fig. 4.10): 2k-3 Toffolis for k >= 3.
* `to_clifford_t`: every Toffoli becomes the standard 6-CNOT, 7-T, 2-H circuit.

`cancel_adjacent` then removes neighbouring gate pairs that multiply to the
identity (X X, H H, T Tdg, identical Toffolis, ...). Between consecutive QROM
entries this removes the shared part of the address-decoding V-chains, the
same saving that motivates unary-iteration QROM.
"""
from __future__ import annotations

from .circuit import Circuit, Gate


def _max_controls(gates: list[Gate]) -> int:
    return max((len(g.controls) for g in gates), default=0)


def mcx_vchain(controls: list[int], target: int, anc: list[int]) -> list[Gate]:
    """X on target controlled by all `controls` (value 1), using clean ancillas."""
    k = len(controls)
    if k <= 2:
        return [Gate("x", target, tuple(controls))]
    if len(anc) < k - 2:
        raise ValueError(f"MCX with {k} controls needs {k - 2} ancillas, got {len(anc)}")
    chain = [Gate("x", anc[0], (controls[0], controls[1]))]
    for i in range(2, k - 1):
        chain.append(Gate("x", anc[i - 1], (anc[i - 2], controls[i])))
    return chain + [Gate("x", target, (anc[k - 3], controls[k - 1]))] + chain[::-1]


def lower_gate(g: Gate, anc: list[int]) -> list[Gate]:
    if not g.controls:
        return [g]
    if g.name not in ("x", "z"):
        raise ValueError(f"cannot lower controlled {g.name}")
    # Most significant qubit first: consecutive QROM addresses differ in the low
    # bits, so their V-chains share a prefix that cancel_adjacent removes.
    pairs = sorted(zip(g.controls, g.ctrl_state), reverse=True)
    ctrls = [c for c, _ in pairs]
    flips = [Gate("x", c) for c, v in pairs if v == 0]
    core = mcx_vchain(ctrls, g.target, anc)
    if g.name == "z":
        core = [Gate("h", g.target)] + core + [Gate("h", g.target)]
    return flips + core + flips


def toffoli_clifford_t(c1: int, c2: int, t: int) -> list[Gate]:
    """Standard exact Toffoli: 2 H, 6 CX, 7 T/Tdg (Nielsen and Chuang, Fig. 4.9)."""
    G = Gate
    return [
        G("h", t),
        G("x", t, (c2,)), G("tdg", t),
        G("x", t, (c1,)), G("t", t),
        G("x", t, (c2,)), G("tdg", t),
        G("x", t, (c1,)), G("t", c2), G("t", t), G("h", t),
        G("x", c2, (c1,)), G("t", c1), G("tdg", c2),
        G("x", c2, (c1,)),
    ]


def cancel_adjacent(gates: list[Gate], num_qubits: int) -> list[Gate]:
    """Remove pairs g, g^-1 with nothing in between on any of their qubits (repeats until stable)."""
    out: list[Gate | None] = []
    stacks: list[list[int]] = [[] for _ in range(num_qubits)]
    for g in gates:
        qs = g.qubits
        tops = {stacks[q][-1] if stacks[q] else -1 for q in qs}
        if len(tops) == 1:
            i = tops.pop()
            if i >= 0:
                h = out[i]
                if set(h.qubits) == set(qs) and h.key() == g.inverse().key():
                    out[i] = None
                    for q in qs:
                        stacks[q].pop()
                    continue
        out.append(g)
        for q in qs:
            stacks[q].append(len(out) - 1)
    return [g for g in out if g is not None]


def to_toffoli(circ: Circuit, cancel: bool = True) -> Circuit:
    need = max(0, _max_controls(circ.gates) - 2)
    new = circ.copy_empty()
    anc = new.add_register("anc", need) if need else []
    gates = []
    for g in circ.gates:
        gates += lower_gate(g, anc)
    if cancel:
        gates = cancel_adjacent(gates, new.num_qubits)
    new.gates = gates
    return new


def to_clifford_t(circ: Circuit, cancel: bool = True) -> Circuit:
    """Lower to {H, X, Z, CX, T, Tdg} (via `to_toffoli` if needed)."""
    circ = to_toffoli(circ, cancel)  # no-op on a circuit already at Toffoli level
    new = circ.copy_empty()
    gates = []
    for g in circ.gates:
        if g.name == "x" and len(g.controls) == 2:
            gates += toffoli_clifford_t(g.controls[0], g.controls[1], g.target)
        else:
            gates.append(g)
    if cancel:
        gates = cancel_adjacent(gates, new.num_qubits)
    new.gates = gates
    return new


def resources(circ: Circuit) -> dict:
    counts = dict(sorted(circ.counts().items()))
    two_q = sum(v for k, v in counts.items() if k.startswith("c") and not k.startswith("cc"))
    return {
        "qubits": circ.num_qubits,
        "registers": {k: len(v) for k, v in circ.registers.items()},
        "depth": circ.depth(),
        "gates": len(circ.gates),
        "counts": counts,
        "two_qubit": two_q,
        "t_count": counts.get("t", 0) + counts.get("tdg", 0),
    }
