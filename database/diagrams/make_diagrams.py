"""Draws the schema diagrams of the three stores (PNG and SVG) into this folder.

    python database/diagrams/make_diagrams.py

postgresql_schema   8 tables, keys and one-to-many links (app/db/postgres.py)
neo4j_graph_model   6 node labels, 4 relationship types (app/db/neo4j_graph.py)
chromadb_collection the one collection and how its records are built (app/scripts/build_vector_index.py)

Reuses the styling of benchmark/report/make_charts.py, so the diagrams match the paper's figures.
Record counts come from app/scripts/seed_data.py.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "benchmark", "report"))
sys.path.insert(0, ROOT)

import make_charts as mc  # noqa: E402
from make_charts import plt, INK, INK2, ORANGE, GRID  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402
from app.scripts import seed_data as sd  # noqa: E402

plt.rcParams["font.family"] = ["Arial", "DejaVu Sans"]
plt.rcParams["svg.fonttype"] = "none"   # keep text as text in the SVG


def save(fig, name):
    for ext in ("png", "svg"):
        fig.savefig(os.path.join(HERE, f"{name}.{ext}"), dpi=220)
    plt.close(fig)
    print("wrote", name)


def postgresql_schema():
    # the paper's ER diagram, saved as PNG and SVG
    for ext in ("png", "svg"):
        mc.er_diagram(os.path.join(HERE, f"postgresql_schema.{ext}"))
    print("wrote postgresql_schema")


def neo4j_graph_model():
    n_enrol = sum(len(c) for *_r, c in sd.STUDENTS)
    n_works = sum(len(p) for *_r, p in sd.RESEARCH_PROJECTS)
    areas = len({a for _t, _d, a, _p in sd.RESEARCH_PROJECTS})
    nodes = [("Student", "student_id, name", len(sd.STUDENTS)),
             ("Course", "course_id, title", len(sd.COURSES)),
             ("Professor", "professor_id, name", len(sd.PROFESSORS)),
             ("ResearchProject", "project_id, title", len(sd.RESEARCH_PROJECTS)),
             ("ResearchArea", "name", areas)]
    rels = [("ENROLLED_IN", n_enrol), ("TAUGHT_BY", len(sd.COURSES)),
            ("WORKS_ON", n_works), ("HAS_AREA", len(sd.RESEARCH_PROJECTS))]
    sources = ["enrollment table", "course.professor_id", "professor_project table",
               "research_project.research_area"]

    W, H = 6.6, 2.45
    fig, ax = mc._blank_canvas(W, H)
    ax.text(0.12, H - 0.12, "Neo4j property graph", fontsize=9, fontweight="bold", color=INK, va="top")
    ax.text(0.12, H - 0.34, "6 node labels, 4 relationship types; built from PostgreSQL by app/scripts/sync_to_neo4j.py",
            fontsize=6.6, color=INK2, va="top")
    NW, NH, y = 1.08, 0.42, 1.43
    xs = [0.66, 1.98, 3.3, 4.62, 5.94]
    for x, (label, props, count) in zip(xs, nodes):
        mc._node(ax, x, y, NW, NH, label, f"{props}\n{count} nodes", label_size=7.2)
    for k, (rel, count) in enumerate(rels):
        mx = (xs[k] + xs[k + 1]) / 2
        mc._arrow(ax, (xs[k] + NW / 2, y), (xs[k + 1] - NW / 2, y))
        ax.text(mx, y + NH / 2 + 0.2, rel, ha="center", va="bottom", fontsize=6.6, color=ORANGE, fontweight="bold")
        ax.text(mx, y + NH / 2 + 0.07, f"{count}", ha="center", va="bottom", fontsize=6.2, color=INK2)
    mc._node(ax, 0.66, 0.6, NW, 0.32, "Department", None, dashed=True, label_size=7.2)
    ax.text(1.32, 0.6, f"department_id, name; {len(sd.DEPARTMENTS)} nodes, no relationships. "
            "Programs are not in the graph.", fontsize=6.4, color=INK2, va="center")
    pairs = [f"{r} ← {s}" for (r, _c), s in zip(rels, sources)]
    ax.text(0.12, 0.25, "Relationships come from:  " + ";  ".join(pairs[:2]) + ";",
            fontsize=6.2, color=INK2, va="center")
    ax.text(0.12, 0.1, ";  ".join(pairs[2:]), fontsize=6.2, color=INK2, va="center")
    save(fig, "neo4j_graph_model")


def chromadb_collection():
    W, H = 6.6, 3.05
    fig, ax = mc._blank_canvas(W, H)
    ax.text(0.12, H - 0.12, "ChromaDB collection", fontsize=9, fontweight="bold", color=INK, va="top")
    ax.text(0.12, H - 0.34, "Built from PostgreSQL by app/scripts/build_vector_index.py; stored in ./chroma_data",
            fontsize=6.6, color=INK2, va="top")

    # source tables (left)
    def table(x, top, name, cols, count):
        bw, hh, rh = 1.55, 0.22, 0.17
        h = hh + rh * len(cols) + 0.04
        ax.add_patch(Rectangle((x, top - h), bw, h, facecolor=mc.PALE_FILL, edgecolor=mc.BOX_EDGE, lw=0.8))
        ax.add_patch(Rectangle((x, top - hh), bw, hh, facecolor=mc.HEAD, edgecolor="none"))
        ax.text(x + bw / 2, top - hh / 2, f"{name}  ({count} rows)", ha="center", va="center",
                color="white", fontsize=6.8, fontweight="bold")
        for k, c in enumerate(cols):
            ax.text(x + 0.08, top - hh - rh * (k + 0.5) - 0.02, c, fontsize=6.6, color=INK, va="center")
        return top - h / 2

    y1 = table(0.15, 2.45, "course", ["course_id", "title", "description"], len(sd.COURSES))
    y2 = table(0.15, 1.42, "research_project", ["project_id", "title", "description", "research_area"],
               len(sd.RESEARCH_PROJECTS))

    # collection (right)
    cx, ctop, cw = 2.55, 2.45, 3.9
    rows = [("id", "course-<course_id>  or  project-<project_id>"),
            ("document", "title + \". \" + description"),
            ("embedding", "384 floats, all-MiniLM-L6-v2"),
            ("metadata.type", "\"course\" or \"research_project\""),
            ("metadata.title", "title"),
            ("metadata.research_area", "projects only")]
    hh, rh = 0.24, 0.19
    ch = hh + rh * len(rows) + 0.06
    ax.add_patch(FancyBboxPatch((cx, ctop - ch), cw, ch, boxstyle="round,pad=0,rounding_size=0.06",
                                facecolor=mc.PALE_FILL, edgecolor=mc.NODE_FILL, lw=1.0))
    ax.add_patch(Rectangle((cx, ctop - hh), cw, hh, facecolor=mc.NODE_FILL, edgecolor="none"))
    ax.text(cx + cw / 2, ctop - hh / 2, f"course_and_research_text  ({len(sd.COURSES) + len(sd.RESEARCH_PROJECTS)} records)",
            ha="center", va="center", color="white", fontsize=7, fontweight="bold")
    for k, (key, val) in enumerate(rows):
        yy = ctop - hh - rh * (k + 0.5) - 0.03
        ax.text(cx + 0.1, yy, key, fontsize=6.6, color=INK2, fontweight="bold", va="center")
        ax.text(cx + 1.45, yy, val, fontsize=6.6, color=INK, va="center")

    for ys in (y1, y2):
        mc._arrow(ax, (1.72, ys), (cx - 0.04, ctop - ch / 2))
    ax.text(cx + cw / 2, ctop - ch - 0.17, "Index: HNSW (Chroma default).  Distance: squared L2; "
            "the application reports similarity = 1 − distance",
            ha="center", fontsize=6.2, color=INK2, va="center")
    ax.text(cx + cw / 2, ctop - ch - 0.36, "Query: the topic phrase is embedded, filtered by metadata.type, top 3; "
            "declined below similarity −0.1043",
            ha="center", fontsize=6.2, color=INK2, va="center")
    ax.plot([0.12, W - 0.12], [0.2, 0.2], color=GRID, lw=0.6)
    ax.text(0.12, 0.1, "Example record:  id project-1 · document \"Federated Learning for Edge AI. Studies "
            "privacy-preserving ...\" · type research_project · research_area Artificial Intelligence",
            fontsize=5.9, color=INK2, va="center")
    save(fig, "chromadb_collection")


if __name__ == "__main__":
    postgresql_schema()
    neo4j_graph_model()
    chromadb_collection()
