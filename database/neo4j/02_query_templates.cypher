// The query templates the system runs against Neo4j (3 of the 8 templates), with example parameters.
// The application (app/db/neo4j_graph.py) passes the parameter as $area or $name;
// set it first in Neo4j Browser with :param, or with --param in cypher-shell.
//
//   cypher-shell -u neo4j -p <password> --param 'area => "Artificial Intelligence"' --param 'name => "Maria Lopez"' -f 02_query_templates.cypher

// 1. students_connected_to_research_area (4 hops)
//    "Which students are taking courses taught by professors involved in Artificial Intelligence research?"
MATCH (s:Student)-[:ENROLLED_IN]->(c:Course)-[:TAUGHT_BY]->(p:Professor)
      -[:WORKS_ON]->(rp:ResearchProject)-[:HAS_AREA]->(ra:ResearchArea)
WHERE toLower(ra.name) CONTAINS toLower($area)
RETURN DISTINCT s.name AS student, c.title AS course, p.name AS professor,
       rp.title AS project, ra.name AS area;

// 2. professors_connected_to_area (2 hops)
//    "Which professors are connected to Artificial Intelligence projects?"
MATCH (p:Professor)-[:WORKS_ON]->(rp:ResearchProject)-[:HAS_AREA]->(ra:ResearchArea)
WHERE toLower(ra.name) CONTAINS toLower($area)
RETURN DISTINCT p.name AS professor, rp.title AS project, ra.name AS area;

// 3. graph_path_for_student (the multi-hop template: every Student-Course-Professor-Project-Area path)
//    "How is Maria Lopez connected to research projects?"
MATCH path = (s:Student)-[:ENROLLED_IN]->(c:Course)-[:TAUGHT_BY]->(p:Professor)
             -[:WORKS_ON]->(rp:ResearchProject)-[:HAS_AREA]->(ra:ResearchArea)
WHERE toLower(s.name) CONTAINS toLower($name)
RETURN s.name AS student, c.title AS course, p.name AS professor,
       rp.title AS project, ra.name AS area;
