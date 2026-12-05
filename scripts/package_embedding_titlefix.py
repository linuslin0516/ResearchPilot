"""Package explicitly separated original and repaired release assets."""
import argparse
import gzip
import hashlib
import itertools
import json
import shutil
import tarfile
from pathlib import Path

def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def save(path,obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')

def archive(src,dest,folder,names):
    assert not dest.exists(),dest
    with tarfile.open(dest,'w:gz',compresslevel=3) as tar:
        for name in names: tar.add(src/name,arcname=folder+'/'+name)
    with tarfile.open(dest,'r:gz') as tar:
        for name in names:
            with tar.extractfile(folder+'/'+name) as f:
                assert hashlib.file_digest(f,'sha256').hexdigest()==sha(src/name)
    print('Packaged and verified',dest.name,dest.stat().st_size,flush=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source-root',type=Path,required=True)
    args=ap.parse_args(); root=args.source_root.resolve()
    fix=root/'data/raw/data-v2-titlefix-1606-09375-v1'
    assert (fix/'repair_report.json').exists()
    # Read both persisted corpora independently; no non-target line may change.
    changed=0; count=0
    with gzip.open(root/'data/raw/section384/papers.jsonl.gz','rb') as a,gzip.open(fix/'papers_titlefix_1606_09375.jsonl.gz','rb') as b:
        for x,y in itertools.zip_longest(a,b):
            assert x is not None and y is not None
            count+=1
            if x==y: continue
            old,new=json.loads(x),json.loads(y)
            assert old['paper_id']==new['paper_id']=='1606.09375'
            assert [k for k in old if old[k]!=new[k]]==['title']
            changed+=1
    assert count==10679 and changed==1
    save(fix/'corpus_verification.json',{'papers':count,'changed_papers':changed,'changed_fields':['title'],
         'all_other_decompressed_lines_byte_identical':True})
    out=root/'data/raw/titlefix_release_assets'
    out.mkdir(exist_ok=False)
    orig=out/'original'; repaired=out/'repaired'
    orig.mkdir(); repaired.mkdir()
    src=root/'data/vectordb/papers_fulltext_384'
    original_names=['index.faiss','meta.parquet','config.json','paper_sources.parquet','report.json',
                    'preflight.json','preparation.json','verification.json','input_limit_notes.json']
    archive(src,orig/'papers_fulltext_384_original_v1.tar.gz','papers_fulltext_384_original',original_names)
    for name in ('papers_abstracts_titlefix_v1','papers_fulltext_192_titlefix_v1','papers_fulltext_384_titlefix_v1'):
        d=fix/name
        names=['index.faiss','meta.parquet','config.json','replacement_vectors.npz','repair_report.json']
        if (d/'paper_sources.parquet').exists(): names.append('paper_sources.parquet')
        archive(d,repaired/(name+'.tar.gz'),name,names)
    for name in ('papers_titlefix_1606_09375.jsonl.gz','repair_report.json','title_correction.json','corpus_verification.json'):
        shutil.copy2(fix/name,repaired/name)
    for directory,version in [(orig,'data-v2-section384-original-v1'),(repaired,'data-v2-titlefix-1606-09375-v1')]:
        assets=[{'name':p.name,'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(directory.iterdir())]
        save(directory/'manifest.json',{'version':version,'assets':assets,
             'original_192_abstracts_and_corpus_release':'https://github.com/linuslin0516/ResearchPilot/releases/tag/data-v2'})
        checks=assets+[{'name':'manifest.json','sha256':sha(directory/'manifest.json')}]
        (directory/'SHA256SUMS.txt').write_text(''.join(f"{r['sha256']}  {r['name']}\n" for r in checks),encoding='utf-8')
    print('PACKAGING COMPLETE',flush=True)

if __name__=='__main__': main()
