"""Corpus-derived method resolution and bounded facet retrieval; no evaluation data or LLM calls."""
import re
from time import perf_counter
from functools import cached_property
from urllib.parse import urlparse

TOKEN = re.compile(r"[A-Za-z0-9]+(?:[-.][A-Za-z0-9]+)*")

def normalize(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())

def terms(text):
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
    return [t.lower() for t in TOKEN.findall(text) if t.lower() not in ENGLISH_STOP_WORDS]

def requirements(question, entities):
    """Keep literal question fragments; do not invent answers or expected values."""
    pieces = re.split(r"[;?,，；？]|\band\b|\bversus\b", question, flags=re.I)
    useful = [p.strip(' .:') for p in pieces if len(terms(p)) >= 1]
    queries = list(dict.fromkeys(useful))[:6]
    return queries or [question]

class FocusedRecall:
    def __init__(self, retriever):
        self.r = retriever

    @cached_property
    def catalog(self):
        groups = {}
        for row in self.r.abstract_metadata.to_dict('records'):
            title = row.get('title') or ''
            key = normalize(title)
            if not key:
                continue
            group = groups.setdefault(key, {'title': title, 'ids': [], 'aliases': set()})
            group['ids'].append(row[self.r.paper_key])
            words = re.findall(r'[A-Za-z0-9]+', title)
            # Leading title/name and title initialisms (e.g. four-word method name).
            group['aliases'].add(normalize(title.split(':')[0]))
            if words:
                group['aliases'].add(normalize(words[0]))
            for n in range(2, min(8, len(words)) + 1):
                initials = ''.join(w[0] for w in words[:n]).lower()
                group['aliases'].add(initials)
            abstract = row.get('abstract') or ''
            for match in re.finditer(r'(?:we (?:introduce|propose|present)|paper presents|called)\s+([A-Za-z][A-Za-z0-9-]{1,24})', abstract, re.I):
                word = match[1]
                if sum(c.isupper() for c in word) >= 2:
                    group['aliases'].add(normalize(word))
            for url in re.findall(r'https?://[^\s<>\]]+', abstract):
                if urlparse(url).hostname not in ('github.com', 'www.github.com'):
                    continue
                parts = urlparse(url).path.strip('/').split('/')
                if len(parts) < 2:
                    continue
                slug = parts[-1].strip('.,')
                group['aliases'].add(normalize(slug))
                slugwords = re.findall(r'[A-Za-z]+', slug)
                initials = ''.join(w[0].lower() for w in slugwords)
                if len(initials) >= 3 and len(set(initials)) == 1:
                    group['aliases'].add(initials[0] + str(len(initials)))
        return groups

    def resolve(self, question):
        mentions = [w for w in TOKEN.findall(question) if sum(c.isupper() for c in w) >= 2
                    or (any(c.isupper() for c in w) and any(c.isdigit() for c in w))]
        resolved = []
        for name in dict.fromkeys(mentions):
            matches = [g for g in self.catalog.values() if normalize(name) in g['aliases']]
            if len(matches) == 1:
                resolved.append({'mention': name, 'title': matches[0]['title'], 'paper_ids': matches[0]['ids']})
        return resolved[:4]

    def retrieve(self, question, paper_id=None, *, on_stage=None):
        r = self.r
        start = perf_counter()
        entities = self.resolve(question) if not paper_id else []
        slots = requirements(question, entities)
        vector = r.fulltext.encode_query(question)
        if paper_id:
            if r.dataset == 'data-v2' and not r.fulltext.has(paper_id):
                paper_id = next((p for p,m in r.paper_metadata.items()
                                 if m.get('anthology_id') == paper_id and r.fulltext.has(p)), paper_id)
            scope = [paper_id] if r.fulltext.has(paper_id) else []
            base = r.fulltext.search_vector(vector, scope, 48) if scope else []
        else:
            base, _ = r.traditional_chunks(question, vector, limit=48)
            named = [p for e in entities for p in e['paper_ids']]
            # Keep all resolved title aliases, and up to twelve other recalled papers.
            scope = list(dict.fromkeys(named + list(dict.fromkeys(h[r.paper_key] for h in base))[:12]))
        frame = r.fulltext.meta
        scoped = frame.loc[frame[r.paper_key].isin(scope)].to_dict('records')
        scoped = [h for h in scoped if isinstance(h['text'], str) and h['text'].strip()]
        from rank_bm25 import BM25Okapi
        docs = [terms(h['title'] + ' ' + (h.get('section') or '') + ' ' + h['text']) for h in scoped]
        bm25 = BM25Okapi(docs) if any(docs) else None
        scores, pool, support = {}, {}, {}
        routes = []
        def add(hits, slot, route):
            keys = []
            for rank,h in enumerate(hits,1):
                # Collapse formatting-equivalent content only within the same title.
                key = (normalize(h['title']), ' '.join(h['text'].split()))
                pool.setdefault(key, dict(h, duplicate_sources=[]))
                source = {'paper_id':h[r.paper_key], 'chunk_id':h['chunk_id']}
                if source not in pool[key]['duplicate_sources']:
                    pool[key]['duplicate_sources'].append(source)
                scores[key] = scores.get(key,0) + 1/(60+rank)
                if slot is not None:
                    support.setdefault(key,{})[slot] = max(support.get(key,{}).get(slot,0),1/(60+rank))
                keys.append(key)
            routes.append({'route':route,'slot':slot,'chunk_ids':[h['chunk_id'] for h in hits],
                           'candidates': [{'paper_id': h[r.paper_key], 'chunk_id': h['chunk_id']}
                                          for h in hits]})
            return keys
        add(base, None, 'original_hybrid')
        method_names = " ".join(dict.fromkeys(w for w in TOKEN.findall(question)
                            if sum(c.isupper() for c in w) >= 2 or
                            (any(c.isupper() for c in w) and any(c.isdigit() for c in w))))
        for i,part in enumerate(slots):
            q = (method_names + " " + part).strip()
            v = r.fulltext.encode_query(q)
            dense = r.fulltext.search_vector(v, scope, 12) if scope else []
            add(dense,i,'scoped_dense')
            if not paper_id:
                add(r.fulltext.search_vector(v,k=12),i,'global_subquery_dense')
            if bm25 is not None:
                values = bm25.get_scores(terms(q))
                positions = sorted(range(len(values)), key=lambda j:(-values[j],scoped[j]['chunk_id']))
                add([scoped[j] for j in positions if values[j]>0][:12],i,'scoped_body_bm25')
        ordered = sorted(pool, key=lambda k:(-scores[k],pool[k]['chunk_id']))
        chosen = []
        def take(k):
            if k not in chosen and len(chosen)<48: chosen.append(k)
        # Preserve facet candidates with actual query matches, not unconditional quotas.
        for i in range(len(slots)):
            matching = [k for k in ordered if i in support.get(k,{})]
            for k in sorted(matching,key=lambda k:-support[k][i])[:2]: take(k)
        for entity in entities:
            matching = [k for k in ordered if any(s['paper_id'] in entity['paper_ids'] for s in pool[k]['duplicate_sources'])
                        and set(terms(question)) & set(terms(pool[k]['text']))]
            for k in matching[:3]: take(k)
        for k in ordered: take(k)
        recalled = perf_counter()
        seeds = [pool[k] for k in chosen]
        queries = []
        for k in chosen:
            strongest = max(support.get(k,{}),key=support.get(k,{}).get) if support.get(k) else None
            queries.append(question if strongest is None else slots[strongest] + ' | ' + question)
        details = []
        for j, k in enumerate(chosen):
            h = seeds[j]
            origins = [route['route'] for route in routes if any(
                source in route['candidates'] for source in h['duplicate_sources'])]
            details.append({**r.evidence(h), 'recall_order': j + 1,
                            'fusion_score': scores[k], 'routes': list(dict.fromkeys(origins)),
                            'reranker_query': queries[j], 'duplicate_sources': h['duplicate_sources']})
        if on_stage:
            on_stage('recalled', {'candidate_details': details, 'requirements': slots,
                                 'resolved_entities': entities, 'recall_routes': routes})
        values=[]
        for off in range(0,len(seeds),32):
            values.extend(float(v) for v in r.reranker.predict([
                (queries[j],h['title']+'\n'+(h.get('section') or '')+'\n'+h['text'])
                for j,h in enumerate(seeds[off:off+32],off)], batch_size=32))
        rank=sorted(range(len(seeds)),key=lambda j:(-values[j],seeds[j]['chunk_id']))
        selected=[]
        for slot in range(len(slots)):
            eligible=[j for j in rank if slot in support.get(chosen[j],{}) and values[j]>=0.5]
            if eligible and eligible[0] not in selected:selected.append(eligible[0])
        for entity in entities:
            eligible=[j for j in rank if values[j]>=0.5 and any(s['paper_id'] in entity['paper_ids'] for s in seeds[j]['duplicate_sources'])]
            if eligible and eligible[0] not in selected:selected.append(eligible[0])
        selected += [j for j in rank if j not in selected]
        selected=selected[:24]
        for j, detail in enumerate(details):
            detail.update(reranker_score=values[j], score_rank=rank.index(j) + 1,
                          selection_order=selected.index(j) + 1 if j in selected else None)
        evidence=[]
        for j in selected:
            h=seeds[j];e=r.evidence(h)
            matches=[x['mention'] for x in entities if any(s['paper_id'] in x['paper_ids'] for s in h['duplicate_sources'])]
            label='matched method paper: '+','.join(matches) if matches else 'method attribution unverified'
            e['section'] += ' | '+label
            e['duplicate_sources']=h['duplicate_sources']
            evidence.append(e)
        return evidence, {'mode':'traditional-48-focused','requirements':slots,'resolved_entities':entities,
            'k1':48,'k2':None,'seed_chunk_ids':[h['chunk_id'] for h in seeds],
            'seed_candidates':seeds,'recall_routes':routes,'scoped_papers':scope,
            'candidate_details':details,
            'reranked_chunk_count':len(seeds),'reranker_scores':values,
            'final_chunk_ids':[seeds[j]['chunk_id'] for j in selected],
            'timing_seconds':{'recall':recalled-start,'rerank':perf_counter()-recalled},
            'semantic_support_verified':False,'planner':'literal rule-based fragments, max 6'}
