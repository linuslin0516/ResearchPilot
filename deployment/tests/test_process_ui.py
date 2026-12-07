"""UI fixtures test rendering and failure cleanup, not real model quality."""
from pathlib import Path
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from threading import Lock

APP = Path(__file__).resolve().parents[1] / "frontend/app.py"


class ProcessUI(unittest.TestCase):
    def test_stream_and_completed_trace_render(self):
        source = dict(paper_id="p", chunk_id="p#0", title="Fixture paper", section="Results",
                      text="The batch size is 128.", paper_url="https://example.org/p", authors=[])
        detail = dict(source, recall_order=1, routes=["original_hybrid"], fusion_score=.01,
                      reranker_query="Batch size?", reranker_score=.9, score_rank=1, selection_order=1)
        trace = dict(candidate_details=[detail], requirements=["Batch size"],
                     timing_seconds=dict(total=1, retrieval=.5, generation_with_packing=.5))
        def streaming(question, retriever, **kw):
            kw["on_stage"]("retrieving", {})
            kw["on_stage"]("recalled", trace)
            kw["on_stage"]("retrieved", trace)
            kw["on_stage"]("packed", dict(prompt_evidence={"E1": source}, evidence_tokens=12))
            kw["on_token"]("128. [E")
            kw["on_token"]("1]")
            return dict(answer="128. [E1]", sources={"E1": source}, retrieval=trace, evidence_tokens=12,
                        prompt_evidence={"E1": source}, packing=[dict(source, status="included", evidence_id="E1")])
        with patch("researchpilot.service.build_retriever", return_value=object()), \
             patch("researchpilot.service.answer", side_effect=streaming):
            app = AppTest.from_file(str(APP)).run()
            app.text_area[0].set_value("Batch size?")
            app.button[0].click().run(timeout=20)
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state.result["answer"], "128. [E1]")
            self.assertEqual(len(app.tabs), 3)
            self.assertTrue(any('href="#source-E1"' in m.value for m in app.markdown))
            app.run()
            self.assertFalse(app.exception)

    def test_failed_stream_clears_provisional_and_previous_answers(self):
        def broken(question, retriever, **kw):
            kw["on_token"]("UNFINISHED DRAFT")
            raise RuntimeError("Connection interrupted")
        with patch("researchpilot.service.build_retriever", return_value=object()), \
             patch("researchpilot.service.answer", side_effect=broken):
            app = AppTest.from_file(str(APP)).run()
            app.text_area[0].set_value("Question")
            app.button[0].click().run(timeout=20)
            self.assertFalse(app.exception)
            self.assertNotIn("result", app.session_state)
            self.assertFalse(any("UNFINISHED DRAFT" in m.value for m in app.markdown))
            self.assertIn("Connection interrupted", app.error[0].value)
