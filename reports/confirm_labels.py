"""Confirm old/missing-evidence case labels by rerunning head tests, separately."""
import argparse,os,sys,subprocess,shutil,stat
from pathlib import Path
from experiments.samples import git
from gate.common import load,save
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    work=out/"worktree";subprocess.run(["git","clone",str(ROOT/"samples/target.bundle"),str(work)],check=True,capture_output=True)
    rows=[]
    for c in load(ROOT/"samples/samples.json"):
        if c["id"] not in ("D01","D02"):continue
        git(work,"checkout","--detach",c["head_sha"])
        pr=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-v"],cwd=work,env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1"),capture_output=True)
        (out/(c["id"]+".log")).write_bytes(pr.stdout+pr.stderr)
        rows.append(dict(case_id=c["id"],head_sha=c["head_sha"],exit_code=pr.returncode,log=c["id"]+".log"))
        assert pr.returncode==1
    save(out/"verification.json",rows)
    shutil.rmtree(work,onexc=lambda fn,path,err:(os.chmod(path,stat.S_IWRITE),fn(path)))
if __name__=="__main__":main()

