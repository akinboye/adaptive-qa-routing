# Rule-Based Question Routing over Replicated Relational, Graph and Vector Stores

Code, data and results for the paper **"Rule-Based Question Routing over Replicated Relational, Graph and Vector Stores: An Empirical Study"** (Akinboye Yusuff, North Dakota State University).

The system is a Flask application that answers natural-language questions about a small university dataset. A rule-based classifier sends each question to one of eight query templates on one of three stores, and every answer comes back with the rows, graph paths or documents behind it:

| Store | Templates | Used for |
|---|---|---|
| PostgreSQL | 4 SQL | counts and lookups ("How many students are in Data Science?", "Who teaches Database Systems?") |
| Neo4j | 3 Cypher | relationship chains, including a 4-hop Student → Course → Professor → Project → Area path |
| ChromaDB | 1 semantic search | topic questions ("What research is related to computer vision?") |

PostgreSQL holds the data; Neo4j and ChromaDB are copies built from it.

## Main results

| Result | Value | Where |
|---|---|---|
| Template questions answered exactly | 499 / 500 (99.8%) | `benchmark/results/20261210-000409` |
| Reworded questions answered exactly | 19 / 186 (10.2%); gold routing 186 / 186 | `benchmark/results/20261210-000426-paraphrased` |
| PostgreSQL-only baseline on template questions | 499 / 500, McNemar p = 1.0 against the router | `benchmark/results/20261210-000409` |
| Topic questions sharing no word with their document | embeddings 59 / 72 (81.9%), full-text search 0 | `benchmark/results/20261210-011126-text-search` |
| Neo4j over PostgreSQL, deepest traversal at 1,000× | up to 115.6× faster | `benchmark/results/20261210-014426-scaling` |
| Out-of-scope questions declined | 76% → 96% with the similarity cut-off | `benchmark/results/20261210-000438-out-of-scope` |

## Repository layout

```
adaptive-qa-routing/
├── app/                     the application
│   ├── db/                  postgres.py, neo4j_graph.py, vector_store.py: connections and query templates
│   ├── router/              classifier.py (rules), query_router.py (dispatch)
│   ├── scripts/             seed_data.py (the dataset) and the three build scripts
│   ├── templates/, static/  web page
│   └── config.py            settings read from .env
├── database/                schema diagrams and scripts that create each store from scratch
│   ├── diagrams/            PostgreSQL, Neo4j and ChromaDB schema diagrams (PNG, SVG)
│   ├── postgresql/          create database, tables, records; query templates (.sql)
│   ├── neo4j/               create the graph; query templates (.cypher)
│   ├── chromadb/            the 72 documents (.jsonl) and the script that builds the collection
│   └── scaling/             schema and queries of the scaling study
├── benchmark/               question sets, evaluation scripts and saved results
│   ├── questions.json                   500 template questions with gold answers
│   ├── paraphrased_questions.json       186 reworded questions
│   ├── no_shared_words_questions.json   72 topic questions sharing no word with their document
│   ├── out_of_scope_questions.json      50 questions the system should decline
│   ├── evaluate.py, baselines.py, metrics.py, ...
│   ├── scaling/run_scaling.py           PostgreSQL against Neo4j at 1× to 1,000×
│   ├── report/                          collects the reported numbers and draws charts of them
│   └── results/                         one folder per run used in the paper
├── tests/                   unit tests (no database needed)
├── run.py                   starts the web app
├── requirements.txt
└── .env.example
```

## Setup

Needs Python 3.10 or later (tested on 3.12.0), PostgreSQL 13 or later (tested on 18.0) and Neo4j 5 or later (tested on Neo4j 2026.10 through Neo4j Desktop). The embedding model, all-MiniLM-L6-v2 (about 90 MB), downloads on first use.

```bash
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                # then set your PostgreSQL and Neo4j passwords
```

Build the three stores, either with the application's scripts:

```bash
python -m app.scripts.init_postgres        # PostgreSQL: schema + records
python -m app.scripts.sync_to_neo4j        # Neo4j: graph copied from PostgreSQL
python -m app.scripts.build_vector_index   # ChromaDB: 72 documents from PostgreSQL
```

or with the standalone files in [`database/`](database/README.md) (plain SQL, Cypher and a short Python script), which build identical copies.

Then run the app and open http://localhost:5000:

```bash
python run.py
curl -G http://localhost:5000/api/ask --data-urlencode "q=Who teaches Database Systems?"
```

## Reproducing the paper

Each command writes a new folder in `benchmark/results/`. The folders the paper reports are already there.

| Paper section | Command |
|---|---|
| RQ1 template questions, baselines, ablations (Tables 7, 8) | `python benchmark/evaluate.py` |
| RQ2 reworded questions (Table 7, Figure 4) | `python benchmark/evaluate.py --questions benchmark/paraphrased_questions.json --label paraphrased` |
| RQ2 failure breakdown (Table 9) | `python benchmark/error_analysis.py benchmark/results/<paraphrased run>` |
| RQ3 full-text search against embeddings (Figure 5) | `python benchmark/compare_text_search.py` |
| RQ3 scaling, PostgreSQL against Neo4j (Figure 6) | `python benchmark/scaling/run_scaling.py` (`--scales 1,10` for a quick run) |
| RQ4 out-of-scope questions and cut-off (Table 10) | `python benchmark/evaluate_out_of_scope.py` |
| All reported numbers, in one file, with charts | `python benchmark/report/collect_numbers.py` |
| Schema diagrams | `python database/diagrams/make_diagrams.py` |

The scaling study creates its own databases (`scaling_bench` in PostgreSQL, `scaling` in Neo4j, which needs Neo4j Enterprise; Neo4j Desktop includes it) and does not touch the application's data.

Other scripts: `benchmark/generate_questions.py` rebuilds `questions.json`, computing every gold answer from `app/scripts/seed_data.py`; `benchmark/paraphrase_questions.py` rebuilds the reworded set (the rewordings came from qwen2.5:7b through Ollama and were checked by hand); `benchmark/report/collect_results.py` runs all 500 questions through the live web path.

### Result folders

| Folder | Contents |
|---|---|
| `20261210-000409` | 500 template questions, 10 systems (router, gold routing, single-store baselines, ablations) |
| `20261210-000426-paraphrased` | 186 reworded questions, same systems |
| `20261210-000438-out-of-scope` | 50 out-of-scope questions, with and without the cut-off |
| `20261210-011126-text-search` | PostgreSQL full-text search against embedding search |
| `20261210-014426-scaling` | scaling study: every timed run and the summary |
| `20261210-020733-live` | all 500 questions through the live web path, per-question record |
| `20261209-234158` | template run before the final classifier fixes, kept for comparison |

In the code and result files, gold routing is named `oracle`.

## Tests

```bash
python -m unittest discover tests
```

26 tests of the classifier, metrics, similarity cut-off and question set; no database needed.

## Citation

The paper itself is not in this repository. See [`CITATION.cff`](CITATION.cff); the preprint link will be added here once it is on arXiv.

## License

MIT; see [`LICENSE`](LICENSE). The dataset is synthetic: every name in it is invented.
