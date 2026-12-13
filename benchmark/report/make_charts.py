"""Draws charts of the results from report_data.json as PNG files.

Called by collect_numbers.py; direct use:
    python make_charts.py <report_data.json> <output folder>

Writes:
    fig_er_diagram.png    entity-relationship diagram of the PostgreSQL schema
    fig_graph_model.png   Neo4j graph model and ChromaDB documents (report)
    fig_graph_model_slide.png  the graph model drawn vertically (slides)
    fig_accuracy.png      exact accuracy per system, template vs reworded
    fig_ablation.png      questions lost when each rule is switched off
    fig_out_of_scope.png  share of out-of-scope questions declined
    fig_latency.png       query and end-to-end latency per back end
    fig_scaling.png       PostgreSQL vs Neo4j query time against data size
"""
import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# Validated categorical slots (dataviz reference palette, light mode) and chart ink.
BLUE, ORANGE = "#257de0", "#f47230"
CONTEXT = "#b3b3b3"          # de-emphasised bars
INK, INK2 = "#191919", "#666666"
GRID, AXIS = "#e7e7e7", "#c2c2c2"
WIDTH_IN, DPI = 6.2, 200

NAME = {
    "adaptive": "Adaptive (this system)", "oracle": "Oracle router", "sql_only": "SQL only",
    "graph_only": "Graph only", "vector_only": "Vector only",
    "no_title_stripping": "Title stripping", "no_area_suffix_stripping": "“research” suffix stripping",
    "no_students_guard": "Students guard", "no_area_synonyms": "Area synonyms",
    "no_doc_type_filter": "Document-type filter", "no_count_needs_program": "Count-needs-program rule",
    "no_similarity_cutoff": "Similarity cut-off",
}
OOS_NAME = {**NAME, "no_similarity_cutoff": "Without similarity cut-off",
            "no_count_needs_program": "Without count-needs-program rule"}

plt.rcParams.update({
    "font.family": "Arial", "font.size": 8.5, "text.color": INK,
    "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK,
    "axes.spines.top": False, "axes.spines.right": False,
})


def _style(ax, xmax, xlabel):
    ax.set_xlim(0, xmax)
    ax.xaxis.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", length=0, labelsize=8)
    ax.set_xlabel(xlabel, fontsize=8)
    ax.invert_yaxis()


