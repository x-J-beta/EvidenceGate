import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gate.check import archive_approval, evaluate
from gate.collect import collect
from gate.common import DEFAULT_POLICY, artifact_path, digest, file_digest, header, load, now, save
from gate.contracts import SCHEMAS, schema, validate
from gate.junit import parse
from jsonschema import Draft202012Validator
from tools.demo import APP, commit, context, create_repo, fixture_review


class GateIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="evidencegate-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo, self.base, self.head = create_repo(self.root)
        self.run = self.root / "run"
        self.ctx = context(self.run, self.repo, self.base, self.head, "test-run")
        self.review = fixture_review(self.ctx)
        save(self.run / "review.json", self.review)
        self.policy = load(DEFAULT_POLICY, "policy")
        self.policy["tests"][0]["required_case_ids"] = ["test_calculator.CalculatorTests::test_positive"]
        self.policy_file = self.root / "policy.json"
        save(self.policy_file, self.policy)

    def capture(self):
        return collect(self.run / "context.json", self.run / "test_run.json", self.policy_file)

    def decision(self, expected, approval=None):
        result = evaluate(self.run, self.policy_file, approval)
        self.assertEqual(expected, result["status"], result["checks"])
        self.assertEqual({"PASS": 0, "BLOCK": 1, "MANUAL_REVIEW": 2}[expected], result["exit_code"])
        validate("decision", result)
        return result

    def change_policy(self):
        save(self.policy_file, self.policy)

    def new_head(self):
        self.head = commit(self.repo, "test change")
        self.ctx = context(self.run, self.repo, self.base, self.head, "test-run")
        self.review = fixture_review(self.ctx)
        save(self.run / "review.json", self.review)

    def approval(self):
        path = self.root / "approval.json"
        value = {**header(self.ctx), "reviewer": "course-reviewer", "decision": "approve",
                 "reason": "test-only approval", "approved_at": now(),
                 "policy_digest": digest(self.policy), "review_digest": digest(self.review)}
        save(path, value)
        return path

    def test_success(self):
        data = self.capture()
        self.assertEqual(2, len(data["commands"][0]["cases"]))
        self.decision("PASS")

    def test_failed_assertion(self):
        (self.repo / "calculator.py").write_text(APP.replace("a + b", "a - b"))
        self.new_head()
        self.capture()
        self.decision("BLOCK")

    def test_dirty_before(self):
        (self.repo / "calculator.py").write_text(APP + "# changed\n")
        self.assertFalse(self.capture()["commands"])
        self.decision("BLOCK")

    def test_stale_evidence(self):
        data = self.capture()
        data["head_sha"] = self.base
        save(self.run / "test_run.json", data)
        self.decision("BLOCK")

    def test_wrong_run_id(self):
        data = self.capture()
        data["run_id"] = "different-run"
        save(self.run / "test_run.json", data)
        self.decision("BLOCK")

    def test_head_changes_after_testing(self):
        self.capture()
        (self.repo / "calculator.py").write_text(APP + "# newer\n")
        commit(self.repo, "later change")
        self.decision("BLOCK")

    def test_missing_evidence(self):
        self.decision("BLOCK")

    def test_invalid_evidence(self):
        save(self.run / "test_run.json", {"status": "passed"})
        self.decision("BLOCK")

    def test_policy_changed(self):
        self.capture()
        self.policy["version"] = "new-version"
        self.change_policy()
        self.decision("BLOCK")

    def test_missing_command(self):
        data = self.capture()
        data["commands"] = []
        save(self.run / "test_run.json", data)
        self.decision("BLOCK")

    def test_missing_required_case(self):
        self.policy["tests"][0]["required_case_ids"] = ["nonexistent::test"]
        self.change_policy()
        self.capture()
        self.decision("BLOCK")

    def test_skipped_required_case(self):
        path = self.repo / "tests/test_calculator.py"
        path.write_text(path.read_text().replace("    def test_positive", "    @unittest.skip('fixture')\n    def test_positive"))
        self.new_head()
        self.capture()
        self.decision("BLOCK")

    def test_tampered_log(self):
        data = self.capture()
        path = self.run / data["commands"][0]["log"]["path"]
        path.write_text("changed")
        self.decision("BLOCK")

    def test_missing_junit(self):
        self.policy["tests"][0]["argv"] = ["{python}", "-c", "print('passed')", "{junit}"]
        self.change_policy()
        self.capture()
        self.decision("BLOCK")

    def test_empty_junit(self):
        self.policy["tests"][0]["argv"] = ["{python}", "-c",
            "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('<testsuite tests=\"20\"/>')", "{junit}"]
        self.change_policy()
        self.capture()
        self.decision("BLOCK")

    def test_timeout(self):
        self.policy["tests"][0]["argv"] = ["{python}", "-c", "import time; time.sleep(20)", "{junit}"]
        self.policy["tests"][0]["timeout_seconds"] = 1
        self.change_policy()
        self.assertEqual("timeout", self.capture()["commands"][0]["status"])
        self.decision("BLOCK")

    def test_cannot_start(self):
        self.policy["tests"][0]["argv"] = ["nonexistent-evidencegate-program", "{junit}"]
        self.change_policy()
        self.capture()
        self.decision("BLOCK")

    def test_mutation_during_test(self):
        path = self.repo / "tests/test_calculator.py"
        path.write_text(path.read_text() + "\nfrom pathlib import Path\nPath('calculator.py').write_text('broken')\n")
        self.new_head()
        self.assertIn("repository changed while executing tests", self.capture()["errors"])
        self.decision("BLOCK")

    def test_artifact_traversal(self):
        data = self.capture()
        data["commands"][0]["log"]["path"] = "../outside.log"
        save(self.run / "test_run.json", data)
        self.decision("BLOCK")

    def test_argv_tampering(self):
        data = self.capture()
        data["commands"][0]["argv"] = ["echo", "success"]
        save(self.run / "test_run.json", data)
        self.decision("BLOCK")

    def test_missing_review(self):
        self.capture()
        (self.run / "review.json").unlink()
        self.decision("MANUAL_REVIEW")

    def test_malformed_review(self):
        self.capture()
        save(self.run / "review.json", {"status": "completed", "findings": []})
        self.decision("MANUAL_REVIEW")

    def test_high_finding(self):
        self.capture()
        self.review["findings"] = [{"id": "F1", "file": "calculator.py", "line": 1,
            "type": "risk", "severity": "high", "evidence": "test fixture", "suggested_validation": "human check"}]
        save(self.run / "review.json", self.review)
        self.decision("MANUAL_REVIEW")

    def test_failed_review(self):
        self.capture()
        self.review["status"] = "failed"
        save(self.run / "review.json", self.review)
        self.decision("MANUAL_REVIEW", self.approval())

    def test_deleted_test(self):
        (self.repo / "tests/extra_test.py").write_text("# deletion fixture\n")
        self.base = commit(self.repo, "add old test file")
        (self.repo / "tests/extra_test.py").unlink()
        self.new_head()
        self.capture()
        self.decision("MANUAL_REVIEW")

    def test_duplicate_command(self):
        data = self.capture()
        data["commands"].append(data["commands"][0])
        save(self.run / "test_run.json", data)
        self.decision("BLOCK")

    def test_nonzero_exit_with_passing_xml(self):
        data = self.capture()
        data["commands"][0]["exit_code"] = 1
        save(self.run / "test_run.json", data)
        self.decision("BLOCK")

    def test_stale_review(self):
        self.capture()
        self.review["head_sha"] = self.base
        save(self.run / "review.json", self.review)
        self.decision("MANUAL_REVIEW")

    def test_high_risk_path(self):
        (self.repo / "auth").mkdir()
        (self.repo / "auth/check.py").write_text("# risk fixture\n")
        self.new_head()
        self.capture()
        self.decision("MANUAL_REVIEW")

    def test_protected_policy(self):
        (self.repo / "policies").mkdir()
        (self.repo / "policies/changed.json").write_text("{}")
        self.new_head()
        self.capture()
        self.decision("MANUAL_REVIEW")

    def test_approved_risk(self):
        self.capture()
        self.review["requires_human_review"] = True
        save(self.run / "review.json", self.review)
        self.decision("MANUAL_REVIEW")
        self.decision("PASS", self.approval())
        # An archived approval is evidence, not automatic authorization on later calls.
        self.decision("MANUAL_REVIEW")

    def test_approval_evidence_is_portable(self):
        self.capture()
        self.review["requires_human_review"] = True
        save(self.run / "review.json", self.review)
        source = self.approval()
        snapshot = source.read_bytes()
        result = self.decision("PASS", source)
        save(self.run / "decision.json", result)
        source.unlink()
        copied = self.root / "c-received-run"
        shutil.copytree(self.run, copied)
        result = load(copied / "decision.json", "decision")
        for relative, expected in result["artifacts"].items():
            self.assertEqual(expected, file_digest(artifact_path(copied, relative)))
        for check in result["checks"]:
            for relative in check["evidence"]:
                self.assertIn(relative, result["artifacts"])
        approval_check = next(c for c in result["checks"] if c["code"] == "G011_APPROVAL")
        self.assertEqual(1, len(approval_check["evidence"]))
        archived = artifact_path(copied, approval_check["evidence"][0])
        self.assertEqual(snapshot, archived.read_bytes())
        validate("approval", load(archived))

    def test_approval_source_change_keeps_snapshot_consistent(self):
        self.capture()
        source = self.approval()
        snapshot = source.read_bytes()

        def change_source(directory, data):
            source.write_bytes(b"no longer a valid approval")
            return archive_approval(directory, data)

        with patch("gate.check.archive_approval", side_effect=change_source):
            result = self.decision("PASS", source)
        relative = next(p for p in result["artifacts"] if p.startswith("approvals/"))
        self.assertEqual(snapshot, (self.run / relative).read_bytes())
        self.assertEqual(result["artifacts"][relative], file_digest(self.run / relative))

    def test_repeated_approval_preserves_archive(self):
        self.capture()
        source = self.approval()
        first = self.decision("PASS", source)
        relative = next(p for p in first["artifacts"] if p.startswith("approvals/"))
        archived = self.run / relative
        modified = archived.stat().st_mtime_ns
        second = self.decision("PASS", source)
        self.assertEqual(first["artifacts"], second["artifacts"])
        self.assertEqual(modified, archived.stat().st_mtime_ns)

    def test_changed_approval_keeps_prior_archive(self):
        self.capture()
        source = self.approval()
        first = self.decision("PASS", source)
        first_path = next(p for p in first["artifacts"] if p.startswith("approvals/"))
        snapshot = (self.run / first_path).read_bytes()
        value = load(source)
        value["reason"] = "second explicit test-only decision"
        save(source, value)
        second = self.decision("PASS", source)
        second_path = next(p for p in second["artifacts"] if p.startswith("approvals/"))
        self.assertNotEqual(first_path, second_path)
        self.assertEqual(snapshot, (self.run / first_path).read_bytes())
        self.assertEqual(source.read_bytes(), (self.run / second_path).read_bytes())

    def test_tampered_approval_archive_fails_closed(self):
        self.capture()
        source = self.approval()
        first = self.decision("PASS", source)
        relative = next(p for p in first["artifacts"] if p.startswith("approvals/"))
        archived = self.run / relative
        archived.write_bytes(b"damaged prior evidence")
        result = self.decision("MANUAL_REVIEW", source)
        self.assertEqual(b"damaged prior evidence", archived.read_bytes())
        self.assertNotIn(relative, result["artifacts"])
        check = next(c for c in result["checks"] if c["code"] == "G011_APPROVAL")
        self.assertEqual("MANUAL_REVIEW", check["status"])

    def test_malformed_approval_is_retained_without_approval(self):
        self.capture()
        source = self.root / "invalid-approval.json"
        for snapshot in (b'{}', b'{"reviewer":"a","reviewer":"b"}',
                         b'{"value":NaN}', b'\xff'):
            with self.subTest(snapshot=snapshot):
                source.write_bytes(snapshot)
                result = self.decision("MANUAL_REVIEW", source)
                check = next(c for c in result["checks"] if c["code"] == "G011_APPROVAL")
                self.assertEqual("MANUAL_REVIEW", check["status"])
                self.assertEqual(1, len(check["evidence"]))
                relative = check["evidence"][0]
                self.assertEqual(snapshot, (self.run / relative).read_bytes())
                self.assertEqual(result["artifacts"][relative], file_digest(self.run / relative))

    def test_missing_explicit_approval_fails_closed(self):
        self.capture()
        self.decision("MANUAL_REVIEW", self.root / "absent-approval.json")

    def test_unavailable_approval_archive_fails_closed(self):
        self.capture()
        (self.run / "approvals").write_text("archive directory is unavailable")
        self.decision("MANUAL_REVIEW", self.approval())

    def test_untrusted_reviewer(self):
        self.capture()
        self.review["requires_human_review"] = True
        save(self.run / "review.json", self.review)
        approval = self.approval()
        data = load(approval)
        data["reviewer"] = "not-authorized"
        save(approval, data)
        self.decision("MANUAL_REVIEW", approval)

    def test_changed_review_invalidates_approval(self):
        self.capture()
        approval = self.approval()
        self.review["requires_human_review"] = True
        save(self.run / "review.json", self.review)
        self.decision("MANUAL_REVIEW", approval)

    def test_manual_cannot_override_failed_test(self):
        (self.repo / "calculator.py").write_text(APP.replace("a + b", "a - b"))
        self.new_head()
        self.capture()
        self.review["requires_human_review"] = True
        save(self.run / "review.json", self.review)
        self.decision("BLOCK", self.approval())

    def test_secret_redaction(self):
        secret = "demo-secret-do-not-publish"
        path = self.repo / "tests/test_calculator.py"
        path.write_text(path.read_text() + "\nimport os\nprint(os.getenv('TEST_API_KEY', ''))\n")
        self.new_head()
        with patch.dict(os.environ, {"TEST_API_KEY": secret}):
            data = self.capture()
        log = (self.run / data["commands"][0]["log"]["path"]).read_text()
        self.assertNotIn(secret, log)
        self.assertIn("[REDACTED]", log)
        self.decision("PASS")

    def test_collection_does_not_overwrite(self):
        self.capture()
        with self.assertRaises(ValueError):
            self.capture()

    def test_cli_exit_codes(self):
        self.capture()
        env = dict(os.environ, PYTHONUTF8="1")
        for expected in (0, 2, 1):
            if expected == 2:
                (self.run / "review.json").unlink()
            if expected == 1:
                (self.run / "test_run.json").unlink()
            p = subprocess.run([sys.executable, "-m", "gate.check", "--input", str(self.run),
                                "--output", str(self.run / "decision.json"), "--policy", str(self.policy_file)],
                               capture_output=True, env=env, timeout=30)
            self.assertEqual(expected, p.returncode, p.stderr)


class ContractTests(unittest.TestCase):
    def test_schemas_valid(self):
        for name in SCHEMAS:
            Draft202012Validator.check_schema(schema(name))

    def test_duplicate_json_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text('{"status":"passed","status":"failed"}')
            with self.assertRaises(ValueError):
                load(path)

    def test_junit_failure_not_hidden_by_counts(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.xml"
            path.write_text('<testsuite failures="0"><testcase name="t"><failure/></testcase></testsuite>')
            self.assertEqual("failed", parse(path)[0]["status"])

    def test_junit_duplicates_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.xml"
            path.write_text('<testsuite><testcase name="t"/><testcase name="t"/></testsuite>')
            with self.assertRaises(ValueError):
                parse(path)


if __name__ == "__main__":
    unittest.main()
