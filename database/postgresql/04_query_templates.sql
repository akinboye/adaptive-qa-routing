-- The query templates the system runs against PostgreSQL, with example parameters.
-- Run inside the adaptive_qa database:  psql -d adaptive_qa -f 04_query_templates.sql
--
-- The application (app/db/postgres.py) sends each query with one parameter,
-- wrapped as '%fragment%' and matched with ILIKE. Here the parameter is written
-- in place so the file runs as it is.

-- ---------------------------------------------------------------------------
-- Templates used by the router (4 of the 8 templates)
-- ---------------------------------------------------------------------------

-- 1. count_students_in_program
--    "How many students are enrolled in the Computer Science program?"
SELECT s.student_id, s.name, p.name AS program_name
FROM student s
JOIN program p ON s.program_id = p.program_id
WHERE p.name ILIKE '%Computer Science%';

-- 2. professor_teaching_course
--    "Who teaches Database Systems?"
SELECT c.title AS course_title, p.name AS professor_name
FROM course c
JOIN professor p ON c.professor_id = p.professor_id
WHERE c.title ILIKE '%Database Systems%';

-- 3. professors_by_research_area
--    "Which professors are researching Robotics?"
SELECT DISTINCT p.name AS professor_name, rp.title AS project_title, rp.research_area
FROM professor p
JOIN professor_project pp ON p.professor_id = pp.professor_id
JOIN research_project rp ON pp.project_id = rp.project_id
WHERE rp.research_area ILIKE '%Robotics%';

-- 4. research_areas_for_professor
--    "What research areas does Alice Chen work in?"
SELECT p.name AS professor_name, rp.title AS project_title, rp.research_area
FROM professor p
JOIN professor_project pp ON p.professor_id = pp.professor_id
JOIN research_project rp ON pp.project_id = rp.project_id
WHERE p.name ILIKE '%Alice Chen%';

-- ---------------------------------------------------------------------------
-- SQL-only baseline (benchmark/baselines.py): the graph and topic questions
-- answered in PostgreSQL alone
-- ---------------------------------------------------------------------------

-- students_connected_to_research_area, as joins
--    "Which students are taking courses taught by professors involved in Artificial Intelligence research?"
SELECT DISTINCT s.name AS student
FROM student s
JOIN enrollment e ON e.student_id = s.student_id
JOIN course c ON c.course_id = e.course_id
JOIN professor_project pp ON pp.professor_id = c.professor_id
JOIN research_project rp ON rp.project_id = pp.project_id
WHERE rp.research_area ILIKE '%Artificial Intelligence%'
ORDER BY student;

-- graph_path_for_student, as joins (the 4-hop Student-Course-Professor-Project-Area path)
--    "How is Maria Lopez connected to research projects?"
SELECT s.name AS student, c.title AS course, p.name AS professor,
       rp.title AS project, rp.research_area AS area
FROM student s
JOIN enrollment e ON e.student_id = s.student_id
JOIN course c ON c.course_id = e.course_id
JOIN professor p ON p.professor_id = c.professor_id
JOIN professor_project pp ON pp.professor_id = p.professor_id
JOIN research_project rp ON rp.project_id = pp.project_id
WHERE s.name ILIKE '%Maria Lopez%';

-- semantic_search, as full-text search ranked with ts_rank (any query word may match)
--    "What research is related to computer vision?"  ->  query words joined with |
SELECT title, type,
       ts_rank(to_tsvector('english', text), to_tsquery('english', 'What | research | is | related | to | computer | vision')) AS rank
FROM (
    SELECT title, 'research_project' AS type, title || '. ' || description AS text
    FROM research_project
) docs
WHERE to_tsvector('english', text) @@ to_tsquery('english', 'What | research | is | related | to | computer | vision')
ORDER BY rank DESC, title
LIMIT 3;
