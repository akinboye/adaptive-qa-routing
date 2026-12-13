"""Generates benchmark/questions.json: 500 natural-language questions with
expected answers.

Every expected answer is computed here directly from the dataset in
app/scripts/seed_data.py (the same data init_postgres.py loads), never
from the system's own output, so the benchmark measures the system
against ground truth rather than against itself. Each expected string is
written in the exact form the matching backend phrases a correct answer,
because run_benchmark.py checks that it appears in the returned answer.

The first 16 questions are the project's original hand-written questions,
kept word for word (their expected answers are recomputed for the larger
dataset).

Usage:
    python benchmark/generate_questions.py
"""
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.scripts import seed_data as d  # noqa: E402

TOTAL = 500
OUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "questions.json")

# Spoken forms of some research areas, and the area each one means.
AREA_SYNONYMS = {
    "AI": "Artificial Intelligence",
    "machine learning": "Artificial Intelligence",
    "ML": "Artificial Intelligence",
    "database": "Databases",
}

# Two descriptive phrases per research project, used for the vector
# (semantic search) questions. Each phrase describes that project and no
# other document in the index.
PROJECT_PHRASES = {
    "Federated Learning for Edge AI": ["computer vision", "privacy-preserving model training on edge devices"],
    "Query Optimization in Distributed Databases": ["cost-based query planning", "indexing strategies for distributed data stores"],
    "Autonomous Drone Navigation": ["drones flying in unmapped outdoor areas", "perception and control for UAVs"],
    "Explainable Models for Clinical Decision Support": ["interpretable diagnosis models for doctors", "explaining AI recommendations to physicians"],
    "Low-Resource Machine Translation": ["translating languages with little training data", "machine translation for rare languages"],
    "Learned Index Structures": ["replacing B-trees with learned models", "predicting record positions in sorted storage"],
    "Provenance Tracking for Scientific Data": ["data lineage for reproducible science", "auditing scientific workflow steps"],
    "Soft Robotic Grippers": ["grasping fragile objects like fruit", "pneumatic robot fingers"],
    "Surgical Robot Assistance": ["robot-assisted minimally invasive surgery", "haptic feedback for teleoperated instruments"],
    "Software-Defined Campus Networks": ["centrally programmed network switches", "rerouting congested university network traffic"],
    "Satellite Internet Latency": ["low-earth-orbit satellite internet", "reducing internet delay through satellites"],
    "Phishing Detection with Email Forensics": ["detecting fraudulent emails", "phishing links and email header anomalies"],
    "Post-Quantum Cryptographic Protocols": ["lattice-based key exchange", "encryption that resists quantum computer attacks"],
    "Intrusion Detection for Industrial Control": ["sabotage of programmable logic controllers", "securing factory control networks"],
    "Accessible Interfaces for Low-Vision Users": ["screen magnification for people with impaired eyesight", "accessibility for blind and low-vision users"],
    "Virtual Reality Training Simulators": ["immersive headsets for training nurses", "virtual reality skill training"],
    "Speech Enhancement in Noisy Environments": ["removing background noise from speech recordings", "speech enhancement"],
    "Radar Gesture Recognition": ["touchless control using hand gestures", "millimetre-wave radar sensing"],
    "Wearable Heart Monitoring": ["detecting irregular heartbeats with wrist sensors", "wearable cardiac monitoring"],
    "Gravitational Wave Signal Analysis": ["black hole mergers in interferometer data", "gravitational-wave detection"],
    "Smart Grid Load Forecasting": ["forecasting electricity demand", "preventing blackouts on the power grid"],
    "Battery Health Monitoring": ["lithium-ion battery lifetime in electric vehicles", "battery degradation estimation"],
    "Protein Folding Simulation": ["predicting protein shapes from amino-acid sequences", "protein structure simulation"],
    "Cancer Genomics Pipelines": ["finding tumour mutations in patient genomes", "cancer genome sequencing"],
    "Superconducting Qubit Error Correction": ["surface codes for qubit errors", "protecting qubits from decoherence"],
    "Quantum Algorithms for Chemistry": ["variational quantum circuits for molecules", "estimating molecular energies with quantum computers"],
    "Large-Scale Linear Programming": ["airline crew scheduling", "logistics problems with millions of constraints"],
    "Gradient-Free Optimization": ["evolutionary search for black-box models", "optimization without derivatives"],
    "Offshore Wind Turbine Aerodynamics": ["floating wind turbines at sea", "blade loads and airflow on wind turbines"],
    "Perovskite Solar Cells": ["perovskite photovoltaic materials", "low-cost high-efficiency solar cells"],
    "Statistical Learning for Epidemic Forecasting": ["predicting influenza outbreaks", "forecasting disease spread from mobility data"],
}


# ---------------------------------------------------------------------------
# Ground truth, computed from the dataset
# ---------------------------------------------------------------------------

