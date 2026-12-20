import itertools
import math

import numpy as np
import pytest

from qsearch import decompose, grover, sim
from qsearch.circuit import Circuit, Gate
from qsearch.database import (FIELDS, Criterion, generate_database, matching_indices, parse_criterion,
                              predicate)
from qsearch.engine import search
from qsearch.oracle import SearchProblem, disjoint_cubes
from qsearch.queries import EXPECTED, QUERIES, criteria

RNG = np.random.default_rng(1234)


# ---------------------------------------------------------------- helpers
def gate_matrix(g: Gate, nq: int) -> np.ndarray:
    """Dense matrix of one gate built from projectors and Kronecker products."""
    P = [np.diag([1, 0]).astype(complex), np.diag([0, 1]).astype(complex)]
    I2 = np.eye(2)

    def kron_all(ops):  # ops[q] for qubit q, qubit 0 least significant
        out = np.ones((1, 1), dtype=complex)
        for q in reversed(range(nq)):
            out = np.kron(out, ops.get(q, I2))
        return out

    on = {c: P[v] for c, v in zip(g.controls, g.ctrl_state)}
    active = kron_all({**on, g.target: sim.MATRICES[g.name]})
    if not g.controls:
        return active
    # identity on the complement of "all controls satisfied"
    total = np.eye(2**nq, dtype=complex) - kron_all(on)
    return total + active


def random_gates(nq, count, names=("h", "x", "z", "t", "tdg", "s"), max_ctrl=3):
    gates = []
    for _ in range(count):
        name = names[RNG.integers(len(names))]
        qs = RNG.permutation(nq)
        k = 0 if name not in ("x", "z") else int(RNG.integers(0, min(max_ctrl, nq - 1) + 1))
        gates.append(Gate(name, int(qs[0]), tuple(int(q) for q in qs[1:k + 1]),
                          tuple(int(v) for v in RNG.integers(0, 2, k))))
    return gates


def random_state(nq):
    v = RNG.normal(size=2**nq) + 1j * RNG.normal(size=2**nq)
    return v / np.linalg.norm(v)


def classical_eval(gates, bits: int) -> int:
    """Run X-type gates on a classical bit string (used for the marking circuit)."""
    for g in gates:
        assert g.name == "x"
        if all(((bits >> c) & 1) == v for c, v in zip(g.controls, g.ctrl_state)):
            bits ^= 1 << g.target
    return bits


# ---------------------------------------------------------------- simulator
@pytest.mark.parametrize("name", ["h", "x", "z", "s", "sdg", "t", "tdg"])
def test_single_qubit_gates_match_dense(name):
    for q in range(3):
        g = Gate(name, q)
        psi = random_state(3)
        out = sim.apply_gate(psi.copy(), g, 3)
        assert np.allclose(out, gate_matrix(g, 3) @ psi)


@pytest.mark.parametrize("k", [1, 2, 3])
@pytest.mark.parametrize("name", ["x", "z"])
def test_controlled_gates_with_mixed_polarity_match_dense(name, k):
    nq = 4
    for ctrl in itertools.permutations(range(nq), k + 1):
        for state in itertools.product((0, 1), repeat=k):
            g = Gate(name, ctrl[0], ctrl[1:], state)
            psi = random_state(nq)
            assert np.allclose(sim.apply_gate(psi.copy(), g, nq), gate_matrix(g, nq) @ psi)


def test_fused_program_matches_reference_simulator():
    for nq in (3, 5, 9):
        gates = random_gates(nq, 120)
        psi = random_state(nq)
        ref = sim.run(gates, psi.copy(), nq)
        fused = sim.Program(gates, nq).run(psi.copy())
        assert np.allclose(fused, ref, atol=1e-12)


def test_dense_unitary_is_unitary():
    u = sim.dense_unitary(random_gates(4, 40), 4)
    assert np.allclose(u.conj().T @ u, np.eye(16))


