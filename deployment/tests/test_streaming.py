"""Protocol and evidence-integrity tests; these are separate from real-model acceptance."""
import io
import json
import unittest
from unittest.mock import patch
from test_service import FakeGenerator
from researchpilot.rag import Generator


def events(parts, finish="stop", done=True):
    data = b": keepalive\n\n"
    for part in parts:
        data += ("data: " + json.dumps({"choices": [{"index": 0, "delta": {"content": part}}]},
                                      ensure_ascii=False) + "\n\n").encode()
    data += ("data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": finish}]}) + "\n\n").encode()
    data += b'data: {"choices": [], "usage": {"completion_tokens": 10}}\n\n'
    return data + (b"data: [DONE]\n\n" if done else b"")


class StreamingContracts(unittest.TestCase):
    def test_real_sse_parser_delivers_fragments_and_joins_unicode(self):
        g = Generator()
        received = []
        with patch("researchpilot.rag.urlopen", return_value=io.BytesIO(events(["你好", " [E", "1]"]))) as call:
            answer, first = g.stream_request({"stream": True}, received.append)
        self.assertEqual(received, ["你好", " [E", "1]"])
        self.assertEqual(answer, "你好 [E1]")
        self.assertGreaterEqual(first, 0)
        self.assertTrue(json.loads(call.call_args.args[0].data)["stream"])

    def test_interrupted_or_truncated_stream_is_not_accepted(self):
        for finish, done in [("length", True), ("stop", False), (None, True)]:
            with self.subTest(finish=finish, done=done):
                with patch("researchpilot.rag.urlopen", return_value=io.BytesIO(events(["partial"], finish, done))):
                    with self.assertRaises(RuntimeError):
                        Generator().stream_request({"stream": True}, lambda t: None)

    def test_stream_preserves_sent_evidence_and_validates_ids_at_end(self):
        hit = dict(paper_id="p", chunk_id="p#1", title="Paper", section="Results", text="Batch size is 128.")
        g = FakeGenerator()
        payloads, stages = [], []
        def stream(payload, callback):
            payloads.append(payload)
            callback("128. [E1]")
            return "128. [E1]", .1
        g.stream_request = stream
        result = g.answer("Batch size?", [hit], on_token=lambda t: None,
                          on_stage=lambda stage, data: stages.append((stage, data)))
        self.assertEqual(result["prompt_evidence"], {"E1": hit})
        self.assertEqual(result["sources"], {"E1": hit})
        self.assertEqual(result["packing"][0]["status"], "included")
        self.assertIn(hit["text"], payloads[0]["messages"][1]["content"])
        self.assertTrue(payloads[0]["stream"])
        self.assertEqual(stages[0][0], "packed")
        g.stream_request = lambda payload, callback: ("128. [E99]", .1)
        with self.assertRaisesRegex(RuntimeError, "unknown evidence"):
            g.answer("Batch size?", [hit], on_token=lambda t: None)

    def test_packing_records_budget_skips_and_duplicates(self):
        hit = dict(paper_id="p", chunk_id="p#1", title="Paper", section="Results", text="Batch size is 128.")
        big = dict(hit, chunk_id="p#2", text="word " * 4096)
        result = FakeGenerator().answer("Batch size?", [big, hit, hit])
        self.assertEqual([p["status"] for p in result["packing"]],
                         ["evidence budget", "included", "duplicate"])
        self.assertEqual(list(result["prompt_evidence"]), ["E1"])

    def test_context_pruning_is_reflected_in_sent_evidence(self):
        class TightContext(FakeGenerator):
            def count(self, text, add_special=False):
                return 9000 if add_special else super().count(text, add_special)
        hit = dict(paper_id="p", title="Paper", section="Results", text="128.")
        result = TightContext().answer("Question", [hit], on_token=lambda t: None)
        self.assertEqual(result["prompt_evidence"], {})
        self.assertEqual(result["packing"][0]["status"], "context limit")
        self.assertEqual(result["generation"]["calls"], 0)
