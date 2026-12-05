"""Offline contracts: no model downloads, live service, or production index writes."""
import copy
import json
import unittest
from types import SimpleNamespace

from researchpilot.adaptive_v2 import AdaptivePipeline, deduplicate, evidence_states
from researchpilot.paper_retrieval import PaperRetriever
from researchpilot.rag import Generator


def evidence(text="The batch size is 128.", score=0.9, chunk="p#1"):
    return {"paper_id": "p", "chunk_id": chunk, "title": "Paper", "section": "Training",
            "text": text, "paper_url": "https://example.org/p", "text_url": None,
            "slot_scores": {"S1": score}, "relevance_score": score}


PLAN = json.dumps({"items": [{"question": "What is the training batch size?",
                              "entity": "Paper", "scope": "training batch size"}]})


def audit(status="answered", quote="The batch size is 128."):
    return json.dumps({"items": [{"id": "S1", "status": status, "evidence_id": "E1",
                                 "quote": quote, "answer_excerpt": "", "reason": "check"}]})


class FakeGenerator(Generator):
    def __init__(self, responses):
        self.model = "fake"
        self.responses = list(responses)
        self.requests = []

    def count(self, text, add_special=False):
        return len(text.split()) + int(add_special)

    def request(self, path, payload):
        if path == "/apply-template":
            return {"prompt": json.dumps(payload)}
        self.requests.append(payload)
        content, finish = self.responses.pop(0)
        return {"choices": [{"message": {"content": content}, "finish_reason": finish}]}


class FixturePipeline(AdaptivePipeline):
    def __init__(self, responses, hit_rounds):
        super().__init__(SimpleNamespace(dataset="data-v2", abstract_dense=False, k1=20, k2=10),
                         FakeGenerator(responses))
        self.hit_rounds = hit_rounds

    def retrieve_round(self, question, slots, queries, prior, paper_id, retry=False):
        self.rounds.append({"retry": retry, "queries": queries})
        return copy.deepcopy(self.hit_rounds[min(len(self.rounds) - 1, len(self.hit_rounds) - 1)]), ["p"]


