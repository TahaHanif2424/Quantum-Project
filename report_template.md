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
* Simulated success probabilities agree with sin²((2k+1)θ) to {{max_err}} for every
  benchmark query and every k. Ancilla leakage after uncomputation is at most {{max_leak}}.
* With {{shots}} shots at k*, the single-match query hits its record with frequency
  {{s16one}} (exact {{s16one_exact}}) at N = 16 and {{s32one}} (exact {{s32one_exact}}) at N = 32.
* The search engine (quantum counting, then Grover, then a classical check of each
  candidate) returned exactly the true match set for {{engine_all_correct}} {{engine_n}} benchmark
  queries. In the two zero-match cases it reports "no match": every claimed match is verified against f.
* Queries to a verified single match at N = 32: classical random scan {{q32one_classical}} on average,
  Grover with known M {{q32one_grover}}. At N = 128 the figures are {{q128_classical}} and {{q128_grover}}.
* Resources for one Grover iteration at N = 32: {{iter32_qubits}} qubits and {{iter32_high_gates}} gates with
  multi-controlled gates as primitives. In Clifford+T that becomes {{iter32_qubits_ct}} qubits,
  {{iter32_ct_gates}} gates, depth {{iter32_ct_depth}} and T-count {{iter32_tcount}}. Cancelling adjacent
  inverse pairs brought it down from {{iter32_ct_raw_gates}} gates and depth {{iter32_ct_raw_depth}}.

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

{{TABLE:queries}}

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

   {{TABLE:encodings}}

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
oracle of query 16/one ({{dec_qubits}} qubits, {{dec_gates}} Clifford+T gates) was also simulated on the
uniform superposition. Its largest amplitude error against (-1)^f(x)/4 was {{dec_err}}.

{{TABLE:mcx}}

![Figure 3a](figures/fig3a_mcx4_vchain.png)
![Figure 3b](figures/fig3b_toffoli_clifford_t.png)

*Figure 3. (a) MCX with four controls as a Toffoli V-chain. (b) The Clifford+T Toffoli.*

## 4. Zero, one and multiple matches (Task 4)

### 4.1 Measured output distributions

For every benchmark query the circuit was simulated at k* = round(π/(4θ) - 1/2)
iterations, and {{shots}} measurement shots of the index register were sampled from the
resulting distribution (seeded multinomial):

{{TABLE:shots}}

![Figure 4a](figures/fig4_shots_N16.png)
![Figure 4b](figures/fig4_shots_N32.png)

*Figure 4. Shot histograms at k*. Blue bars are the records that satisfy every
criterion, gray bars the rest, and black ticks the exact expected counts. For zero matches k* = 0 and the
output is uniform.*

With no match the oracle is the identity, so the uniform superposition is an
eigenvector of G and the distribution stays exactly uniform for every k. The largest
deviation from 1/N over all simulated k is {{zero_dev}}. Grover then returns a uniformly random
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

Engine results for every benchmark query (counting mode, {{shots}} shots for the final
Grover stage). Oracle queries count the counting runs plus a single Grover run of
k iterations, since one run suffices to obtain a candidate. The histogram shots are
for illustration and are not counted.

{{TABLE:engine}}

Quantum counting distributions (exact, from the gate-level G):

{{TABLE:counting}}

![Figure 7](figures/fig7_counting.png)

The number of counting qubits t is chosen so that M = 1 can be told apart from M = 0.
At that precision the estimates for larger M are coarse. For N = 16 and M = 3, no outcome
rounds to 3: the two estimates nearest the true value are {{cnt3_lo}} and {{cnt3_hi}}. The
engine's estimate was {{eng16three_est}}, which rounds to 4. This costs nothing here, because
k* is {{k16_m4}} for M = 4 and {{k16_m3}} for M = 3. Had it rounded down to 2, k* would have been
{{k16_m2}}, where the success probability for M = 3 drops to {{c16three_k2_again}}. The verification
step still guards correctness in that case: a weaker k costs queries, never correctness.
The same happened for N = 32, query `four`: the estimate {{eng32four_est}} rounded to 5 and the
engine used k = {{eng32four_k}} instead of k* = 2, yet all four matches were measured and verified.

*Figure 7. Counting outcome distributions. For M = 0 the phase is exactly 1/2 and
the outcome y = 2^(t-1) occurs with probability 1, so a zero-match database is
recognised with certainty in this noiseless simulation.*

BBHT with a budget, N = 32 (each cell: P(verified match found) / mean queries
spent, {{trials}} Monte Carlo runs on the simulated distributions):

{{TABLE:bbht}}

