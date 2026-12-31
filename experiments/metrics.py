"""MANUAL_REVIEW counts as interception, not automated pass."""
import statistics, argparse
from pathlib import Path
from gate.common import load,save
def calculate(rows,labels):
    index={x["id"]:x for x in labels};result={}
    seen=set()
    for r in rows:
        key=(r["case_id"],r["workflow"])
        if key in seen or r["case_id"] not in index or r["head_sha"]!=index[r["case_id"]]["head_sha"]:raise ValueError("duplicate, unknown or mismatched commit")
        if r["status"] not in ("PASS","BLOCK","MANUAL_REVIEW"):raise ValueError("invalid status")
        seen.add(key)
    for split in ("all","dev","holdout"):
        result[split]={}
        for workflow in ("baseline","evidencegate"):
            group=[r for r in rows if r["workflow"]==workflow and (split=="all" or index[r["case_id"]]["split"]==split)]
            if not group:continue
            tp=tn=fp=fn=0
            for r in group:
                bad=index[r["case_id"]]["expected"]=="BLOCK";intercept=r["status"]!="PASS"
                if bad and intercept:tp+=1
                elif bad:fn+=1
                elif intercept:fp+=1
                else:tn+=1
            m=sum(r["status"]=="MANUAL_REVIEW" for r in group)
            result[split][workflow]=dict(n=len(group),TP=tp,TN=tn,FP=fp,FN=fn,false_release_rate=fn/(tp+fn) if tp+fn else None,
                false_block_rate=fp/(fp+tn) if fp+tn else None,manual_count=m,manual_rate=m/len(group),median_seconds=statistics.median(r["duration_seconds"] for r in group),
                pass_count=sum(r["status"]=="PASS" for r in group),block_count=sum(r["status"]=="BLOCK" for r in group))
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument("--input",required=True,type=Path);a=p.parse_args()
    save(a.input/"metrics.json",calculate(load(a.input/"records.json"),load(a.input/"labels.json")))
if __name__=="__main__":main()