def accuracy_chart(d, path):
    systems = ["adaptive", "oracle", "sql_only", "graph_only", "vector_only"]
    sets = [("Template questions (n = 500)", d["tmpl"]["systems"], BLUE),
            (f"Reworded questions (n = {d['para']['systems']['adaptive']['exact']['n']})", d["para"]["systems"], ORANGE)]
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.0), dpi=DPI)
    h = 0.36
    for k, (label, S, color) in enumerate(sets):
        for j, name in enumerate(systems):
            e = S[name]["exact"]
            y = j + (k - 0.5) * (h + 0.04)     # small surface gap between the pair
            acc, lo, hi = e["accuracy"] * 100, e["ci95"][0] * 100, e["ci95"][1] * 100
            ax.barh(y, acc, height=h, color=color, label=label if j == 0 else None)
            ax.errorbar(acc, y, xerr=[[acc - lo], [hi - acc]], fmt="none", ecolor=INK2, elinewidth=0.8, capsize=2)
            ax.text(hi + 1.2, y, f"{acc:.1f}%", va="center", fontsize=7.5, color=INK)
    ax.set_yticks(range(len(systems)), [NAME[s] for s in systems])
    _style(ax, 112, "Exact answers (%), with 95% confidence interval")
    ax.set_xticks(range(0, 101, 20))
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=2, frameon=False, fontsize=8, handlelength=1.2)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def ablation_chart(d, path):
    S = d["tmpl"]["systems"]
    rows = sorted(((NAME[n], S[n]["mcnemar_vs_adaptive"]["only_adaptive_correct"],
                    S[n]["mcnemar_vs_adaptive"]["p_value"]) for n in S if n.startswith("no_")),
                  key=lambda r: -r[1])
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 0.3 * len(rows) + 0.7), dpi=DPI)
    xmax = max(r[1] for r in rows) * 1.35 + 1
    for j, (label, lost, pv) in enumerate(rows):
        ax.barh(j, lost, height=0.62, color=BLUE)
        sig = "p < 0.001" if pv < 0.001 else f"p = {pv:.3f}"
        ax.text(lost + xmax * 0.012, j, f"{lost}  ({sig})", va="center", fontsize=7.5, color=INK)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows])
    _style(ax, xmax, "Template questions answered correctly only with the rule (of 500); McNemar p in brackets")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def out_of_scope_chart(d, path):
    S = d["oos"]["systems"]
    order = ["adaptive", "no_similarity_cutoff", "no_count_needs_program", "sql_only", "graph_only", "vector_only"]
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 2.5), dpi=DPI)
    for j, name in enumerate(order):
        s = S[name]
        rate, lo, hi = s["rate"] * 100, s["ci95"][0] * 100, s["ci95"][1] * 100
        ax.barh(j, rate, height=0.62, color=BLUE if name == "adaptive" else CONTEXT)
        ax.errorbar(rate, j, xerr=[[rate - lo], [hi - rate]], fmt="none", ecolor=INK2, elinewidth=0.8, capsize=2)
        ax.text(max(hi, rate) + 1.2, j, f"{s['refused']}/{s['n']}", va="center", fontsize=7.5, color=INK)
    ax.set_yticks(range(len(order)), [OOS_NAME[n] for n in order])
    _style(ax, 112, "Out-of-scope questions declined (%), with 95% confidence interval")
    ax.set_xticks(range(0, 101, 20))
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def latency_chart(d, path):
    """Two panels on one log millisecond axis: query time with connections
    open, and the whole web request before and after the Neo4j address fix."""
    from matplotlib.lines import Line2D
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

    backends = [("sql", "SQL"), ("graph", "Graph"), ("vector", "Vector"), ("hybrid", "Hybrid")]
    query = d["tmpl"]["systems"]["adaptive"]["latency_by_category"]
    after = d["tmpl"]["end_to_end_latency"]["by_backend"]
    before = d["prefix_e2e"]["by_backend"] if d.get("prefix_e2e") else None

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(WIDTH_IN, 3.9), dpi=DPI, sharex=True,
                                   gridspec_kw={"height_ratios": [1, 1], "hspace": 0.55})
    for ax in (ax1, ax2):
        ax.set_xscale("log")
        ax.set_xlim(0.3, 8000)
        ax.xaxis.set_major_locator(FixedLocator([1, 10, 100, 1000]))
        ax.xaxis.set_minor_locator(NullLocator())
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
        ax.xaxis.grid(True, color=GRID, linewidth=0.6)
        ax.set_axisbelow(True)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.tick_params(axis="x", length=0, labelsize=8, labelbottom=True)
        ax.set_yticks(range(len(backends)), [lbl for _, lbl in backends])
        ax.set_ylim(len(backends) - 0.5, -0.5)

    # Panel 1: median dot, thin line out to the 95th percentile.
    for j, (k, _) in enumerate(backends):
        med, p95 = query[k]["median_ms"], query[k]["p95_ms"]
        ax1.plot([med, p95], [j, j], color=BLUE, linewidth=2, solid_capstyle="round")
        ax1.plot(med, j, "o", color=BLUE, markersize=7, markeredgecolor="white", markeredgewidth=1)
        ax1.text(p95 * 1.25, j, f"{med:.1f} ms  (p95 {p95:.1f})", va="center", fontsize=7.5)
    ax1.set_title("Query time with connections already open", loc="left", fontsize=8.5, color=INK)

    # Panel 2: before fix (grey) -> after fix (blue), medians.
    for j, (k, _) in enumerate(backends):
        new = after[k]["median_ms"]
        if before:
            old = before[k]["median_ms"]
            ax2.plot([old, new], [j, j], color=GRID, linewidth=2, zorder=1)
            ax2.plot(old, j, "o", color=CONTEXT, markersize=7, markeredgecolor="white", markeredgewidth=1, zorder=2)
        ax2.plot(new, j, "o", color=BLUE, markersize=7, markeredgecolor="white", markeredgewidth=1, zorder=3)
        right = max(new, old) if before else new
        text = f"{old:,.0f} → {new:.0f} ms" if before else f"{new:.0f} ms"
        ax2.text(right * 1.25, j, text, va="center", fontsize=7.5)
    ax2.set_title("Whole web request, adaptive system (median)", loc="left", fontsize=8.5, color=INK)
    ax2.set_xlabel("Milliseconds (log scale)", fontsize=8)

    handles = [Line2D([], [], marker="o", color=BLUE, linestyle="", markersize=6, label="Current (median)")]
    if before:
        handles.append(Line2D([], [], marker="o", color=CONTEXT, linestyle="", markersize=6,
                              label="Before Neo4j address fix (median)"))
    ax1.legend(handles=handles, loc="lower right", bbox_to_anchor=(1.0, 1.08), ncol=2, frameon=False,
               fontsize=8, handletextpad=0.3)
    fig.subplots_adjust(left=0.1, right=0.97, top=0.86, bottom=0.12)
    fig.savefig(path)
    plt.close(fig)