![Figure 8](figures/fig8_bbht_budget.png)

*Figure 8. BBHT budget trade-off at N = 32.*

**What "no match" means.** For a zero-match query both strategies answer "no
match" and never return a record. The answer is
probabilistic, though. When a single match does exist, the budgeted BBHT finds it in a fraction
{{bb_32_one_4_found}} of runs at c = 4 (budget {{bb_budget_4}} queries) and {{bb_32_one_6_found}} at c = 6
(budget {{bb_budget_6}}), so a "no match" answer at c = 4 is wrong for a single-match database
in about 1 - {{bb_32_one_4_found}} of cases. Quantum counting
identifies M = 1 at N = 32 in one run with probability {{cnt_32_one_p}}. A classical
certificate that no record matches needs all N = 32 queries. At this size,
counting ({{cnt_32_one_calls}} controlled-G calls per run) costs more than that. The
quantum advantage for proving absence appears only for larger N.

## 5. Success probability vs iterations and database size (Task 5)

{{TABLE:curves}}

![Figure 5](figures/fig5_success_vs_k.png)

*Figure 5. P(measure a matching record) after k iterations: simulated statevector
(dots) and sin²((2k+1)θ), sin θ = √(M/N) (lines). The probability oscillates. Past k*
it falls again: for N = 16 and M = 3, one iteration gives {{c16three_k1}} and two give {{c16three_k2}}.*

To study size, a single-match four-criterion query was chosen for N = 16, 32, 64, 128.
For 16 and 32 that is the benchmark query `one`. For 64 and 128 it is the first query in a fixed grid
(`find_query`) with exactly one match.

{{TABLE:scaling}}

![Figure 6](figures/fig6_scaling.png)

*Figure 6. Left: success vs k for M = 1 at four sizes; k* grows like (π/4)√N and the
peak stays at or above {{scal_min_peak}}. Right: expected queries to a verified match (log-log).*

## 6. Query counts, resources and runtime (Task 6)

### 6.1 Classical vs quantum query counts

A *query* is one call of the oracle O_f (quantum) or one evaluation of f on one
record (classical). The classical baseline scans the records in a random order
until f(x) = 1. Its expected cost is (N+1)/(M+1), and certifying M = 0 takes N queries. For Grover
with known M, one attempt costs k* oracle calls plus one classical check and succeeds
with probability p = P(match at k*), so the expected cost is (k*+1)/p.

{{TABLE:query_counts}}

{{TABLE:query_scaling}}

Classical cost grows like N/2, Grover like (π/4)√N. Already at N = 16 Grover with known M needs
fewer queries ({{q16one_grover}} vs {{q16one_classical}}), and at N = 128 it needs {{q128_grover}} vs
{{q128_classical}}. The unknown-M BBHT pays a constant factor ({{q128_bbht}} at N = 128) and
beats the classical scan from N = {{bbht_beats_from}} on.

### 6.2 Qubits, depth and gate counts

Counts per circuit for N = 32, query `one`. "Gates" and "depth" in the first columns treat each
multi-controlled gate as one gate (mcxK = X with K controls, mczK = Z with K controls,
open controls included). The Clifford+T columns are after decomposition and cancellation; the
last column is before cancellation.

{{TABLE:res_parts}}

The QROM load and unload make up {{qrom32_share}} % of the oracle's Clifford+T gates. The
predicate and phase are small, because thresholds compile to one or two cubes.
The complete search at N = 32 with k = {{full32_k}} needs {{full32_ct_gates}}
Clifford+T gates, depth {{full32_ct_depth}} and T-count {{full32_tcount}}.

All benchmark queries, full search circuit at k* (k = 1 for the zero-match queries,
to show the cost of one iteration):

{{TABLE:res_queries}}

Scaling with N (single-match queries):

{{TABLE:res_scaling}}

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
| 16 | 18 | {{ref16}} | {{fused16}} |
| 32 | 19 | {{ref32}} | {{fused32}} |

Compile times and N = 64, 128 are in the scaling table in Section 5. Simulating the
decomposed Clifford+T oracle of query 16/one took {{dec_compile}} s to compile and {{dec_run}} s
to run. Timings were taken on a {{cpus}}-core machine (Python {{python}}, NumPy {{numpy}}) shared
with other jobs: the 1-minute load average was {{load_scaling}} and {{load_res}} at the start of the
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

* The simulation is noiseless. On hardware the {{iter32_ct_depth}}-deep Clifford+T iteration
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

{{TABLE:db16}}

N = 32 (seed 420):

{{TABLE:db32}}
