import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "skills/evidencegate-review/SKILL.md"
SCHEMAS = ROOT.parent / "schemas"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def invoke(command, prompt, timeout):
    result = subprocess.run(
        command, input=prompt.encode(), stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, timeout=timeout, check=True,
    )
    return json.loads(result.stdout.decode("utf-8-sig"))


def review(context, patch, schema, args):
    skill = SKILL.read_text(encoding="utf-8")
    version = next(line.split('"')[1] for line in skill.splitlines()
                   if line.startswith("  version: "))
    identity = {k: context[k] for k in ("schema_version", "run_id", "base_sha", "head_sha")}
    report = dict(identity, rule_version=version, status="failed",
                  requires_human_review=True, findings=[])
    validator = Draft202012Validator(schema)
    fields = ["status", "requires_human_review", "findings"]
    response = dict(type="object", required=fields, additionalProperties=False,
                    properties={k: schema["properties"][k] for k in fields})
    try:
        diff = patch.read_text(encoding="utf-8-sig")
        if not diff.strip():
            raise ValueError("empty patch")
        prompt = skill + "\nResponse schema:\n" + json.dumps(response)
        prompt += "\nInput:\n" + json.dumps({"context": identity, "diff": diff}, ensure_ascii=False)
        command = args.agent or [
            "codex", "exec", "--sandbox", "read-only", "--ephemeral",
            "--skip-git-repo-check", "--web-search", "disabled", "-",
        ]
        answer = invoke(command, prompt, args.timeout)
        Draft202012Validator(response).validate(answer)
        findings = answer["findings"]
        if len({item["id"] for item in findings}) != len(findings):
            raise ValueError("duplicate finding id")
        for item in findings:
            if any(isinstance(v, str) and not v.strip() for v in item.values()):
                raise ValueError("blank finding field")
        if answer["status"] != "completed" or any(
            item["severity"] in ("high", "critical") for item in findings
        ):
            answer["requires_human_review"] = True
        report.update(answer)
    except (OSError, ValueError, subprocess.SubprocessError, ValidationError) as exc:
        print("Review failed:", exc, file=sys.stderr)
    validator.validate(report)
    return report


def write_report(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        temp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--agent", nargs=argparse.REMAINDER, help="agent command and arguments")
    args = parser.parse_args()
    patch = args.input.with_name("diff.patch")
    if args.timeout <= 0 or args.agent == []:
        parser.error("expected positive timeout and nonempty agent command")
    if args.output.resolve() in (args.input.resolve(), patch.resolve()):
        parser.error("output would overwrite input")
    try:
        context = load(args.input)
        Draft202012Validator(load(SCHEMAS / "context.schema.json")).validate(context)
        report = review(context, patch, load(SCHEMAS / "review.schema.json"), args)
        write_report(args.output, report)
    except (OSError, ValueError, ValidationError) as exc:
        print("Input/output error:", exc, file=sys.stderr)
        return 2
    if report["status"] != "completed":
        print("Review status:", report["status"], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
