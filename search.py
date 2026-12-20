"""Criterion-driven quantum search tool.

Examples:
    python search.py --size 32 --where dept=Math --where "gpa>=3.5" --where "age<=21" --where eligible=yes
    python search.py --size 16 --where "dept in CS,EE" --where "gpa>=3.5" --where "age<20" --check
    python search.py --size 32 --where dept=EE --where "gpa>=3.5" --where "age<=21" --mode bbht
    python search.py --size 16 --show-db
"""
from __future__ import annotations

import argparse
import sys

from qsearch import decompose, draw
from qsearch.database import FIELDS, format_table, generate_database, matching_indices, parse_criterion
from qsearch.engine import search
from qsearch.oracle import SearchProblem, disjoint_cubes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", type=int, default=32, help="number of records (power of two, default 32)")
    ap.add_argument("--seed", type=int, default=420, help="database seed (default 420)")
    ap.add_argument("--where", action="append", default=[], metavar="COND",
                    help="criterion such as dept=CS, 'gpa>=3.5', 'age<21', eligible=yes, 'dept in CS,EE'")
    ap.add_argument("--mode", choices=["counting", "bbht", "known"], default="counting",
                    help="how the iteration count is chosen when M is unknown (default counting)")
    ap.add_argument("--matches", type=int, help="assumed number of matches for --mode known")
    ap.add_argument("--shots", type=int, default=1024)
    ap.add_argument("--rng", type=int, default=7, help="measurement seed")
    ap.add_argument("--draw", metavar="PNG", help="save one Grover iteration as a circuit diagram")
    ap.add_argument("--show-db", action="store_true", help="print the database and exit if no criteria")
    ap.add_argument("--check", action="store_true", help="also run the classical linear scan for comparison")
    args = ap.parse_args(argv)

    db = generate_database(args.size, args.seed)
    if args.show_db:
        print(format_table(db))
        if not args.where:
            return 0
    if not args.where:
        ap.error("give at least one --where criterion (fields: " + ", ".join(FIELDS) + ")")
    try:
        criteria = [parse_criterion(w) for w in args.where]
    except ValueError as e:
        ap.error(str(e))
    problem = SearchProblem(db, criteria)

    print(f"Database: {args.size} records (seed {args.seed}); index register {problem.n} qubits")
    print("Criteria:")
    for c in criteria:
        f = FIELDS[c.field]
        cubes = disjoint_cubes(set(c.allowed_codes()), f.bits)
        print(f"  {c}  ->  {len(c.allowed_codes())} of {2 ** f.bits} codes of '{c.field}', {len(cubes)} cube(s)")

    it = problem.grover_iteration()
    hi = decompose.resources(it)
    lo = decompose.resources(decompose.to_clifford_t(it))
    regs = ", ".join(f"{k}={v}" for k, v in hi["registers"].items())
    print(f"Grover iteration: {hi['qubits']} qubits ({regs}); {hi['gates']} gates, depth {hi['depth']} "
          f"(multi-controlled gates as primitives)")
    print(f"  Clifford+T: {lo['qubits']} qubits, {lo['gates']} gates, depth {lo['depth']}, "
          f"CX {lo['counts'].get('cx', 0)}, T-count {lo['t_count']}")
    if args.draw:
        draw.draw(it, args.draw, title="One Grover iteration: oracle (QROM load, clauses, phase, uncompute) + diffuser")
        print(f"  diagram written to {args.draw}")

    res = search(db, criteria, mode=args.mode, shots=args.shots, seed=args.rng, known_m=args.matches)
    print(f"\nMode: {res.mode}")
    if res.m_estimate is not None:
        print(f"  quantum counting outcomes {res.counting_outcomes} -> M estimate {res.m_estimate:.2f}")
    if res.counts is not None:
        print(f"  Grover iterations k = {res.iterations}; exact P(match) at k = {res.success_probability:.4f}")
        top = sorted(range(args.size), key=lambda x: -res.counts[x])[:8]
        print("  top outcomes (index: shots): " + ", ".join(f"{x}: {res.counts[x]}" for x in top))
    for note in res.notes:
        print(f"  {note}")
    print(f"  queries: {res.oracle_queries} oracle (quantum) + {res.classical_checks} classical checks"
          + (f"; the {args.shots}-shot histogram used {res.histogram_oracle_queries} more oracle calls"
             if res.histogram_oracle_queries else ""))
    if res.found:
        print("\nVerified matches:")
        for x in sorted(res.matches):
            r = db[x]
            print(f"  [{x}] {r.name}  dept={r.dept} gpa={r.gpa:.2f} age={r.age} eligible={r.eligible}")
        if res.rejected:
            print(f"  candidates rejected by the classical check: {sorted(res.rejected)}")
    else:
        print("\nNo record satisfying all criteria was found.")
    if args.check:
        truth = matching_indices(db, criteria)
        print(f"\nClassical linear scan ({args.size} queries): matches {truth}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