SCALING_PANELS = [
    ("Q1 teacher of a course (1 hop)", "Who teaches a course (1 hop)"),
    ("Q2 students connected to an area (4 hops)", "Students connected to an area (4 hops)"),
    ("Q4 professors within 6 collaboration hops", "Professors within 6 hops"),
    ("Q5 shortest collaboration path (up to 6 hops)", "Shortest path between professors"),
]


def scaling_chart(d, path):
    """Small multiples: median query time against data size, both log scales."""
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator
    res = d["scaling"]["results"]
    scales = sorted({r["scale"] for r in res})
    fig, axes = plt.subplots(2, 2, figsize=(WIDTH_IN, 4.6), dpi=DPI, sharex=True, sharey=True)
    for ax, (key, title) in zip(axes.flat, SCALING_PANELS):
        rows = {r["scale"]: r for r in res if r["query"] == key}
        ends = {e: rows[scales[-1]][e]["median_ms"] for e in ("postgres", "neo4j")}
        hi_e = max(ends, key=ends.get)
        close = max(ends.values()) / min(ends.values()) < 2  # end labels would touch: push them apart
        for eng, color, label in (("postgres", BLUE, "PostgreSQL"), ("neo4j", ORANGE, "Neo4j")):
            ys = [rows[s][eng]["median_ms"] for s in scales]
            ax.plot(scales, ys, color=color, linewidth=2, marker="o", markersize=5,
                    markeredgecolor="white", markeredgewidth=1, label=label)
            y_label = ys[-1] * ((1.3 if eng == hi_e else 0.77) if close else 1)
            ax.text(scales[-1] * 1.35, y_label, f"{ys[-1]:.1f}" if ys[-1] < 10 else f"{ys[-1]:.0f}",
                    va="center", fontsize=7.5, color=INK)
        ax.set_xscale("log"); ax.set_yscale("log")
        ax.set_xlim(0.6, scales[-1] * 4); ax.set_ylim(0.05, 1000)
        ax.xaxis.set_major_locator(FixedLocator(scales)); ax.xaxis.set_minor_locator(NullLocator())
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}×"))
        ax.yaxis.set_major_locator(FixedLocator([0.1, 1, 10, 100, 1000])); ax.yaxis.set_minor_locator(NullLocator())
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        ax.grid(True, color=GRID, linewidth=0.6); ax.set_axisbelow(True)
        ax.tick_params(length=0, labelsize=8)
        ax.set_title(title, loc="left", fontsize=8.5, color=INK)
    for ax in axes[1]:
        ax.set_xlabel("Data size (1× = 150 students)", fontsize=8)
    for ax in axes[:, 0]:
        ax.set_ylabel("Median ms (log)", fontsize=8)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=2, frameon=False, fontsize=8, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(path)
    plt.close(fig)


# ---------- data-model diagrams (static: they follow app/db/postgres.py SCHEMA_SQL,
# app/db/neo4j_graph.py and app/scripts/build_vector_index.py) ----------
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle  # noqa: E402

HEAD, HEAD_JOIN, BOX_EDGE, PALE_FILL = "#1f4e79", "#5b84ad", "#9fb3c8", "#f4f7fa"

# table -> (column, (col, row) grid cell, attributes as (key, name))
ER_TABLES = {
    "student": (0, 0, [("PK", "student_id"), ("", "name"), ("FK", "program_id")]),
    "program": (1, 0, [("PK", "program_id"), ("", "name"), ("FK", "department_id")]),
    "department": (2, 0, [("PK", "department_id"), ("", "name")]),
    "enrollment": (0, 1, [("PK, FK", "student_id"), ("PK, FK", "course_id")]),
    "course": (1, 1, [("PK", "course_id"), ("", "title"), ("", "description"),
                      ("FK", "department_id"), ("FK", "professor_id")]),
    "professor": (2, 1, [("PK", "professor_id"), ("", "name"), ("FK", "department_id")]),
    "research_project": (1, 2, [("PK", "project_id"), ("", "title"), ("", "description"),
                                ("", "research_area")]),
    "professor_project": (2, 2, [("PK, FK", "professor_id"), ("PK, FK", "project_id")]),
}
JOIN_TABLES = {"enrollment", "professor_project"}


def _blank_canvas(w, h):
    fig = plt.figure(figsize=(w, h), dpi=DPI)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.set_axis_off()
    return fig, ax


