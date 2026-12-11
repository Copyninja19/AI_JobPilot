"""Deterministic PDF extraction through API response regression coverage."""

import json
import os
import unittest
from unittest.mock import patch

import pymupdf
from fastapi import HTTPException

import ai.analyzer as analyzer
import main
from ai.explain import explain_score
from ai.schemas import AnalyzeResponse
from ai.scoring import calculate_match_score
from .fakes import PRIMARY, ScriptedGemini


def pdf_with_text(text):
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), text)
    data = document.tobytes()
    document.close()
    return data


class DocumentToResultsTests(unittest.TestCase):
    def test_pdf_extraction_and_deterministic_analysis_return_consistent_concepts(self):
        resume_pdf = pdf_with_text("Project: Used Java.\nProject: wrote unit and integration tests.")
        jd = "Java and unit testing are required. Integration testing is preferred. Docker is required."
        gemini_output = {
            "candidate_summary": "Candidate with Java and testing project experience.",
            "target_role": "Software Engineer",
            "matched_skills": [{"skill": "Java", "evidence": "Project: Used Java."}],
            "missing_skills": [
                {"skill": "Unit tests", "importance": "high"},
                {"skill": "Integration testing", "importance": "medium"},
                {"skill": "Docker", "importance": "high"},
            ],
            "relevant_experience": ["Testing project"],
            "resume_strengths": ["Java"],
            "resume_weaknesses": ["Docker is not demonstrated"],
            "ats_keywords": ["Java", "Unit testing", "Docker"],
            "keyword_gaps": ["Integration tests"],
            "recommendations": [],
            "job_requirements": [
                {"name": "Java", "kind": "skill", "tier": "core_required", "source_text": "Java and unit testing are required."},
                {"name": "Unit testing", "kind": "skill", "tier": "core_required", "source_text": "unit testing are required."},
                {"name": "Integration testing", "kind": "skill", "tier": "preferred", "source_text": "Integration testing is preferred."},
                {"name": "Docker", "kind": "skill", "tier": "core_required", "source_text": "Docker is required."},
            ],
        }
        scripted = ScriptedGemini({PRIMARY: [json.dumps(gemini_output)]})
        environment = patch.dict(os.environ, {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": PRIMARY, "GEMINI_FALLBACK_MODEL": ""})
        environment.start()
        self.addCleanup(environment.stop)

        _, resume_text = main.extract_pdf_text(resume_pdf)
        self.assertIn("unit and integration tests", resume_text.casefold())
        with patch.object(analyzer.genai, "Client", scripted):
            normalized = analyzer.analyze_resume(resume_text, jd)
            score, breakdown = calculate_match_score(normalized)
            factors, improvements = explain_score(normalized)
            result = AnalyzeResponse(
                **normalized.model_dump(), overall_score=score, score_breakdown=breakdown,
                score_factors=factors, improvements=improvements,
            ).model_dump()

        skill_names = [item["skill"] for item in result["matched_skills"] + result["missing_skills"]]
        self.assertIn("Unit tests", skill_names)
        self.assertIn("Integration tests", skill_names)
        self.assertNotIn("Unit", skill_names)
        self.assertNotIn("Integration", skill_names)
        self.assertEqual(
            [item["context"] for item in result["ats_concepts"] if item["display_name"] in {"Unit tests", "Integration tests"}],
            ["strong", "strong"],
            result["ats_concepts"],
        )
        parsed = AnalyzeResponse.model_validate(result)
        expected_score, expected_breakdown = calculate_match_score(parsed)
        self.assertEqual(result["overall_score"], expected_score)
        self.assertEqual([item["earned"] for item in result["score_breakdown"]], [item.earned for item in expected_breakdown])
        self.assertEqual(scripted.models_called, [PRIMARY])

    def test_blank_or_scanned_pdf_is_rejected_safely(self):
        document = pymupdf.open()
        document.new_page()
        empty_pdf = document.tobytes()
        document.close()

        with self.assertRaises(HTTPException) as error:
            main.extract_pdf_text(empty_pdf)
        self.assertEqual(error.exception.status_code, 422)
        self.assertIn("No text was found", error.exception.detail)


if __name__ == "__main__":
    unittest.main()