# ---------------------------------------------------------------- decomposition
def test_toffoli_clifford_t_is_exact():
    target = gate_matrix(Gate("x", 2, (0, 1)), 3)
    got = sim.dense_unitary(decompose.toffoli_clifford_t(0, 1, 2), 3)
    assert np.allclose(got, target)  # equal, not just up to global phase
    counts = Circuit(3, decompose.toffoli_clifford_t(0, 1, 2)).counts()
    assert counts["cx"] == 6 and counts["t"] + counts["tdg"] == 7 and counts["h"] == 2


@pytest.mark.parametrize("k", [3, 4, 5, 6])
def test_vchain_mcx_on_every_basis_state(k):
    controls, target, anc = list(range(k)), k, list(range(k + 1, 2 * k - 1))
    gates = decompose.mcx_vchain(controls, target, anc)
    assert len(gates) == 2 * k - 3
    for bits in range(2 ** (k + 1)):  # ancillas start clean
        out = classical_eval(gates, bits)
        expect = bits ^ (1 << target) if all((bits >> c) & 1 for c in controls) else bits
        assert out == expect


@pytest.mark.parametrize("name", ["x", "z"])
def test_lowered_gate_equals_original_including_open_controls(name):
    nq_main = 5  # 4 controls + target; 2 ancillas
    g = Gate(name, 4, (0, 1, 2, 3), (1, 0, 1, 0))
    lowered = decompose.lower_gate(g, [5, 6])
    lowered_ct = []
    for h in lowered:
        lowered_ct += (decompose.toffoli_clifford_t(*h.controls, h.target)
                       if len(h.controls) == 2 else [h])
    for gl in (lowered, lowered_ct):
        for x in range(2**nq_main):  # ancillas (qubits 5, 6) start in |0>
            psi = sim.basis_state(7, x)
            out = sim.run(gl, psi, 7)
            expect = np.zeros(2**7, dtype=complex)
            expect[: 2**nq_main] = gate_matrix(g, nq_main)[:, x]
            assert np.allclose(out, expect)


def test_cancel_adjacent_preserves_unitary_and_removes_pairs():
    base = random_gates(4, 30, max_ctrl=2)
    noisy = []
    for g in base:
        noisy.append(g)
        if RNG.random() < 0.4:
            noisy += [g.inverse(), g]  # g g^-1 g == g
    out = decompose.cancel_adjacent(noisy, 4)
    assert len(out) <= len(base)
    assert np.allclose(sim.dense_unitary(out, 4), sim.dense_unitary(base, 4))


# ---------------------------------------------------------------- database / criteria
def test_database_is_reproducible():
    assert generate_database(32, 420) == generate_database(32, 420)
    assert generate_database(32, 420) != generate_database(32, 421)
    db = generate_database(16)
    for r in db:  # every attribute is encodable losslessly
        for f in FIELDS.values():
            assert f.decode(r.code(f.name)) == r.value(f.name)


def test_parse_criterion():
    assert parse_criterion("dept=cs") == Criterion("dept", "=", "CS")
    assert parse_criterion("gpa >= 3.5") == Criterion("gpa", ">=", 3.5)
    assert parse_criterion("age<21") == Criterion("age", "<", 21)
    assert parse_criterion("eligible=yes") == Criterion("eligible", "=", True)
    assert parse_criterion("dept in CS,EE") == Criterion("dept", "in", ("CS", "EE"))
    with pytest.raises(ValueError):
        parse_criterion("salary>3")


def test_disjoint_cubes_cover_exactly():
    for subset in range(2**8):
        codes = {c for c in range(8) if (subset >> c) & 1}
        cubes = disjoint_cubes(codes, 3)
        hits = [sum(all(((c >> b) & 1) == v for b, v in cube.items()) for cube in cubes) for c in range(8)]
        assert all(h == (1 if c in codes else 0) for c, h in enumerate(hits))  # covered once, disjoint


def test_benchmark_queries_have_expected_matches():
    for N, qs in QUERIES.items():
        db = generate_database(N)
        for name, q in qs.items():
            assert len(q) >= 3
            assert matching_indices(db, criteria(q)) == EXPECTED[N][name]


