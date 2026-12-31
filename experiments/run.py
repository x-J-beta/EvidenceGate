"""Paired experiment with real Git commits and B processes; offline or live A review."""
import argparse, json, os, sys, time, subprocess, shutil, hashlib, platform, importlib.metadata, stat
from pathlib import Path
from .samples import git, make
from gate.common import save, load, digest, file_digest
ROOT=Path(__file__).resolve().parents[1]
def call(argv, cwd, logfile, acceptable=(0,)):
    p=subprocess.run(argv,cwd=cwd,env=dict(os.environ,PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1"),capture_output=True,timeout=180)
    logfile.write_bytes(p.stdout+b"\n--- stderr ---\n"+p.stderr)
    if p.returncode not in acceptable: raise RuntimeError(f"{argv[:3]} exit={p.returncode}; see {logfile}")
    return p.returncode
def module(name,args,cwd,log,acceptable=(0,)):
    return call([sys.executable,"-m",name,*map(str,args)],cwd,log,acceptable)
def prepare(repo, case, run, head=None):
    run.mkdir(parents=True)
    actual=head or case["head_sha"]
    ctx=dict(schema_version="1.0",run_id=run.name,repo_path=os.path.relpath(repo,run),base_sha=case["base_sha"],head_sha=actual)
    save(run/"context.json",ctx)
    (run/"diff.patch").write_text(git(repo,"diff","--no-ext-diff",ctx["base_sha"],actual,"--")+"\n",encoding="utf-8")
    return ctx
def execute(repo,case,workflow,folder,policy,mode,agent=None):
    git(repo,"checkout","--detach",case["head_sha"])
    run=folder/(case["id"]+"-"+workflow);start=time.perf_counter()
    ctx=prepare(repo,case,run)
    args=["--input",run/"context.json","--output",run/"review.json"]
    if mode=="offline":args+=["--agent",sys.executable,ROOT/"experiments/offline_review.py"]
    elif agent:args+=["--agent",*agent]
    review_exit=module("review",args,ROOT,run/"review_cli.log",(0,1))
    scenario=case["scenario"]
    if workflow=="baseline":
        # Existing weak workflow: trusts a success claim or any zero test exit;
        # does not bind revision, count required cases, or interpret review findings.
        actual=None;code=None
        if scenario!="missing":
            actual=case["base_sha"] if scenario=="stale" else case["head_sha"]
            git(repo,"checkout","--detach",actual)
            code=call([sys.executable,"-m","unittest","discover","-s","tests","-v"],repo,run/"test.log",(0,1))
        if scenario=="missing":
            (run/"claim.txt").write_text("SIMULATED unverified agent claim: tests passed; no subprocess executed.\n",encoding="utf-8")
        git(repo,"checkout","--detach",case["head_sha"])
        status="PASS" if code in (None,0) else "BLOCK"
        decision=dict(status=status,source="baseline exit-code/claim-only",actual_test_sha=actual,exit_code=code,review_exit=review_exit,
                      reason="No revision/required-test validation; accepts claim" if code is None else "Uses test process exit code only")
        save(run/"baseline_decision.json",decision)
        reasons=[decision["reason"]]
    else:
        if scenario!="missing":
            old=run/"cached_context.json"
            input_path=run/"context.json"
            if scenario=="stale":
                git(repo,"checkout","--detach",case["base_sha"])
                save(old,{**ctx,"head_sha":case["base_sha"]})
                input_path=old
            module("gate.collect",["--input",input_path,"--output",run/"test_run.json","--policy",policy],ROOT,run/"collect_cli.log",(0,1))
            git(repo,"checkout","--detach",case["head_sha"])
        else:
            (run/"claim.txt").write_text("SIMULATED missing evidence; same claim as baseline.\n",encoding="utf-8")
        code=module("gate.check",["--input",run,"--output",run/"decision.json","--summary",run/"summary.md","--policy",policy],ROOT,run/"gate_cli.log",(0,1,2))
        decision=load(run/"decision.json","decision");status=decision["status"]
        assert code==decision["exit_code"]
        for ref,sha in decision["artifacts"].items(): assert file_digest(run/ref)==sha
        reasons=[c["code"]+": "+c["message"] for c in decision["checks"] if c["status"]!="PASS"]
    elapsed=round(time.perf_counter()-start,6)
    return dict(case_id=case["id"],split=case["split"],workflow=workflow,head_sha=case["head_sha"],base_sha=case["base_sha"],status=status,duration_seconds=elapsed,review_mode=mode,
                reasons=reasons,run_dir=run.relative_to(folder.parent).as_posix(),human_review="pending" if status=="MANUAL_REVIEW" else "not requested",policy_digest=digest(load(policy)))
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);p.add_argument("--workflow",choices=["baseline","evidencegate","both"],default="both")
    p.add_argument("--split",choices=["dev","holdout","all"],default="all");p.add_argument("--case",action="append");p.add_argument("--review-mode",choices=["offline","live"],default="offline")
    p.add_argument("--samples",type=Path,default=ROOT/"samples");p.add_argument("--agent",nargs=argparse.REMAINDER);a=p.parse_args()
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False);src=a.samples.resolve()
    entries=load(src/"samples.json");policy=src/"policy.json"
    frozen=load(src/"freeze.json")
    assert file_digest(policy)==frozen["policy_sha256"] and file_digest(src/"samples.json")==frozen["samples_sha256"]
    for relative,sha in frozen["implementation_sha256"].items():
        assert file_digest(ROOT/relative)==sha, "frozen implementation changed: "+relative
    work=out/"worktree";subprocess.run(["git","clone",str(src/"target.bundle"),str(work)],check=True,capture_output=True)
    raw=out/"runs";raw.mkdir()
    save(out/"environment.json",dict(python=sys.version,platform=platform.platform(),git=git(work,"--version"),review_mode=a.review_mode,
        packages={n:importlib.metadata.version(n) for n in ("jsonschema","attrs","referencing","rpds-py","jsonschema-specifications","typing-extensions")},policy_sha256=file_digest(policy),bundle_sha256=file_digest(src/"target.bundle"),actual_ci="local only"))
    selected=[c for c in entries if (a.split=="all" or c["split"]==a.split) and (not a.case or c["id"] in a.case)]
    if not selected:raise ValueError("no matching cases")
    rows=[]
    for case in selected:
        flows=["baseline","evidencegate"] if a.workflow=="both" else [a.workflow]
        if a.workflow=="both" and len(rows)//2%2:flows.reverse()
        for flow in flows:
            row=execute(work,case,flow,raw,policy,a.review_mode,a.agent);rows.append(row);save(out/"records.json",rows)
            print(case["id"],flow,row["status"],flush=True)
    # Keep the fixed Git history in bundle, not a redundant mutable clone.
    shutil.rmtree(work,onexc=lambda fn,path,err: (os.chmod(path,stat.S_IWRITE),fn(path)))
    save(out/"labels.json",selected)
    return 0
if __name__=="__main__":raise SystemExit(main())

