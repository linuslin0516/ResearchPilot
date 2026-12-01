"""Convert downloaded arXiv LaTeX sources into QASPER-style JSON so the same chunker applies.

Per paper -> {"title", "abstract", "full_text": [{"section_name", "paragraphs"}], "figures_and_tables": [{"caption"}]}
Rules (from the proposal): resolve \\input/\\include, strip comments and bibliography, keep figure/table captions,
replace display equations with [EQUATION], split sections as "Section ::: Subsection" (QASPER convention).

Archives are only extracted (tarfile 'data' filter, no execution) into data/raw/arxiv_extracted/<id>/.
Output: data/processed/arxiv_fulltext.jsonl  +  data/processed/arxiv_conversion_report.csv
"""
import csv, gzip, json, re, shutil, tarfile
from pathlib import Path

from pylatexenc.latex2text import LatexNodes2Text

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/raw/arxiv_src"
EXT = ROOT / "data/raw/arxiv_extracted"
OUT = ROOT / "data/processed/arxiv_fulltext.jsonl"
REPORT = ROOT / "data/processed/arxiv_conversion_report.csv"
L2T = LatexNodes2Text(math_mode="text", strict_latex_spaces=False)

COMMENT = re.compile(r"(?<!\\)%.*")
INPUT = re.compile(r"\\(?:input|include)\s*\{([^}]+)\}")
DISPLAY_MATH = re.compile(r"\\begin\{(equation|align|gather|multline|eqnarray|displaymath)\*?\}.*?\\end\{\1\*?\}|\$\$.*?\$\$|\\\[.*?\\\]", re.S)
FLOAT = re.compile(r"\\begin\{(figure|table|wrapfigure|wraptable)\*?\}(.*?)\\end\{\1\*?\}", re.S)
DROP_ENV = re.compile(r"\\begin\{(thebibliography|tikzpicture|algorithm|algorithmic|lstlisting|verbatim)\*?\}.*?\\end\{\1\*?\}", re.S)
SECTION = re.compile(r"\\(section|subsection|subsubsection)\*?\s*(?:\[[^\]]*\])?\s*\{")


def balanced(s, i):
    """s[i] == '{' -> return (content, index after closing brace)."""
    depth, j = 0, i
    while j < len(s):
        if s[j] == "{" and s[j - 1] != "\\": depth += 1
        elif s[j] == "}" and s[j - 1] != "\\":
            depth -= 1
            if depth == 0: return s[i + 1:j], j + 1
        j += 1
    return s[i + 1:], len(s)


def macro_arg(s, name):
    m = re.search(r"\\" + name + r"\*?\s*(?:\[[^\]]*\])?\s*\{", s)
    return balanced(s, m.end() - 1)[0] if m else ""


def extract(path: Path, dest: Path):
    if dest.exists(): shutil.rmtree(dest)
    dest.mkdir(parents=True)
    if path.name.endswith(".tar.gz"):
        with tarfile.open(path) as t: t.extractall(dest, filter="data")
    elif path.name.endswith(".tex.gz"):
        (dest / "main.tex").write_bytes(gzip.decompress(path.read_bytes()))
    else:
        return False
    return True


def find_main(d: Path):
    cands = []
    for p in d.rglob("*.tex"):
        t = p.read_text(encoding="utf-8", errors="ignore")
        if "\\documentclass" in t and "\\begin{document}" in t:
            cands.append((len(t), p))
    return max(cands)[1] if cands else None


def resolve_inputs(text, base: Path, depth=0):
    if depth > 5: return text
    def rep(m):
        name = m.group(1).strip()
        for cand in (base / name, base / (name + ".tex")):
            if cand.is_file():
                return resolve_inputs(COMMENT.sub("", cand.read_text(encoding="utf-8", errors="ignore")), base, depth + 1)
        return ""
    return INPUT.sub(rep, text)


def to_text(s):
    try:
        t = L2T.latex_to_text(s)
    except Exception:
        t = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?", " ", s).replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", t).strip()


NEWCMD = re.compile(r"\\(?:re)?newcommand\*?\s*\{?\\([a-zA-Z]+)\}?\s*\{|\\def\s*\\([a-zA-Z]+)\s*\{")


