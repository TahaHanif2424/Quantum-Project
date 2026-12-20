"""Run every experiment and cache the results in results/*.json.

Stages (each skipped if its file exists, unless --force):
  database   seeded databases, benchmark queries, criterion encodings
  curves     success probability vs iteration count, N = 16, 32 (all queries)
  scaling    M = 1 queries for N = 16, 32, 64, 128: success vs k, runtime
  shots      shot-based output distributions at k*, plus the search engine
  counting   quantum counting distributions for every benchmark query
  queries    classical vs quantum query counts, BBHT budget sweep
  resources  qubits, depth, gate counts (high level and Clifford+T), runtime
"""
from __future__ import annotations

import argparse
import json
import math
import os
import platform
import time
from pathlib import Path

import numpy as np

from qsearch import decompose, grover, sim
from qsearch.database import FIELDS, generate_database, matching_indices
from qsearch.engine import search
from qsearch.oracle import SearchProblem, disjoint_cubes
from qsearch.queries import EXPECTED, QUERIES, criteria, find_query

OUT = Path(__file__).parent / "results"
SEED = 420
SHOTS = 2048
MC_TRIALS = 20000
BUDGET_FACTORS = [2, 3, 4, 6, 8, 12]
SCALING_SIZES = [16, 32, 64, 128]


def save(name: str, data) -> None:
    OUT.mkdir(exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(data, indent=1))


def machine() -> dict:
    return {"python": platform.python_version(), "numpy": np.__version__, "cpus": os.cpu_count(),
            "load_average_1min": round(os.getloadavg()[0], 2)}


def problem_for(N: int, name: str) -> tuple[list, SearchProblem]:
    db = generate_database(N, SEED)
    return db, SearchProblem(db, criteria(QUERIES[N][name]))


def scaling_query(N: int) -> list[str]:
    return QUERIES[N]["one"] if N in QUERIES else find_query(generate_database(N, SEED), 1)


# ------------------------------------------------------------------ stages
def stage_database():
    out = {"seed": SEED, "fields": {f.name: {"bits": f.bits, "values": list(f.values), "description": f.description}
                                    for f in FIELDS.values()}, "sizes": {}}
    for N in (16, 32):
        db = generate_database(N, SEED)
        qs = {}
        for name, texts in QUERIES[N].items():
            crit = criteria(texts)
            qs[name] = {"criteria": texts, "matches": matching_indices(db, crit),
                        "encodings": [{"criterion": str(c), "allowed_codes": c.allowed_codes(),
                                       "cubes": [{str(k): v for k, v in cube.items()} for cube in
                                                 disjoint_cubes(set(c.allowed_codes()), FIELDS[c.field].bits)]}
                                      for c in crit]}
        out["sizes"][str(N)] = {"records": [r.__dict__ for r in db], "queries": qs}
    save("database", out)


def stage_curves():
    out = {}
    for N in (16, 32):
        kmax = 3 * grover.optimal_iterations(1, N) + 3
        for name in QUERIES[N]:
            _, p = problem_for(N, name)
            run = grover.simulate(p, kmax)
            marked = EXPECTED[N][name]
            M = len(marked)
            out[f"{N}/{name}"] = {
                "N": N, "M": M, "kmax": kmax, "k_opt": grover.optimal_iterations(M, N),
                "simulated": [float(run.probs[k][marked].sum()) for k in range(kmax + 1)],
                "theory": [grover.theory_success(k, M, N) for k in range(kmax + 1)],
                "max_abs_error": float(max(abs(run.probs[k][marked].sum() - grover.theory_success(k, M, N))
                                           for k in range(kmax + 1))),
                "max_leak": float(run.leak.max()),
                "max_dev_from_uniform": float(np.abs(run.probs - 1 / N).max()) if M == 0 else None,
            }
    save("curves", out)


def stage_scaling():
    out = {"machine": machine(), "sizes": {}}
    for N in SCALING_SIZES:
        texts = scaling_query(N)
        db = generate_database(N, SEED)
        p = SearchProblem(db, criteria(texts))
        marked = matching_indices(db, p.criteria)
        k_opt = grover.optimal_iterations(len(marked), N)
        run = grover.simulate(p, 2 * k_opt + 2)
        out["sizes"][str(N)] = {
            "criteria": texts, "matches": marked, "k_opt": k_opt, "qubits": run.qubits,
            "simulated": [float(run.probs[k][marked].sum()) for k in range(2 * k_opt + 3)],
            "theory": [grover.theory_success(k, len(marked), N) for k in range(2 * k_opt + 3)],
            "max_leak": float(run.leak.max()),
            "gates_per_iteration": run.gates_per_iteration,
            "compile_seconds": run.compile_seconds,
            "seconds_per_iteration": run.seconds_per_iteration,
        }
        print(f"  scaling N={N}: k*={k_opt}, qubits={run.qubits}, {run.seconds_per_iteration:.3f}s/it", flush=True)
    save("scaling", out)