# ---------------------------------------------------------------- oracle == classical predicate
def all_test_queries():
    out = [(N, q) for N, qs in QUERIES.items() for q in qs.values()]
    out += [(16, ["dept in CS,Math", "gpa<3.0", "age!=19"]),
            (16, ["gpa>=2.0", "age<=25", "eligible=no"]),  # first two criteria always true
            (32, ["dept!=Physics", "gpa>3.0", "age>18", "age<23"]),  # two criteria on one field
            (32, ["age<18", "dept=CS", "eligible=yes"]),  # impossible criterion
            (8, ["dept=CS", "eligible=yes", "gpa>=3.0"])]
    rng = np.random.default_rng(99)
    ops = {"dept": ["=", "!="], "gpa": [">=", "<=", "<", ">"], "age": ["<=", ">=", "=", "<"], "eligible": ["="]}
    vals = {"dept": ["CS", "EE", "Math", "Physics"], "gpa": ["2.5", "3.0", "3.25", "3.5"],
            "age": ["19", "20", "21", "22"], "eligible": ["yes", "no"]}
    for _ in range(12):
        fields = rng.choice(list(ops), size=3, replace=False)
        out.append((int(rng.choice([16, 32])),
                    [f"{f}{rng.choice(ops[f])}{rng.choice(vals[f])}" for f in fields]))
    return out


@pytest.mark.parametrize("N,texts", all_test_queries())
def test_marking_circuit_marks_exactly_the_classical_matches(N, texts):
    db = generate_database(N)
    crit = criteria(texts)
    problem = SearchProblem(db, crit)
    circ = problem.marking_circuit()
    regs = circ.registers
    for rec in db:
        out = classical_eval(circ.gates, rec.index)
        read = lambda qs: sum(((out >> q) & 1) << i for i, q in enumerate(qs))  # noqa: E731
        assert read(regs["idx"]) == rec.index
        for f in problem.fields:  # QROM loaded the record's own attribute codes
            assert read(regs[f]) == rec.code(f)
        clause_bits = [(out >> q) & 1 for q in regs["c"]]
        assert clause_bits == [int(c.matches(rec)) for c in crit]
        assert int(all(clause_bits)) == int(predicate(rec, crit))
        assert (out >> regs["sel"][0]) & 1 == 0


@pytest.mark.parametrize("N,texts", all_test_queries()[:10])
def test_phase_oracle_is_minus_one_to_the_f_with_clean_ancillas(N, texts):
    db = generate_database(N)
    crit = criteria(texts)
    problem = SearchProblem(db, crit)
    oracle = problem.oracle()
    prog = sim.compile_gates(oracle)
    for rec in db:
        out = prog.run(sim.basis_state(oracle.num_qubits, rec.index))
        expect = np.zeros_like(out)
        expect[rec.index] = -1 if predicate(rec, crit) else 1
        assert np.allclose(out, expect)


def test_diffuser_is_minus_inversion_about_mean():
    db = generate_database(16)
    problem = SearchProblem(db, criteria(QUERIES[16]["one"]))
    d = problem.diffuser()
    prog = sim.compile_gates(d)
    N = 16
    D = np.zeros((N, N), dtype=complex)
    for x in range(N):
        D[:, x] = prog.run(sim.basis_state(d.num_qubits, x))[:N]
    s = np.full(N, 1 / 4)
    assert np.allclose(D, -(2 * np.outer(s, s) - np.eye(N)))


def test_decomposed_oracle_equals_high_level_oracle():
    db = generate_database(8)
    crit = criteria(["dept=CS", "gpa>=3.0", "age<=20"])
    problem = SearchProblem(db, crit)
    high = problem.oracle()
    for cancel in (False, True):
        low = decompose.to_clifford_t(high, cancel=cancel)
        assert set(low.counts()) <= {"h", "x", "z", "cx", "t", "tdg"}
        prog = sim.compile_gates(low)
        for rec in db:
            out = prog.run(sim.basis_state(low.num_qubits, rec.index))
            expect = np.zeros_like(out)
            expect[rec.index] = -1 if predicate(rec, crit) else 1
            assert np.allclose(out, expect)


def test_cancellation_reduces_clifford_t_count():
    problem = SearchProblem(generate_database(16), criteria(QUERIES[16]["one"]))
    it = problem.grover_iteration()
    raw = decompose.resources(decompose.to_clifford_t(it, cancel=False))
    opt = decompose.resources(decompose.to_clifford_t(it, cancel=True))
    assert opt["gates"] < raw["gates"] and opt["t_count"] < raw["t_count"]