def expand_simple_macros(preamble, body):
    """Expand zero-argument \\newcommand / \\def macros (model names like \\ours, \\bilstm)."""
    defs = {}
    for m in NEWCMD.finditer(preamble):
        name = m.group(1) or m.group(2)
        val, _ = balanced(preamble, m.end() - 1)
        if "#" not in val and len(val) < 200:
            defs[name] = to_text(val)
    if not defs:
        return body
    pat = re.compile(r"\\(" + "|".join(sorted(map(re.escape, defs), key=len, reverse=True)) + r")(?![a-zA-Z])(\{\})?")
    return pat.sub(lambda m: defs[m.group(1)].replace("\\", " ") + " ", body)


def convert(main: Path):
    raw = COMMENT.sub("", main.read_text(encoding="utf-8", errors="ignore"))
    raw = resolve_inputs(raw, main.parent)
    title = to_text(macro_arg(raw, "title"))
    preamble, _, rest = raw.partition("\\begin{document}")
    body = rest.split("\\end{document}", 1)[0]
    body = expand_simple_macros(preamble, body)
    body = re.split(r"\\bibliography\{|\\printbibliography|\\begin\{thebibliography\}", body)[0]
    abstract = ""
    m = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", body, re.S)
    if m:
        abstract, body = to_text(m.group(1)), body[m.end():]
    captions = []
    def float_rep(m):
        c = macro_arg(m.group(2), "caption")
        if c:
            label = "Table" if "table" in m.group(1) else "Figure"
            captions.append({"caption": f"{label} {len(captions) + 1}: {to_text(c)}"})
        return "\n\n"
    body = FLOAT.sub(float_rep, body)
    body = DROP_ENV.sub("\n\n", body)
    body = DISPLAY_MATH.sub(" [EQUATION] ", body)
    body = re.sub(r"\\maketitle|\\appendix", "\n\n", body)

    sections, names, pos = [], {"section": "", "subsection": ""}, 0
    cur_name, chunks = "Introduction", []
    for m in SECTION.finditer(body):
        chunks.append((cur_name, body[pos:m.start()]))
        name, end = balanced(body, m.end() - 1)
        name = to_text(name)
        if m.group(1) == "section":
            names = {"section": name, "subsection": ""}; cur_name = name
        elif m.group(1) == "subsection":
            names["subsection"] = name; cur_name = f"{names['section']} ::: {name}"
        else:
            cur_name = " ::: ".join(x for x in (names["section"], names["subsection"], name) if x)
        pos = end
    chunks.append((cur_name, body[pos:]))
    for name, txt in chunks:
        paras = [to_text(p) for p in re.split(r"\n\s*\n", txt)]
        paras = [p for p in paras if len(p.split()) >= 5]
        if paras:
            sections.append({"section_name": name, "paragraphs": paras})
    return {"title": title, "abstract": abstract, "full_text": sections, "figures_and_tables": captions}


def main():
    m = {r["arxiv_id"].replace("/", "_"): r["anthology_id"]
         for r in csv.DictReader((ROOT / "data/processed/arxiv_pilot_map.csv").open(encoding="utf-8")) if r["arxiv_id"]}
    report = []
    with OUT.open("w", encoding="utf-8") as out:
        for p in sorted(SRC.iterdir()):
            stem = p.name.split(".", 1)[0] if not re.match(r"^\d{4}\.\d{4,5}", p.name) else re.match(r"^\d{4}\.\d{4,5}(v\d+)?", p.name).group(0)
            row = {"arxiv_id": stem, "anthology_id": m.get(stem, ""), "status": "", "n_sections": 0, "n_paragraphs": 0, "n_words": 0}
            try:
                if not extract(p, EXT / stem):
                    row["status"] = "no_latex(" + p.suffix + ")"
                else:
                    main_tex = find_main(EXT / stem)
                    if main_tex is None:
                        row["status"] = "no_main_tex"
                    else:
                        doc = convert(main_tex)
                        nw = sum(len(x.split()) for s in doc["full_text"] for x in s["paragraphs"])
                        row.update(n_sections=len(doc["full_text"]), n_paragraphs=sum(len(s["paragraphs"]) for s in doc["full_text"]), n_words=nw)
                        row["status"] = "ok" if nw >= 1000 and len(doc["full_text"]) >= 3 else "too_short"
                        if row["status"] == "ok":
                            out.write(json.dumps({"arxiv_id": stem, "anthology_id": row["anthology_id"], **doc}, ensure_ascii=False) + "\n")
            except Exception as e:
                row["status"] = f"error:{type(e).__name__}"
            report.append(row)
    with REPORT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(report[0])); w.writeheader(); w.writerows(report)
    from collections import Counter
    print(Counter(r["status"].split("(")[0] for r in report))


if __name__ == "__main__":
    main()
