import unittest
from types import SimpleNamespace

def evidence(text="The batch size is 128.", score=0.9, chunk="p#1"):
    return {"paper_id": "p", "chunk_id": chunk, "title": "Paper", "section": "Training",
            "text": text, "paper_url": "https://example.org/p", "text_url": None,
            "slot_scores": {"S1": score}, "relevance_score": score}


class RecallContracts(unittest.TestCase):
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
        details = trace['candidate_details']
        self.assertEqual([d['reranker_score'] for d in details], trace['reranker_scores'])
        selected = sorted((d for d in details if d['selection_order'] is not None),
                          key=lambda d: d['selection_order'])
        self.assertEqual([d['chunk_id'] for d in selected], [h['chunk_id'] for h in hits])
        self.assertEqual([d['text'] for d in selected], [h['text'] for h in hits])
        duplicate=next(h for h in trace['seed_candidates'] if h['paper_id']=='p')
        self.assertEqual(len(duplicate['duplicate_sources']),2)
        self.assertEqual(f.retrieve('Describe SimCLR.',paper_id='absent')[0],[])
