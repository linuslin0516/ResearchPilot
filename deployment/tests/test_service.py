import importlib.util
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from researchpilot.rag import Generator, NO_EVIDENCE
from researchpilot.service import answer


class FakeGenerator(Generator):
    def __init__(self):
        self.model = "fake"
        self.requests = []
    def count(self, text, add_special=False):
        return len(text.split()) + int(add_special)
    def request(self, path, payload):
        if path == "/apply-template":
            return {"prompt": json.dumps(payload)}
        self.requests.append(payload)
        return {"choices": [{"message": {"content": "128. [E1]"}, "finish_reason": "stop"}]}


class ServiceContracts(unittest.TestCase):
    def test_group_a_single_call_and_original_prompt(self):
        hit = dict(paper_id="p", title="Paper", section="Training", text="Batch size is 128.")
        r = SimpleNamespace(abstract_dense=False, retrieve=Mock(return_value=(
            [hit], {"requirements": ["DO NOT INSERT CHECKLIST"], "timing_seconds": {}})))
        g = FakeGenerator()
        result = answer(" Batch size? ", r, generator=g)
        r.retrieve.assert_called_once_with("Batch size?", paper_id=None)
        self.assertEqual(len(g.requests), 1)
        payload = g.requests[0]
        self.assertEqual(payload["max_tokens"], 1024)
        self.assertEqual(payload["temperature"], .2)
        self.assertNotIn("Requested parts", str(payload))
        self.assertNotIn("DO NOT INSERT", str(payload))
        self.assertEqual(result["retrieval"]["answer_mode"], "A")
        self.assertFalse(result["retrieval"]["llm_audit"])
        self.assertLessEqual(result["evidence_tokens"], 4096)
    def test_budget_skip_and_no_generation_without_evidence(self):
        g = FakeGenerator()
        big = dict(paper_id="p", title="Paper", section="Body", text="word "*4096)
        self.assertEqual(g.answer("Question", [big])["answer"], NO_EVIDENCE)
        self.assertEqual(g.requests, [])
        with self.assertRaises(ValueError): g.answer("Question", [], evidence_budget=4097)
    def test_no_historical_modules_in_deployment(self):
        self.assertIsNone(importlib.util.find_spec("researchpilot.adaptive_v2"))
        from researchpilot.fulltext import FullTextStore
        self.assertFalse(hasattr(FullTextStore, "ensure"))
    def test_empty_question_does_not_retrieve(self):
        r = Mock()
        with self.assertRaises(ValueError): answer(" ", r)
        r.retrieve.assert_not_called()
