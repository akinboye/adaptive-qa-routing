# Evaluation results (2026-12-10T00:04:12)

186 questions; embedding model `all-MiniLM-L6-v2` (sentence-transformers).

## Overall

| System | Exact accuracy | 95% CI | Mean F1 | 95% CI | Routing | Unsupported | McNemar vs adaptive (b / c, p) |
|---|---|---|---|---|---|---|---|
| adaptive | 10.2% | [6.6, 15.4] | 0.102 | [0.059, 0.145] | 10.2% | 0 | — |
| oracle | 100.0% | [98.0, 100.0] | 1.000 | [1.000, 1.000] | 100.0% | 0 | 0 / 167, p=<0.001 |
| sql_only | 10.8% | [7.1, 16.0] | 0.108 | [0.065, 0.156] | — | 146 | 0 / 1, p=1.000 |
| graph_only | 5.4% | [2.9, 9.6] | 0.054 | [0.022, 0.086] | — | 156 | 10 / 1, p=0.012 |
| vector_only | 19.9% | [14.8, 26.2] | 0.199 | [0.140, 0.258] | — | 0 | 11 / 29, p=0.006 |
| no_area_suffix_stripping | 10.2% | [6.6, 15.4] | 0.102 | [0.059, 0.145] | 10.2% | 0 | 0 / 0, p=1.000 |
| no_area_synonyms | 10.2% | [6.6, 15.4] | 0.102 | [0.059, 0.145] | 10.2% | 0 | 0 / 0, p=1.000 |
| no_count_needs_program | 10.2% | [6.6, 15.4] | 0.102 | [0.059, 0.145] | 10.2% | 0 | 0 / 0, p=1.000 |
| no_doc_type_filter | 10.2% | [6.6, 15.4] | 0.102 | [0.059, 0.145] | 10.2% | 0 | 0 / 0, p=1.000 |
| no_similarity_cutoff | 10.2% | [6.6, 15.4] | 0.102 | [0.059, 0.145] | 10.2% | 0 | 0 / 0, p=1.000 |
| no_students_guard | 10.2% | [6.6, 15.4] | 0.102 | [0.059, 0.145] | 10.2% | 0 | 0 / 0, p=1.000 |
| no_title_stripping | 10.2% | [6.6, 15.4] | 0.102 | [0.059, 0.145] | 10.2% | 0 | 0 / 0, p=1.000 |

b = questions only the adaptive system answered exactly; c = questions only this system answered exactly. p from the exact McNemar test.

## Exact accuracy by category

| System | sql | graph | vector | hybrid |
|---|---|---|---|---|
| adaptive | 10/84 | 1/50 | 8/39 | 0/13 |
| oracle | 84/84 | 50/50 | 39/39 | 13/13 |
| sql_only | 10/84 | 1/50 | 9/39 | 0/13 |
| graph_only | 0/84 | 1/50 | 9/39 | 0/13 |
| vector_only | 0/84 | 0/50 | 37/39 | 0/13 |
| no_area_suffix_stripping | 10/84 | 1/50 | 8/39 | 0/13 |
| no_area_synonyms | 10/84 | 1/50 | 8/39 | 0/13 |
| no_count_needs_program | 10/84 | 1/50 | 8/39 | 0/13 |
| no_doc_type_filter | 10/84 | 1/50 | 8/39 | 0/13 |
| no_similarity_cutoff | 10/84 | 1/50 | 8/39 | 0/13 |
| no_students_guard | 10/84 | 1/50 | 8/39 | 0/13 |
| no_title_stripping | 10/84 | 1/50 | 8/39 | 0/13 |

## Topic (vector) questions: retrieval quality

| System | Hit@1 | Hit@3 | MRR@3 |
|---|---|---|---|
| adaptive | 20.5% | 23.1% | 0.214 |
| oracle | 100.0% | 100.0% | 1.000 |
| sql_only | 23.1% | 23.1% | 0.231 |
| graph_only | 23.1% | 23.1% | 0.231 |
| vector_only | 94.9% | 100.0% | 0.974 |
| no_area_suffix_stripping | 20.5% | 23.1% | 0.214 |
| no_area_synonyms | 20.5% | 23.1% | 0.214 |
| no_count_needs_program | 20.5% | 23.1% | 0.214 |
| no_doc_type_filter | 20.5% | 23.1% | 0.214 |
| no_similarity_cutoff | 20.5% | 23.1% | 0.214 |
| no_students_guard | 20.5% | 23.1% | 0.214 |
| no_title_stripping | 20.5% | 23.1% | 0.214 |

## Where the adaptive system and its ablations go wrong

| System | Wrong route | Wrong parameters | Wrong result |
|---|---|---|---|
| adaptive | 166 | 1 | 0 |
| oracle | 0 | 0 | 0 |
| no_area_suffix_stripping | 166 | 1 | 0 |
| no_area_synonyms | 166 | 1 | 0 |
| no_count_needs_program | 166 | 1 | 0 |
| no_doc_type_filter | 166 | 1 | 0 |
| no_similarity_cutoff | 166 | 1 | 0 |
| no_students_guard | 166 | 1 | 0 |
| no_title_stripping | 166 | 1 | 0 |

## Query latency with open connections (median / p95, ms)

| System | sql | graph | vector | hybrid |
|---|---|---|---|---|
| adaptive | 0.0 / 13.4 | 0.0 / 19.0 | 0.0 / 16.9 | 0.0 / 0.0 |
| oracle | 0.7 / 0.9 | 2.2 / 7.1 | 15.6 / 20.3 | 2.4 / 2.9 |
| sql_only | 0.0 / 2.6 | 0.0 / 2.7 | 0.0 / 1.6 | 0.0 / 0.0 |
| graph_only | 0.0 / 5.1 | 0.0 / 3.7 | 0.0 / 2.0 | 0.0 / 0.0 |
| vector_only | 15.7 / 19.1 | 17.9 / 19.3 | 15.8 / 19.2 | 18.3 / 19.8 |
| no_area_suffix_stripping | 0.0 / 10.9 | 0.0 / 18.2 | 0.0 / 20.1 | 0.0 / 0.0 |
| no_area_synonyms | 0.0 / 9.0 | 0.0 / 19.3 | 0.0 / 20.1 | 0.0 / 0.0 |
| no_count_needs_program | 0.0 / 8.8 | 0.0 / 18.2 | 0.0 / 20.2 | 0.0 / 0.0 |
| no_doc_type_filter | 0.0 / 11.3 | 0.0 / 17.9 | 0.0 / 17.6 | 0.0 / 0.0 |
| no_similarity_cutoff | 0.0 / 15.8 | 0.0 / 19.8 | 0.0 / 19.0 | 0.0 / 0.0 |
| no_students_guard | 0.0 / 9.7 | 0.0 / 19.4 | 0.0 / 20.1 | 0.0 / 0.0 |
| no_title_stripping | 0.0 / 14.8 | 0.0 / 19.0 | 0.0 / 20.4 | 0.0 / 0.0 |

## Environment

- timestamp: 2026-12-10T00:04:12
- questions: 186
- python: 3.12.0
- postgresql: 18.0
- neo4j: 2026.10.2
- chromadb: 0.5.5
- neo4j_driver: 5.23.0
- sentence_transformers: 3.0.1
- embedding_backend: sentence-transformers
- embedding_model: all-MiniLM-L6-v2
- question_set: paraphrased_questions.json
