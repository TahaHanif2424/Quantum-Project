"""Build figures/*.png, results/tables.md and REPORT.md from results/*.json.

REPORT.md is rendered from report_template.md: every {{name}} placeholder is
replaced by a number or table computed here from the cached results, so the
report cannot drift from the experiments.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from qsearch import decompose, draw, grover  # noqa: E402
from qsearch.circuit import Circuit  # noqa: E402
from qsearch.database import generate_database  # noqa: E402
from qsearch.oracle import SearchProblem  # noqa: E402
from qsearch.queries import QUERIES, criteria  # noqa: E402

ROOT = Path(__file__).parent
RES, FIG = ROOT / "results", ROOT / "figures"
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]  # categorical slots 1-4, fixed order
GRAY, INK, INK2, GRID = "#b8b8b8", "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.6, "axes.axisbelow": True, "legend.frameon": False, "axes.titlesize": 9.5,
    "axes.titleweight": "bold", "lines.linewidth": 2, "savefig.dpi": 160,
})

V: dict[str, str] = {}  # report placeholders


def load(name):
    return json.loads((RES / f"{name}.json").read_text())


def save(fig, name):
    FIG.mkdir(exist_ok=True)
    fig.savefig(FIG / name, bbox_inches="tight")
    plt.close(fig)


def md_table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def f3(x):
    return f"{x:.3f}"


def fmt_counts(c: dict, keys=None) -> str:
    keys = keys or sorted(c)
    return ", ".join(f"{k} {c[k]}" for k in keys if c.get(k))


# ------------------------------------------------------------------ circuits
def circuit_figures():
    db = generate_database(16, 420)
    p = SearchProblem(db, criteria(QUERIES[16]["one"]))
    it = p.grover_iteration()
    draw.draw(it, str(FIG / "fig1_grover_iteration_N16.png"), cols_per_row=56,
              title="One Grover iteration, N = 16, query 'one': " + ", ".join(QUERIES[16]["one"]))
    # predicate part only, larger, for the N = 32 query with four matches
    p32 = SearchProblem(generate_database(32, 420), criteria(QUERIES[32]["four"]))
    c = p32.new_circuit()
    c.section("clauses")
    clauses = p32.clause_gates(c)
    c.extend(clauses)
    c.section("phase")
    c.extend(p32.phase_gates(c))
    c.section("uncompute clauses")
    c.extend([g.inverse() for g in reversed(clauses)])
    keep = sorted({q for g in c.gates for q in g.qubits})
    sub = Circuit(len(keep))
    remap = {q: i for i, q in enumerate(keep)}
    labels = c.qubit_labels()
    from qsearch.circuit import Gate
    sub.gates = [Gate(g.name, remap[g.target], tuple(remap[q] for q in g.controls), g.ctrl_state) for g in c.gates]
    sub.sections = c.sections
    draw.draw(sub, str(FIG / "fig2_predicate_N32.png"), wire_labels=[labels[q] for q in keep],
              title="Predicate and phase, N = 32, query 'four': " + ", ".join(QUERIES[32]["four"]))
    # MCX decomposition: 4 controls with V-chain, then one Toffoli in Clifford+T
    m = Circuit()
    m.add_register("c", 4)
    m.add_register("t", 1)
    m.add_register("anc", 2)
    m.extend(decompose.mcx_vchain([0, 1, 2, 3], 4, [5, 6]))
    draw.draw(m, str(FIG / "fig3a_mcx4_vchain.png"), title="MCX with 4 controls as a V-chain of 5 Toffolis (2 clean ancillas)")
    t = Circuit()
    t.add_register("c", 2)
    t.add_register("t", 1)
    t.extend(decompose.toffoli_clifford_t(0, 1, 2))
    draw.draw(t, str(FIG / "fig3b_toffoli_clifford_t.png"), title="Toffoli in Clifford+T: 6 CX, 7 T/T†, 2 H")


# ------------------------------------------------------------------ data figures
def shots_figures(shots):
    for N in (16, 32):
        names = list(QUERIES[N])
        fig, axes = plt.subplots(2, 2, figsize=(9, 5.2), sharey=False)
        for ax, name in zip(axes.flat, names):
            r = shots[f"{N}/{name}"]
            counts = np.array(r["counts"])
            marked = set(DBM[N][name])
            colors = [SERIES[0] if x in marked else GRAY for x in range(N)]
            ax.bar(range(N), counts, color=colors, width=0.8, edgecolor="white", linewidth=0.5)
            ax.scatter(range(N), np.array(r["exact"]) * r["shots"], marker="_", s=25, color=INK, zorder=3,
                       label="exact expectation")
            ax.set_title(f"'{name}' (M = {r['M']}), k = {r['k']}: P(match) shots {r['p_shots']:.3f}, exact {r['p_exact']:.3f}",
                         loc="left", fontsize=8.5)
            ax.set_xlabel("measured record index")
            ax.set_ylabel(f"count of {r['shots']} shots")
            ax.set_xticks(range(0, N, 2 if N == 16 else 4))
        axes.flat[0].legend(loc="upper right", fontsize=7.5)
        fig.suptitle(f"Measured output distributions, N = {N} (blue = records satisfying all criteria)",
                     x=0.01, ha="left", fontsize=10, fontweight="bold")
        fig.tight_layout()
        save(fig, f"fig4_shots_N{N}.png")


def curves_figure(curves):
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.4), sharey=True)
    for ax, N in zip(axes, (16, 32)):
        keys = [k for k in curves if k.startswith(f"{N}/")]
        for i, key in enumerate(keys):
            r = curves[key]
            ks = np.arange(r["kmax"] + 1)
            kk = np.linspace(0, r["kmax"], 400)
            th = np.arcsin(math.sqrt(r["M"] / N))
            ax.plot(kk, np.sin((2 * kk + 1) * th) ** 2, color=SERIES[i], lw=1.2, alpha=0.6)
            ax.plot(ks, r["simulated"], "o", color=SERIES[i], ms=4.5, mec="white", mew=0.8,
                    label=f"M = {r['M']} ('{key.split('/')[1]}')")
        ax.set_title(f"N = {N}", loc="left")
        ax.set_xlabel("Grover iterations k")
        ax.set_ylim(-0.03, 1.03)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2, fontsize=7.5)
    axes[0].set_ylabel("P(measure a matching record)")
    fig.suptitle("Success probability vs iterations: simulated (dots) and sin²((2k+1)θ) (lines)",
                 x=0.01, ha="left", fontsize=10, fontweight="bold")
    fig.tight_layout()
    save(fig, "fig5_success_vs_k.png")


def scaling_figure(scaling, queries):
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.4))
    ax = axes[0]
    for i, (N, r) in enumerate(scaling["sizes"].items()):
        ks = np.arange(len(r["simulated"]))
        kk = np.linspace(0, ks[-1], 400)
        th = np.arcsin(math.sqrt(len(r["matches"]) / int(N)))
        ax.plot(kk, np.sin((2 * kk + 1) * th) ** 2, color=SERIES[i], lw=1.2, alpha=0.6)
        ax.plot(ks, r["simulated"], "o", color=SERIES[i], ms=4, mec="white", mew=0.8, label=f"N = {N}, k* = {r['k_opt']}")
    ax.set_xlabel("Grover iterations k")
    ax.set_ylabel("P(match), M = 1")
    ax.set_title("Single-match queries, four sizes", loc="left")
    ax.legend(fontsize=7.5, loc="upper right")
    ax = axes[1]
    Ns = np.array([int(n) for n in queries["scaling"]])
    q = queries["scaling"]
    ax.plot(Ns, [q[str(n)]["classical_expected"] for n in Ns], "-o", color=SERIES[1], ms=5, label="classical scan, expected (N+1)/2")
    ax.plot(Ns, [q[str(n)]["known_m_expected_total"] for n in Ns], "-o", color=SERIES[0], ms=5,
            label="Grover, M known: (k*+1)/p")
    ax.plot(Ns, [q[str(n)]["bbht_unbounded_mean_total"] for n in Ns], "-o", color=SERIES[2], ms=5,
            label="BBHT, M unknown (incl. checks)")
    ax.set_xscale("log", base=2)
    ax.set_yscale("log", base=2)
    ax.set_xticks(Ns, [str(n) for n in Ns])
    ax.set_xlabel("database size N")
    ax.set_ylabel("expected queries to a verified match")
    ax.set_title("Query cost vs N (M = 1)", loc="left")
    ax.legend(fontsize=7.5, loc="upper left")
    fig.tight_layout()
    save(fig, "fig6_scaling.png")


def counting_figure(counting):
    fig, axes = plt.subplots(2, 4, figsize=(11, 4.4))
    for row, N in enumerate((16, 32)):
        for ax, name in zip(axes[row], QUERIES[N]):
            r = counting[f"{N}/{name}"]
            T = 2 ** r["t"]
            dist = np.array(r["distribution"])
            ok = [round(e) == r["M"] for e in r["estimates"]]
            ax.bar(range(T), dist, color=[SERIES[0] if o else GRAY for o in ok], width=0.9)
            ax.set_title(f"N = {N}, '{name}' (M = {r['M']})", loc="left", fontsize=8.5)
            ax.text(0.98, 0.95, f"P(round(M̂) = M) = {r['p_round_correct']:.2f}", transform=ax.transAxes,
                    ha="right", va="top", fontsize=7.5, color=INK)
            ax.set_xlabel(f"phase register outcome y (t = {r['t']})", fontsize=8)
            ax.set_ylim(0, 1.05)
    axes[0, 0].set_ylabel("probability")
    axes[1, 0].set_ylabel("probability")
    fig.suptitle("Quantum counting: outcome distributions (blue = outcomes whose estimate rounds to the true M)",
                 x=0.01, ha="left", fontsize=10, fontweight="bold")
    fig.tight_layout()
    save(fig, "fig7_counting.png")


def bbht_figure(queries):
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.4))
    fs = queries["budget_factors"]
    keys = [k for k in queries["per_query"] if k.startswith("32/")]
    for i, key in enumerate(keys):
        r = queries["per_query"][key]
        bb = r["bbht"]
        axes[0].plot(fs, [bb[str(f)]["found_rate"] for f in fs], "-o", ms=4.5, color=SERIES[i],
                     label=f"M = {r['M']} ('{key.split('/')[1]}')")
        axes[1].plot(fs, [bb[str(f)]["mean_total"] for f in fs], "-o", ms=4.5, color=SERIES[i],
                     label=f"M = {r['M']}")
    axes[1].axhline(32, color=INK2, lw=1, ls="--")
    axes[1].text(fs[0], 33, "classical certificate of 'no match': 32 queries", fontsize=7.5, color=INK2)
    axes[0].set_ylabel("P(verified match found)")
    axes[1].set_ylabel("mean queries (oracle + checks)")
    for ax in axes:
        ax.set_xlabel("budget factor c (budget = c·√N queries)")
    axes[0].set_title("BBHT with a query budget, N = 32", loc="left")
    axes[1].set_title("Queries spent", loc="left")
    axes[0].legend(fontsize=7.5, loc="center right")
    fig.tight_layout()
    save(fig, "fig8_bbht_budget.png")


def resources_figure(res):
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.4))
    Ns = list(res["scaling"])
    kinds = ["cx", "t+tdg", "h", "x"]
    bottoms = np.zeros(len(Ns))
    for i, kind in enumerate(kinds):
        vals = []
        for n in Ns:
            c = res["scaling"][n]["oracle"]["clifford_t"]["counts"]
            vals.append(c.get("t", 0) + c.get("tdg", 0) if kind == "t+tdg" else c.get(kind, 0))
        axes[0].bar(Ns, vals, bottom=bottoms, color=SERIES[i], label=kind.upper().replace("+TDG", " + T†"),
                    edgecolor="white", linewidth=1)
        bottoms += vals
    axes[0].set_xlabel("database size N")
    axes[0].set_ylabel("gates in one oracle call")
    axes[0].set_title("Clifford+T gate counts per oracle (after cancellation)", loc="left")
    axes[0].legend(fontsize=7.5)
    x = np.arange(len(Ns))
    raw = [res["scaling"][n]["iteration"]["clifford_t_raw"]["depth"] for n in Ns]
    opt = [res["scaling"][n]["iteration"]["clifford_t"]["depth"] for n in Ns]
    axes[1].bar(x - 0.2, raw, width=0.38, color=SERIES[1], label="naive V-chains")
    axes[1].bar(x + 0.2, opt, width=0.38, color=SERIES[0], label="after adjacent-gate cancellation")
    axes[1].set_xticks(x, Ns)
    axes[1].set_xlabel("database size N")
    axes[1].set_ylabel("circuit depth")
    axes[1].set_title("Clifford+T depth of one Grover iteration", loc="left")
    axes[1].legend(fontsize=7.5)
    fig.tight_layout()
    save(fig, "fig9_resources.png")


# ------------------------------------------------------------------ tables & values
def tables(db_json, curves, scaling, shots, counting, queries, res):
    T = {}
    for N in (16, 32):
        s = db_json["sizes"][str(N)]
        rows = [(r["index"], r["name"], r["dept"], f"{r['gpa']:.2f}", r["age"], "yes" if r["eligible"] else "no",
                 ", ".join(n for n, q in s["queries"].items() if r["index"] in q["matches"]))
                for r in s["records"]]
        T[f"db{N}"] = md_table(["idx", "id", "dept", "GPA", "age", "eligible", "matches query"], rows)
    rows = []
    for N in (16, 32):
        for name, q in db_json["sizes"][str(N)]["queries"].items():
            rows.append((N, name, ", ".join(f"`{c}`" for c in q["criteria"]), len(q["matches"]),
                         ", ".join(map(str, q["matches"])) or "none"))
    T["queries"] = md_table(["N", "query", "criteria", "M", "matching indices"], rows)
    enc = db_json["sizes"]["32"]["queries"]["four"]["encodings"]
    T["encodings"] = md_table(["criterion", "allowed codes", "cubes (bit: value)"],
                              [(e["criterion"], e["allowed_codes"], "; ".join(
                                  "{" + ", ".join(f"b{k}={v}" for k, v in c.items()) + "}" for c in e["cubes"]))
                               for e in enc]).replace("\n", "\n   ")  # indented inside a list item
    rows = []
    for key, r in curves.items():
        k = r["k_opt"]
        rows.append((r["N"], key.split("/")[1], r["M"], k, f3(r["simulated"][k]), f3(r["theory"][k]),
                     f"{r['max_abs_error']:.1e}", f"{r['max_leak']:.1e}"))
    T["curves"] = md_table(["N", "query", "M", "k*", "P(match) simulated at k*", "sin²((2k*+1)θ)",
                            "max abs(sim - theory), all k", "max ancilla leakage"], rows)
    rows = []
    for N, r in scaling["sizes"].items():
        rows.append((N, r["qubits"], r["k_opt"], f3(r["simulated"][r["k_opt"]]), r["gates_per_iteration"],
                     f"{r['compile_seconds']:.2f}", f"{r['seconds_per_iteration'] * 1e3:.0f}",
                     f"{res['scaling'][N]['reference_seconds_per_iteration']:.2f}"
                     if res["scaling"][N]["reference_seconds_per_iteration"] else "not run"))
    T["scaling"] = md_table(["N", "simulated qubits", "k*", "P(match) at k*", "gates / iteration",
                             "compile (s)", "fused ms / iteration", "unfused s / iteration"], rows)
    rows = []
    for key, r in shots.items():
        e = r["engine"]
        rows.append((r["N"], key.split("/")[1], r["M"], r["k"], f"{r['p_shots']:.3f} ± {r['p_shots_se']:.3f}",
                     f3(r["p_exact"]), f3(r["p_theory"])))
    T["shots"] = md_table(["N", "query", "M", "k*", f"P(match) from {SHOTS_OF(shots)} shots ± s.e.",
                           "exact (statevector)", "theory"], rows)
    rows = []
    for key, r in shots.items():
        e = r["engine"]
        rows.append((r["N"], key.split("/")[1], r["M"], ", ".join(map(str, e["counting_outcomes"])),
                     f"{e['m_estimate']:.2f}", e["iterations"] if e["m_estimate"] >= 0.5 else "BBHT check",
                     ", ".join(map(str, e["matches"])) or "none", ", ".join(map(str, e["rejected"])) or "none",
                     e["oracle_queries"], e["classical_checks"], "yes" if e["correct"] else "NO"))
    T["engine"] = md_table(["N", "query", "M", "counting outcomes y", "M estimate", "k used", "reported matches",
                            "rejected candidates", "oracle queries", "classical checks", "matches = truth"], rows)
    rows = []
    for key, r in counting.items():
        rows.append((r["N"], key.split("/")[1], r["M"], r["t"], r["oracle_calls_per_run"],
                     f"{r['p_round_correct']:.3f}", f"{r['p_median3_correct']:.3f}"))
    T["counting"] = md_table(["N", "query", "M", "t", "controlled-G calls per run", "P(one run rounds to M)",
                              "P(median of 3 runs rounds to M)"], rows)
    rows = []
    for key, r in queries["per_query"].items():
        b6 = r["bbht"]["6"]
        rows.append((r["N"], key.split("/")[1], r["M"], f"{r['classical_mean']:.2f}", f"{r['classical_expected']:.2f}",
                     r["classical_worst"], r["known_m_k"],
                     f"{r['known_m_expected_total']:.2f}" if r["known_m_expected_total"] else "n/a (no match)",
                     f"{b6['found_rate']:.3f}", f"{b6['mean_total']:.2f}"))
    T["query_counts"] = md_table(["N", "query", "M", "classical scan, measured mean", "classical expected",
                             "classical worst case", "k*", "Grover, M known: expected queries",
                             "BBHT c=6: P(found)", "BBHT c=6: mean queries"], rows)
    rows = []
    for N, r in queries["scaling"].items():
        rows.append((N, f"{r['classical_expected']:.1f}", r["classical_worst"], r["k_opt"], f3(r["p_opt"]),
                     f"{r['known_m_expected_total']:.2f}", f"{r['bbht_unbounded_mean_total']:.2f}",
                     f"{math.pi / 4 * math.sqrt(int(N)):.2f}"))
    T["query_scaling"] = md_table(["N", "classical expected (N+1)/2", "classical worst", "k*", "P(match) at k*",
                                   "Grover expected (k*+1)/p", "BBHT mean (no budget)", "(π/4)√N"], rows)
    rows = []
    for key, r in queries["per_query"].items():
        if not key.startswith("32/"):
            continue
        rows.append([key.split("/")[1] + f" (M={r['M']})"] +
                    [f"{r['bbht'][str(f)]['found_rate']:.3f} / {r['bbht'][str(f)]['mean_total']:.1f}"
                     for f in queries["budget_factors"]])
    T["bbht"] = md_table(["N = 32 query"] + [f"c = {f} (budget {math.ceil(f * math.sqrt(32))})"
                                             for f in queries["budget_factors"]], rows)

    def res_row(label, r):
        h, tf, ct, cr = r["high"], r["toffoli"], r["clifford_t"], r["clifford_t_raw"]
        return (label, h["qubits"], h["gates"], h["depth"], fmt_counts(h["counts"]), tf["qubits"],
                tf["counts"].get("ccx", 0), ct["gates"], ct["depth"], ct["counts"].get("cx", 0), ct["t_count"],
                f"{cr['gates']} / {cr['depth']}")
    hdr = ["circuit", "qubits", "gates", "depth", "gate counts by type (multi-controlled gates as primitives)",
           "qubits incl. ancillas", "Toffolis", "Clifford+T gates", "Clifford+T depth", "CX", "T-count",
           "Clifford+T gates / depth without cancellation"]
    r32 = res["per_query"]["32/one"]
    T["res_parts"] = md_table(hdr, [res_row(n, r32["parts"][n]) for n in ("qrom", "clauses", "phase")] +
                              [res_row("oracle", r32["oracle"]), res_row("diffuser", r32["diffuser"]),
                               res_row("one iteration", r32["iteration"]),
                               res_row(f"full search, k = {r32['full_k']}", r32["full"])])
    rows = []
    for key, r in res["per_query"].items():
        rows.append(res_row(f"{key} full, k = {r['full_k']}", r["full"]))
    T["res_queries"] = md_table(hdr, rows)
    rows = [res_row(f"N = {N}, oracle", r["oracle"]) for N, r in res["scaling"].items()]
    rows += [res_row(f"N = {N}, full k = {r['k']}", r["full"]) for N, r in res["scaling"].items()]
    T["res_scaling"] = md_table(hdr, rows)
    rows = []
    for r in res["mcx_table"]:
        ct = r["clifford_t"]["counts"]
        rows.append((r["controls"], r["ancillas"], r["toffoli"]["counts"].get("ccx", 0), ct.get("cx", 0), ct.get("t", 0) + ct.get("tdg", 0),
                     ct.get("h", 0), r["clifford_t"]["depth"]))
    T["mcx"] = md_table(["controls k", "clean ancillas", "Toffolis", "CX", "T + T†", "H", "depth"], rows)
    return T


def SHOTS_OF(shots):
    return next(iter(shots.values()))["shots"]


def values(curves, scaling, shots, counting, queries, res):
    r = res["per_query"]["32/one"]
    V["iter32_high_gates"] = str(r["iteration"]["high"]["gates"])
    V["iter32_ct_gates"] = str(r["iteration"]["clifford_t"]["gates"])
    V["iter32_ct_raw_gates"] = str(r["iteration"]["clifford_t_raw"]["gates"])
    V["iter32_ct_depth"] = str(r["iteration"]["clifford_t"]["depth"])
    V["iter32_ct_raw_depth"] = str(r["iteration"]["clifford_t_raw"]["depth"])
    V["iter32_tcount"] = str(r["iteration"]["clifford_t"]["t_count"])
    V["iter32_qubits"] = str(r["iteration"]["high"]["qubits"])
    V["iter32_qubits_ct"] = str(r["iteration"]["clifford_t"]["qubits"])
    V["qrom32_share"] = f"{100 * r['parts']['qrom']['clifford_t']['gates'] * 2 / r['oracle']['clifford_t']['gates']:.0f}"
    V["full32_ct_gates"] = str(r["full"]["clifford_t"]["gates"])
    V["full32_ct_depth"] = str(r["full"]["clifford_t"]["depth"])
    V["full32_tcount"] = str(r["full"]["clifford_t"]["t_count"])
    V["full32_k"] = str(r["full_k"])
    V["max_err"] = f"{max(c['max_abs_error'] for c in curves.values()):.1e}"
    V["max_leak"] = f"{max(c['max_leak'] for c in curves.values()):.1e}"
    V["zero_dev"] = f"{max(c['max_dev_from_uniform'] for c in curves.values() if c['M'] == 0):.1e}"
    V["dec_err"] = f"{res['decomposed_check']['max_abs_error']:.1e}"
    V["dec_gates"] = str(res["decomposed_check"]["gates"])
    V["dec_qubits"] = str(res["decomposed_check"]["qubits"])
    V["dec_run"] = f"{res['decomposed_check']['run_seconds']:.2f}"
    V["dec_compile"] = f"{res['decomposed_check']['compile_seconds']:.1f}"
    V["load_scaling"] = str(scaling["machine"]["load_average_1min"])
    V["load_res"] = str(res["machine"]["load_average_1min"])
    V["cpus"] = str(scaling["machine"]["cpus"])
    V["python"] = scaling["machine"]["python"]
    V["numpy"] = scaling["machine"]["numpy"]
    for N in ("16", "32"):
        V[f"ref{N}"] = f"{res['scaling'][N]['reference_seconds_per_iteration']:.2f}"
        V[f"fused{N}"] = f"{scaling['sizes'][N]['seconds_per_iteration'] * 1e3:.0f}"
    V["shots"] = str(SHOTS_OF(shots))
    V["engine_all_correct"] = "all" if all(s["engine"]["correct"] for s in shots.values()) else "NOT all"
    V["engine_n"] = str(len(shots))
    for key in ("16/one", "32/one", "16/zero", "32/zero"):
        c = counting[key]
        V[f"cnt_{key.replace('/', '_')}_p"] = f"{c['p_round_correct']:.3f}"
        V[f"cnt_{key.replace('/', '_')}_calls"] = str(c["oracle_calls_per_run"])
        V[f"cnt_{key.replace('/', '_')}_t"] = str(c["t"])
    for key in ("32/one", "32/zero", "32/two", "32/four"):
        b = queries["per_query"][key]["bbht"]
        for f in ("4", "6", "8"):
            V[f"bb_{key.replace('/', '_')}_{f}_found"] = f"{b[f]['found_rate']:.3f}"
            V[f"bb_{key.replace('/', '_')}_{f}_total"] = f"{b[f]['mean_total']:.1f}"
            V[f"bb_budget_{f}"] = str(b[f]["budget"])
    q = queries["per_query"]
    V["q32one_classical"] = f"{q['32/one']['classical_mean']:.2f}"
    V["q32one_grover"] = f"{q['32/one']['known_m_expected_total']:.2f}"
    V["q16one_classical"] = f"{q['16/one']['classical_mean']:.2f}"
    V["q16one_grover"] = f"{q['16/one']['known_m_expected_total']:.2f}"
    qs = queries["scaling"]
    V["q128_classical"] = f"{qs['128']['classical_expected']:.1f}"
    V["q128_grover"] = f"{qs['128']['known_m_expected_total']:.2f}"
    V["q128_bbht"] = f"{qs['128']['bbht_unbounded_mean_total']:.2f}"
    V["trials"] = str(queries["trials"])
    c3 = counting["16/three"]
    ests = sorted({round(e, 9) for e in c3["estimates"]})
    V["cnt3_lo"] = f"{max(e for e in ests if e < 3):.2f}"
    V["cnt3_hi"] = f"{min(e for e in ests if e > 3):.2f}"
    for m in (2, 3, 4):
        V[f"k16_m{m}"] = str(grover.optimal_iterations(m, 16))
    V["c16three_k2_again"] = f"{curves['16/three']['simulated'][2]:.3f}"
    V["eng32four_est"] = f"{shots['32/four']['engine']['m_estimate']:.2f}"
    V["eng32four_k"] = str(shots["32/four"]["engine"]["iterations"])
    V["eng16three_est"] = f"{shots['16/three']['engine']['m_estimate']:.2f}"
    V["c16three_k1"] = f"{curves['16/three']['simulated'][1]:.3f}"
    V["c16three_k2"] = f"{curves['16/three']['simulated'][2]:.3f}"
    V["scal_min_peak"] = f"{min(r['simulated'][r['k_opt']] for r in scaling['sizes'].values()):.3f}"
    beats = [int(n) for n, r in qs.items() if r["bbht_unbounded_mean_total"] < r["classical_expected"]]
    first = min((n for n in beats if all(m in beats for m in map(int, qs) if m >= n)), default=None)
    V["bbht_beats_from"] = str(first) if first else "none of the sizes tested"
    V["s32one"] = f"{shots['32/one']['p_shots']:.3f}"
    V["s32one_exact"] = f"{shots['32/one']['p_exact']:.3f}"
    V["s16one"] = f"{shots['16/one']['p_shots']:.3f}"
    V["s16one_exact"] = f"{shots['16/one']['p_exact']:.3f}"


def render_report(T):
    tpl = (ROOT / "report_template.md").read_text()
    subs = {**{f"TABLE:{k}": v for k, v in T.items()}, **V}

    def rep(m):
        key = m.group(1)
        if key not in subs:
            raise KeyError(f"report_template.md uses unknown placeholder {{{{{key}}}}}")
        return subs[key]
    out = re.sub(r"\{\{([A-Za-z0-9_:]+)\}\}", rep, tpl)
    bad = [ch for ch in ("–", "—") if ch in out]
    if bad:
        raise ValueError("REPORT.md would contain en/em dashes")
    (ROOT / "REPORT.md").write_text(out)


DBM: dict = {}


def main():
    FIG.mkdir(exist_ok=True)
    db_json, curves, scaling = load("database"), load("curves"), load("scaling")
    shots, counting, queries, res = load("shots"), load("counting"), load("queries"), load("resources")
    for N in (16, 32):
        DBM[N] = {n: q["matches"] for n, q in db_json["sizes"][str(N)]["queries"].items()}
    circuit_figures()
    shots_figures(shots)
    curves_figure(curves)
    scaling_figure(scaling, queries)
    counting_figure(counting)
    bbht_figure(queries)
    resources_figure(res)
    T = tables(db_json, curves, scaling, shots, counting, queries, res)
    values(curves, scaling, shots, counting, queries, res)
    (RES / "tables.md").write_text("\n\n".join(f"## {k}\n\n{v}" for k, v in T.items()) + "\n")
    if (ROOT / "report_template.md").exists():
        render_report(T)
    print(f"wrote {len(list(FIG.glob('*.png')))} figures, results/tables.md"
          + (", REPORT.md" if (ROOT / "report_template.md").exists() else ""))


if __name__ == "__main__":
    main()