def test_depth_and_counts():
    c = Circuit()
    c.add_register("q", 3)
    c.h(0); c.h(1); c.x(2, (0, 1)); c.h(0)  # noqa: E702
    assert c.depth() == 3
    assert dict(c.counts()) == {"h": 3, "ccx": 1}


# ---------------------------------------------------------------- Grover behaviour
@pytest.mark.parametrize("N,name", [(16, "one"), (16, "three"), (32, "one"), (32, "four")])
def test_success_probability_matches_theory(N, name):
    db = generate_database(N)
    crit = criteria(QUERIES[N][name])
    M = len(EXPECTED[N][name])
    run = grover.simulate(SearchProblem(db, crit), 8)
    for k in range(9):
        assert run.probs[k][EXPECTED[N][name]].sum() == pytest.approx(grover.theory_success(k, M, N), abs=1e-9)
    assert run.leak.max() < 1e-12


def test_zero_matches_leaves_uniform_distribution():
    db = generate_database(32)
    run = grover.simulate(SearchProblem(db, criteria(QUERIES[32]["zero"])), 6)
    assert np.allclose(run.probs, 1 / 32)


def test_optimal_iterations():
    assert grover.optimal_iterations(1, 16) == 3
    assert grover.optimal_iterations(1, 32) == 4
    assert grover.optimal_iterations(0, 32) == 0
    assert grover.optimal_iterations(20, 32) == 0


def test_grover_unitary_eigenphases_and_counting():
    for N, name in [(16, "two"), (32, "one"), (32, "zero")]:
        db = generate_database(N)
        problem = SearchProblem(db, criteria(QUERIES[N][name]))
        G, leak = grover.grover_unitary(problem)
        assert leak < 1e-12
        assert np.allclose(G.conj().T @ G, np.eye(N))
        M = len(EXPECTED[N][name])
        t = grover.counting_qubits(N)
        dist = grover.counting_distribution(G, t)
        assert dist.sum() == pytest.approx(1)
        y = int(np.argmax(dist))
        assert grover.counting_estimate(y, t, N) == pytest.approx(M, abs=0.5 + 0.25 * M)
        if M == 0:
            assert dist[2 ** (t - 1)] == pytest.approx(1)  # phase exactly 1/2 -> M = 0


def test_engine_never_reports_an_unverified_match():
    for N, qs in QUERIES.items():
        db = generate_database(N)
        for name, q in qs.items():
            crit = criteria(q)
            for mode, seed in (("counting", 1), ("bbht", 2), ("known", 3)):
                res = search(db, crit, mode=mode, seed=seed, shots=256, known_m=max(1, len(EXPECTED[N][name])))
                assert set(res.matches) <= set(EXPECTED[N][name])
                assert all(predicate(db[x], crit) for x in res.matches)
                if not EXPECTED[N][name]:
                    assert not res.found
                if mode == "known" and EXPECTED[N][name]:
                    assert set(res.matches) == set(EXPECTED[N][name])


def test_bbht_reports_nothing_for_zero_matches_and_finds_single_match():
    db = generate_database(32)
    rng = np.random.default_rng(5)
    for name, want in (("zero", 0.0), ("one", None)):
        problem = SearchProblem(db, criteria(QUERIES[32][name]))
        run = grover.simulate(problem, math.ceil(math.sqrt(32)))
        st = grover.bbht(run.probs, set(EXPECTED[32][name]), 32, grover.bbht_budget(32, 6), 400, rng)
        if want is not None:
            assert st.found_rate == want
        else:
            assert st.found_rate > 0.8


def test_classical_scan_average():
    db = generate_database(32)
    q = grover.classical_scan_queries(db, criteria(QUERIES[32]["one"]), np.random.default_rng(0), 4000)
    assert q.mean() == pytest.approx((32 + 1) / 2, rel=0.05)
    q0 = grover.classical_scan_queries(db, criteria(QUERIES[32]["zero"]), np.random.default_rng(0), 10)
    assert (q0 == 32).all()
