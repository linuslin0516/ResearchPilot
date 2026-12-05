"""Repair only arXiv:1606.09375 in copied indexes; never modify input artifacts.

Example: python scripts/repair_embedding_title.py --source-root ../ResearchPilot
Requires the original data-v2 assets and the original papers_fulltext_384 build.
"""
import argparse
import gc
import gzip
import hashlib
import json
import shutil
import time
from pathlib import Path

import faiss
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import torch
from sentence_transformers import SentenceTransformer

PID = '1606.09375'
TITLE = 'Convolutional Neural Networks on Graphs with Fast Localized Spectral Filtering'
SOURCE_URL = 'https://arxiv.org/abs/1606.09375'
VERSION = 'data-v2-titlefix-1606-09375-v1'

def digest(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

def code_hash(codes, excluded):
    h = hashlib.sha256()
    start = 0
    for row in sorted(excluded):
        h.update(memoryview(codes[start:row]))
        start = row + 1
    h.update(memoryview(codes[start:]))
    return h.hexdigest()

def repair_index(src, dst, model, expected, abstract, original_title):
    dst.mkdir()
    t0 = time.perf_counter()
    original_hashes = {n: digest(src/n) for n in ('index.faiss', 'meta.parquet', 'config.json')}
    pf = pq.ParquetFile(src/'meta.parquet')
    rows, before, after, ids = [], [], [], []
    offset = 0
    with pq.ParquetWriter(dst/'meta.parquet', pf.schema_arrow) as writer:
        for batch in pf.iter_batches(batch_size=4096):
            table = pa.Table.from_batches([batch])
            pids = table['paper_id'].to_pylist()
            indices = [i for i,pid in enumerate(pids) if pid == PID]
            if indices:
                titles = table['title'].to_pylist()
                headers = table['header'].to_pylist() if not abstract else None
                for i in indices:
                    record = table.slice(i,1).to_pylist()[0]
                    assert titles[i] == original_title
                    rows.append(offset+i)
                    ids.append(record.get('chunk_id', PID))
                    if abstract:
                        before.append(titles[i]+'. '+record['abstract'])
                        after.append(TITLE+'. '+record['abstract'])
                    else:
                        assert headers[i].startswith(original_title+' | ')
                        before.append(headers[i]+record['text'])
                        headers[i] = TITLE + headers[i][len(original_title):]
                        after.append(headers[i]+record['text'])
                    titles[i] = TITLE
                for name, values in [('title',titles)] + ([] if abstract else [('header',headers)]):
                    field = table.schema.field(name)
                    table = table.set_column(table.schema.get_field_index(name),field,pa.array(values,type=field.type))
            writer.write_table(table)
            offset += len(batch)
    assert len(rows) == expected and offset == pf.metadata.num_rows
    before_lengths = [len(x) for x in model.tokenizer(before, truncation=False)['input_ids']]
    after_lengths = [len(x) for x in model.tokenizer(after, truncation=False)['input_ids']]
    te = time.perf_counter()
    vectors = model.encode(after, batch_size=32, normalize_embeddings=True,
                           convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
    torch.cuda.synchronize()
    encode_seconds = time.perf_counter()-te
    assert np.isfinite(vectors).all()
    np.savez_compressed(dst/'replacement_vectors.npz',rows=np.asarray(rows,dtype=np.int64),vectors=vectors)
    index = faiss.read_index(str(src/'index.faiss'))
    assert index.ntotal == offset and index.d == 768
    codes = faiss.rev_swig_ptr(index.codes.data(), index.codes.size()).reshape(index.ntotal,index.code_size)
    unchanged_before = code_hash(codes, rows)
    old_codes = codes[rows].copy()
    encoded = index.sa_encode(vectors)
    codes[rows] = encoded
    assert code_hash(codes, rows) == unchanged_before
    assert np.all(np.any(old_codes != codes[rows],axis=1))
    faiss.write_index(index,str(dst/'index.faiss'))
    del codes, index
    gc.collect()
    index = faiss.read_index(str(dst/'index.faiss'))
    codes = faiss.rev_swig_ptr(index.codes.data(),index.codes.size()).reshape(index.ntotal,index.code_size)
    assert code_hash(codes,rows) == unchanged_before
    assert np.array_equal(codes[rows],encoded)
    # Independent metadata check: every value except the target title/header is identical.
    columns = pf.schema_arrow.names
    checked = 0
    for old,new in zip(pf.iter_batches(batch_size=4096),pq.ParquetFile(dst/'meta.parquet').iter_batches(batch_size=4096)):
        assert len(old)==len(new)
        for name in columns:
            a=old.column(old.schema.get_field_index(name))
            b=new.column(new.schema.get_field_index(name))
            if a.equals(b): continue
            assert name in ('title','header')
            oldvals,newvals = a.to_pylist(),b.to_pylist()
            for i,(x,y) in enumerate(zip(oldvals,newvals)):
                if x!=y: assert checked+i in rows
        checked += len(old)
    assert checked == offset
    cfg = json.loads((src/'config.json').read_text())
    for key in ('corpus_path','preparation_path'):
        cfg.pop(key,None)
    cfg.update(dataset_version=VERSION, repair_paper_id=PID, repair='title and embedding header only',
               corpus_path='../papers_titlefix_1606_09375.jsonl.gz')
    cfg['pairs_with'] = ('papers_fulltext_192_titlefix_v1 and papers_fulltext_384_titlefix_v1 (join on paper_id)' if abstract
                         else '../papers_abstracts_titlefix_v1 (join on paper_id)')
    if (src/'paper_sources.parquet').exists():
        shutil.copy2(src/'paper_sources.parquet',dst/'paper_sources.parquet')
    save(dst/'config.json',cfg)
    query = 'How do fast localized spectral filters implement convolutional neural networks on graphs?'
    q = model.encode([cfg['query_prefix']+query],normalize_embeddings=True,convert_to_numpy=True).astype(np.float32)
    scores,positions = index.search(q,10)
    assert np.isfinite(scores).all() and (positions>=0).all()
    pids=pq.read_table(dst/'meta.parquet',columns=['paper_id'])['paper_id'].to_pylist()
    hits=[{'row':int(i),'paper_id':pids[i],'score':float(s)} for i,s in zip(positions[0],scores[0])]
    target_hit = any(h['paper_id']==PID for h in hits)
    assert target_hit, 'Corrected paper missing from targeted query top 10'
    assert all(digest(src/n)==h for n,h in original_hashes.items())
    result={'index':dst.name,'vectors_total':offset,'vectors_recomputed':len(rows),'rows':rows,'chunk_ids':ids,
            'source_files_sha256':original_hashes,'unaffected_vector_codes_sha256':unchanged_before,
            'unaffected_vector_codes_byte_identical':True,'metadata_unchanged_except_target_title_header':True,
            'original_files_unchanged':True,'captions_and_body_text_unchanged':True,
            'input_tokens_before':before_lengths,'input_tokens_after':after_lengths,
            'over_512_before':sum(n>512 for n in before_lengths),'over_512_after':sum(n>512 for n in after_lengths),
            'encoding_seconds':encode_seconds,'total_seconds':time.perf_counter()-t0,
            'query_smoke':{'query':query,'target_in_top10':target_hit,'hits':hits},
            'index_type':type(index).__name__,'code_size':index.code_size}
    save(dst/'repair_report.json',result)
    print(f'{dst.name}: recomputed {len(rows)}/{offset}; unaffected codes identical; query passed',flush=True)
    return result

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source-root',type=Path,required=True)
    ap.add_argument('--output',type=Path)
    args=ap.parse_args()
    root=args.source_root.resolve()
    out=args.output or root/'data/raw'/VERSION
    assert not out.exists(), 'Use a new output directory; refusing to overwrite'
    out.mkdir(parents=True)
    base=root/'data/raw/section384/baseline'
    source=root/'data/raw/section384/papers.jsonl.gz'
    t0=time.perf_counter()
    source_hash=digest(source)
    changed=0
    raw_count=0
    original=None
    raw_before,raw_after=hashlib.sha256(),hashlib.sha256()
    with gzip.open(source,'rb') as stream,gzip.open(out/'papers_titlefix_1606_09375.jsonl.gz','wb') as dest:
        for line in stream:
            p=json.loads(line)
            raw_count+=1
            if p['paper_id']==PID:
                original=p.copy()
                p['title']=TITLE
                assert {k:v for k,v in p.items() if k!='title'}=={k:v for k,v in original.items() if k!='title'}
                line=(json.dumps(p,ensure_ascii=False)+'\n').encode('utf-8')
                changed+=1
            else:
                raw_before.update(line); raw_after.update(line)
            dest.write(line)
    assert changed==1 and raw_count==10679 and original
    assert raw_before.hexdigest()==raw_after.hexdigest()
    save(out/'title_correction.json',{'paper_id':PID,'corrected_title':TITLE,'source_url':SOURCE_URL,
        'source_html':'https://arxiv.org/html/1606.09375v3','original_title_chars':len(original['title']),
        'original_title_sha256':hashlib.sha256(original['title'].encode()).hexdigest(),
        'scope':'Only title and embedding headers; abstract/body/caption content and chunk spans unchanged.'})
    torch.set_num_threads(4); faiss.omp_set_num_threads(4)
    assert torch.cuda.is_available()
    model=SentenceTransformer('BAAI/bge-base-en-v1.5',device='cuda',model_kwargs={'torch_dtype':torch.float16})
    model.max_seq_length=512
    results=[]
    for src,name,count,abstract in [
        (base/'papers_abstracts','papers_abstracts_titlefix_v1',1,True),
        (base/'papers_fulltext','papers_fulltext_192_titlefix_v1',58,False),
        (root/'data/vectordb/papers_fulltext_384','papers_fulltext_384_titlefix_v1',35,False)]:
        results.append(repair_index(src,out/name,model,count,abstract,original['title']))
    assert digest(source)==source_hash
    save(out/'repair_report.json',{'version':VERSION,'paper_id':PID,'corrected_title':TITLE,
        'source_url':SOURCE_URL,'papers':raw_count,'vectors_recomputed_total':sum(r['vectors_recomputed'] for r in results),
        'raw_corpus_original_sha256':source_hash,'raw_corpus_non_target_lines_unchanged':True,
        'raw_corpus_original_unchanged':True,'gpu':torch.cuda.get_device_name(0),'dtype':str(next(model.parameters()).dtype),
        'model':'BAAI/bge-base-en-v1.5','max_seq_length':512,'total_seconds':time.perf_counter()-t0,'indexes':results})
    print('COMPLETE',flush=True)

if __name__=='__main__': main()
