import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from review.__main__ import ROOT, SCHEMAS, load

EXAMPLES = ROOT / "examples"


class ReviewCLI(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.context = Path(directory.name) / "context.json"
        self.patch = self.context.with_name("diff.patch")
        self.output = self.context.with_name("review.json")
        for path in (self.context, self.patch):
            path.write_bytes((EXAMPLES / path.name).read_bytes())

    def run_cli(self, code=None, expected=0, timeout=10):
        agent = [str(EXAMPLES / "mock_agent.py")] if code is None else ["-c", code]
        result = subprocess.run([
            sys.executable, "-m", "review", "--input", self.context, "--output", self.output,
            "--timeout", str(timeout), "--agent", sys.executable, *agent,
        ], cwd=ROOT.parent, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, expected, result.stderr)
        if expected == 2:
            self.assertFalse(self.output.exists())
            return
        report = load(self.output)
        Draft202012Validator(load(SCHEMAS / "review.schema.json")).validate(report)
        for key in ("run_id", "base_sha", "head_sha", "schema_version"):
            self.assertEqual(report[key], load(self.context)[key])
        if expected == 1:
            self.assertTrue(report["requires_human_review"])
            self.assertTrue(result.stderr)
        return report

    def answer(self, status="completed", findings=None, **extra):
        data = dict(status=status, findings=findings or [], requires_human_review=False, **extra)
        return f"print({json.dumps(data)!r})"

    def test_example(self):
        self.assertEqual(self.run_cli(), load(EXAMPLES / "review.json"))

    def test_clean(self):
        self.assertFalse(self.run_cli(self.answer())["requires_human_review"])

    def test_high_risk(self):
        findings = load(EXAMPLES / "review.json")["findings"]
        findings[0]["severity"] = "high"
        self.assertTrue(self.run_cli(self.answer(findings=findings))["requires_human_review"])

    def test_incomplete(self):
        self.assertEqual(self.run_cli(self.answer("incomplete"), 1)["status"], "incomplete")

    def test_invalid_answers_replace_previous_success(self):
        finding = load(EXAMPLES / "review.json")["findings"][0]
        self.run_cli()
        for code in ("print('invalid')", "print('{}')", "exit(7)", self.answer(head_sha="fake"),
                     self.answer(findings=[dict(finding, line=0)]),
                     self.answer(findings=[dict(finding, evidence=" ")]),
                     self.answer(findings=[finding, finding])):
            with self.subTest(code=code):
                report = self.run_cli(code, 1)
                self.assertEqual(report["status"], "failed")
                self.assertEqual(report["findings"], [])

    def test_timeout(self):
        self.assertEqual(self.run_cli("import time; time.sleep(5)", 1, 1)["status"], "failed")

    def test_missing_patch(self):
        self.patch.unlink()
        self.assertEqual(self.run_cli(self.answer(), 1)["status"], "failed")

    def test_invalid_context(self):
        self.context.write_text("{}")
        self.run_cli(expected=2)
