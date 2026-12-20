# Quantum search engine for a multi-criteria database (Grover's search)

CS 420 course project. A user picks search criteria over a seeded student
database (16 or 32 records, or any power of two), and the tool builds a Grover
oracle from them gate by gate: a QROM lookup of the record attributes, a
Boolean predicate circuit, a phase, and uncomputation. It then searches, and
checks every reported record against the classical predicate. Plain NumPy: the
statevector simulator, the multi-controlled gate decomposition and the circuit
drawer are all part of this project. The full write-up is in [REPORT.md](REPORT.md).

## Run everything

```bash
./run_all.sh
```

This creates `.venv`, installs `requirements.txt` (numpy, matplotlib, pytest),
runs the tests, the experiments (cached in `results/*.json`; pass `--force` to
recompute) and `make_figures.py`, which writes `figures/*.png`,
`results/tables.md` and `REPORT.md` (rendered from `report_template.md`).

## Search from the command line

```bash
.venv/bin/python search.py --size 32 --where dept=Math --where "gpa>=3.5" --where "age<=21" --where eligible=yes --check
```

```bash
.venv/bin/python search.py --size 16 --show-db
```

Fields: `dept` (CS, EE, Math, Physics), `gpa` (2.00 to 3.75 in 0.25 steps),
`age` (18 to 25), `eligible` (yes/no). Operators: `= != < <= > >=` and
`in` (for example `"dept in CS,EE"`). Modes: `--mode counting` (default,
quantum counting first), `--mode bbht` (randomized iteration counts with a
query budget), and `--mode known --matches M`. Add `--draw iteration.png` to
save the circuit diagram.

## Layout

| Path | What it holds |
|---|---|
| `qsearch/database.py` | Seeded database, attribute encodings, criteria parser, classical predicate f |
| `qsearch/circuit.py` | Gate list with named registers, depth and gate counts |
| `qsearch/sim.py` | Reference (gate by gate) and fused statevector simulators |
| `qsearch/oracle.py` | QROM load, clause circuits (disjoint cubes), phase oracle, diffuser, Grover circuit |
| `qsearch/decompose.py` | V-chain MCX, Clifford+T Toffoli, adjacent-gate cancellation, resource counts |
| `qsearch/grover.py` | Grover simulation, theory, quantum counting, BBHT, classical scan |
| `qsearch/engine.py` | The search pipeline used by `search.py` |
| `qsearch/queries.py` | Benchmark queries and their expected matches |
| `qsearch/draw.py` | Matplotlib circuit diagrams |
| `run_experiments.py` | All experiments, cached as `results/*.json` |
| `make_figures.py` | Figures, tables and the report from the cached results |
| `tests/test_qsearch.py` | Gate, decomposition, oracle-vs-predicate and Grover tests |
