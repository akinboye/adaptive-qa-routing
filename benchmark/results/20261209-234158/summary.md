# Evaluation results (2026-12-09T23:34:17)

500 questions; embedding model `all-MiniLM-L6-v2` (sentence-transformers).

## Overall

| System | Exact accuracy | 95% CI | Mean F1 | 95% CI | Routing | Unsupported | McNemar vs adaptive (b / c, p) |
|---|---|---|---|---|---|---|---|
| adaptive | 99.8% | [98.9, 100.0] | 0.998 | [0.994, 1.000] | 100.0% | 0 | — |
| oracle | 99.8% | [98.9, 100.0] | 0.998 | [0.994, 1.000] | 100.0% | 0 | 0 / 0, p=1.000 |
| sql_only | 99.8% | [98.9, 100.0] | 0.998 | [0.994, 1.000] | — | 0 | 1 / 1, p=1.000 |
| graph_only | 88.0% | [84.9, 90.6] | 0.880 | [0.850, 0.906] | — | 30 | 59 / 0, p=<0.001 |
| vector_only | 20.0% | [16.7, 23.7] | 0.200 | [0.166, 0.234] | — | 0 | 399 / 0, p=<0.001 |
| no_area_suffix_stripping | 94.8% | [92.5, 96.4] | 0.948 | [0.928, 0.966] | 100.0% | 0 | 25 / 0, p=<0.001 |
| no_area_synonyms | 98.2% | [96.6, 99.1] | 0.982 | [0.970, 0.994] | 100.0% | 0 | 8 / 0, p=0.008 |
| no_doc_type_filter | 99.6% | [98.6, 99.9] | 0.996 | [0.990, 1.000] | 100.0% | 0 | 1 / 0, p=1.000 |
| no_students_guard | 97.4% | [95.6, 98.5] | 0.974 | [0.960, 0.988] | 97.6% | 0 | 12 / 0, p=<0.001 |
| no_title_stripping | 94.8% | [92.5, 96.4] | 0.948 | [0.926, 0.966] | 100.0% | 0 | 25 / 0, p=<0.001 |

b = questions only the adaptive system answered exactly; c = questions only this system answered exactly. p from the exact McNemar test.

## Exact accuracy by category

| System | sql | graph | vector | hybrid |
|---|---|---|---|---|
| adaptive | 189/189 | 113/113 | 102/103 | 95/95 |
| oracle | 189/189 | 113/113 | 102/103 | 95/95 |
| sql_only | 189/189 | 113/113 | 102/103 | 95/95 |
| graph_only | 159/189 | 113/113 | 73/103 | 95/95 |
| vector_only | 0/189 | 0/113 | 100/103 | 0/95 |
| no_area_suffix_stripping | 189/189 | 88/113 | 102/103 | 95/95 |
| no_area_synonyms | 186/189 | 108/113 | 102/103 | 95/95 |
| no_doc_type_filter | 189/189 | 113/113 | 101/103 | 95/95 |
| no_students_guard | 189/189 | 101/113 | 102/103 | 95/95 |
| no_title_stripping | 164/189 | 113/113 | 102/103 | 95/95 |

## Topic (vector) questions: retrieval quality

| System | Hit@1 | Hit@3 | MRR@3 |
|---|---|---|---|
| adaptive | 99.0% | 100.0% | 0.994 |
| oracle | 99.0% | 100.0% | 0.994 |
| sql_only | 99.0% | 100.0% | 0.995 |
| graph_only | 70.9% | 74.8% | 0.725 |
| vector_only | 97.1% | 99.0% | 0.981 |
| no_area_suffix_stripping | 99.0% | 100.0% | 0.994 |
| no_area_synonyms | 99.0% | 100.0% | 0.994 |
| no_doc_type_filter | 98.1% | 99.0% | 0.985 |
| no_students_guard | 99.0% | 100.0% | 0.994 |
| no_title_stripping | 99.0% | 100.0% | 0.994 |

## Where the adaptive system and its ablations go wrong

| System | Wrong route | Wrong parameters | Wrong result |
|---|---|---|---|
| adaptive | 0 | 0 | 1 |
| oracle | 0 | 0 | 1 |
| no_area_suffix_stripping | 0 | 25 | 1 |
| no_area_synonyms | 0 | 8 | 1 |
| no_doc_type_filter | 0 | 2 | 0 |
| no_students_guard | 12 | 0 | 1 |
| no_title_stripping | 0 | 25 | 1 |

## Query latency with open connections (median / p95, ms)

| System | sql | graph | vector | hybrid |
|---|---|---|---|---|
| adaptive | 0.3 / 0.5 | 2.3 / 5.8 | 10.0 / 11.8 | 2.6 / 3.8 |
| oracle | 0.3 / 0.4 | 1.9 / 4.8 | 10.9 / 12.0 | 2.1 / 2.8 |
| sql_only | 0.2 / 0.6 | 0.6 / 1.9 | 0.6 / 1.6 | 1.1 / 2.0 |
| graph_only | 0.9 / 2.2 | 2.0 / 3.6 | 1.4 / 2.6 | 1.0 / 1.6 |
| vector_only | 10.3 / 12.0 | 9.8 / 10.8 | 10.0 / 11.9 | 10.6 / 11.7 |
| no_area_suffix_stripping | 0.3 / 0.4 | 1.5 / 4.5 | 10.7 / 11.9 | 1.6 / 2.0 |
| no_area_synonyms | 0.3 / 0.4 | 1.9 / 4.7 | 10.4 / 11.7 | 1.6 / 2.4 |
| no_doc_type_filter | 0.3 / 0.4 | 1.9 / 5.2 | 8.4 / 10.6 | 1.5 / 1.9 |
| no_students_guard | 0.3 / 0.4 | 1.4 / 4.4 | 10.4 / 12.2 | 1.5 / 1.8 |
| no_title_stripping | 0.3 / 0.4 | 1.8 / 5.2 | 10.8 / 12.5 | 1.6 / 1.9 |

## End-to-end latency of the adaptive system (answer_question, new connections per request)

| Back end | Median ms | p95 ms |
|---|---|---|
| graph | 2051.3 | 2078.6 |
| hybrid | 2055.8 | 2079.1 |
| sql | 22.4 | 133.2 |
| vector | 12.0 | 13.1 |
| all | 30.8 | 2071.6 |

## Environment

- timestamp: 2026-12-09T23:34:17
- questions: 500
- python: 3.12.0
- postgresql: 18.0
- neo4j: 2026.10.2
- chromadb: 0.5.5
- neo4j_driver: 5.23.0
- sentence_transformers: 3.0.1
- embedding_backend: sentence-transformers
- embedding_model: all-MiniLM-L6-v2
