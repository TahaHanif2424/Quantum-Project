"""Criterion-driven Grover oracle and diffuser, built gate by gate.

Register layout (qubit 0 first):

    idx    n qubits    record index x (the search register)
    <f>    b_f qubits  one attribute register per field the query uses
    c      m qubits    one clause bit per criterion
    sel    1 qubit     QROM address-decoding ancilla

Phase oracle O_f |x>|0> = (-1)^f(x) |x>|0>:

    1. QROM load:  for every record x, flip `sel` iff idx == x, copy the
       record's attribute bits into the attribute registers with CX from
       `sel`, flip `sel` back. Afterwards the registers hold attr(x).
    2. Clauses:    clause j <- [attr satisfies criterion j], as an XOR of
       disjoint cubes (one controlled-X per cube, mutually exclusive so XOR = OR).
    3. Phase:      multi-controlled Z on the m clause bits = (-1)^(c1 AND ... AND cm).
    4. Uncompute:  steps 2 and 1 in reverse, returning every ancilla to |0>.

The oracle never sees the answer: it only sees attribute bits loaded from the
database and the criteria, exactly the information the classical predicate uses.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .circuit import Circuit, Gate, inverse_gates
from .database import FIELD_ORDER, FIELDS, Criterion, Record


def index_bits(x: int, n: int) -> tuple[int, ...]:
    return tuple((x >> i) & 1 for i in range(n))


def disjoint_cubes(codes: set[int], bits: int, top: int | None = None) -> list[dict[int, int]]:
    """Cover `codes` (subset of 0..2**bits-1) by disjoint cubes via Shannon splits.

    A cube is {bit position: required value}; positions missing are don't-cares.
    Splitting on the most significant bit first turns ranges such as
    `age <= 21` into one or two cubes.
    """
    if top is None:
        top = bits - 1
    full = 2 ** (top + 1)
    if len(codes) == 0:
        return []
    if len(codes) == full:
        return [{}]
    half = full // 2
    lo = {c for c in codes if c < half}
    hi = {c - half for c in codes if c >= half}
    cubes = []
    for val, sub in ((0, lo), (1, hi)):
        for cube in disjoint_cubes(sub, bits, top - 1):
            cube = dict(cube)
            cube[top] = val
            cubes.append(cube)
    return cubes


@dataclass
class SearchProblem:
    db: list[Record]
    criteria: list[Criterion]

    def __post_init__(self):
        if not self.criteria:
            raise ValueError("at least one criterion is required")
        self.N = len(self.db)
        self.n = int(math.log2(self.N))
        if 2**self.n != self.N:
            raise ValueError("database size must be a power of two")
        used = {c.field for c in self.criteria}
        self.fields = [f for f in FIELD_ORDER if f in used]

    # -- layout ---------------------------------------------------------
    def new_circuit(self) -> Circuit:
        c = Circuit()
        c.add_register("idx", self.n)
        for f in self.fields:
            c.add_register(f, FIELDS[f].bits)
        c.add_register("c", len(self.criteria))
        c.add_register("sel", 1)
        return c

    # -- oracle pieces ----------------------------------------------------
    def qrom_gates(self, circ: Circuit) -> list[Gate]:
        idx = circ.registers["idx"]
        sel = circ.registers["sel"][0]
        gates: list[Gate] = []
        for rec in self.db:
            ones = []
            for f in self.fields:
                code = rec.code(f)
                reg = circ.registers[f]
                ones += [reg[b] for b in range(FIELDS[f].bits) if (code >> b) & 1]
            if not ones:
                continue  # all-zero attributes: nothing to load
            addr = Gate("x", sel, tuple(idx), index_bits(rec.index, self.n))
            if len(ones) == 1:  # load the single bit directly
                gates.append(Gate("x", ones[0], tuple(idx), index_bits(rec.index, self.n)))
                continue
            gates.append(addr)
            gates += [Gate("x", q, (sel,)) for q in ones]
            gates.append(addr)
        return gates

    def clause_gates(self, circ: Circuit) -> list[Gate]:
        gates: list[Gate] = []
        for j, crit in enumerate(self.criteria):
            clause = circ.registers["c"][j]
            reg = circ.registers[crit.field]
            bits = FIELDS[crit.field].bits
            allowed = set(crit.allowed_codes())
            complement = set(range(2**bits)) - allowed
            cubes = disjoint_cubes(allowed, bits)
            comp_cubes = disjoint_cubes(complement, bits)
            negate = len(comp_cubes) + 1 < len(cubes)
            for cube in comp_cubes if negate else cubes:
                ctrls = tuple(reg[b] for b in sorted(cube, reverse=True))
                state = tuple(cube[b] for b in sorted(cube, reverse=True))
                gates.append(Gate("x", clause, ctrls, state))
            if negate:
                gates.append(Gate("x", clause))
        return gates

    def phase_gates(self, circ: Circuit) -> list[Gate]:
        c = circ.registers["c"]
        return [Gate("z", c[-1], tuple(c[:-1]))]

    def oracle(self, circ: Circuit | None = None) -> Circuit:
        circ = circ or self.new_circuit()
        load = self.qrom_gates(circ)
        clauses = self.clause_gates(circ)
        circ.section("QROM load")
        circ.extend(load)
        circ.section("clauses")
        circ.extend(clauses)
        circ.section("phase")
        circ.extend(self.phase_gates(circ))
        circ.section("uncompute")
        circ.extend(inverse_gates(clauses))
        circ.extend(inverse_gates(load))
        return circ

    def marking_circuit(self) -> Circuit:
        """Compute half only (QROM + clauses): leaves attr(x) and clause bits set."""
        circ = self.new_circuit()
        circ.extend(self.qrom_gates(circ))
        circ.extend(self.clause_gates(circ))
        return circ

    def diffuser(self, circ: Circuit | None = None) -> Circuit:
        """H^n X^n (multi-controlled Z) X^n H^n = -(2|s><s| - I) on the index register."""
        circ = circ or self.new_circuit()
        idx = circ.registers["idx"]
        circ.section("diffuser")
        for q in idx:
            circ.h(q)
        for q in idx:
            circ.x(q)
        circ.z(idx[-1], idx[:-1])
        for q in idx:
            circ.x(q)
        for q in idx:
            circ.h(q)
        return circ

    def grover_iteration(self) -> Circuit:
        circ = self.oracle()
        return self.diffuser(circ)

    def compiled_iteration(self):
        """Fused simulator program for one Grover iteration (built once, cached)."""
        if getattr(self, "_program", None) is None:
            from .sim import compile_gates

            self._program = compile_gates(self.grover_iteration())
        return self._program

    def grover_circuit(self, k: int) -> Circuit:
        """Full search circuit: uniform superposition, then k Grover iterations."""
        circ = self.new_circuit()
        circ.section("H^n")
        for q in circ.registers["idx"]:
            circ.h(q)
        it = self.grover_iteration()
        for i in range(k):
            off = len(circ.gates)
            circ.gates += it.gates
            circ.sections += [(off + j, f"{label} [{i + 1}]") for j, label in it.sections]
        return circ
