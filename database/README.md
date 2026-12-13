# Databases

The system keeps one dataset in three stores. PostgreSQL holds it; Neo4j and ChromaDB are copies built from PostgreSQL. This folder has a schema diagram for each store and standalone scripts that create each one from scratch, without running the application.

| Store | What it holds | Records |
|---|---|---|
| PostgreSQL `adaptive_qa` | 8 tables, 9 foreign keys | 670 rows: 6 departments, 10 programs, 25 professors, 145 students, 41 courses, 361 enrollments, 31 research projects, 51 professor–project links |
| Neo4j (default database) | 6 node labels, 4 relationship types | 260 nodes, 484 relationships |
| ChromaDB `course_and_research_text` | 1 collection | 72 documents (41 courses, 31 research projects), 384-dimensional embeddings |

The dataset is synthetic. Its single definition is [`app/scripts/seed_data.py`](../app/scripts/seed_data.py).

## Schema diagrams

### PostgreSQL

![PostgreSQL schema](diagrams/postgresql_schema.png)

`enrollment` and `professor_project` are link tables for the two many-to-many relationships. A research area is a text column of `research_project`, not a table.

### Neo4j

![Neo4j graph model](diagrams/neo4j_graph_model.png)

Each research area becomes its own `ResearchArea` node, so projects in the same area share a node. `Department` nodes are loaded but not linked.

### ChromaDB

![ChromaDB collection](diagrams/chromadb_collection.png)

The SVG versions are in [`diagrams/`](diagrams/); `python database/diagrams/make_diagrams.py` redraws all three.

## Creating the databases

Run from the repository root. Each script drops what it creates first, so all can be re-run.

### PostgreSQL

```bash
psql -U postgres -d postgres    -f database/postgresql/01_create_database.sql   # CREATE DATABASE adaptive_qa
psql -U postgres -d adaptive_qa -f database/postgresql/02_create_tables.sql     # 8 tables
psql -U postgres -d adaptive_qa -f database/postgresql/03_insert_records.sql    # 670 rows
psql -U postgres -d adaptive_qa -f database/postgresql/04_query_templates.sql   # the SQL templates, with example values
```

### Neo4j

```bash
cypher-shell -u neo4j -p <password> -f database/neo4j/01_create_graph.cypher
cypher-shell -u neo4j -p <password> --param 'area => "Artificial Intelligence"' --param 'name => "Maria Lopez"' \
             -f database/neo4j/02_query_templates.cypher
```

Or paste the files into Neo4j Browser, with the multi-statement query editor turned on in its settings. `01_create_graph.cypher` starts by deleting every node in the current database, as the application's sync script does.

### ChromaDB

ChromaDB has no query language for creating collections, so a short Python script takes the place of the SQL and Cypher files:

```bash
python database/chromadb/create_collection.py            # writes ./chroma_data, where the app looks
```

It reads [`chromadb/documents.jsonl`](chromadb/documents.jsonl), embeds each document with all-MiniLM-L6-v2, and ends with an example topic search.

## Files

| File | Contents |
|---|---|
| `postgresql/01_create_database.sql` | `CREATE DATABASE adaptive_qa` |
| `postgresql/02_create_tables.sql` | the 8 tables, keys and foreign keys (`SCHEMA_SQL` in `app/db/postgres.py`) |
| `postgresql/03_insert_records.sql` | every record, with the ids the application assigns |
| `postgresql/04_query_templates.sql` | the 4 SQL templates, and the SQL-only baseline's joins and full-text search |
| `neo4j/01_create_graph.cypher` | every node and relationship |
| `neo4j/02_query_templates.cypher` | the 3 Cypher templates |
| `chromadb/documents.jsonl` | the 72 documents: id, text and metadata |
| `chromadb/create_collection.py` | builds the collection and runs an example search |
| `scaling/postgresql_scaling.sql` | scaling study: tables, indexes and the 5 timed queries |
| `scaling/neo4j_scaling.cypher` | scaling study: constraints, loading pattern and the 5 timed queries |
| `export_database_scripts.py` | regenerates `02_create_tables.sql`, `03_insert_records.sql`, `01_create_graph.cypher` and `documents.jsonl` from the code |
| `diagrams/make_diagrams.py` | draws the three diagrams |

The scaling study's records are generated at random by `benchmark/scaling/run_scaling.py` (seed 42), so they are not stored here.

## Checks

The files were checked against the stores the application builds:

- PostgreSQL: loading `02` and `03` into an empty database gave all 8 tables identical, row for row, to the application's database. All of `04` runs.
- Neo4j: the nodes and relationships in `01_create_graph.cypher` match the 260 nodes and 484 relationships `app/scripts/sync_to_neo4j.py` creates from PostgreSQL. This was a comparison of contents; the file itself was not run, because Neo4j was not running at the time.
- ChromaDB: the collection from `create_collection.py` has the same 72 ids, texts, metadata and embeddings as the application's. The example search scores the closest project for "computer vision" at −0.136, the value the paper reports.
