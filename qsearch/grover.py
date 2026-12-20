"""Grover search, quantum counting and the unknown-M randomized search (BBHT).

Every amplitude here comes from simulating the gate-level circuits of
`oracle.py` (oracle, diffuser) one gate at a time; theory formulas are only
used for comparison and for choosing an iteration count from an *estimated* M.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

import numpy as np

from . import sim
from .circuit import Gate
from .database import predicate
from .oracle import SearchProblem


# -- theory ---------------------------------------------------------------
def grover_angle(M: int | float, N: int) -> float:
    return math.asin(math.sqrt(min(max(M, 0), N) / N))


def theory_success(k: int, M: int | float, N: int) -> float:
    """sin^2((2k+1) theta) with sin(theta) = sqrt(M/N)."""
    return math.sin((2 * k + 1) * grover_angle(M, N)) ** 2


def optimal_iterations(M: int | float, N: int) -> int:
    """Integer k nearest to the optimum pi/(4 theta) - 1/2; 0 when M = 0 or M >= N/2."""
    if M <= 0 or M >= N / 2:
        return 0
    return max(0, round(math.pi / (4 * grover_angle(M, N)) - 0.5))


# -- statevector Grover -----------------------------------------------------
@dataclass
class GroverRun:
    probs: np.ndarray  # (kmax + 1, N): P(measure index x) after k iterations
    leak: np.ndarray  # (kmax + 1,): probability outside clean-ancilla subspace
    compile_seconds: float
    seconds_per_iteration: float
    gates_per_iteration: int
    qubits: int


def initial_state(problem: SearchProblem, num_qubits: int) -> np.ndarray:
    """H on every index qubit: uniform superposition over records, ancillas |0>."""
    psi = sim.zero_state(num_qubits)
    for q in range(problem.n):
        sim.apply_gate(psi, Gate("h", q), num_qubits)
    return psi


def simulate(problem: SearchProblem, kmax: int) -> GroverRun:
    """Run 0..kmax Grover iterations (fused gate-level simulation), recording
    the index distribution after every iteration."""
    it = problem.grover_iteration()
    nq = it.num_qubits
    t0 = time.perf_counter()
    prog = problem.compiled_iteration()
    t_compile = time.perf_counter() - t0
    psi = initial_state(problem, nq)
    probs = np.zeros((kmax + 1, problem.N))
    leak = np.zeros(kmax + 1)
    probs[0], leak[0] = sim.register_probabilities(psi, problem.n)
    t0 = time.perf_counter()
    for k in range(1, kmax + 1):
        psi = prog.run(psi)
        probs[k], leak[k] = sim.register_probabilities(psi, problem.n)
    secs = (time.perf_counter() - t0) / max(kmax, 1)
    return GroverRun(probs, leak, t_compile, secs, len(it.gates), nq)


def reference_iteration_seconds(problem: SearchProblem) -> float:
    """Wall time of one Grover iteration with the unfused gate-by-gate simulator."""
    it = problem.grover_iteration()
    psi = initial_state(problem, it.num_qubits)
    t0 = time.perf_counter()
    sim.run(it, psi)
    return time.perf_counter() - t0


def sample_counts(p: np.ndarray, shots: int, rng: np.random.Generator) -> np.ndarray:
    p = np.clip(p, 0, None)
    return rng.multinomial(shots, p / p.sum())


def grover_unitary(problem: SearchProblem) -> tuple[np.ndarray, float]:
    """The N x N action of one Grover iteration on the index register.

    Obtained by running the gate-level iteration on each |x>|0...0>; the
    returned leak is the largest ancilla population left behind, which is ~0
    when uncomputation is correct (then the restriction is exact).
    """
    it = problem.grover_iteration()
    prog = problem.compiled_iteration()
    G = np.zeros((problem.N, problem.N), dtype=complex)
    worst = 0.0
    for x in range(problem.N):
        psi = prog.run(sim.basis_state(it.num_qubits, x))
        G[:, x] = psi[: problem.N]
        worst = max(worst, float(1 - np.sum(np.abs(G[:, x]) ** 2)))
    return G, worst


# -- quantum counting -----------------------------------------------------------
def counting_distribution(G: np.ndarray, t: int) -> np.ndarray:
    """Exact outcome distribution of t-qubit phase estimation of G on |s>.

    Counting qubit j controls G^(2^j); the counting register is then read
    through the inverse QFT. Returns P(y) for y in 0..2^t-1.
    """
    N = G.shape[0]
    T = 2**t
    psi = np.full((T, N), 1 / math.sqrt(T * N), dtype=complex)  # H^t |0> (x) |s>
    rows = np.arange(T)
    power = G.copy()
    for j in range(t):
        sel = (rows >> j) & 1 == 1
        psi[sel] = psi[sel] @ power.T
        power = power @ power
    y = np.arange(T)
    iqft = np.exp(-2j * np.pi * np.outer(y, y) / T) / math.sqrt(T)
    psi = iqft @ psi
    return np.sum(np.abs(psi) ** 2, axis=1)


def counting_estimate(y: int, t: int, N: int) -> float:
    """M from the measured phase. The circuit diffuser is -(2|s><s|-I), so the
    eigenphases are 1/2 +- theta/pi and M = N cos^2(pi y / 2^t)."""
    return N * math.cos(math.pi * y / 2**t) ** 2


def counting_qubits(N: int) -> int:
    """Enough precision to separate M = 0 from M = 1: 2^t > 2 pi sqrt(N), i.e. a
    phase step below theta/pi for M = 1."""
    return math.ceil(math.log2(2 * math.pi * math.sqrt(N)))


# -- unknown-M randomized search (Boyer, Brassard, Hoyer, Tapp 1998) -----------
@dataclass
class BBHTStats:
    budget: int
    trials: int
    found_rate: float
    mean_oracle: float
    mean_verify: float
    mean_total: float


def bbht_once(probs: np.ndarray, is_match, N: int, budget: int, rng: np.random.Generator,
              lam: float = 6 / 5, cdf: np.ndarray | None = None) -> tuple[int | None, int, int]:
    """One run of BBHT (Boyer, Brassard, Hoyer, Tapp 1998) with a total-query budget.

    Each round draws j uniformly from {0, ..., ceil(m)-1}, runs j Grover
    iterations (j oracle queries), measures, and checks the candidate with one
    classical evaluation of f (`is_match`). A record is returned only if that
    check passes; when the budget (oracle + checks) runs out the answer is
    None, "no match found". `probs[j]` must be the simulated index
    distribution after j iterations. Returns (record or None, oracle, checks).
    """
    jcap = probs.shape[0] - 1
    if cdf is None:
        cdf = np.cumsum(probs, axis=1)
    m, used_o, used_v = 1.0, 0, 0
    while True:
        j = min(int(rng.integers(0, math.ceil(m))), jcap)
        if used_o + used_v + j + 1 > budget:
            return None, used_o, used_v
        used_o += j
        x = min(int(np.searchsorted(cdf[j], rng.random() * cdf[j][-1], side="right")), N - 1)
        used_v += 1
        if is_match(x):
            return x, used_o, used_v
        m = min(lam * m, math.sqrt(N))


def bbht(probs: np.ndarray, marked: set[int], N: int, budget: int, trials: int,
         rng: np.random.Generator) -> BBHTStats:
    """Monte Carlo statistics of `bbht_once` over many independent runs."""
    found = oracle_q = verify_q = 0
    cdf = np.cumsum(probs, axis=1)
    for _ in range(trials):
        x, o, v = bbht_once(probs, marked.__contains__, N, budget, rng, cdf=cdf)
        found += x is not None
        oracle_q += o
        verify_q += v
    return BBHTStats(budget, trials, found / trials, oracle_q / trials, verify_q / trials,
                     (oracle_q + verify_q) / trials)


def bbht_budget(N: int, factor: float) -> int:
    return math.ceil(factor * math.sqrt(N))


# -- classical baseline -------------------------------------------------------
def classical_scan_queries(db, criteria, rng: np.random.Generator, trials: int) -> np.ndarray:
    """Queries of f a random-order linear scan needs to find a match (N if none)."""
    N = len(db)
    marked = np.array([predicate(r, criteria) for r in db])
    out = np.empty(trials, dtype=int)
    for i in range(trials):
        order = rng.permutation(N)
        hits = np.flatnonzero(marked[order])
        out[i] = hits[0] + 1 if hits.size else N
    return out
