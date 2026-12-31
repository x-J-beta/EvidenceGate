"""B-only integration demonstration. Review inputs are explicitly synthetic fixtures."""
import argparse
import sys
import uuid
from pathlib import Path

from gate.check import evaluate, summary
from gate.collect import collect
from gate.common import DEFAULT_POLICY, artifact_path, digest, file_digest, git, header, load, now, save
from gate.contracts import schema


APP = 'def add(a, b):\n    return a + b\n'
TESTS = '''import unittest
from calculator import add

class CalculatorTests(unittest.TestCase):
    def test_positive(self):
        self.assertEqual(add(1, 2), 3)
    def test_negative(self):
        self.assertEqual(add(-1, -2), -3)
'''


def commit(repo, message):
    git(repo, "add", ".")
    git(repo, "-c", "user.name=EvidenceGate Demo", "-c", "user.email=demo@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def create_repo(directory):
    repo = directory / "target"
    repo.mkdir(parents=True)
    git(repo, "init")
    git(repo, "config", "core.autocrlf", "false")
    (repo / ".gitignore").write_text("__pycache__/\n*.pyc\n", encoding="utf-8")
    (repo / "calculator.py").write_text(APP, encoding="utf-8")
    (repo / "tests").mkdir()
    (repo / "tests/test_calculator.py").write_text(TESTS, encoding="utf-8")
    base = commit(repo, "demo baseline")
    (repo / "calculator.py").write_text('"""Small demonstration calculator."""\n' + APP, encoding="utf-8")
    head = commit(repo, "document calculator")
    return repo, base, head


def context(directory, repo, base, head, run_id):
    value = {"schema_version": "1.0", "run_id": run_id, "repo_path": str(repo),
             "base_sha": base, "head_sha": head}
    save(directory / "context.json", value)
    return value


def fixture_review(ctx, risk=False):
    return {**header(ctx), "status": "completed", "rule_version": "SYNTHETIC-B-TEST-ONLY",
            "requires_human_review": risk, "findings": []}


def demo(output):
    output = output.resolve()
    if output.exists():
        raise ValueError("demo output exists; use a fresh directory")
    output.mkdir(parents=True)
    repo, base, head = create_repo(output)
    policy = load(DEFAULT_POLICY, "policy")
    policy["tests"][0]["min_passed"] = 2
    policy["tests"][0]["required_case_ids"] = [
        "test_calculator.CalculatorTests::test_positive",
        "test_calculator.CalculatorTests::test_negative"]
    policy_path = output / "policy.json"
    save(policy_path, policy)
    records = []
    for name, expected in (("pass", "PASS"), ("stale", "BLOCK"),
                           ("manual", "MANUAL_REVIEW"), ("approved", "PASS")):
        run = output / name
        ctx = context(run, repo, base, head, "demo-" + name)
        review = fixture_review(ctx, risk=name in ("manual", "approved"))
        save(run / "review.json", review)
        data = collect(run / "context.json", run / "test_run.json", policy_path)
        if name == "stale":
            data["head_sha"] = base
            save(run / "test_run.json", data)
        approval_path = None
        if name == "approved":
            approval_path = output / "trusted-demo-approval.json"
            save(approval_path, {**header(ctx), "reviewer": "course-reviewer", "decision": "approve",
                                "reason": "Synthetic fixture exercising approval binding; not a human review",
                                "approved_at": now(), "policy_digest": digest(policy), "review_digest": digest(review)})
        result = evaluate(run, policy_path, approval_path)
        save(run / "decision.json", result)
        (run / "summary.md").write_text(summary(result), encoding="utf-8")
        assert result["status"] == expected, (name, result)
        for relative, sha256 in result["artifacts"].items():
            assert file_digest(artifact_path(run, relative)) == sha256, (name, relative)
        for check in result["checks"]:
            assert all(ref in result["artifacts"] for ref in check["evidence"]), (name, check)
        records.append({"case": name, "expected": expected, "actual": result["status"],
                        "exit_code": result["exit_code"], "review_source": "synthetic fixture",
                        "artifact_count": len(result["artifacts"]), "evidence_complete": True})
    for name in ("context", "review", "test_run", "policy", "approval", "decision"):
        save(output / "schemas" / (name + ".schema.json"), schema(name))
    save(output / "demo_results.json", {"kind": "B integration demonstration, NOT course benchmark",
                                        "python": sys.version, "results": records})
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("out") / ("demo-" + uuid.uuid4().hex[:8]))
    args = parser.parse_args()
    for row in demo(args.output):
        print(f"{row['case']}: {row['actual']} (exit {row['exit_code']})")
    print(args.output.resolve())


if __name__ == "__main__":
    main()
