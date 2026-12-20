<!-- REPORT.md is generated from report_template.md by make_figures.py; edit the template, not the report. -->
# Quantum Search Engine for a Multi-Criteria Database (Grover's search)

CS 420, quantum computing: course project report.

A search engine that finds the records of a 16- or 32-record student database
satisfying several simultaneous conditions, with Grover's algorithm. The oracle
reads the database through a reversible lookup (QROM) into attribute registers,
evaluates every condition with a Boolean predicate circuit, applies the phase
and uncomputes everything. It never compares the index with a hard-coded
answer. Every circuit is built gate by gate in this repository and simulated
by a NumPy statevector simulator written for the project. No quantum SDK or
built-in Grover routine is used.

**Model.** f(x) = 1 if record x satisfies all search conditions, else 0.
Grover's iteration is G = D·O_f with O_f|x> = (-1)^f(x)|x> and D the inversion
about the mean.

## Key results

* The oracle marks exactly the records the classical predicate selects. This is checked
  on every basis state for 25 queries (8 benchmark, 5 edge-case and 12 random). The
  phase oracle and the Clifford+T decomposed oracle are checked the same way.
* Simulated success probabilities agree with sin²((2k+1)θ) to 2.3e-14 for every
  benchmark query and every k. Ancilla leakage after uncomputation is at most 0.0e+00.
* With 2048 shots at k*, the single-match query hits its record with frequency
  0.955 (exact 0.961) at N = 16 and 0.998 (exact 0.999) at N = 32.
* The search engine (quantum counting, then Grover, then a classical check of each
  candidate) returned exactly the true match set for all 8 benchmark
  queries. In the two zero-match cases it reports "no match": every claimed match is verified against f.
* Queries to a verified single match at N = 32: classical random scan 16.55 on average,
  Grover with known M 5.00. At N = 128 the figures are 64.5 and 9.04.
* Resources for one Grover iteration at N = 32: 19 qubits and 452 gates with
  multi-controlled gates as primitives. In Clifford+T that becomes 22 qubits,
  3984 gates, depth 2718 and T-count 1764. Cancelling adjacent
  inverse pairs brought it down from 14590 gates and depth 8396.

## Task-to-section mapping

