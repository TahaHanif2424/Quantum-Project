"""The search engine: criteria in, verified matching records out.

Pipeline (mode "counting", the default):

1. Build the phase oracle from the criteria (`SearchProblem`).
2. Estimate the number of matches M with quantum counting (phase estimation
   of the gate-level Grover iteration), median of a few runs.
3. If the estimate rounds to 0: run a budgeted BBHT search as a second check;
   report "no match" unless it returns a record that passes f.
4. Otherwise run Grover with k = optimal_iterations(M_est), take `shots`
   measurements, and verify every candidate seen more often than the uniform
   level shots/N with one classical evaluation of f each.

A record is only ever reported as a match after it passes the classical
predicate, so a wrong estimate (or M = 0) can cost queries but can never
produce a false match.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field

import numpy as np

from . import grover
from .database import Criterion, Record, predicate
from .oracle import SearchProblem


@dataclass
class SearchResult:
    mode: str
    N: int
    matches: list[int]  # verified by f
    rejected: list[int]  # candidates that failed f
    m_estimate: float | None
    counting_outcomes: list[int] = field(default_factory=list)
    iterations: int = 0
    counts: np.ndarray | None = None
    success_probability: float | None = None  # exact P(measure a match) at k
    oracle_queries: int = 0  # quantum queries spent (counting + one search run)
    histogram_oracle_queries: int = 0  # extra queries to draw the shot histogram
    classical_checks: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def found(self) -> bool:
        return bool(self.matches)


def search(db: list[Record], criteria: list[Criterion], *, mode: str = "counting",
           shots: int = 1024, seed: int = 7, counting_runs: int = 3,
           budget_factor: float = 6.0, known_m: int | None = None) -> SearchResult:
    problem = SearchProblem(db, criteria)
    N = problem.N
    rng = np.random.default_rng(seed)
    is_match = lambda x: predicate(db[x], criteria)  # noqa: E731

    if mode == "bbht":
        jmax = int(np.ceil(np.sqrt(N)))
        run = grover.simulate(problem, jmax)
        x, o, v = grover.bbht_once(run.probs, is_match, N, grover.bbht_budget(N, budget_factor), rng)
        res = SearchResult(mode, N, [x] if x is not None else [], [], None,
                           oracle_queries=o, classical_checks=v)
        if x is not None:
            res.notes.append("BBHT stops at the first verified match; use counting mode to list all matches")
        if x is None:
            res.notes.append(f"budget of {grover.bbht_budget(N, budget_factor)} queries spent with no "
                             "verified candidate: reporting no match")
        return res

    m_est, outcomes, spent = None, [], 0
    if mode == "counting":
        t = grover.counting_qubits(N)
        G, leak = grover.grover_unitary(problem)
        dist = grover.counting_distribution(G, t)
        outcomes = [int(y) for y in rng.choice(2**t, size=counting_runs, p=dist / dist.sum())]
        m_est = statistics.median(grover.counting_estimate(y, t, N) for y in outcomes)
        spent = counting_runs * (2**t - 1)
        m_used = int(round(m_est))
    elif mode == "known":
        if known_m is None:
            raise ValueError("mode 'known' needs known_m")
        m_used = known_m
    else:
        raise ValueError(f"unknown mode {mode!r}")

    res = SearchResult(mode, N, [], [], m_est, outcomes, oracle_queries=spent)
    if m_used == 0:
        res.notes.append("estimated M = 0")
        jmax = int(np.ceil(np.sqrt(N)))
        run = grover.simulate(problem, jmax)
        budget = grover.bbht_budget(N, budget_factor)
        x, o, v = grover.bbht_once(run.probs, is_match, N, budget, rng)
        res.oracle_queries += o
        res.classical_checks += v
        if x is None:
            res.notes.append(f"BBHT check: {v} candidates measured and all failed f "
                             f"({o} oracle queries); reporting no match")
        else:
            res.matches = [x]
            res.notes.append("BBHT check found a verified match despite the estimate")
        return res

    k = grover.optimal_iterations(m_used, N)
    run = grover.simulate(problem, k)
    p = run.probs[k]
    counts = grover.sample_counts(p, shots, rng)
    res.iterations = k
    res.counts = counts
    marked = [x for x in range(N) if is_match(x)]  # used only to report the exact probability
    res.success_probability = float(p[marked].sum()) if marked else 0.0
    res.oracle_queries += k  # one search run
    res.histogram_oracle_queries = (shots - 1) * k
    for x in np.argsort(-counts, kind="stable"):
        if counts[x] <= shots / N:
            break
        res.classical_checks += 1
        (res.matches if is_match(int(x)) else res.rejected).append(int(x))
    if not res.matches:
        res.notes.append("no measured candidate passed f: reporting no match")
    return res
