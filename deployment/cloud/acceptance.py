"""Real cloud requests, with sent evidence retained for citation auditing."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, '/app/backend')
from researchpilot.rag import Generator
from researchpilot.service import build_retriever, answer

class RecordedGenerator(Generator):
    def request(self, path, payload):
        if path == '/v1/chat/completions':
            self.sent = payload
        started = time.perf_counter()
        result = super().request(path, payload)
        if path == '/v1/chat/completions':
            self.api_seconds = time.perf_counter() - started
            self.usage = result.get('usage')
        return result

started = time.perf_counter()
retriever = build_retriever()
load_seconds = time.perf_counter() - started
questions = [
    'How does CLIP convert image classification into a zero-shot prediction problem, and what text prompt does the paper use for class labels?',
    "What is ResearchPilot's exact production cost per question in December 2026?",
]
report = {'retriever_load_seconds': load_seconds, 'results': []}
for question in questions:
    generator = RecordedGenerator()
    result = answer(question, retriever, generator=generator)
    sent = getattr(generator, 'sent', {})
    context = '\n'.join(m['content'] for m in sent.get('messages', []))
    checks = {}
    for key, source in result['sources'].items():
        rows = retriever.fulltext.meta
        found = rows[(rows.paper_id == source['paper_id']) & (rows.chunk_id == source['chunk_id'])]
        checks[key] = {
            'exact_index_text_match': any(found.text == source['text']),
            'sent_to_model': source['text'] in context,
            'paper_url': source['paper_url'],
        }
        assert checks[key]['exact_index_text_match'] and checks[key]['sent_to_model']
    report['results'].append({'question': question, 'result': result,
        'sent_request': sent, 'citation_checks': checks,
        'api_seconds': getattr(generator, 'api_seconds', None),
        'usage': getattr(generator, 'usage', None)})
    Path('/reports/acceptance.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps({'question': question, 'answer': result['answer'],
        'citations': checks, 'timing': result['retrieval']['timing_seconds']}, ensure_ascii=False), flush=True)