def stage_shots():
    out = {}
    for N in (16, 32):
        for i, name in enumerate(QUERIES[N]):
            db, p = problem_for(N, name)
            marked = EXPECTED[N][name]
            M = len(marked)
            k = grover.optimal_iterations(M, N)
            run = grover.simulate(p, k)
            rng = np.random.default_rng(1000 + 10 * N + i)
            counts = grover.sample_counts(run.probs[k], SHOTS, rng)
            hits = int(counts[marked].sum()) if marked else 0
            p_hat = hits / SHOTS
            eng = search(db, p.criteria, mode="counting", shots=SHOTS, seed=2000 + 10 * N + i)
            out[f"{N}/{name}"] = {
                "N": N, "M": M, "k": k, "shots": SHOTS, "counts": counts.tolist(),
                "exact": run.probs[k].tolist(), "p_exact": float(run.probs[k][marked].sum()) if marked else 0.0,
                "p_theory": grover.theory_success(k, M, N), "p_shots": p_hat,
                "p_shots_se": math.sqrt(p_hat * (1 - p_hat) / SHOTS),
                "engine": {"m_estimate": eng.m_estimate, "counting_outcomes": eng.counting_outcomes,
                           "iterations": eng.iterations, "matches": sorted(eng.matches),
                           "rejected": sorted(eng.rejected), "oracle_queries": eng.oracle_queries,
                           "classical_checks": eng.classical_checks, "notes": eng.notes,
                           "correct": sorted(eng.matches) == marked},
            }
            print(f"  shots {N}/{name}: k={k} p_shots={p_hat:.3f} engine matches={sorted(eng.matches)}", flush=True)
    save("shots", out)


def stage_counting():
    out = {}
    for N in (16, 32):
        t = grover.counting_qubits(N)
        for name in QUERIES[N]:
            _, p = problem_for(N, name)
            G, leak = grover.grover_unitary(p)
            dist = grover.counting_distribution(G, t)
            M = len(EXPECTED[N][name])
            est = [grover.counting_estimate(y, t, N) for y in range(2**t)]
            p_correct = float(sum(d for d, e in zip(dist, est) if round(e) == M))
            # median of three runs is right iff at least two of three are right
            p3 = p_correct**3 + 3 * p_correct**2 * (1 - p_correct)
            eig = np.angle(np.linalg.eigvals(G)) / (2 * np.pi) % 1
            out[f"{N}/{name}"] = {"N": N, "M": M, "t": t, "oracle_calls_per_run": 2**t - 1,
                                  "distribution": dist.tolist(), "estimates": est,
                                  "p_round_correct": p_correct, "p_median3_correct": p3,
                                  "leak": leak, "theta_theory": grover.grover_angle(M, N),
                                  "eigenphases": sorted(float(e) for e in eig)}
    save("counting", out)