| Required task | Where it is answered | Code |
|---|---|---|
| 1. Seeded database, at least three simultaneous criteria | [Section 1](#1-database-and-criteria-task-1), [Appendix A](#appendix-a-the-databases) | `qsearch/database.py`, `qsearch/queries.py` |
| 2. Reversible lookup (QROM) + predicate circuit with uncomputation | [Section 2](#2-oracle-reversible-lookup-and-predicate-circuit-task-2) | `qsearch/oracle.py` |
| 3. Phase oracle and diffusion operator built gate by gate | [Section 2](#2-oracle-reversible-lookup-and-predicate-circuit-task-2), [Section 3](#3-diffusion-operator-and-multi-controlled-gates-task-3) | `qsearch/oracle.py`, `qsearch/decompose.py` |
| 4. Zero, one and multiple matches, honest zero-solution handling | [Section 4](#4-zero-one-and-multiple-matches-task-4) | `qsearch/engine.py`, `qsearch/grover.py` |
| 5. Success probability vs iterations and vs database size | [Section 5](#5-success-probability-vs-iterations-and-database-size-task-5) | `qsearch/grover.py`, `run_experiments.py` |
| 6. Classical vs quantum queries; qubits, depth, gate counts, runtime | [Section 6](#6-query-counts-resources-and-runtime-task-6) | `qsearch/decompose.py`, `run_experiments.py` |
| Deliverable: search tool (user picks criteria) | [Section 7](#7-the-search-tool) | `search.py`, `qsearch/engine.py` |
| Deliverable: circuit diagrams | Figures 1 to 3 | `qsearch/draw.py`, `make_figures.py` |
| Deliverable: shot-based output distributions | Figure 4, [Section 4](#4-zero-one-and-multiple-matches-task-4) | `run_experiments.py` (stage `shots`) |
| Deliverable: classical baseline | [Section 6.1](#61-classical-vs-quantum-query-counts) | `qsearch/grover.py` |
| Deliverable: tests that oracle = classical predicate | [Section 8](#8-tests) | `tests/test_qsearch.py` |

## 1. Database and criteria (Task 1)

Each record has four attributes. Each is stored losslessly in a few bits, so the
circuit (which only sees bit codes) and the classical predicate (which sees the
decoded values) can be compared exactly.

| Attribute | Meaning | Values | Bits |
|---|---|---|---|
| `dept` | department | CS, EE, Math, Physics | 2 |
| `gpa` | academic performance | 2.00, 2.25, ..., 3.75 | 3 |
| `age` | age in years | 18, ..., 25 | 3 |
| `eligible` | scholarship eligibility | no, yes | 1 |

`generate_database(N, seed=420)` draws the records with
`numpy.random.default_rng(seed + N)`. The department mix is 35/25/20/20 %, GPA is
a rounded normal around 3.0, ages skew young, and eligibility is more likely for
GPA >= 3.25. The same seed always gives the same database (tested). The full
16- and 32-record tables are in [Appendix A](#appendix-a-the-databases).

A criterion is `field op value` with op one of `= != < <= > >=` or `in` (e.g.
`dept in CS,EE`). Any number of criteria can be combined; f is their conjunction.
The benchmark queries all use four simultaneous criteria, one per attribute,
and cover zero, one and several matches:

| N | query | criteria | M | matching indices |
|---|---|---|---|---|
| 16 | zero | `dept=EE`, `gpa>=3.5`, `age<=21`, `eligible=yes` | 0 | none |
| 16 | one | `dept=CS`, `gpa>=3.5`, `age>=20`, `eligible=no` | 1 | 2 |
| 16 | two | `dept=Physics`, `gpa>=3.5`, `age<=19`, `eligible=yes` | 2 | 1, 15 |
| 16 | three | `dept=CS`, `gpa>=3.5`, `age<=19`, `eligible=yes` | 3 | 6, 8, 13 |
| 32 | zero | `dept=EE`, `gpa>=3.5`, `age<=21`, `eligible=yes` | 0 | none |
| 32 | one | `dept=Math`, `gpa>=3.5`, `age<=21`, `eligible=yes` | 1 | 11 |
| 32 | two | `dept=CS`, `gpa>=3.25`, `age<=21`, `eligible=yes` | 2 | 2, 25 |
| 32 | four | `dept=Physics`, `gpa>=3.25`, `age<=22`, `eligible=yes` | 4 | 0, 1, 7, 26 |

## 2. Oracle: reversible lookup and predicate circuit (Task 2)

**Register layout.** The `idx` register holds n = log2 N qubits (the search register). Next come
one register per attribute the query uses: attributes no criterion refers to are
not loaded. The query uses one clause qubit `c_j` per criterion and one address-decoding ancilla `sel`.
For the four-criterion queries that is n + 9 + 4 + 1 qubits: 18 at N = 16 and 19 at N = 32.

**Phase oracle** O_f|x>|0> = (-1)^f(x)|x>|0>, in four steps (`SearchProblem.oracle`):

1. *QROM load.* For each record x whose attribute bits are not all zero, an
   n-controlled X with control pattern x flips `sel` exactly when idx = x. CX gates
   from `sel` then copy the record's 1-bits into the attribute registers, and a second
   n-controlled X resets `sel`. A record with a single 1-bit is loaded with one
   n-controlled X directly onto that bit. After this step the registers hold attr(x)
   for every x in the superposition at once.
2. *Clauses.* Each criterion's allowed codes are covered by disjoint cubes (Shannon
   splits, most significant bit first): for example `age <= 21` is the single cube
   "age bit 2 = 0". Each cube becomes one X on `c_j`, controlled on the cube's bits
   with open controls for required zeros. Because the cubes are disjoint, XOR equals OR, and
   `c_j` = [criterion j holds]. If the complement has fewer cubes, it is used with a final X.
   Encoding of the N = 32 query `four`:

   | criterion | allowed codes | cubes (bit: value) |
   |---|---|---|
   | dept = Physics | [3] | {b0=1, b1=1} |
   | gpa >= 3.25 | [5, 6, 7] | {b0=1, b1=0, b2=1}; {b1=1, b2=1} |
   | age <= 22 | [0, 1, 2, 3, 4] | {b2=0}; {b0=0, b1=0, b2=1} |
   | eligible = True | [1] | {b0=1} |

3. *Phase.* A multi-controlled Z on the clause qubits gives (-1)^(c_1 AND ... AND c_m)
   = (-1)^f(x).
4. *Uncompute.* Steps 2 and 1 run in reverse, so the clause qubits, `sel` and the
   attribute registers return to |0>. The oracle is then a pure phase on the index
   register, which Grover's interference needs.

The oracle's only inputs are the database and the criteria, the same information
the classical predicate uses. Nothing in it knows which indices match.

![Figure 1](figures/fig1_grover_iteration_N16.png)

*Figure 1. One complete Grover iteration for N = 16 (query `one`), gate by gate:
QROM load, clauses, phase, uncompute, diffuser. Filled dots are controls on |1>,
open dots controls on |0>.*

![Figure 2](figures/fig2_predicate_N32.png)

*Figure 2. Predicate part for N = 32, query `four`: one controlled X per cube, the
multi-controlled Z on the four clause bits, and the uncomputation.*

**Correctness.** `test_marking_circuit_marks_exactly_the_classical_matches` runs the compute half on
every basis state |x>. It checks that the attribute registers hold exactly
record x's codes, that every clause bit equals the classical truth value of its
criterion, and that AND(clauses) = f(x), for 25 queries. These are the 8 benchmark queries plus edge cases (criteria that are
always true, two criteria on one field, an impossible criterion, `in` and `!=`, N = 8)
and 12 random three-criterion queries. `test_phase_oracle_is_minus_one_to_the_f_with_clean_ancillas`
checks that the full oracle maps |x>|0> to (-1)^f(x)|x>|0> exactly.

## 3. Diffusion operator and multi-controlled gates (Task 3)

The diffuser is H^n, X^n, a multi-controlled Z on the n index qubits, X^n, H^n
(`SearchProblem.diffuser`). This circuit equals -(2|s><s| - I): the global sign is
irrelevant for search, but it shifts the eigenphases seen by quantum counting by
1/2, which the counting estimate M = N cos²(πy/2^t) accounts for. The test
`test_diffuser_is_minus_inversion_about_mean` checks the matrix exactly. The full
search circuit is H^n followed by k copies of (oracle, diffuser), assembled by
`SearchProblem.grover_circuit(k)`. Nothing calls a library Grover routine.

**Multi-controlled gate decomposition** (`qsearch/decompose.py`). A k-controlled X
becomes a V-chain of 2k-3 Toffolis with k-2 clean ancillas (Figure 3a).
Open controls are conjugated by X, and a multi-controlled Z is an MCX conjugated by H. Each Toffoli
becomes the exact 6-CX, 7-T, 2-H circuit (Figure 3b). Both steps are tested:
against dense matrices, on every basis state, and for the whole decomposed oracle
(`test_decomposed_oracle_equals_high_level_oracle`). Finally `cancel_adjacent`
removes neighbouring gate pairs that multiply to the identity. Consecutive QROM
entries share the high-order part of their address V-chains, which this pass
removes, the same saving that motivates unary-iteration QROM. The decomposed
oracle of query 16/one (20 qubits, 1901 Clifford+T gates) was also simulated on the
uniform superposition. Its largest amplitude error against (-1)^f(x)/4 was 3.2e-15.

| controls k | clean ancillas | Toffolis | CX | T + T† | H | depth |
|---|---|---|---|---|---|---|
| 1 | 0 | 0 | 1 | 0 | 0 | 1 |
| 2 | 0 | 1 | 6 | 7 | 2 | 11 |
| 3 | 1 | 3 | 18 | 21 | 6 | 29 |
| 4 | 2 | 5 | 30 | 35 | 10 | 47 |
| 5 | 3 | 7 | 42 | 49 | 14 | 65 |
| 6 | 4 | 9 | 54 | 63 | 18 | 83 |
| 7 | 5 | 11 | 66 | 77 | 22 | 101 |
| 8 | 6 | 13 | 78 | 91 | 26 | 119 |

![Figure 3a](figures/fig3a_mcx4_vchain.png)
![Figure 3b](figures/fig3b_toffoli_clifford_t.png)

*Figure 3. (a) MCX with four controls as a Toffoli V-chain. (b) The Clifford+T Toffoli.*

## 4. Zero, one and multiple matches (Task 4)

### 4.1 Measured output distributions

For every benchmark query the circuit was simulated at k* = round(π/(4θ) - 1/2)
iterations, and 2048 measurement shots of the index register were sampled from the
resulting distribution (seeded multinomial):

| N | query | M | k* | P(match) from 2048 shots ± s.e. | exact (statevector) | theory |
|---|---|---|---|---|---|---|
| 16 | zero | 0 | 0 | 0.000 ± 0.000 | 0.000 | 0.000 |
| 16 | one | 1 | 3 | 0.955 ± 0.005 | 0.961 | 0.961 |
| 16 | two | 2 | 2 | 0.952 ± 0.005 | 0.945 | 0.945 |
| 16 | three | 3 | 1 | 0.945 ± 0.005 | 0.949 | 0.949 |
| 32 | zero | 0 | 0 | 0.000 ± 0.000 | 0.000 | 0.000 |
| 32 | one | 1 | 4 | 0.998 ± 0.001 | 0.999 | 0.999 |
| 32 | two | 2 | 3 | 0.965 ± 0.004 | 0.961 | 0.961 |
| 32 | four | 4 | 2 | 0.945 ± 0.005 | 0.945 | 0.945 |

![Figure 4a](figures/fig4_shots_N16.png)
![Figure 4b](figures/fig4_shots_N32.png)

*Figure 4. Shot histograms at k*. Blue bars are the records that satisfy every
criterion, gray bars the rest, and black ticks the exact expected counts. For zero matches k* = 0 and the
output is uniform.*

With no match the oracle is the identity, so the uniform superposition is an
eigenvector of G and the distribution stays exactly uniform for every k. The largest
deviation from 1/N over all simulated k is 9.4e-16. Grover then returns a uniformly random
record, which is why a measured index must never be reported without a check.

### 4.2 How the engine handles an unknown number of matches

The engine (`qsearch/engine.py`) never reports a record as a match unless the
record passes the classical predicate f (one classical query per candidate). A wrong
estimate or M = 0 can therefore waste queries, but it can never produce a false
match. Two strategies are implemented for choosing k when M is unknown:

* **Quantum counting** (default). Phase estimation of the gate-level Grover
  iteration G with t = ceil(log2(2π√N)) counting qubits, so that the phase step
  1/2^t is finer than the M = 1 phase θ/π. G restricted to the index register is
  extracted by running the gate-level iteration on each |x>|0> (ancilla leakage is
  checked to be 0, so the restriction is exact). Each counting run uses 2^t - 1
  controlled-G applications. The engine takes the median estimate of 3 runs. If
  it rounds to 0, the engine runs a budgeted BBHT search as a second check. Otherwise it runs Grover with
  k = k*(M estimate), measures, and checks every outcome seen more often than the
  uniform level shots/N.
* **BBHT randomized iteration counts** (Boyer, Brassard, Høyer, Tapp). Each round runs j
  iterations with j uniform in {0, ..., ceil(m)-1}, measures, checks the candidate and
  sets m = min(6m/5, √N). With M = 0 the algorithm would never stop, so it is given a total
  query budget c·√N (oracle calls + checks) and reports "no match found" when the
  budget runs out.

Engine results for every benchmark query (counting mode, 2048 shots for the final
Grover stage). Oracle queries count the counting runs plus a single Grover run of
k iterations, since one run suffices to obtain a candidate. The histogram shots are
for illustration and are not counted.

| N | query | M | counting outcomes y | M estimate | k used | reported matches | rejected candidates | oracle queries | classical checks | matches = truth |
|---|---|---|---|---|---|---|---|---|---|---|
| 16 | zero | 0 | 16, 16, 16 | 0.00 | BBHT check | none | none | 103 | 11 | yes |
| 16 | one | 1 | 20, 18, 19 | 1.35 | 3 | 2 | none | 96 | 1 | yes |
| 16 | two | 2 | 12, 12, 19 | 2.34 | 2 | 1, 15 | none | 95 | 2 | yes |
| 16 | three | 3 | 21, 11, 12 | 3.56 | 1 | 6, 8, 13 | none | 94 | 3 | yes |
| 32 | zero | 0 | 32, 32, 32 | 0.00 | BBHT check | none | none | 209 | 13 | yes |
| 32 | one | 1 | 28, 17, 29 | 1.22 | 4 | 11 | none | 193 | 1 | yes |
| 32 | two | 2 | 27, 27, 37 | 1.89 | 3 | 2, 25 | none | 192 | 2 | yes |
| 32 | four | 4 | 24, 25, 24 | 4.69 | 1 | 0, 1, 7, 26 | none | 190 | 4 | yes |

Quantum counting distributions (exact, from the gate-level G):

| N | query | M | t | controlled-G calls per run | P(one run rounds to M) | P(median of 3 runs rounds to M) |
|---|---|---|---|---|---|---|
| 16 | zero | 0 | 5 | 31 | 1.000 | 1.000 |
| 16 | one | 1 | 5 | 31 | 0.829 | 0.922 |
| 16 | two | 2 | 5 | 31 | 0.708 | 0.795 |
| 16 | three | 3 | 5 | 31 | 0.000 | 0.000 |
| 32 | zero | 0 | 6 | 63 | 1.000 | 1.000 |
| 32 | one | 1 | 6 | 63 | 0.838 | 0.930 |
| 32 | two | 2 | 6 | 63 | 0.931 | 0.986 |
| 32 | four | 4 | 6 | 63 | 0.638 | 0.701 |

![Figure 7](figures/fig7_counting.png)

The number of counting qubits t is chosen so that M = 1 can be told apart from M = 0.
At that precision the estimates for larger M are coarse. For N = 16 and M = 3, no outcome
rounds to 3: the two estimates nearest the true value are 2.34 and 3.56. The
engine's estimate was 3.56, which rounds to 4. This costs nothing here, because
k* is 1 for M = 4 and 1 for M = 3. Had it rounded down to 2, k* would have been
2, where the success probability for M = 3 drops to 0.616. The verification
step still guards correctness in that case: a weaker k costs queries, never correctness.
The same happened for N = 32, query `four`: the estimate 4.69 rounded to 5 and the
engine used k = 1 instead of k* = 2, yet all four matches were measured and verified.

*Figure 7. Counting outcome distributions. For M = 0 the phase is exactly 1/2 and
the outcome y = 2^(t-1) occurs with probability 1, so a zero-match database is
recognised with certainty in this noiseless simulation.*

BBHT with a budget, N = 32 (each cell: P(verified match found) / mean queries
spent, 20000 Monte Carlo runs on the simulated distributions):

| N = 32 query | c = 2 (budget 12) | c = 3 (budget 17) | c = 4 (budget 23) | c = 6 (budget 34) | c = 8 (budget 46) | c = 12 (budget 68) |
|---|---|---|---|---|---|---|
| zero (M=0) | 0.000 / 11.2 | 0.000 / 15.6 | 0.000 / 21.4 | 0.000 / 32.3 | 0.000 / 44.3 | 0.000 / 66.3 |
| one (M=1) | 0.796 / 7.4 | 0.939 / 8.3 | 0.994 / 8.6 | 1.000 / 8.6 | 1.000 / 8.6 | 1.000 / 8.6 |
| two (M=2) | 0.963 / 5.6 | 0.993 / 5.7 | 0.999 / 5.7 | 1.000 / 5.7 | 1.000 / 5.7 | 1.000 / 5.8 |
| four (M=4) | 0.996 / 3.9 | 0.999 / 3.9 | 0.999 / 3.9 | 1.000 / 3.9 | 1.000 / 3.9 | 1.000 / 3.9 |

![Figure 8](figures/fig8_bbht_budget.png)

*Figure 8. BBHT budget trade-off at N = 32.*

**What "no match" means.** For a zero-match query both strategies answer "no
match" and never return a record. The answer is
probabilistic, though. When a single match does exist, the budgeted BBHT finds it in a fraction
0.994 of runs at c = 4 (budget 23 queries) and 1.000 at c = 6
(budget 34), so a "no match" answer at c = 4 is wrong for a single-match database
in about 1 - 0.994 of cases. Quantum counting
identifies M = 1 at N = 32 in one run with probability 0.838. A classical
certificate that no record matches needs all N = 32 queries. At this size,
counting (63 controlled-G calls per run) costs more than that. The
quantum advantage for proving absence appears only for larger N.

## 5. Success probability vs iterations and database size (Task 5)

| N | query | M | k* | P(match) simulated at k* | sin²((2k*+1)θ) | max abs(sim - theory), all k | max ancilla leakage |
|---|---|---|---|---|---|---|---|
| 16 | zero | 0 | 0 | 0.000 | 0.000 | 0.0e+00 | 0.0e+00 |
| 16 | one | 1 | 3 | 0.961 | 0.961 | 1.1e-14 | 0.0e+00 |
| 16 | two | 2 | 2 | 0.945 | 0.945 | 1.4e-14 | 0.0e+00 |
| 16 | three | 3 | 1 | 0.949 | 0.949 | 1.6e-14 | 0.0e+00 |
| 32 | zero | 0 | 0 | 0.000 | 0.000 | 0.0e+00 | 0.0e+00 |
| 32 | one | 1 | 4 | 0.999 | 0.999 | 2.1e-14 | 0.0e+00 |
| 32 | two | 2 | 3 | 0.961 | 0.961 | 2.3e-14 | 0.0e+00 |
| 32 | four | 4 | 2 | 0.945 | 0.945 | 2.3e-14 | 0.0e+00 |

![Figure 5](figures/fig5_success_vs_k.png)

*Figure 5. P(measure a matching record) after k iterations: simulated statevector
(dots) and sin²((2k+1)θ), sin θ = √(M/N) (lines). The probability oscillates. Past k*
it falls again: for N = 16 and M = 3, one iteration gives 0.949 and two give 0.616.*

To study size, a single-match four-criterion query was chosen for N = 16, 32, 64, 128.
For 16 and 32 that is the benchmark query `one`. For 64 and 128 it is the first query in a fixed grid
(`find_query`) with exactly one match.

| N | simulated qubits | k* | P(match) at k* | gates / iteration | compile (s) | fused ms / iteration | unfused s / iteration |
|---|---|---|---|---|---|---|---|
| 16 | 18 | 3 | 0.961 | 214 | 0.23 | 22 | 0.04 |
| 32 | 19 | 4 | 0.999 | 452 | 1.16 | 31 | 0.20 |
| 64 | 20 | 6 | 0.997 | 808 | 3.94 | 50 | not run |
| 128 | 21 | 8 | 0.996 | 1566 | 15.22 | 144 | not run |

![Figure 6](figures/fig6_scaling.png)

*Figure 6. Left: success vs k for M = 1 at four sizes; k* grows like (π/4)√N and the
peak stays at or above 0.961. Right: expected queries to a verified match (log-log).*

## 6. Query counts, resources and runtime (Task 6)

### 6.1 Classical vs quantum query counts

A *query* is one call of the oracle O_f (quantum) or one evaluation of f on one
record (classical). The classical baseline scans the records in a random order
until f(x) = 1. Its expected cost is (N+1)/(M+1), and certifying M = 0 takes N queries. For Grover
with known M, one attempt costs k* oracle calls plus one classical check and succeeds
with probability p = P(match at k*), so the expected cost is (k*+1)/p.

| N | query | M | classical scan, measured mean | classical expected | classical worst case | k* | Grover, M known: expected queries | BBHT c=6: P(found) | BBHT c=6: mean queries |
|---|---|---|---|---|---|---|---|---|---|
| 16 | zero | 0 | 16.00 | 16.00 | 16 | 0 | n/a (no match) | 0.000 | 22.98 |
| 16 | one | 1 | 8.46 | 8.50 | 16 | 3 | 4.16 | 1.000 | 5.75 |
| 16 | two | 2 | 5.70 | 5.67 | 15 | 2 | 3.17 | 1.000 | 3.91 |
| 16 | three | 3 | 4.23 | 4.25 | 14 | 1 | 2.11 | 1.000 | 3.19 |
| 32 | zero | 0 | 32.00 | 32.00 | 32 | 0 | n/a (no match) | 0.000 | 32.34 |
| 32 | one | 1 | 16.55 | 16.50 | 32 | 4 | 5.00 | 1.000 | 8.58 |
| 32 | two | 2 | 10.97 | 11.00 | 31 | 3 | 4.16 | 1.000 | 5.74 |
| 32 | four | 4 | 6.56 | 6.60 | 29 | 2 | 3.17 | 1.000 | 3.91 |

| N | classical expected (N+1)/2 | classical worst | k* | P(match) at k* | Grover expected (k*+1)/p | BBHT mean (no budget) | (π/4)√N |
|---|---|---|---|---|---|---|---|
| 16 | 8.5 | 16 | 3 | 0.961 | 4.16 | 5.71 | 3.14 |
| 32 | 16.5 | 32 | 4 | 0.999 | 5.00 | 8.53 | 4.44 |
| 64 | 32.5 | 64 | 6 | 0.997 | 7.02 | 12.50 | 6.28 |
| 128 | 64.5 | 128 | 8 | 0.996 | 9.04 | 18.24 | 8.89 |

Classical cost grows like N/2, Grover like (π/4)√N. Already at N = 16 Grover with known M needs
fewer queries (4.16 vs 8.46), and at N = 128 it needs 9.04 vs
64.5. The unknown-M BBHT pays a constant factor (18.24 at N = 128) and
beats the classical scan from N = 16 on.

### 6.2 Qubits, depth and gate counts

Counts per circuit for N = 32, query `one`. "Gates" and "depth" in the first columns treat each
multi-controlled gate as one gate (mcxK = X with K controls, mczK = Z with K controls,
open controls included). The Clifford+T columns are after decomposition and cancellation; the
last column is before cancellation.

| circuit | qubits | gates | depth | gate counts by type (multi-controlled gates as primitives) | qubits incl. ancillas | Toffolis | Clifford+T gates | Clifford+T depth | CX | T-count | Clifford+T gates / depth without cancellation |
|---|---|---|---|---|---|---|---|---|---|---|---|
| qrom | 19 | 211 | 211 | cx 147, mcx5 64 | 22 | 120 | 1897 | 1323 | 867 | 840 | 7187 / 4160 |
| clauses | 19 | 4 | 1 | ccx 2, cx 2 | 19 | 2 | 36 | 12 | 14 | 14 | 36 / 12 |
| phase | 19 | 1 | 1 | mcz3 1 | 20 | 3 | 43 | 29 | 18 | 21 | 47 / 29 |
| oracle | 19 | 431 | 423 | ccx 4, cx 298, mcx5 128, mcz3 1 | 22 | 247 | 3895 | 2670 | 1780 | 1729 | 14493 / 8348 |
| diffuser | 19 | 21 | 5 | h 10, mcz4 1, x 10 | 21 | 5 | 93 | 50 | 30 | 35 | 97 / 50 |
| one iteration | 19 | 452 | 428 | ccx 4, cx 298, h 10, mcx5 128, mcz3 1, mcz4 1, x 10 | 22 | 252 | 3984 | 2718 | 1810 | 1764 | 14590 / 8396 |
| full search, k = 4 | 19 | 1813 | 1713 | ccx 16, cx 1192, h 45, mcx5 512, mcz3 4, mcz4 4, x 40 | 22 | 1008 | 15905 | 10873 | 7240 | 7056 | 58365 / 33585 |

The QROM load and unload make up 97 % of the oracle's Clifford+T gates. The
predicate and phase are small, because thresholds compile to one or two cubes.
The complete search at N = 32 with k = 4 needs 15905
Clifford+T gates, depth 10873 and T-count 7056.

All benchmark queries, full search circuit at k* (k = 1 for the zero-match queries,
to show the cost of one iteration):

| circuit | qubits | gates | depth | gate counts by type (multi-controlled gates as primitives) | qubits incl. ancillas | Toffolis | Clifford+T gates | Clifford+T depth | CX | T-count | Clifford+T gates / depth without cancellation |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 16/zero full, k = 1 | 18 | 216 | 193 | ccx 4, cx 126, h 12, mcx4 64, mcz3 2, x 8 | 20 | 122 | 1926 | 1281 | 858 | 854 | 5364 / 3067 |
| 16/one full, k = 3 | 18 | 646 | 577 | ccx 18, cx 378, h 28, mcx4 192, mcz3 6, x 24 | 20 | 372 | 5854 | 3841 | 2610 | 2604 | 16198 / 9199 |
| 16/two full, k = 2 | 18 | 428 | 385 | ccx 12, cx 248, h 20, mcx4 128, mcz3 4, x 16 | 20 | 248 | 3892 | 2561 | 1736 | 1736 | 10780 / 6133 |
| 16/three full, k = 1 | 18 | 216 | 193 | ccx 6, cx 124, h 12, mcx4 64, mcz3 2, x 8 | 20 | 124 | 1958 | 1281 | 868 | 868 | 5400 / 3067 |
| 32/zero full, k = 1 | 19 | 457 | 429 | ccx 4, cx 298, h 15, mcx5 128, mcz3 1, mcz4 1, x 10 | 22 | 252 | 3989 | 2719 | 1810 | 1764 | 14595 / 8397 |
| 32/one full, k = 4 | 19 | 1813 | 1713 | ccx 16, cx 1192, h 45, mcx5 512, mcz3 4, mcz4 4, x 40 | 22 | 1008 | 15905 | 10873 | 7240 | 7056 | 58365 / 33585 |
| 32/two full, k = 3 | 19 | 1367 | 1285 | ccx 12, cx 894, h 35, mcx3 6, mcx5 384, mcz3 3, mcz4 3, x 30 | 22 | 774 | 12197 | 8389 | 5538 | 5418 | 44069 / 25423 |
| 32/four full, k = 2 | 19 | 917 | 857 | ccx 8, cx 596, h 25, mcx3 8, mcx5 256, mcz3 2, mcz4 2, x 20 | 22 | 528 | 8313 | 5645 | 3764 | 3696 | 29561 / 17017 |

Scaling with N (single-match queries):

| circuit | qubits | gates | depth | gate counts by type (multi-controlled gates as primitives) | qubits incl. ancillas | Toffolis | Clifford+T gates | Clifford+T depth | CX | T-count | Clifford+T gates / depth without cancellation |
|---|---|---|---|---|---|---|---|---|---|---|---|
| N = 16, oracle | 18 | 197 | 187 | ccx 6, cx 126, mcx4 64, mcz3 1 | 20 | 121 | 1901 | 1250 | 852 | 847 | 5335 / 3036 |
| N = 32, oracle | 19 | 431 | 423 | ccx 4, cx 298, mcx5 128, mcz3 1 | 22 | 247 | 3895 | 2670 | 1780 | 1729 | 14493 / 8348 |
| N = 64, oracle | 20 | 783 | 775 | ccx 4, cx 522, mcx3 2, mcx6 254, mcz3 1 | 24 | 507 | 7899 | 5424 | 3564 | 3549 | 36553 / 21164 |
| N = 128, oracle | 21 | 1537 | 1529 | ccx 4, cx 1024, mcx3 2, mcx7 506, mcz3 1 | 26 | 1015 | 15775 | 10878 | 7114 | 7105 | 88275 / 51192 |
| N = 16, full k = 3 | 18 | 646 | 577 | ccx 18, cx 378, h 28, mcx4 192, mcz3 6, x 24 | 20 | 372 | 5854 | 3841 | 2610 | 2604 | 16198 / 9199 |
| N = 32, full k = 4 | 19 | 1813 | 1713 | ccx 16, cx 1192, h 45, mcx5 512, mcz3 4, mcz4 4, x 40 | 22 | 1008 | 15905 | 10873 | 7240 | 7056 | 58365 / 33585 |
| N = 64, full k = 6 | 20 | 4854 | 4681 | ccx 24, cx 3132, h 78, mcx3 12, mcx6 1524, mcz3 6, mcz5 6, x 72 | 24 | 3084 | 48046 | 32941 | 21636 | 21588 | 220110 / 127381 |
| N = 128, full k = 8 | 21 | 12535 | 12273 | ccx 32, cx 8192, h 119, mcx3 16, mcx7 4048, mcz3 8, mcz6 8, x 112 | 26 | 8192 | 127305 | 87697 | 57344 | 57344 | 707527 / 410209 |

![Figure 9](figures/fig9_resources.png)

*Figure 9. Left: Clifford+T gates per oracle call by type. Right: depth of one Grover
iteration with and without the adjacent-gate cancellation pass.*

**An honest reading of these numbers.** Grover saves *oracle queries*, but this
oracle has to load the whole database through the QROM on every call. Its gate count
therefore grows linearly in N: up to two n-controlled X gates per record for the load and two for
the unload, so up to 4N address decoders per call. The total gate
count of the search, (π/4)√N oracle calls of O(N log N) gates each, is larger than
the N predicate evaluations of a classical scan. The speed-up applies when the
oracle is cheap relative to the data, for example a database held in a
quantum-accessible memory (QRAM) with logarithmic access cost, or an implicitly
defined search space. With an explicitly loaded table it does not apply.

### 6.3 Simulator runtime

Two exact simulators are included. The *reference* simulator applies one gate at a time by tensor slicing.
The *fused* simulator folds every run of X-type and diagonal gates into one gather
index and phase vector, and each H layer on the index register into one matmul.
Tests check that the two agree on random circuits. Every amplitude in this report comes from the fused simulator
running the gate-level circuits.

| N | qubits simulated | unfused, s / iteration | fused, ms / iteration |
|---|---|---|---|
| 16 | 18 | 0.04 | 22 |
| 32 | 19 | 0.20 | 31 |

Compile times and N = 64, 128 are in the scaling table in Section 5. Simulating the
decomposed Clifford+T oracle of query 16/one took 7.3 s to compile and 3.02 s
to run. Timings were taken on a 16-core machine (Python 3.14.4, NumPy 2.5.5) shared
with other jobs: the 1-minute load average was 9.82 and 7.67 at the start of the
two timed stages. Treat the timings as upper bounds: an earlier run with load average near 20
was several times slower, and only the timings changed between runs.

## 7. The search tool

```bash
.venv/bin/python search.py --size 32 --where dept=Math --where "gpa>=3.5" --where "age<=21" --where eligible=yes --check
```

The tool parses the criteria, prints their encodings, and builds the oracle and the
diffuser. It reports qubits, gates, depth and T-count (high level and
Clifford+T), estimates M with quantum counting, runs Grover and prints the verified matches with their attributes.
`--mode bbht` uses the randomized strategy instead and stops at the first verified match. `--mode known --matches M` uses
a user-supplied M. `--draw iteration.png` saves the circuit diagram, `--show-db` prints the
table, and `--check` adds the classical scan for comparison. The engine results table in
Section 4.2 comes from the same `search()` function the tool calls, run on every benchmark
query with fixed seeds.

## 8. Tests

`tests/test_qsearch.py` (run with `.venv/bin/python -m pytest`):

* every gate type, with 1 to 3 controls in every polarity, against dense matrices built from Kronecker products;
  fused vs reference simulator on random circuits;
* Toffoli to Clifford+T exactly (not just up to phase), V-chain MCX on every basis
  state for 3 to 6 controls, lowered gates with open controls and Z targets, and gate cancellation preserving
  the unitary;
* disjoint cube covers for all 256 subsets of 3-bit codes, criterion parsing,
  database reproducibility and lossless encoding;
* **the oracle marks exactly the classical matches** (25 queries, every basis state, QROM contents,
  each clause bit and the final AND), the phase oracle is exactly (-1)^f with clean ancillas,
  and the decomposed oracle equals the high-level one;
* Grover success equals theory for k = 0..8, zero matches leave the distribution uniform,
  counting eigenphases and estimates are correct, and the engine never reports an unverified match in any mode
  (zero-match queries always give "no match"), plus the BBHT and classical-scan statistics.

## 9. Limitations

* The simulation is noiseless. On hardware the 2718-deep Clifford+T iteration
  would need error correction.
* The V-chain uses clean ancillas. Dirty-ancilla or relative-phase Toffoli
  constructions, and true unary-iteration QROM, would cut the T-count further.
* Quantum counting is simulated with the exact restriction of G to the index register and
  dense matrix powers. A gate-level controlled-G would add one control to every gate,
  and its cost is reported only as controlled-G call counts.
* N = 16 and 32 are far too small for a practical advantage: counting and budgeted BBHT
  cost more queries than a classical certificate of absence at these sizes.

## Reproducing

```bash
./run_all.sh
```

This creates `.venv`, installs `requirements.txt`, runs the tests, runs
`run_experiments.py` (results cached in `results/*.json`; `--force` reruns) and
`make_figures.py`, which writes `figures/*.png`, `results/tables.md` and this
report from `report_template.md`.

## Appendix A: the databases

N = 16 (seed 420); the last column names the benchmark queries each record satisfies.

| idx | id | dept | GPA | age | eligible | matches query |
|---|---|---|---|---|---|---|
| 0 | S000 | CS | 3.50 | 18 | no |  |
| 1 | S001 | Physics | 3.75 | 19 | yes | two |
| 2 | S002 | CS | 3.50 | 21 | no | one |
| 3 | S003 | Physics | 2.75 | 22 | no |  |
| 4 | S004 | Math | 2.25 | 18 | no |  |
| 5 | S005 | Math | 3.00 | 20 | no |  |
| 6 | S006 | CS | 3.50 | 18 | yes | three |
| 7 | S007 | CS | 2.50 | 18 | yes |  |
| 8 | S008 | CS | 3.50 | 18 | yes | three |
| 9 | S009 | CS | 2.75 | 19 | no |  |
| 10 | S010 | Physics | 3.00 | 19 | no |  |
| 11 | S011 | EE | 2.75 | 20 | no |  |
| 12 | S012 | Math | 3.00 | 19 | no |  |
| 13 | S013 | CS | 3.50 | 18 | yes | three |
| 14 | S014 | Physics | 3.00 | 25 | no |  |
| 15 | S015 | Physics | 3.75 | 19 | yes | two |

N = 32 (seed 420):

| idx | id | dept | GPA | age | eligible | matches query |
|---|---|---|---|---|---|---|
| 0 | S000 | Physics | 3.25 | 22 | yes | four |
| 1 | S001 | Physics | 3.25 | 19 | yes | four |
| 2 | S002 | CS | 3.25 | 18 | yes | two |
| 3 | S003 | CS | 2.50 | 19 | no |  |
| 4 | S004 | Physics | 2.75 | 22 | no |  |
| 5 | S005 | CS | 2.50 | 23 | yes |  |
| 6 | S006 | EE | 3.00 | 20 | no |  |
| 7 | S007 | Physics | 3.25 | 21 | yes | four |
| 8 | S008 | EE | 3.00 | 19 | no |  |
| 9 | S009 | EE | 3.00 | 20 | no |  |
| 10 | S010 | EE | 3.00 | 24 | no |  |
| 11 | S011 | Math | 3.50 | 20 | yes | one |
| 12 | S012 | CS | 2.75 | 18 | no |  |
| 13 | S013 | Physics | 2.50 | 21 | no |  |
| 14 | S014 | Physics | 2.75 | 24 | yes |  |
| 15 | S015 | Physics | 3.25 | 20 | no |  |
| 16 | S016 | CS | 2.25 | 20 | no |  |
| 17 | S017 | Math | 3.25 | 19 | yes |  |
| 18 | S018 | Physics | 3.50 | 19 | no |  |
| 19 | S019 | Physics | 2.75 | 21 | no |  |
| 20 | S020 | Math | 3.25 | 18 | yes |  |
| 21 | S021 | Math | 2.75 | 21 | no |  |
| 22 | S022 | EE | 3.75 | 23 | yes |  |
| 23 | S023 | Math | 2.75 | 18 | no |  |
| 24 | S024 | Math | 2.50 | 21 | no |  |
| 25 | S025 | CS | 3.25 | 21 | yes | two |
| 26 | S026 | Physics | 3.75 | 20 | yes | four |
| 27 | S027 | CS | 3.75 | 20 | no |  |
| 28 | S028 | EE | 2.50 | 23 | no |  |
| 29 | S029 | Physics | 2.25 | 23 | no |  |
| 30 | S030 | Physics | 3.50 | 18 | no |  |
| 31 | S031 | Math | 3.50 | 25 | yes |  |
