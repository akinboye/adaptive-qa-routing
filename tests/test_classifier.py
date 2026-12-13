"""Unit tests for the rule-based classifier. These do not require a live
PostgreSQL, Neo4j, or vector-store connection -- they only check that each
representative question is routed to the expected backend.

Usage:
    python -m unittest discover tests
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.router.classifier import classify  # noqa: E402


class TestClassifier(unittest.TestCase):

    def test_aggregation_routes_to_sql(self):
        result = classify("How many students are enrolled in the Computer Science program?")
        self.assertEqual(result["backend"], "sql")
        self.assertEqual(result["intent"], "count_students_in_program")

    def test_direct_lookup_routes_to_sql(self):
        result = classify("Who teaches Database Systems?")
        self.assertEqual(result["backend"], "sql")
        self.assertEqual(result["intent"], "professor_teaching_course")

    def test_professors_by_area_routes_to_sql(self):
        result = classify("Which professors are researching artificial intelligence?")
        self.assertEqual(result["backend"], "sql")
        self.assertEqual(result["intent"], "professors_by_research_area")

    def test_research_areas_for_professor_routes_to_sql(self):
        result = classify("What research areas are associated with Professor Alice Chen?")
        self.assertEqual(result["backend"], "sql")
        self.assertEqual(result["intent"], "research_areas_for_professor")

    def test_relationship_question_routes_to_graph(self):
        result = classify("Which students are connected to AI research?")
        self.assertEqual(result["backend"], "graph")
        self.assertEqual(result["intent"], "students_connected_to_research_area")

    def test_professor_relationship_question_routes_to_graph(self):
        result = classify("Which professors are connected to robotics projects?")
        self.assertEqual(result["backend"], "graph")
        self.assertEqual(result["intent"], "professors_connected_to_area")

    def test_similarity_question_routes_to_vector(self):
        result = classify("What research is related to computer vision?")
        self.assertEqual(result["backend"], "vector")
        self.assertEqual(result["intent"], "semantic_search")

    def test_multi_hop_question_routes_to_hybrid(self):
        result = classify(
            "Which courses, professors, and research projects is Diana Osei "
            "connected to through multiple relationships?"
        )
        self.assertEqual(result["backend"], "hybrid")
        self.assertEqual(result["intent"], "graph_path_for_student")

    def test_professor_title_is_not_part_of_name(self):
        result = classify("What research areas are associated with Professor Alice Chen?")
        self.assertEqual(result["params"]["professor_name_fragment"], "Alice Chen")

    def test_trailing_research_word_is_dropped_from_area(self):
        result = classify("Which students are connected to AI research?")
        self.assertEqual(result["params"]["area_fragment"], "Artificial Intelligence")
        result = classify("Which professors are connected to robotics research?")
        self.assertEqual(result["params"]["area_fragment"], "Robotics")

    def test_students_of_professors_researching_routes_to_graph(self):
        result = classify("Which students are taking courses taught by professors researching robotics?")
        self.assertEqual(result["backend"], "graph")
        self.assertEqual(result["intent"], "students_connected_to_research_area")
        self.assertEqual(result["params"]["area_fragment"], "Robotics")

    def test_similarity_question_names_document_type(self):
        self.assertEqual(
            classify("What research is related to computer vision?")["params"]["doc_type"], "research_project")
        self.assertEqual(
            classify("Which research projects are about cancer genome sequencing?")["params"]["doc_type"],
            "research_project")
        self.assertEqual(
            classify("What courses are similar to Machine Learning?")["params"]["doc_type"], "course")
        # The topic after "about" must not decide the type.
        self.assertIsNone(classify("What is there about research courses?")["params"]["doc_type"])

    def test_how_many_without_program_is_not_a_student_count(self):
        for q in ["How many legs does a spider have?", "How many credits is Quantum Mechanics worth?"]:
            self.assertEqual(classify(q)["backend"], "unknown", q)
        # A program is still found when one is named.
        result = classify("How many students are in the Physics program?")
        self.assertEqual(result["intent"], "count_students_in_program")
        self.assertEqual(result["params"]["program_name_fragment"], "Physics")
        # "How many professors are researching X?" now reaches the professor rule.
        self.assertEqual(classify("How many professors are researching robotics?")["intent"],
                         "professors_by_research_area")

    def test_unrecognized_question_falls_back(self):
        result = classify("What is the weather like today?")
        self.assertEqual(result["backend"], "unknown")


if __name__ == "__main__":
    unittest.main()
