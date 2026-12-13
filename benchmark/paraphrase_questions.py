"""Builds benchmark/paraphrased_questions.json: a held-out test set of
benchmark questions reworded by a local LLM (through Ollama).

The template questions in questions.json were written with the same
phrasings the rule-based classifier was built around, so scoring well on
them says little about questions worded differently. This script takes a
stratified sample of them and asks an LLM, which knows nothing about the
classifier's rules, to reword each one without changing its meaning. Each
reworded question keeps the gold answer of the question it came from.

Safeguards:
- every name, course title and program name the question depends on must
  appear unchanged in the rewording, or it is regenerated (up to 3 tries)
  and otherwise dropped;
- generation is reproducible: fixed model, temperature and per-question
  seed are recorded in the output;
- every rewording was then reviewed by hand; any that changed the meaning
  are listed in REJECTED below with the reason and are excluded.

Usage:
    python benchmark/paraphrase_questions.py              # apply the review to the saved rewordings
    python benchmark/paraphrase_questions.py --generate   # regenerate them (needs Ollama + the model)

Generation writes every rewording to paraphrased_questions_raw.json; the
final test set, paraphrased_questions.json, is that file minus REJECTED.
"""
import argparse
import json
import os
import random
import re
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "questions.json")
RAW = os.path.join(HERE, "paraphrased_questions_raw.json")
OUT = os.path.join(HERE, "paraphrased_questions.json")

MODEL = "qwen2.5:7b"
TEMPERATURE = 0.8
SAMPLE_SEED = 7
OLLAMA_URL = "http://127.0.0.1:11434/api/generate"

# How many questions to sample per question type (200 in total).
PER_INTENT = {
    "count_students_in_program": 20,
    "professor_teaching_course": 30,
    "professors_by_research_area": 20,
    "research_areas_for_professor": 20,
    "professors_connected_to_area": 25,
    "students_connected_to_research_area": 25,
    "semantic_search": 40,
    "graph_path_for_student": 20,
}

# Reworded questions rejected in manual review (all 200 were read against
# their source question), by source question id.
REJECTED = {
    14: "asks for research areas within computer vision, not research projects",
    35: "changes the Statistics program into a course",
    79: "asks which course the professor teaches in, not who teaches it",
    81: "garbled; asks which course rather than who teaches it",
    85: "invents a 'Professor Smith'",
    95: "asks which course the professor teaches in, not who teaches it",
    121: "asks which course the professor teaches in, not who teaches it",
    409: "asks about connections to other students rather than research",
    415: "drops the research projects from the question",
    418: "drops the research projects and adds 'in her program'",
    430: "drops the research projects from the question",
    454: "drops the research projects from the question",
    478: "asks about connections to other students rather than research",
    484: "asks about connections to other researchers rather than research projects",
}

PROMPT = """You rewrite questions for a university database. Rewrite the question below so that it asks for exactly the same information, but in different words and a different sentence structure, the way a real student might type it.

Rules:
- Keep every person's name, course title and program name exactly as written.
- You may describe research areas and topics in your own words, but keep their meaning.
- Do not add or remove any condition, and do not answer the question.
- Avoid reusing the original sentence's phrasing where you can.
- Output only the rewritten question, on one line.

Question: {question}
Rewritten question:"""


def required_strings(q):
    """Names and titles that must survive the rewording verbatim."""
    p = q["expected_params"]
    keys = ["program_name_fragment", "course_title_fragment", "professor_name_fragment", "student_name_fragment"]
    req = [p[k] for k in keys if k in p]
    if q["expected_intent"] == "semantic_search" and p.get("doc_type") == "course" and p["query"] in q["question"]:
        req.append(p["query"])  # "courses similar to <course title>"
    return req


def ollama(prompt, seed):
    body = json.dumps({"model": MODEL, "prompt": prompt, "stream": False,
                       "options": {"temperature": TEMPERATURE, "seed": seed}}).encode()
    req = urllib.request.Request(OLLAMA_URL, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.load(resp)["response"]


def clean(text):
    line = text.strip().splitlines()[0].strip() if text.strip() else ""
    line = re.sub(r"^(rewritten question|question)\s*:\s*", "", line, flags=re.IGNORECASE)
    return line.strip().strip('"').strip()


def sample(questions):
    rng = random.Random(SAMPLE_SEED)
    chosen = []
    for intent, n in PER_INTENT.items():
        pool = [q for q in questions if q["expected_intent"] == intent]
        chosen += rng.sample(pool, n)
    return sorted(chosen, key=lambda q: q["id"])


def generate(questions):
    raw, dropped = [], []
    for n, q in enumerate(sample(questions), start=1):
        need = required_strings(q)
        reworded = None
        for attempt in range(3):
            seed = q["id"] * 10 + attempt
            text = clean(ollama(PROMPT.format(question=q["question"]), seed))
            if text and text.lower() != q["question"].lower() and all(s.lower() in text.lower() for s in need):
                reworded = (text, seed)
                break
        if reworded is None:
            dropped.append(q["id"])
            print(f"[{n}/200] #{q['id']} dropped: names not kept after 3 tries")
            continue
        text, seed = reworded
        print(f"[{n}/200] #{q['id']}: {text}", flush=True)
        rec = {k: v for k, v in q.items() if k != "id"}
        rec.update({"question": text, "source_id": q["id"], "source_question": q["question"],
                    "generator": {"model": MODEL, "temperature": TEMPERATURE, "seed": seed}})
        raw.append(rec)
    with open(RAW, "w", encoding="utf-8") as f:
        json.dump(raw, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Generated {len(raw)} rewordings ({len(dropped)} dropped for losing names).")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate", action="store_true", help="regenerate the rewordings with Ollama")
    args = parser.parse_args()
    if args.generate or not os.path.exists(RAW):
        with open(SOURCE, encoding="utf-8") as f:
            generate(json.load(f))
    with open(RAW, encoding="utf-8") as f:
        raw = json.load(f)
    kept = [rec for rec in raw if rec["source_id"] not in REJECTED]
    out = [{"id": i, **r} for i, r in enumerate(kept, start=1)]
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(out)} reworded questions to {OUT} ({len(raw) - len(out)} rejected in review).")


if __name__ == "__main__":
    main()
