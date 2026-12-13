-- Scaling study, PostgreSQL side: the database, tables, indexes and the five timed queries.
-- Taken from benchmark/scaling/run_scaling.py, which runs all of this itself.
--
-- Records are not in this file: run_scaling.py generates them at random (seed 42 + scale)
-- at 1, 10, 100 and 1,000 times a base of 25 professors, 40 courses, 30 projects and
-- 150 students, with 12 research areas fixed; each project has 3 professors and each
-- student takes 3 courses. Ids start at 0.

-- Run connected to the postgres database:
CREATE DATABASE scaling_bench;

-- Then, inside scaling_bench:
DROP TABLE IF EXISTS enrollment, works_on, course, project, student, professor, area;
CREATE TABLE area (id int PRIMARY KEY);
CREATE TABLE professor (id int PRIMARY KEY);
CREATE TABLE student (id int PRIMARY KEY);
CREATE TABLE course (id int PRIMARY KEY, professor_id int NOT NULL REFERENCES professor);
CREATE TABLE project (id int PRIMARY KEY, area_id int NOT NULL REFERENCES area);
CREATE TABLE works_on (professor_id int REFERENCES professor, project_id int REFERENCES project,
                       PRIMARY KEY (professor_id, project_id));
CREATE TABLE enrollment (student_id int REFERENCES student, course_id int REFERENCES course,
                         PRIMARY KEY (student_id, course_id));

-- (run_scaling.py inserts the generated rows here, then builds the indexes)

-- Indexes for traversal in the reverse direction of each primary key.
CREATE INDEX ON course (professor_id);
CREATE INDEX ON project (area_id);
CREATE INDEX ON works_on (project_id, professor_id);
CREATE INDEX ON enrollment (course_id, student_id);
VACUUM ANALYZE;

-- ---------------------------------------------------------------------------
-- The timed queries. Each returns one count; run_scaling.py checks that Neo4j
-- returns the same count. Parameters are written as :name (psql variables);
-- set them first, e.g.  \set c 7  \set a 3  \set s 12  \set k 2  \set b 9
-- ---------------------------------------------------------------------------

-- Q1 teacher of a course (1 hop)
SELECT count(*) FROM course WHERE id = :c;

-- Q2 students connected to an area (4 hops)
SELECT count(DISTINCT e.student_id) FROM project r
JOIN works_on w ON w.project_id = r.id
JOIN course c ON c.professor_id = w.professor_id
JOIN enrollment e ON e.course_id = c.id
WHERE r.area_id = :a;

-- Q3 course-project paths of a student (3 hops)
SELECT count(*) FROM enrollment e
JOIN course c ON c.id = e.course_id
JOIN works_on w ON w.professor_id = c.professor_id
WHERE e.student_id = :s;

-- Q4 professors within k collaboration hops (timed for k = 2, 4 and 6)
WITH RECURSIVE reach(prof, depth) AS (
    SELECT :a::int, 0
    UNION
    SELECT w2.professor_id, r.depth + 1
    FROM reach r
    JOIN works_on w1 ON w1.professor_id = r.prof
    JOIN works_on w2 ON w2.project_id = w1.project_id
    WHERE r.depth < :k)
SELECT count(DISTINCT prof) FROM reach WHERE prof <> :a;

-- Q5 shortest collaboration path between professors a and b (up to 6 hops; -1 if none)
WITH RECURSIVE reach(prof, depth) AS (
    SELECT :a::int, 0
    UNION
    SELECT w2.professor_id, r.depth + 1
    FROM reach r
    JOIN works_on w1 ON w1.professor_id = r.prof
    JOIN works_on w2 ON w2.project_id = w1.project_id
    WHERE r.depth < 6)
SELECT coalesce(min(depth), -1) FROM reach WHERE prof = :b;
