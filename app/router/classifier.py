"""Rule-based natural-language question classifier.

This is intentionally simple and transparent: keyword and regex matching
over a question's surface features, with no learned model involved. It
inspects the question for:

- aggregation language ("how many", "count", "number of")            -> SQL
- direct structured lookups ("who teaches", "which professor")        -> SQL
- explicit multi-hop relationship language ("connected to", "taking
  courses taught by")                                                 -> Graph (Cypher)
- descriptive / similarity language ("related to", "similar to",
  "about")                                                             -> Vector (semantic search)
- language combining several relationship hops across multiple
  entity types ("connected through multiple relationships")           -> Hybrid (graph + evidence merge)

Each branch returns a dict: {"backend": ..., "intent": ..., "params": {...}}
which app.router.query_router uses to dispatch to the right backend
function.
"""
import re

_AREA_SYNONYMS = {
    "ai": "Artificial Intelligence",
    "artificial intelligence": "Artificial Intelligence",
    "machine learning": "Artificial Intelligence",
    "ml": "Artificial Intelligence",
    "database": "Databases",
    "databases": "Databases",
    "robotics": "Robotics",
}


# Optional rules that can be switched off with classify(..., disable={...}),
# so an ablation study can measure what each one contributes.
FEATURES = (
    "area_synonyms",          # "AI" / "ML" / "database" -> canonical area name
    "area_suffix_stripping",  # "AI research" -> "AI"
    "title_stripping",        # "Professor Alice Chen" -> "Alice Chen"
    "students_guard",         # "students ... professors researching X" -> graph, not SQL
    "doc_type_filter",        # "What research ..." searches research projects only
    "count_needs_program",    # "how many" with no program named is not counted as Computer Science
)


def _normalize_area(fragment: str, disable=frozenset()) -> str:
    fragment = fragment.strip()
    if "area_suffix_stripping" not in disable:
        # Drop a trailing "research" / "projects" so "AI research" -> "AI".
        fragment = re.sub(r"\s+(research|projects?)$", "", fragment, flags=re.IGNORECASE).strip()
    if "area_synonyms" in disable:
        return fragment
    return _AREA_SYNONYMS.get(fragment.lower(), fragment)


_TITLE_RE = re.compile(r"\b(?:Professor|Prof\.?|Dr\.?)\s+")
_NAME_RE = re.compile(r"\b([A-Z][a-z]+ [A-Z][a-z]+)\b")


def _find_person_name(question: str, disable=frozenset()) -> str | None:
    """Returns the first "First Last" name in the question, ignoring a
    leading title, so "Professor Alice Chen" gives "Alice Chen" rather
    than "Professor Alice"."""
    if "title_stripping" not in disable:
        question = _TITLE_RE.sub("", question)
    match = _NAME_RE.search(question)
    return match.group(1) if match else None


def _requested_doc_type(lowered: str) -> str | None:
    """For a similarity question, says which kind of document it asks for,
    judged only from the words before "related to" / "similar to" /
    "about" (so the topic itself can't sway it): "course",
    "research_project", or None for either."""
    cut = min((i for i in (lowered.find(m) for m in ["related to", "similar to", "about "]) if i != -1),
              default=len(lowered))
    asking = lowered[:cut]
    if re.search(r"\bcourses?\b", asking):
        return "course"
    if re.search(r"\b(research|projects?)\b", asking):
        return "research_project"
    return None


def _extract_after(question: str, markers: list[str]) -> str | None:
    """Returns the trailing text after the first marker phrase found, with
    a trailing question mark and filler words stripped."""
    lowered = question.lower()
    for marker in markers:
        idx = lowered.find(marker)
        if idx != -1:
            tail = question[idx + len(marker):].strip()
            tail = tail.rstrip("?").strip()
            tail = re.sub(r"^(the|a|an)\s+", "", tail, flags=re.IGNORECASE)
            tail = re.sub(r"\s+(program|course|project)s?$", "", tail, flags=re.IGNORECASE)
            return tail
    return None