def er_diagram(path):
    W, H = 6.2, 4.35
    BW, HEAD_H, ROW_H = 1.62, 0.22, 0.165
    COL_X = [0.95, 3.1, 5.25]          # box centres
    ROW_TOP = [4.25, 2.98, 1.42]
    fig, ax = _blank_canvas(W, H)
    box = {}
    for name, (c, r, attrs) in ER_TABLES.items():
        x0, top = COL_X[c] - BW / 2, ROW_TOP[r]
        h = HEAD_H + ROW_H * len(attrs) + 0.04
        box[name] = (x0, top - h, BW, h)
        ax.add_patch(Rectangle((x0, top - h), BW, h, facecolor=PALE_FILL, edgecolor=BOX_EDGE, lw=0.8))
        ax.add_patch(Rectangle((x0, top - HEAD_H), BW, HEAD_H,
                               facecolor=HEAD_JOIN if name in JOIN_TABLES else HEAD, edgecolor="none"))
        ax.text(x0 + BW / 2, top - HEAD_H / 2, name, ha="center", va="center", color="white",
                fontsize=8, fontweight="bold")
        for k, (key, col) in enumerate(attrs):
            y = top - HEAD_H - ROW_H * (k + 0.5) - 0.02
            ax.text(x0 + 0.07, y, key, ha="left", va="center", fontsize=6.3, color=INK2, fontweight="bold")
            ax.text(x0 + 0.5, y, col, ha="left", va="center", fontsize=7.2, color=INK,
                    fontweight="bold" if "PK" in key else "normal")

    def side(name, which, y=None, x=None):
        x0, y0, w, h = box[name]
        if which == "right":
            return (x0 + w, y)
        if which == "left":
            return (x0, y)
        if which == "top":
            return (x, y0 + h)
        return (x, y0)  # bottom

    def link(p_many, p_one, many_off=(0, 0), one_off=(0, 0)):
        ax.plot([p_many[0], p_one[0]], [p_many[1], p_one[1]], color=INK2, lw=0.9, zorder=0)
        ax.text(p_many[0] + many_off[0], p_many[1] + many_off[1], "N", fontsize=7.5, color=ORANGE,
                fontweight="bold", ha="center", va="center")
        ax.text(p_one[0] + one_off[0], p_one[1] + one_off[1], "1", fontsize=7.5, color=ORANGE,
                fontweight="bold", ha="center", va="center")

    r0, r1, r2 = ROW_TOP[0] - 0.42, ROW_TOP[1] - 0.42, ROW_TOP[2] - 0.42
    # horizontal links (many side, one side)
    link(side("student", "right", r0), side("program", "left", r0), (0.09, 0.09), (-0.09, 0.09))
    link(side("program", "right", r0), side("department", "left", r0), (0.09, 0.09), (-0.09, 0.09))
    link(side("enrollment", "right", r1), side("course", "left", r1), (0.09, 0.09), (-0.09, 0.09))
    link(side("course", "right", r1), side("professor", "left", r1), (0.09, 0.09), (-0.09, 0.09))
    link(side("professor_project", "left", r2), side("research_project", "right", r2), (-0.09, 0.09), (0.09, 0.09))
    # vertical links
    cx0, cx2 = COL_X[0], COL_X[2]
    link(side("enrollment", "top", x=cx0), side("student", "bottom", x=cx0), (0.09, 0.08), (0.09, -0.08))
    link(side("professor", "top", x=cx2), side("department", "bottom", x=cx2), (0.09, 0.08), (0.09, -0.08))
    link(side("professor_project", "top", x=cx2), side("professor", "bottom", x=cx2), (0.09, 0.08), (0.09, -0.08))
    # course.department_id -> department (diagonal)
    cx, cy, cw, ch = box["course"]
    dx, dy, dw, dh = box["department"]
    link((cx + cw - 0.25, cy + ch), (dx + 0.3, dy), (-0.1, 0.06), (-0.1, -0.06))

    ax.text(0.14, 1.36, "PK  primary key\nFK  foreign key\n1 ── N  one-to-many\n\n"
            "Lighter headers: link tables\nfor the two many-to-many\nrelationships",
            fontsize=6.8, color=INK2, ha="left", va="top", linespacing=1.45)
    fig.savefig(path)
    plt.close(fig)


GRAPH_NODES = [("Student", "student_id, name"), ("Course", "course_id, title"),
               ("Professor", "professor_id, name"), ("ResearchProject", "project_id, title"),
               ("ResearchArea", "name")]
GRAPH_RELS = ["ENROLLED_IN", "TAUGHT_BY", "WORKS_ON", "HAS_AREA"]
NODE_FILL = "#2a9d8f"