def _check_dataset():
    def no_substrings(names, kind):
        lowered = [n.lower() for n in names]
        assert len(set(lowered)) == len(lowered), f"duplicate {kind}"
        for a in lowered:
            for b in lowered:
                assert a == b or a not in b, f"{kind} {a!r} is a substring of {b!r}"

    no_substrings([p for p, _ in d.PROGRAMS], "program")
    no_substrings([c[0] for c in d.COURSES], "course")
    no_substrings([p for p, _ in d.PROFESSORS], "professor")
    no_substrings([s[0] for s in d.STUDENTS], "student")
    no_substrings(d.RESEARCH_AREAS, "research area")
    assert set(PROJECT_PHRASES) == {p[0] for p in d.RESEARCH_PROJECTS}


TEACHER = {title: prof for title, _, _, prof in d.COURSES}
PROJECTS_OF = {}
for _title, _, _area, _profs in d.RESEARCH_PROJECTS:
    for _p in _profs:
        PROJECTS_OF.setdefault(_p, []).append((_title, _area))


def students_in_program(program):
    return sum(1 for _, p, _ in d.STUDENTS if p == program)


def professors_in_area(area):
    return sorted({p for _, _, a, profs in d.RESEARCH_PROJECTS if a == area for p in profs})


def areas_of_professor(professor):
    return sorted({a for _, a in PROJECTS_OF.get(professor, [])})


def students_connected_to_area(area):
    profs = set(professors_in_area(area))
    return sorted({s for s, _, courses in d.STUDENTS if any(TEACHER[c] in profs for c in courses)})


def course_project_paths(student):
    """Every Student -> Course -> Professor -> Project path for a student,
    as "course -> project" strings (one per path, as the hybrid Cypher query
    returns them)."""
    courses = next(c for s, _, c in d.STUDENTS if s == student)
    return sorted(f"{c} -> {proj}" for c in courses for proj, _ in PROJECTS_OF.get(TEACHER[c], []))


# ---------------------------------------------------------------------------
# Gold records. Each returns the fields that describe the correct answer:
#   category                  the back end that should answer it
#   expected_answer_contains  how a correct answer is phrased (used by
#                             run_benchmark.py's substring check)
#   expected_intent           the query template that answers it
#   expected_params           that template's correct parameters (used by
#                             the oracle router in evaluate.py)
#   expected_items            the complete correct answer as a set of items
#                             (used for precision / recall / F1)
# ---------------------------------------------------------------------------

def _names(items):
    return ", ".join(items)


def gold_count(program):
    n = students_in_program(program)
    return dict(category="sql", expected_answer_contains=f"{n} student(s)",
                expected_intent="count_students_in_program",
                expected_params={"program_name_fragment": program}, expected_items=[str(n)])


def gold_teacher(course):
    return dict(category="sql", expected_answer_contains=TEACHER[course],
                expected_intent="professor_teaching_course",
                expected_params={"course_title_fragment": course}, expected_items=[TEACHER[course]])


def gold_professors_researching(area):
    names = professors_in_area(area)
    return dict(category="sql", expected_answer_contains=_names(names),
                expected_intent="professors_by_research_area",
                expected_params={"area_fragment": area}, expected_items=names)


def gold_areas_of(professor):
    areas = areas_of_professor(professor)
    return dict(category="sql", expected_answer_contains=_names(areas),
                expected_intent="research_areas_for_professor",
                expected_params={"professor_name_fragment": professor}, expected_items=areas)


def gold_professors_connected(area):
    names = professors_in_area(area)
    return dict(category="graph", expected_answer_contains=_names(names),
                expected_intent="professors_connected_to_area",
                expected_params={"area_fragment": area}, expected_items=names)


def gold_students_connected(area):
    names = students_connected_to_area(area)
    return dict(category="graph", expected_answer_contains=_names(names),
                expected_intent="students_connected_to_research_area",
                expected_params={"area_fragment": area}, expected_items=names)


def gold_similar(title, query, doc_type):
    return dict(category="vector", expected_answer_contains=title,
                expected_intent="semantic_search",
                expected_params={"query": query, "doc_type": doc_type}, expected_items=[title])


def gold_paths(student):
    paths = course_project_paths(student)
    return dict(category="hybrid",
                expected_answer_contains=f"{student} is connected to {len(paths)} project/area path(s)",
                expected_intent="graph_path_for_student",
                expected_params={"student_name_fragment": student}, expected_items=paths)


# ---------------------------------------------------------------------------
# Question generation
# ---------------------------------------------------------------------------

