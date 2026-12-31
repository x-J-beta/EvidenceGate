"""Evaluate deterministic rules. PASS=0, BLOCK=1, MANUAL_REVIEW=2, config error=3."""
import argparse
import fnmatch
import hashlib
import os
import sys
import time
from pathlib import Path
from xml.etree.ElementTree import ParseError

from .collect import expand
from .common import DEFAULT_POLICY, artifact_path, changed, digest, file_digest, header, load, now, parse_json, repo_path, save, state
from .contracts import validate
from .junit import parse


def matches(paths, patterns):
    return sorted(path for path in paths if any(fnmatch.fnmatchcase(path, p) for p in patterns))


def archive_approval(directory, data):
    """Retain the exact approval snapshot without replacing earlier evidence."""
    sha256 = hashlib.sha256(data).hexdigest()
    relative = f"approvals/{sha256}.json"
    path = artifact_path(directory, relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as stream:
            stream.write(data)
    except FileExistsError:
        if path.read_bytes() != data:
            raise ValueError("archived approval differs from supplied snapshot")
    return relative, sha256


def evaluate(directory, policy_file=DEFAULT_POLICY, approval_file=None):
    clock = time.monotonic()
    directory = Path(directory).resolve()
    context = load(directory / "context.json", "context")
    policy = load(policy_file, "policy")
    repo = repo_path(context, directory / "context.json")
    checks, artifacts = [], {"context.json": file_digest(directory / "context.json")}

    def record(code, status, message, refs=()):
        checks.append({"code": code, "status": status, "message": message, "evidence": list(refs)})

    def assertion(code, condition, message, refs=()):
        record(code, "PASS" if condition else "BLOCK", message, refs)

    try:
        current = state(repo)
        assertion("G001_HEAD", current["head_sha"] == context["head_sha"] and current["clean"],
                  "工作区必须干净且 HEAD 等于待审提交", ["context.json"])
        paths, deleted = changed(repo, context), changed(repo, context, True)
    except (ValueError, OSError):
        paths, deleted = [], []
        record("G001_HEAD", "BLOCK", "无法读取实际 Git 状态或基线提交")

    try:
        evidence = load(directory / "test_run.json", "test_run")
        artifacts["test_run.json"] = file_digest(directory / "test_run.json")
        assertion("G002_BINDING", header(evidence) == header(context) and evidence["policy_digest"] == digest(policy),
                  "测试证据必须匹配 run、base、head 和当前策略", ["test_run.json"])
        assertion("G003_WORKTREE", not evidence["errors"] and all(
            evidence[k]["clean"] and evidence[k]["head_sha"] == context["head_sha"]
            for k in ("state_before", "state_after")), "测试前后必须是同一干净提交", ["test_run.json"])
        assertion("G004_DIFF", evidence["changed_paths"] == paths and evidence["deleted_paths"] == deleted,
                  "证据中的变更范围必须与真实 diff 一致", ["test_run.json"])
        command_ids = [cmd["id"] for cmd in evidence["commands"]]
        assertion("G005_REQUIRED", len(set(command_ids)) == len(command_ids) and
                  set(command_ids) == {test["id"] for test in policy["tests"]},
                  "必须执行策略指定的全部测试命令，且 ID 不重复", ["test_run.json"])
        by_id = {cmd["id"]: cmd for cmd in evidence["commands"]}
        for spec in policy["tests"]:
            cmd = by_id.get(spec["id"])
            if cmd is None:
                continue
            ident = spec["id"]
            assertion(f"G006_EXIT:{ident}", cmd["status"] == "passed" and cmd["exit_code"] == 0 and not cmd["error"],
                      "命令必须正常完成且无采集错误", ["test_run.json"])
            try:
                for key in ("log", "junit"):
                    ref = cmd[key]
                    if ref is None:
                        raise ValueError("missing artifact")
                    path = artifact_path(directory, ref["path"])
                    if file_digest(path) != ref["sha256"]:
                        raise ValueError("artifact hash differs")
                    artifacts[ref["path"]] = ref["sha256"]
                junit_path = artifact_path(directory, cmd["junit"]["path"])
                cases = parse(junit_path)
                assertion(f"G007_ARTIFACT:{ident}", cases == cmd["cases"],
                          "JUnit 实际用例必须匹配采集记录，日志和报告哈希有效", [cmd["junit"]["path"], cmd["log"]["path"]])
                assertion(f"G008_COMMAND:{ident}", cmd["argv"] == expand(spec["argv"], junit_path),
                          "实际命令必须匹配可信策略", ["test_run.json"])
                passed = {c["id"] for c in cases if c["status"] == "passed"}
                assertion(f"G009_CASES:{ident}", len(passed) >= spec["min_passed"] and
                          set(spec["required_case_ids"]).issubset(passed) and
                          not any(c["status"] in ("failed", "error") for c in cases),
                          "必需用例必须通过；跳过不计为通过，零用例不能通过", [cmd["junit"]["path"]])
            except (ValueError, OSError, ParseError):
                record(f"G007_ARTIFACT:{ident}", "BLOCK", "测试原始证据缺失、越界、损坏或无法解析", ["test_run.json"])
    except (ValueError, OSError):
        record("G002_BINDING", "BLOCK", "test_run.json 缺失或不符合 v1 契约")

    review, review_valid = None, False
    try:
        review = load(directory / "review.json", "review")
        artifacts["review.json"] = file_digest(directory / "review.json")
        review_valid = header(review) == header(context) and review["status"] == "completed"
        record("G010_REVIEW", "PASS" if review_valid else "MANUAL_REVIEW",
               "审查必须完成并绑定当前 run 和提交", ["review.json"])
    except (ValueError, OSError):
        record("G010_REVIEW", "MANUAL_REVIEW", "review.json 缺失或格式错误；请 A 重新生成审查")

    reasons = []
    risky = matches(paths, policy["risk_paths"])
    protected = matches(paths, policy["protected_paths"])
    deleted_tests = matches(deleted, policy["test_paths"])
    if risky:
        reasons.append("高风险路径: " + ", ".join(risky))
    if protected:
        reasons.append("门禁/策略/CI 变更: " + ", ".join(protected))
    if deleted_tests:
        reasons.append("删除测试需复核: " + ", ".join(deleted_tests))
    if review_valid and (review["requires_human_review"] or
                         any(f["severity"] in ("high", "critical") for f in review["findings"])):
        reasons.append("Agent 提出高风险发现或请求人工判断")
    approved = False
    if approval_file is not None:
        approval_refs = []
        try:
            # Parse, hash and retain the same bytes even if the source later changes.
            snapshot = Path(approval_file).read_bytes()
            relative, sha256 = archive_approval(directory, snapshot)
            artifacts[relative] = sha256
            approval_refs.append(relative)
            approval = parse_json(snapshot, "approval")
            approved = (review_valid and header(approval) == header(context) and
                        approval["policy_digest"] == digest(policy) and
                        approval["review_digest"] == digest(review) and
                        approval["reviewer"] in policy["authorized_reviewers"])
            record("G011_APPROVAL", "PASS" if approved else "MANUAL_REVIEW",
                   "人工决定必须来自允许的审核者，绑定提交、策略和当前审查", approval_refs)
        except (ValueError, OSError):
            record("G011_APPROVAL", "MANUAL_REVIEW", "人工决定无效、无法读取或无法完整归档", approval_refs)
    if reasons:
        record("G012_RISK", "PASS" if approved else "MANUAL_REVIEW", "；".join(reasons),
               ["context.json", "review.json"])
    else:
        record("G012_RISK", "PASS", "未触发当前策略的人审条件")
    outcome = "BLOCK" if any(c["status"] == "BLOCK" for c in checks) else (
        "MANUAL_REVIEW" if any(c["status"] == "MANUAL_REVIEW" for c in checks) else "PASS")
    run_url = ""
    if os.getenv("GITHUB_ACTIONS") == "true":
        run_url = f"{os.getenv('GITHUB_SERVER_URL', 'https://github.com')}/{os.getenv('GITHUB_REPOSITORY', '')}/actions/runs/{os.getenv('GITHUB_RUN_ID', '')}"
    result = {**header(context), "policy_version": policy["version"], "policy_digest": digest(policy),
              "generated_at": now(), "status": outcome,
              "exit_code": {"PASS": 0, "BLOCK": 1, "MANUAL_REVIEW": 2}[outcome],
              "duration_seconds": round(time.monotonic() - clock, 6), "checks": checks,
              "artifacts": artifacts, "ci": {"provider": "github" if run_url else "local", "run_url": run_url}}
    return validate("decision", result)


def summary(result):
    lines = [f"# EvidenceGate: {result['status']}", "", f"Run: `{result['run_id']}`",
             f"Base: `{result['base_sha']}`", f"Head: `{result['head_sha']}`",
             f"Policy: `{result['policy_version']}`", "",
             "| Rule | State | Reason |", "|---|---|---|"]
    for check in result["checks"]:
        message = check["message"].replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {check['code']} | {check['status']} | {message} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    parser.add_argument("--approval", type=Path)
    parser.add_argument("--summary", type=Path)
    args = parser.parse_args()
    try:
        result = evaluate(args.input, args.policy, args.approval)
        save(args.output, result)
        if args.summary:
            args.summary.parent.mkdir(parents=True, exist_ok=True)
            args.summary.write_text(summary(result), encoding="utf-8")
        print(f"{result['status']}: {args.output}")
        return result["exit_code"]
    except (ValueError, OSError) as exc:
        print(f"Gate configuration error: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