def _node(ax, x, y, w, h, label, props, fill=NODE_FILL, dashed=False, label_size=7.6):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0,rounding_size=0.14",
                                facecolor="white" if dashed else fill, edgecolor=INK2 if dashed else fill,
                                lw=0.9, ls="--" if dashed else "-"))
    ax.text(x, y, label, ha="center", va="center", fontsize=label_size, fontweight="bold",
            color=INK2 if dashed else "white")
    if props:
        ax.text(x, y - h / 2 - 0.1, props, ha="center", va="top", fontsize=6.4, color=INK2)


def _arrow(ax, p, q):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=8, color=INK2, lw=0.9))


def graph_model(path):
    """Report figure: Neo4j graph model (top) and ChromaDB documents (bottom)."""
    W, H = 6.2, 3.25
    fig, ax = _blank_canvas(W, H)
    ax.text(0.1, H - 0.14, "Neo4j graph", fontsize=8.5, fontweight="bold", color=INK, va="top")
    NW, NH, y = 1.02, 0.4, 2.35
    xs = [0.62, 1.87, 3.12, 4.37, 5.6]
    for x, (label, props) in zip(xs, GRAPH_NODES):
        _node(ax, x, y, NW, NH, label, props, label_size=7.2)
    for k, rel in enumerate(GRAPH_RELS):
        _arrow(ax, (xs[k] + NW / 2, y), (xs[k + 1] - NW / 2, y))
        ax.text((xs[k] + xs[k + 1]) / 2, y + NH / 2 + 0.1, rel, ha="center", va="bottom", fontsize=6.4,
                color=ORANGE, fontweight="bold")
    _node(ax, 0.62, 1.55, NW, 0.34, "Department", None, dashed=True, label_size=7.2)
    ax.text(1.2, 1.55, "department_id, name: loaded as nodes but not linked to anything; "
            "programs are not in the graph", fontsize=6.4, color=INK2, va="center")

    ax.plot([0.1, W - 0.1], [1.22, 1.22], color=GRID, lw=0.8)
    ax.text(0.1, 1.1, "ChromaDB collection", fontsize=8.5, fontweight="bold", color=INK, va="top")
    rows = [("One document per", "course and per research project"),
            ("id", "course-<course_id>  or  project-<project_id>"),
            ("text", "title + \". \" + description (from PostgreSQL)"),
            ("embedding", "384 numbers from all-MiniLM-L6-v2"),
            ("metadata", "type (course / research_project), title, research_area (projects only)")]
    for k, (key, val) in enumerate(rows):
        yy = 0.82 - k * 0.15
        ax.text(0.22, yy, key, fontsize=6.9, color=INK2, fontweight="bold", va="center")
        ax.text(1.35, yy, val, fontsize=6.9, color=INK, va="center")
    fig.savefig(path)
    plt.close(fig)


def graph_model_slide(path):
    """Slide version: the graph chain drawn vertically, to sit beside the ER diagram."""
    W, H = 2.75, 3.55
    fig, ax = _blank_canvas(W, H)
    NW, NH, x = 1.45, 0.4, 0.95
    ys = [3.28, 2.55, 1.82, 1.09, 0.36]
    for yv, (label, _props) in zip(ys, GRAPH_NODES):
        _node(ax, x, yv, NW, NH, label, None, label_size=8.4)
    for k, rel in enumerate(GRAPH_RELS):
        _arrow(ax, (x, ys[k] - NH / 2), (x, ys[k + 1] + NH / 2))
        ax.text(x + 0.12, (ys[k] + ys[k + 1]) / 2, rel, ha="left", va="center", fontsize=8,
                color=ORANGE, fontweight="bold")
    fig.savefig(path, transparent=True)
    plt.close(fig)


def main(data_path, out_dir):
    with open(data_path, encoding="utf-8") as f:
        d = json.load(f)
    os.makedirs(out_dir, exist_ok=True)
    er_diagram(os.path.join(out_dir, "fig_er_diagram.png"))
    graph_model(os.path.join(out_dir, "fig_graph_model.png"))
    graph_model_slide(os.path.join(out_dir, "fig_graph_model_slide.png"))
    accuracy_chart(d, os.path.join(out_dir, "fig_accuracy.png"))
    ablation_chart(d, os.path.join(out_dir, "fig_ablation.png"))
    out_of_scope_chart(d, os.path.join(out_dir, "fig_out_of_scope.png"))
    latency_chart(d, os.path.join(out_dir, "fig_latency.png"))
    if d.get("scaling"):
        scaling_chart(d, os.path.join(out_dir, "fig_scaling.png"))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
