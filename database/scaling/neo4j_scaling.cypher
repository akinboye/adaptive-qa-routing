// Scaling study, Neo4j side: the database, constraints, loading pattern and the five timed queries.
// Taken from benchmark/scaling/run_scaling.py, which runs all of this itself.
// A second database needs Neo4j Enterprise; Neo4j Desktop includes it.
//
// Records are not in this file: run_scaling.py generates them at random (seed 42 + scale)
// and sends them as $ids / $rows lists in batches of 10,000.

// Run against the system database:
CREATE OR REPLACE DATABASE scaling WAIT;

// Then, in the scaling database: a uniqueness constraint (and with it an index) on every label's id.
CREATE CONSTRAINT FOR (n:Area) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT FOR (n:Professor) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT FOR (n:Course) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT FOR (n:Project) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT FOR (n:Student) REQUIRE n.id IS UNIQUE;
CALL db.awaitIndexes(300);

// Loading pattern, once per label and once per relationship type:
//   UNWIND $ids AS i CREATE (:Professor {id: i});
//   UNWIND $rows AS r MATCH (x:Course {id: r[0]}), (y:Professor {id: r[1]}) CREATE (x)-[:TAUGHT_BY]->(y);
// Relationship types: (Course)-[:TAUGHT_BY]->(Professor), (Project)-[:IN_AREA]->(Area),
//                     (Professor)-[:WORKS_ON]->(Project), (Student)-[:ENROLLED_IN]->(Course)

// ---------------------------------------------------------------------------
// The timed queries. Each returns one count, compared with PostgreSQL's.
// ---------------------------------------------------------------------------

// Q1 teacher of a course (1 hop)
MATCH (:Course {id: $c})-[:TAUGHT_BY]->(p:Professor) RETURN count(p);

// Q2 students connected to an area (4 hops)
MATCH (:Area {id: $a})<-[:IN_AREA]-(:Project)<-[:WORKS_ON]-(:Professor)
      <-[:TAUGHT_BY]-(:Course)<-[:ENROLLED_IN]-(s:Student)
RETURN count(DISTINCT s);

// Q3 course-project paths of a student (3 hops)
MATCH (:Student {id: $s})-[:ENROLLED_IN]->(:Course)-[:TAUGHT_BY]->(:Professor)-[:WORKS_ON]->(r:Project)
RETURN count(r);

// Q4 professors within k collaboration hops; one hop is Professor-Project-Professor,
// so k = 2, 4, 6 becomes *..4, *..8, *..12 (shown for k = 2)
MATCH (a:Professor {id: $a})-[:WORKS_ON*..4]-(q:Professor) WHERE q <> a
RETURN count(DISTINCT q);

// Q5 shortest collaboration path between professors a and b (up to 6 hops; -1 if none)
MATCH (a:Professor {id: $a}), (b:Professor {id: $b})
OPTIONAL MATCH p = shortestPath((a)-[:WORKS_ON*..12]-(b))
RETURN coalesce(length(p) / 2, -1);
