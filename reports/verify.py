"""Check completeness, evidence hashes, labels and report links in packaged results."""
import argparse
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import unquote
from gate.common import load,file_digest
from experiments.metrics import calculate
ROOT=Path(__file__).resolve().parents[1]
class Links(HTMLParser):
    def __init__(self):super().__init__();self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":self.links.extend(v for k,v in attrs if k=="href")
def verify(inp):
    samples=load(ROOT/"samples/samples.json");frozen=load(ROOT/"samples/freeze.json")
    for name in ("policy","samples"):assert file_digest(ROOT/"samples"/(name+".json"))==frozen[name+"_sha256"]
    assert file_digest(ROOT/"samples/target.bundle")==frozen["bundle_sha256"]
    for name,sha in frozen["implementation_sha256"].items():assert file_digest(ROOT/name)==sha,name
    rows=load(inp/"records.json");labels=load(inp/"labels.json");assert labels==samples
    assert len(rows)==24 and len({(r["case_id"],r["workflow"]) for r in rows})==24
    for r in rows:
        run=inp/r["run_dir"];ctx=load(run/"context.json","context");review=load(run/"review.json","review")
        assert all(ctx[k]==review[k] for k in ("schema_version","run_id","base_sha","head_sha"))
        assert ctx["head_sha"]==r["head_sha"]
        if r["workflow"]=="evidencegate":
            decision=load(run/"decision.json","decision");assert decision["status"]==r["status"]
            assert all(file_digest(run/ref)==sha for ref,sha in decision["artifacts"].items())
            assert all(ref in decision["artifacts"] for c in decision["checks"] for ref in c["evidence"])
        else:assert load(run/"baseline_decision.json")["status"]==r["status"]
    assert calculate(rows,labels)==load(inp/"metrics.json")
    parser=Links();parser.feed((inp/"report.html").read_text(encoding="utf-8"))
    assert parser.links and all((inp/unquote(link)).is_file() for link in parser.links)
    print(f"Verified {len(rows)} paired judgments, frozen source and policy, decision artifact hashes, and {len(parser.links)} report links.")
def main():
    p=argparse.ArgumentParser();p.add_argument("--input",required=True,type=Path);a=p.parse_args();verify(a.input.resolve())
if __name__=="__main__":main()

