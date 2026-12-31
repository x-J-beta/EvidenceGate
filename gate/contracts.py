"""Single source of truth for the A/B/C v1 JSON contracts."""
from copy import deepcopy

from jsonschema import Draft202012Validator


def obj(properties, required=None):
    return {"type": "object", "properties": properties,
            "required": list(properties) if required is None else required,
            "additionalProperties": False}


TEXT = {"type": "string", "minLength": 1}
SHA = {"type": "string", "pattern": "^[0-9a-f]{40}([0-9a-f]{24})?$"}
DIGEST = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
STRINGS = {"type": "array", "items": TEXT, "uniqueItems": True}
BOOL = {"type": "boolean"}
HEADER = {"schema_version": {"const": "1.0"}, "run_id": TEXT,
          "base_sha": SHA, "head_sha": SHA}
CASE = obj({"id": TEXT, "status": {"enum": ["passed", "failed", "error", "skipped"]}})
TEST = obj({"id": {"type": "string", "pattern": "^[A-Za-z0-9_-]+$"},
            "argv": {"type": "array", "items": TEXT, "minItems": 1},
            "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 3600},
            "min_passed": {"type": "integer", "minimum": 1},
            "required_case_ids": STRINGS})
ARTIFACT = obj({"path": TEXT, "sha256": DIGEST})
STATE = obj({"head_sha": SHA, "clean": BOOL})
FINDING = obj({"id": TEXT, "file": TEXT, "line": {"type": "integer", "minimum": 1},
               "type": TEXT, "severity": {"enum": ["low", "medium", "high", "critical"]},
               "evidence": TEXT, "suggested_validation": TEXT})
COMMAND = obj({"id": TEXT, "argv": {"type": "array", "items": TEXT},
               "status": {"enum": ["passed", "failed", "timeout", "error"]},
               "exit_code": {"type": ["integer", "null"]},
               "duration_seconds": {"type": "number", "minimum": 0},
               "started_at": TEXT, "finished_at": TEXT,
               "log": ARTIFACT, "junit": {"anyOf": [ARTIFACT, {"type": "null"}]},
               "cases": {"type": "array", "items": CASE}, "error": {"type": "string"}})

SCHEMAS = {
    "context": obj({**HEADER, "repo_path": TEXT}),
    "policy": obj({"schema_version": {"const": "1.0"}, "version": TEXT,
                   "tests": {"type": "array", "items": TEST, "minItems": 1},
                   "risk_paths": STRINGS, "protected_paths": STRINGS,
                   "test_paths": STRINGS, "authorized_reviewers": STRINGS}),
    "review": obj({**HEADER, "status": {"enum": ["completed", "failed", "incomplete"]},
                   "rule_version": TEXT, "requires_human_review": BOOL,
                   "findings": {"type": "array", "items": FINDING}}),
    "test_run": obj({**HEADER, "collector_version": TEXT, "policy_digest": DIGEST,
                     "started_at": TEXT, "finished_at": TEXT,
                     "state_before": STATE, "state_after": STATE,
                     "changed_paths": STRINGS, "deleted_paths": STRINGS,
                     "commands": {"type": "array", "items": COMMAND}, "errors": STRINGS}),
    "approval": obj({**HEADER, "reviewer": TEXT, "decision": {"const": "approve"},
                     "reason": TEXT, "approved_at": TEXT,
                     "policy_digest": DIGEST, "review_digest": DIGEST}),
    "decision": obj({**HEADER, "policy_version": TEXT, "policy_digest": DIGEST,
                     "generated_at": TEXT, "status": {"enum": ["PASS", "BLOCK", "MANUAL_REVIEW"]},
                     "exit_code": {"enum": [0, 1, 2]}, "duration_seconds": {"type": "number"},
                     "checks": {"type": "array", "items": obj({"code": TEXT,
                         "status": {"enum": ["PASS", "BLOCK", "MANUAL_REVIEW"]},
                         "message": TEXT, "evidence": {"type": "array", "items": TEXT}})},
                     "artifacts": {"type": "object", "additionalProperties": DIGEST},
                     "ci": obj({"provider": TEXT, "run_url": {"type": "string"}})}),
}


def schema(name):
    result = deepcopy(SCHEMAS[name])
    result["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    result["title"] = f"EvidenceGate {name} v1"
    return result


def validate(name, value):
    errors = sorted(Draft202012Validator(schema(name)).iter_errors(value),
                    key=lambda error: str(list(error.path)))
    if errors:
        first = errors[0]
        # Do not echo raw invalid values: they may contain secrets.
        raise ValueError(f"{name}: invalid {'.'.join(map(str, first.path)) or '<root>'} ({first.validator})")
    if name == "policy":
        ids = [test["id"] for test in value["tests"]]
        if len(ids) != len(set(ids)):
            raise ValueError("policy: duplicate test id")
        for test in value["tests"]:
            if not any("{junit}" in part for part in test["argv"]):
                raise ValueError("policy: each command must write {junit}")
    return value
