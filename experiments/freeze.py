"""Create sample bundle, policy and immutable manifest before first experiment."""
from pathlib import Path
import argparse,shutil,os,stat
from .samples import make
from gate.common import save,load,file_digest,now
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,default=ROOT/"samples");a=p.parse_args()
    out=a.output.resolve();make(out)
    policy=load(ROOT/"policies/default.json")
    policy["version"]="c-checkout-1.0"
    policy["tests"][0]["min_passed"]=4
    policy["tests"][0]["required_case_ids"]=["test_checkout.CheckoutTests::test_"+n for n in ("boundary","below","negative","total")]
    save(out/"policy.json",policy)
    paths=[p for d in ("gate","review","schemas","experiments") for p in (ROOT/d).rglob("*") if p.is_file() and p.suffix in (".py",".json",".md") and "__pycache__" not in p.parts]
    save(out/"freeze.json",dict(frozen_at=now(),policy_sha256=file_digest(out/"policy.json"),samples_sha256=file_digest(out/"samples.json"),bundle_sha256=file_digest(out/"target.bundle"),implementation_sha256={p.relative_to(ROOT).as_posix():file_digest(p) for p in paths}))
    shutil.rmtree(out/"seed",onexc=lambda fn,path,err: (os.chmod(path,stat.S_IWRITE),fn(path)))
if __name__=="__main__":main()

