"""Small streaming check, not a formal performance benchmark."""
import json
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
BASE = 'http://127.0.0.1:8000'

def post(path, data):
    req = urllib.request.Request(BASE + path, data=json.dumps(data).encode(),
                                 headers={'Content-Type': 'application/json'})
    return urllib.request.urlopen(req, timeout=180)

samples = []
stop = threading.Event()
def monitor():
    while not stop.is_set():
        output = subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used,utilization.gpu',
                                          '--format=csv,noheader,nounits'], text=True)
        memory, util = map(int, output.strip().split(','))
        samples.append({'time': time.time(), 'memory_mib': memory, 'gpu_util_percent': util})
        stop.wait(0.5)

worker = threading.Thread(target=monitor, daemon=True)
worker.start()
reports = []
try:
    for name, content in [('short', '请用中文解释 RAG 的检索、证据和生成三个步骤，约 300 字。'),
                          ('long', ('实验记录：模型根据检索到的论文证据回答问题，证据不足时应明确说明。\n' * 200)
                           + '请用中文概括以上记录，并说明引用证据有什么作用，约 300 字。')]:
        messages = [{'role': 'user', 'content': content}]
        with post('/apply-template', {'messages': messages}) as r:
            rendered = json.load(r)['prompt']
        with post('/tokenize', {'content': rendered, 'add_special': False}) as r:
            input_tokens = len(json.load(r)['tokens'])
        assert input_tokens + 1024 + 256 <= 8192, input_tokens
        payload = dict(model='researchpilot-qwen3-8b', messages=messages, stream=True,
                       stream_options={'include_usage': True}, max_tokens=1024,
                       temperature=0.7, top_p=0.8, top_k=20, min_p=0, seed=42)
        start = time.perf_counter()
        ttft = None
        text = ''
        reasoning = ''
        usage = None
        finish = None
        with post('/v1/chat/completions', payload) as response:
            for line in response:
                if not line.startswith(b'data: '):
                    continue
                value = line[6:].strip()
                if value == b'[DONE]':
                    break
                event = json.loads(value)
                usage = event.get('usage') or usage
                for choice in event.get('choices', []):
                    delta = choice.get('delta', {})
                    token = delta.get('content') or ''
                    reasoning += delta.get('reasoning_content') or ''
                    if token and ttft is None:
                        ttft = time.perf_counter() - start
                    text += token
                    finish = choice.get('finish_reason') or finish
        assert text and not reasoning and '<think>' not in text
        report = dict(case=name, template_tokens=input_tokens, ttft_seconds=ttft,
                      elapsed_seconds=time.perf_counter()-start, usage=usage,
                      finish_reason=finish, content=text)
        reports.append(report)
        print(json.dumps(report, ensure_ascii=False), flush=True)
finally:
    stop.set()
    worker.join(timeout=3)
    report = {'requests': reports, 'gpu_samples': samples,
              'peak_observed_memory_mib': max((s['memory_mib'] for s in samples), default=None)}
    Path(__file__).with_name('logs').joinpath('benchmark.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
