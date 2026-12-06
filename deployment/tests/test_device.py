import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from researchpilot.paper_retrieval import resolve_device


class DeviceSelection(unittest.TestCase):
    def test_auto_uses_available_gpu_and_falls_back_on_cpu(self):
        for available, expected in [(True, "cuda"), (False, "cpu")]:
            with self.subTest(available=available), patch.dict(sys.modules, {
                "torch": SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: available))
            }):
                self.assertEqual(resolve_device("auto"), expected)
                self.assertEqual(resolve_device("cpu"), "cpu")

    def test_explicit_cuda_fails_when_gpu_is_unavailable(self):
        with patch.dict(sys.modules, {
            "torch": SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: False))
        }):
            with self.assertRaisesRegex(RuntimeError, "container GPU access"):
                resolve_device("cuda")
            with self.assertRaises(ValueError):
                resolve_device("typo")

    def test_reranker_uses_retriever_device(self):
        from researchpilot.paper_retrieval import PaperRetriever
        constructor = Mock()
        with patch.dict(sys.modules, {"sentence_transformers": SimpleNamespace(CrossEncoder=constructor)}):
            retriever = PaperRetriever.__new__(PaperRetriever)
            retriever.device = "cuda"
            retriever.reranker
        self.assertEqual(constructor.call_args.kwargs["device"], "cuda")
