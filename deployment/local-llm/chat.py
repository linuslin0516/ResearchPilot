"""English-first terminal client for the currently loaded model (standard library only)."""
import argparse
import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API_BASE = os.environ.get('LLM_BASE_URL', 'http://127.0.0.1:8000/v1').rstrip('/')
BASE = API_BASE[:-3] if API_BASE.endswith('/v1') else API_BASE

def request(path, payload=None):
    body = None if payload is None else json.dumps(payload).encode('utf-8')
    headers = {'Content-Type': 'application/json'}
    if os.environ.get('LLM_API_KEY'):
        headers['Authorization'] = 'Bearer ' + os.environ['LLM_API_KEY']
    req = urllib.request.Request(BASE + path, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=240) as response:
        return json.load(response)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prompt', nargs='?', default='Answer in English, using only the evidence. Cite the evidence ID in square brackets. Evidence: [E1] The study evaluated its system on QASPER. Question: Which dataset did the study use?')
    parser.add_argument('--max-tokens', type=int)
    parser.add_argument('--check', action='store_true', help='Require a completed final answer and check thinking policy')
    args = parser.parse_args()
    profiles = json.loads((ROOT / 'models.json').read_text(encoding='utf-8'))
    model = request('/v1/models')['data'][0]['id']
    key, profile = next((k, p) for k, p in profiles.items() if p['alias'] == model)
    budget = args.max_tokens if args.max_tokens is not None else profile['max_tokens']
    if budget <= 0:
        parser.error('--max-tokens must be positive')
    messages = [{'role': 'user', 'content': args.prompt}]
    rendered = request('/apply-template', {'messages': messages})['prompt']
    prompt_tokens = len(request('/tokenize', {'content': rendered, 'add_special': False})['tokens'])
    if prompt_tokens + budget + 128 > 8192:
        parser.error(f'Input ({prompt_tokens}) + output ({budget}) + 128 exceeds the 8192 context. Reduce the input or output budget.')
    payload = dict(model=model, messages=messages, max_tokens=budget,
                   temperature=profile['temperature'], top_p=profile['top_p'],
                   top_k=20 if key == 'qwen' else 0, min_p=0, seed=42, stream=False)
    start = time.perf_counter()
    result = request('/v1/chat/completions', payload)
    elapsed = time.perf_counter() - start
    choice = result['choices'][0]
    message = choice['message']
    content = message.get('content') or ''
    reasoning = message.get('reasoning_content') or ''
    # Count each channel separately; usage.completion_tokens may include both.
    final_tokens = len(request('/tokenize', {'content': content, 'add_special': False})['tokens'])
    reasoning_tokens = len(request('/tokenize', {'content': reasoning, 'add_special': False})['tokens']) if reasoning else 0
    report = dict(model_key=key, elapsed_seconds=elapsed, prompt_tokens_estimate=prompt_tokens,
                  final_tokens_retokenized=final_tokens, reasoning_tokens_retokenized=reasoning_tokens,
                  profile=profile, request=payload, response=result)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    log = ROOT / 'logs' / f'chat-{key}-{stamp}.json'
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'Model: {model}\nElapsed: {elapsed:.3f}s; finish: {choice["finish_reason"]}')
    print(f'Final tokens: {final_tokens}; reasoning tokens: {reasoning_tokens} (retokenized)')
    print(content or '[No final answer: inspect the log and output budget.]')
    print(f'Log: {log}')
    if args.check:
        assert content.strip(), 'No final answer'
        assert choice['finish_reason'] == 'stop', 'Generation did not finish normally'
        if key != 'deepseek':
            assert not reasoning and '<think>' not in content, 'Unexpected reasoning output'

if __name__ == '__main__':
    main()