def classify(question: str, disable=frozenset()) -> dict:
    """Classifies a question. `disable` names rules from FEATURES to switch
    off (used only by the ablation study); by default every rule is on."""
    unknown = set(disable) - set(FEATURES)
    if unknown:
        raise ValueError(f"unknown classifier feature(s): {sorted(unknown)}")
    q = question.strip()
    lowered = q.lower()

    # --- Hybrid: multiple relationship hops spanning several entity types ---
    if "multiple relationship" in lowered or ("connected through" in lowered and "relationship" in lowered):
        name = _extract_after(q, ["is ", "are "]) or _extract_after(q, ["which "])
        # Fall back to scanning for a capitalized two-word name (e.g. "Diana Osei")
        student_name = _find_person_name(q, disable) or name or ""
        return {
            "backend": "hybrid",
            "intent": "graph_path_for_student",
            "params": {"student_name_fragment": student_name},
        }

    # --- Vector: descriptive / similarity language ---
    if any(kw in lowered for kw in ["related to", "similar to", "about "]):
        query_text = (
            _extract_after(q, ["related to", "similar to", "about "]) or q
        )
        return {
            "backend": "vector",
            "intent": "semantic_search",
            "params": {
                "query": query_text,
                "doc_type": None if "doc_type_filter" in disable else _requested_doc_type(lowered),
            },
        }

    # --- SQL: aggregation / counts ---
    # A count needs a program. Without one ("How many legs does a spider
    # have?") the question is left to the rules below, or declined, rather
    # than answered with a Computer Science student count.
    if any(kw in lowered for kw in ["how many", "number of", "count of"]):
        program = _extract_after(q, ["enrolled in the", "enrolled in", "in the", "in "])
        if not program and "count_needs_program" in disable:
            program = "Computer Science"  # the old default, kept only for the ablation
        if program:
            return {
                "backend": "sql",
                "intent": "count_students_in_program",
                "params": {"program_name_fragment": program},
            }

    # --- SQL: direct lookup of who teaches a course ---
    if "who teaches" in lowered or ("which professor" in lowered and "teach" in lowered):
        course = _extract_after(q, ["who teaches", "teaches"])
        return {
            "backend": "sql",
            "intent": "professor_teaching_course",
            "params": {"course_title_fragment": course or ""},
        }

    # --- SQL: professors by research area (no explicit relationship chain) ---
    # Questions about students ("students taking courses taught by professors
    # researching X") are relationship questions, handled by the graph branch.
    if ("students" not in lowered or "students_guard" in disable) and (
        "which professors are researching" in lowered
        or ("professors" in lowered and "researching" in lowered and "connected" not in lowered)
    ):
        area = _extract_after(q, ["researching"])
        return {
            "backend": "sql",
            "intent": "professors_by_research_area",
            "params": {"area_fragment": _normalize_area(area or "", disable)},
        }

    # --- SQL: research areas for a named professor ---
    if "research area" in lowered and ("professor" in lowered or re.search(r"[A-Z][a-z]+ [A-Z][a-z]+", q)):
        professor = _find_person_name(q, disable) or _extract_after(q, ["for ", "with "]) or ""
        return {
            "backend": "sql",
            "intent": "research_areas_for_professor",
            "params": {"professor_name_fragment": professor},
        }

    # --- Graph: professors connected to projects/areas (relationship framing) ---
    if "professors" in lowered and "connected to" in lowered:
        area = _extract_after(q, ["connected to"])
        return {
            "backend": "graph",
            "intent": "professors_connected_to_area",
            "params": {"area_fragment": _normalize_area(area or "", disable)},
        }

    # --- Graph: students connected to a research area via courses/professors ---
    if "students" in lowered and ("connected to" in lowered or "taking courses taught by" in lowered):
        area = _extract_after(q, ["connected to", "involved in", "researching"])
        return {
            "backend": "graph",
            "intent": "students_connected_to_research_area",
            "params": {"area_fragment": _normalize_area(area or "AI", disable)},
        }

    # --- Fallback: no confident pattern match ---
    return {"backend": "unknown", "intent": None, "params": {}}
