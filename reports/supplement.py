"""Independent feedback-loop trial, never overwrites formal results."""
import argparse,subprocess,shutil,os,stat
from pathlib import Path
from experiments.run import execute
from gate.common import load,save
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    policy=load(ROOT/"samples/policy.json")
    policy["version"]="c-checkout-1.1-supplement"
    policy["risk_paths"]=[v for v in policy["risk_paths"] if v!="migrations/*"]+["migrations/*.py","migrations/*.sql"]
    save(out/"policy.json",policy)
    work=out/"worktree";subprocess.run(["git","clone",str(ROOT/"samples/target.bundle"),str(work)],check=True,capture_output=True)
    (out/"runs").mkdir()
    cases=load(ROOT/"samples/samples.json")
    row=execute(work,next(c for c in cases if c["id"]=="D08"),"evidencegate",out/"runs",out/"policy.json","offline")
    save(out/"records.json",[row])
    shutil.rmtree(work,onexc=lambda fn,path,err:(os.chmod(path,stat.S_IWRITE),fn(path)))
    print(row["status"])
if __name__=="__main__":main()