def stage_queries():
    rng = np.random.default_rng(77)
    out = {"per_query": {}, "scaling": {}, "budget_factors": BUDGET_FACTORS, "trials": MC_TRIALS}
    for N in (16, 32):
        for name in QUERIES[N]:
            db, p = problem_for(N, name)
            marked = EXPECTED[N][name]
            M = len(marked)
            scan = grover.classical_scan_queries(db, p.criteria, rng, MC_TRIALS)
            jmax = math.ceil(math.sqrt(N))
            run = grover.simulate(p, max(jmax, grover.optimal_iterations(M, N)))
            k = grover.optimal_iterations(M, N)
            pk = float(run.probs[k][marked].sum()) if M else 0.0
            bb = {}
            for f in BUDGET_FACTORS:
                st = grover.bbht(run.probs[: jmax + 1], set(marked), N, grover.bbht_budget(N, f), MC_TRIALS, rng)
                bb[str(f)] = st.__dict__
            out["per_query"][f"{N}/{name}"] = {
                "N": N, "M": M,
                "classical_mean": float(scan.mean()), "classical_std": float(scan.std()),
                "classical_expected": (N + 1) / (M + 1) if M else N,
                "classical_worst": N - M + 1 if M else N,
                "known_m_k": k, "known_m_p": pk,
                "known_m_expected_total": (k + 1) / pk if pk > 0 else None,
                "bbht": bb,
            }
            print(f"  queries {N}/{name}: classical {scan.mean():.2f}, known-M {(k + 1) / pk if pk else float('nan'):.2f}",
                  flush=True)
    for N in SCALING_SIZES:
        db = generate_database(N, SEED)
        p = SearchProblem(db, criteria(scaling_query(N)))
        marked = matching_indices(db, p.criteria)
        k = grover.optimal_iterations(1, N)
        jmax = math.ceil(math.sqrt(N))
        run = grover.simulate(p, max(k, jmax))
        pk = float(run.probs[k][marked].sum())
        st = grover.bbht(run.probs[: jmax + 1], set(marked), N, 10**9, MC_TRIALS // 4, rng)
        out["scaling"][str(N)] = {"classical_expected": (N + 1) / 2, "classical_worst": N,
                                  "k_opt": k, "p_opt": pk, "known_m_expected_total": (k + 1) / pk,
                                  "bbht_unbounded_mean_total": st.mean_total,
                                  "bbht_unbounded_mean_oracle": st.mean_oracle}
    save("queries", out)


def stage_resources():
    out = {"machine": machine(), "per_query": {}, "scaling": {}, "mcx_table": [], "decomposed_check": {}}

    def summarize(circ):
        return {"high": decompose.resources(circ),
                "toffoli": decompose.resources(decompose.to_toffoli(circ)),
                "clifford_t_raw": decompose.resources(decompose.to_clifford_t(circ, cancel=False)),
                "clifford_t": decompose.resources(decompose.to_clifford_t(circ, cancel=True))}

    for N in (16, 32):
        for name in QUERIES[N]:
            _, p = problem_for(N, name)
            M = len(EXPECTED[N][name])
            k = grover.optimal_iterations(M, N)
            parts = {}
            base = p.new_circuit()
            for label, gates in (("qrom", p.qrom_gates(base)), ("clauses", p.clause_gates(base)),
                                 ("phase", p.phase_gates(base))):
                c = p.new_circuit()
                c.extend(gates)
                parts[label] = summarize(c)
            out["per_query"][f"{N}/{name}"] = {
                "N": N, "M": M, "k": k, "parts": parts,
                "oracle": summarize(p.oracle()), "diffuser": summarize(p.diffuser()),
                "iteration": summarize(p.grover_iteration()),
                "full": summarize(p.grover_circuit(max(k, 1))), "full_k": max(k, 1),
            }
            print(f"  resources {N}/{name}", flush=True)
    for N in SCALING_SIZES:
        db = generate_database(N, SEED)
        p = SearchProblem(db, criteria(scaling_query(N)))
        k = grover.optimal_iterations(1, N)
        t0 = time.perf_counter()
        ref = grover.reference_iteration_seconds(p) if N <= 32 else None
        out["scaling"][str(N)] = {"k": k, "oracle": summarize(p.oracle()), "iteration": summarize(p.grover_iteration()),
                                  "full": summarize(p.grover_circuit(k)),
                                  "reference_seconds_per_iteration": ref}
        print(f"  resources scaling N={N} ({time.perf_counter() - t0:.1f}s)", flush=True)
    for k in range(1, 9):
        c = SearchProblem(generate_database(16), criteria(QUERIES[16]["one"])).new_circuit()
        circ = type(c)()
        circ.add_register("c", k)
        circ.add_register("t", 1)
        circ.x(k, tuple(range(k)))
        out["mcx_table"].append({"controls": k, "ancillas": max(0, k - 2),
                                 "toffoli": decompose.resources(decompose.to_toffoli(circ)),
                                 "clifford_t": decompose.resources(decompose.to_clifford_t(circ))})
    # Simulate the decomposed Clifford+T oracle (N = 16, one match) on the uniform superposition.
    _, p = problem_for(16, "one")
    low = decompose.to_clifford_t(p.oracle())
    t0 = time.perf_counter()
    prog = sim.compile_gates(low)
    t_compile = time.perf_counter() - t0
    psi = sim.zero_state(low.num_qubits)
    for q in range(p.n):
        sim.apply_gate(psi, sim.Gate("h", q), low.num_qubits)
    t0 = time.perf_counter()
    psi = prog.run(psi)
    t_run = time.perf_counter() - t0
    expect = np.zeros_like(psi)
    for x in range(16):
        expect[x] = (-1 if x in EXPECTED[16]["one"] else 1) / 4
    out["decomposed_check"] = {"query": "16/one", "qubits": low.num_qubits, "gates": len(low.gates),
                               "max_abs_error": float(np.abs(psi - expect).max()),
                               "compile_seconds": t_compile, "run_seconds": t_run}
    save("resources", out)


STAGES = {"database": stage_database, "curves": stage_curves, "scaling": stage_scaling, "shots": stage_shots,
          "counting": stage_counting, "queries": stage_queries, "resources": stage_resources}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="rerun stages whose results exist")
    ap.add_argument("--only", nargs="*", choices=list(STAGES), help="run only these stages")
    args = ap.parse_args()
    for name, fn in STAGES.items():
        if args.only and name not in args.only:
            continue
        path = OUT / f"{name}.json"
        if path.exists() and not args.force:
            print(f"stage {name}: cached ({path.name})")
            continue
        t0 = time.perf_counter()
        print(f"stage {name} ...", flush=True)
        fn()
        print(f"stage {name}: done in {time.perf_counter() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