class Contracts(unittest.TestCase):
    def test_short_requirements_are_not_dropped(self):
        from researchpilot.optimized48 import requirements
        parts=requirements('How many training pairs, which GPUs, and what is the target?', [])
        self.assertIn('which GPUs',parts)
        self.assertIn('what is the target',parts)
        self.assertEqual(requirements('Describe BYOL.', [{'mention':'BYOL'}]),['Describe BYOL'])

    def test_focused_recall_alias_dedup_and_scope(self):
        import pandas as pd
        from researchpilot.optimized48 import FocusedRecall
        rows = [evidence("Training uses a batch of images.",chunk="p#0") |
                {"title":"A Simple Framework", "paper_id":"p"},
                evidence("Training uses a batch of images.",chunk="alias#0") |
                {"title":"A SIMPLE FRAMEWORK", "paper_id":"alias"}]
        rows += [evidence("Other evidence " + str(i),chunk=f"x#{i}") |
                 {"title":"Other paper", "paper_id":"x"} for i in range(60)]
        meta = pd.DataFrame(rows)
        def search(v, scope=None, k=12, **kw):
            return [h for h in rows if scope is None or h['paper_id'] in scope][:k]
        scorer = SimpleNamespace(predict=lambda pairs,**kw:[.9]*len(pairs))
        r = SimpleNamespace(paper_key='paper_id', dataset='data-v2',
            abstract_metadata=pd.DataFrame([
                {'paper_id':'p','title':'A Simple Framework','abstract':'This paper presents SimCLR: a framework.'},
                {'paper_id':'alias','title':'A SIMPLE FRAMEWORK','abstract':'This paper presents SimCLR: a framework.'}]),
            fulltext=SimpleNamespace(meta=meta,encode_query=lambda q:None,search_vector=search,has=lambda p:False),
            traditional_chunks=lambda *a,**kw:(rows[:48],{}),reranker=scorer,evidence=lambda h:dict(h),paper_metadata={})
        f=FocusedRecall(r)
        self.assertEqual(set(f.resolve('Describe SimCLR training.')[0]['paper_ids']),{'p','alias'})
        hits,trace=f.retrieve('Describe SimCLR training and batch size.')
        self.assertLessEqual(trace['reranked_chunk_count'],48)
        self.assertLessEqual(len(hits),24)
        duplicate=next(h for h in trace['seed_candidates'] if h['paper_id']=='p')
        self.assertEqual(len(duplicate['duplicate_sources']),2)
        self.assertEqual(f.retrieve('Describe SimCLR.',paper_id='absent')[0],[])

    def test_itemized_answer_preserves_evidence_and_one_call(self):
        plain=FakeGenerator([('128. [E1]','stop')])
        item=FakeGenerator([('1. 128. [E1]','stop')])
        a=plain.answer('What batch size?', [evidence()],evidence_budget=4096)
        b=item.answer('What batch size?', [evidence()],evidence_budget=4096,requirements=['What batch size?'])
        self.assertEqual(len(plain.requests),1)
        self.assertEqual(len(item.requests),1)
        self.assertEqual(a['candidate_evidence_ids'],b['candidate_evidence_ids'])
        self.assertEqual(plain.requests[0]['messages'][-1]['content'].split('Evidence:')[1],
                         item.requests[0]['messages'][-1]['content'].split('Evidence:')[1])
        self.assertIn('exact dates', item.requests[0]['messages'][0]['content'])

    def test_traditional48_reranks_only_seed_chunks(self):
        from unittest.mock import Mock
        r = object.__new__(PaperRetriever)
        r.dataset, r.paper_key, r.abstract_dense = "data-v2", "paper_id", False
        r.fulltext = SimpleNamespace(encode_query=lambda q: None)
        seeds = [evidence(str(i), chunk=f"p#{i}") for i in range(48)]
        r.traditional_chunks = Mock(return_value=(seeds, {}))
        scored = []
        def predict(pairs, **kw):
            scored.extend(pairs)
            return [float(t.split("\n")[-1]) for q,t in pairs]
        r.reranker = SimpleNamespace(predict=predict)
        r.evidence = lambda h: h
        hits, trace = r.retrieve("question", "traditional-48", compare=True)
        r.traditional_chunks.assert_called_once_with("question", None, limit=48)
        self.assertEqual(len(scored), 48)
        self.assertEqual(len(hits), 24)
        self.assertEqual(hits[0]["chunk_id"], "p#47")
        self.assertFalse(trace["paper_expansion"])
        self.assertEqual(trace["reranked_chunk_count"], 48)
        r.traditional_chunks.return_value = ([], {})
        self.assertEqual(r.retrieve("question", "traditional-48")[0], [])
        r.fulltext.has = lambda p: False
        r.paper_metadata = {}
        r.traditional_chunks.reset_mock()
        self.assertEqual(r.retrieve("question", "traditional-48", paper_id="missing")[0], [])
        r.traditional_chunks.assert_not_called()

    def test_traditional_reranks_all_chunks_without_k2_gate(self):
        import pandas as pd
        from unittest.mock import Mock
        r = object.__new__(PaperRetriever)
        r.dataset, r.paper_key = "data-v2", "paper_id"
        r.k1, r.k2, r.abstract_dense = 20, 1, False
        rows = [evidence(str(i), chunk=f"p#{i}") for i in range(70)]
        rows += [evidence("71", chunk="q#1") | {"paper_id": "q"}]
        rows += [evidence("outside", chunk="z#1") | {"paper_id": "z"}]
        r.fulltext = SimpleNamespace(meta=pd.DataFrame(rows), encode_query=lambda q: None)
        r.traditional_chunks = lambda q, v: (rows[:19] + [rows[70]], {})
        r.reranker = SimpleNamespace(predict=lambda pairs, **kw: [float(t.split("\n")[-1]) for q,t in pairs])
        r.evidence = lambda h: h
        hits, trace = r.retrieve("question", "traditional")
        self.assertEqual(trace["reranked_chunk_count"], 71)
        self.assertEqual(trace["retained_papers"], ["p", "q"])
        self.assertIsNone(trace["k2"])
        self.assertEqual(len(hits), 24)
        self.assertEqual(hits[0]["chunk_id"], "q#1")
        self.assertTrue(all(h["paper_id"] in ("p", "q") for h in hits))
        r.fulltext.has = lambda pid: False
        r.paper_metadata = {}
        r.traditional_chunks = Mock(side_effect=AssertionError("global recall"))
        self.assertEqual(r.retrieve("question", "traditional", paper_id="absent")[0], [])
        r.traditional_chunks.assert_not_called()

    def test_traditional_hybrid_maps_lexical_papers_to_chunk_seeds(self):
        r = object.__new__(PaperRetriever)
        r.k1, r.paper_key, r.abstract_dense = 2, "paper_id", False
        body = evidence(chunk="p#1")
        lexical = evidence(chunk="q#9") | {"paper_id": "q"}
        def search(vector, papers=None, k=40, one_per_paper=False):
            if papers is None:
                return [body]
            self.assertEqual(papers, ["q"])
            self.assertTrue(one_per_paper)
            return [lexical]
        r.fulltext = SimpleNamespace(search_vector=search)
        r.keyword_candidates = lambda *args: ["q"]
        seeds, trace = r.traditional_chunks("question", None)
        self.assertEqual({h["chunk_id"] for h in seeds}, {"p#1", "q#9"})
        self.assertEqual(trace["chunk_rankings"]["title_abstract_bm25"], ["q#9"])

    def test_traditional_seed_k_counts_chunks_not_papers(self):
        r = object.__new__(PaperRetriever)
        r.k1, r.paper_key, r.abstract_dense = 20, "paper_id", False
        rows = [evidence(chunk=f"p#{i}") for i in range(40)]
        r.fulltext = SimpleNamespace(search_vector=lambda *args, **kw: rows)
        r.keyword_candidates = lambda *args: []
        seeds, trace = r.traditional_chunks("question", None)
        self.assertEqual(len(seeds), 20)
        self.assertEqual({h["paper_id"] for h in seeds}, {"p"})
        self.assertNotIn("abstract_index", r.__dict__)

    def test_unknown_paper_scope_never_falls_back_to_global_search(self):
        from unittest.mock import Mock
        body = SimpleNamespace(has=lambda pid: False, encode_query=lambda q: None,
                               search_vector=Mock(side_effect=AssertionError("Global search leaked")))
        r = SimpleNamespace(dataset="data-v2", paper_metadata={}, fulltext=body,
                            reranker=SimpleNamespace(tokenizer=None), k1=20, k2=10)
        p = AdaptivePipeline(r, FakeGenerator([]))
        p.rounds, p.pairs = [], 0
        hits, ids = p.retrieve_round("question", [{"id": "S1", "question": "question"}],
                                    ["question"], [], "outside-corpus")
        self.assertEqual((hits, ids), ([], []))
        body.search_vector.assert_not_called()

    def test_hard_call_and_reranker_caps(self):
        p = AdaptivePipeline(None, FakeGenerator([]))
        p.calls = [{}] * 4
        with self.assertRaisesRegex(RuntimeError, "LLM call budget"):
            p.chat("system", "question", 10)
        p.pairs = 319
        with self.assertRaisesRegex(RuntimeError, "Reranker pair budget"):
            p.score("question", [evidence(), evidence()])

    def test_entity_resolution_does_not_promote_later_extension(self):
        import pandas as pd
        r = object.__new__(PaperRetriever)
        r.paper_key = "paper_id"
        r.abstract_metadata = pd.DataFrame([
            {"paper_id": "original", "title": "Dense Passage Retrieval for Open-Domain Question Answering"},
            {"paper_id": "later", "title": "RocketQA: An Optimized Training Approach to Dense Passage Retrieval"},
        ])
        resolved = r.resolve_named_papers("In the original DPR paper, what batch size is used?")
        self.assertEqual(resolved[0]["paper_ids"], ["original"])

    def test_original_method_rejects_other_paper_as_verified_support(self):
        p = FixturePipeline([(PLAN, "stop"), ("128. [E1]", "stop"),
                             (audit(), "stop"), ("Cannot establish original settings. [E1]", "stop")],
                            [[evidence()]])
        p.retriever.resolve_named_papers = lambda q: [{"mention": "training", "title": "Original",
                                                       "paper_ids": ["original"]}]
        result = p.run("What is the original training batch size?")
        self.assertEqual(result["retrieval"]["audit_of_draft"][0]["status"], "uncertain")
        self.assertTrue(result["retrieval"]["revision_attempted"])
        self.assertEqual(result["retrieval"]["evidence_states"][0]["state"], "missing")

    def test_abstract_dense_off_does_not_access_vector_index(self):
        r = object.__new__(PaperRetriever)
        r.k1, r.abstract_dense = 20, False
        calls = []
        r.fulltext_candidates = lambda *args: calls.append("body") or ["body", "both"]
        r.keyword_candidates = lambda *args: calls.append("bm25") or ["lexical", "both"]
        found, route = r.joint_candidates("query", None)
        self.assertEqual(calls, ["body", "bm25"])
        self.assertEqual(found[0], "both")
        self.assertEqual(route["abstract_dense"], [])
        self.assertNotIn("abstract_index", r.__dict__)

    def test_opt_in_adds_abstract_rank_without_disabling_mandatory_routes(self):
        import numpy as np
        r = object.__new__(PaperRetriever)
        r.k1, r.abstract_dense = 20, True
        r.fulltext = SimpleNamespace(cfg={"query_prefix": "q:"})
        r.fulltext_candidates = lambda *args: ["body"]
        r.keyword_candidates = lambda *args: ["lexical"]
        index = SimpleNamespace(search=lambda *args: (None, [[0]]))
        r.abstract_index = (index, ["abstract"], "q:", [])
        found, route = r.joint_candidates("query", np.array([1.0]))
        self.assertEqual(set(found), {"body", "lexical", "abstract"})
        self.assertEqual(route["abstract_dense"], ["abstract"])

    def test_budget_includes_headers_and_preserves_exact_source(self):
        g = FakeGenerator([])
        items = [evidence("word " * 20, chunk=f"p#{i}") | {"paper_id": str(i)} for i in range(50)]
        blocks, sources = g.pack(items, budget=100)
        self.assertLessEqual(g.count("\n\n".join(blocks)), 100)
        self.assertTrue(sources)
        self.assertEqual(list(sources), [f"E{i+1}" for i in range(len(sources))])
        self.assertEqual(sources["E1"]["text"], items[0]["text"])
        self.assertEqual(len(g.pack(items, budget=4096)[1]), 24)

    def test_dedup_does_not_erase_negation_or_changed_numbers(self):
        hits = [evidence(), evidence(), evidence("The batch size is not 128.", chunk="p#2"),
                evidence("The batch size is 256.", chunk="p#3")]
        unique = deduplicate(hits)
        self.assertEqual(len(unique), 3)
        self.assertEqual(len(unique[0]["duplicate_sources"]), 1)

    def test_retrieved_but_not_packed_is_budget_limited(self):
        state = evidence_states([evidence()], {}, [{"id": "S1"}])[0]
        self.assertEqual(state["state"], "budget_limited")
        self.assertFalse(state["semantic_support_verified"])

    def test_missing_triggers_only_one_retry_and_four_calls_max(self):
        p = FixturePipeline([(PLAN, "stop"), ("No batch size given. [E1]", "stop"),
                             (audit("missing"), "stop"), ("128. [E1]", "stop")],
                            [[evidence(score=0.1)], [evidence(score=0.1)]])
        result = p.run("What is the training batch size?")
        self.assertEqual(len(p.rounds), 2)
        self.assertEqual(len(p.calls), 4)
        self.assertEqual(result["answer"], "128. [E1]")
        self.assertTrue(result["retrieval"]["revision_attempted"])

    def test_fabricated_audit_quote_never_passes(self):
        p = FixturePipeline([(PLAN, "stop"), ("128. [E1]", "stop"),
                             (audit(quote="The batch size is 999."), "stop")], [[evidence()]])
        result = p.run("What is the training batch size?")
        self.assertEqual(result["status"], "unverified")
        self.assertEqual(result["retrieval"]["audit_of_draft"], [])
        self.assertEqual(len(p.calls), 3)

    def test_repeated_truncation_remains_incomplete(self):
        p = FixturePipeline([(PLAN, "stop"), ("128. [E1]", "length"),
                             (audit(), "stop"), ("128. [E1]", "length")], [[evidence()]])
        result = p.run("What is the training batch size?")
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(len(p.calls), 4)

    def test_empty_evidence_does_not_generate_facts(self):
        p = FixturePipeline([(PLAN, "stop")], [[]])
        result = p.run("What is the training batch size?")
        self.assertEqual(result["sources"], {})
        self.assertEqual(result["evidence_tokens"], 0)
        self.assertEqual(len(p.calls), 1)
        self.assertEqual(len(p.rounds), 2)

    def test_unknown_citation_gets_one_repair_but_not_false_success(self):
        p = FixturePipeline([(PLAN, "stop"), ("128. [E999]", "stop"),
                             (audit(), "stop"), ("128. [E999]", "stop")], [[evidence()]])
        result = p.run("What is the training batch size?")
        self.assertEqual(result["status"], "unverified")
        self.assertEqual(result["sources"], {})
        self.assertIn("invalid_citations: E999", result["retrieval"]["errors"])


if __name__ == "__main__":
    unittest.main()