def generate():
    _check_dataset()
    questions = []
    seen = set()

    def add(text, gold):
        # Several templates reproduce one of the original questions word for
        # word; keep only the first copy.
        if text in seen:
            return
        seen.add(text)
        questions.append({"question": text, **gold})

    # --- The 16 original questions, word for word ---
    add("How many students are enrolled in the Computer Science program?", gold_count("Computer Science"))
    add("How many students are enrolled in the Electrical Engineering program?", gold_count("Electrical Engineering"))
    for course in ["Database Systems", "Machine Learning", "Robotics Fundamentals"]:
        add(f"Who teaches {course}?", gold_teacher(course))
    add("Which professors are researching artificial intelligence?", gold_professors_researching("Artificial Intelligence"))
    add("Which professors are researching databases?", gold_professors_researching("Databases"))
    for prof in ["Alice Chen", "Carol Diaz"]:
        add(f"What research areas are associated with Professor {prof}?", gold_areas_of(prof))
    add("Which students are connected to AI research?", gold_students_connected("Artificial Intelligence"))
    for area in ["robotics", "artificial intelligence", "databases"]:
        canonical = "Databases" if area == "databases" else area.title()
        add(f"Which professors are connected to {area} projects?", gold_professors_connected(canonical))
    add("What research is related to computer vision?",
        gold_similar("Federated Learning for Edge AI", "computer vision", "research_project"))
    add("What courses are similar to Machine Learning?", gold_similar("Machine Learning", "Machine Learning", "course"))
    add("Which courses, professors, and research projects is Diana Osei connected to through multiple "
        "relationships?", gold_paths("Diana Osei"))

    # --- SQL: counts per program ---
    for program, _ in d.PROGRAMS:
        add(f"How many students are enrolled in the {program} program?", gold_count(program))
        add(f"How many students are in the {program} program?", gold_count(program))
        add(f"What is the number of students enrolled in {program}?", gold_count(program))

    # --- SQL: who teaches a course ---
    for title, _, _, _ in d.COURSES:
        add(f"Who teaches {title}?", gold_teacher(title))
        add(f"Which professor teaches {title}?", gold_teacher(title))

    # --- SQL: professors by research area ---
    for area in d.RESEARCH_AREAS:
        add(f"Which professors are researching {area.lower()}?", gold_professors_researching(area))
        add(f"What professors are researching {area.lower()}?", gold_professors_researching(area))
    for spoken in ["AI", "machine learning", "ML"]:
        add(f"Which professors are researching {spoken}?", gold_professors_researching(AREA_SYNONYMS[spoken]))

    # --- SQL: research areas of a professor ---
    for prof, _ in d.PROFESSORS:
        add(f"What research areas are associated with Professor {prof}?", gold_areas_of(prof))
        add(f"What research areas does {prof} work in?", gold_areas_of(prof))

    # --- Graph: professors connected to an area ---
    for area in d.RESEARCH_AREAS:
        a = area.lower()
        add(f"Which professors are connected to {a} projects?", gold_professors_connected(area))
        add(f"Which professors are connected to {a}?", gold_professors_connected(area))
        add(f"What professors are connected to {a} projects?", gold_professors_connected(area))
        add(f"Which professors are connected to {a} research?", gold_professors_connected(area))

    # --- Graph: students connected to an area through courses and professors ---
    for area in d.RESEARCH_AREAS:
        a = area.lower()
        add(f"Which students are connected to {a} research?", gold_students_connected(area))
        add(f"Which students are connected to {a} projects?", gold_students_connected(area))
        add(f"Which students are connected to {a}?", gold_students_connected(area))
        add(f"Which students are taking courses taught by professors involved in {a}?", gold_students_connected(area))
        add(f"Which students are taking courses taught by professors researching {a}?", gold_students_connected(area))
    for spoken in ["AI", "machine learning"]:
        add(f"Which students are connected to {spoken} projects?", gold_students_connected(AREA_SYNONYMS[spoken]))
        add(f"Which professors are connected to {spoken} projects?", gold_professors_connected(AREA_SYNONYMS[spoken]))

    # --- Vector: similar courses and descriptive research questions ---
    for title, _, _, _ in d.COURSES:
        add(f"What courses are similar to {title}?", gold_similar(title, title, "course"))
    for project, (first, second) in PROJECT_PHRASES.items():
        add(f"What research is related to {first}?", gold_similar(project, first, "research_project"))
        add(f"Which research projects are about {second}?", gold_similar(project, second, "research_project"))

    # --- Hybrid: multi-hop paths for individual students (fills up to TOTAL) ---
    hybrid_templates = [
        "Which courses, professors, and research projects is {name} connected to through multiple relationships?",
        "How is {name} connected through multiple relationships to professors and research?",
        "Show the research {name} is connected through relationships to via courses and professors.",
    ]
    i = 0
    for name, _, _ in d.STUDENTS:
        if len(questions) >= TOTAL:
            break
        text = hybrid_templates[i % len(hybrid_templates)].format(name=name)
        if text in seen:
            continue
        add(text, gold_paths(name))
        i += 1

    texts = [q["question"] for q in questions]
    assert len(texts) == len(set(texts)), "duplicate question text"
    assert len(questions) == TOTAL, f"generated {len(questions)} questions, expected {TOTAL}"

    return [{"id": n, **q} for n, q in enumerate(questions, start=1)]


def main():
    questions = generate()
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(questions, f, indent=2, ensure_ascii=False)
        f.write("\n")
    counts = Counter(q["category"] for q in questions)
    print(f"Wrote {len(questions)} questions to {OUT_PATH}")
    for category in ["sql", "graph", "vector", "hybrid"]:
        print(f"  {category:<7} {counts[category]}")


if __name__ == "__main__":
    main()
