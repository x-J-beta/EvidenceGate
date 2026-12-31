import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from .contracts import validate

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_POLICY = ROOT / "policies/default.json"


def now():
    return datetime.now(timezone.utc).isoformat()


def parse_json(data, kind=None):
    """Parse and validate a single snapshot, rejecting ambiguous JSON."""
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON field")
            result[key] = value
        return result
    if isinstance(data, bytes):
        data = data.decode("utf-8-sig")
    value = json.loads(data, object_pairs_hook=pairs,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError("non-finite JSON")))
    return validate(kind, value) if kind else value


def load(path, kind=None):
    return parse_json(Path(path).read_bytes(), kind)


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def digest(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def file_digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def header(context):
    return {key: context[key] for key in ("schema_version", "run_id", "base_sha", "head_sha")}


def git(repo, *args):
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=30)
    if proc.returncode:
        raise ValueError("git operation failed: " + args[0])
    return proc.stdout.decode("utf-8", errors="replace").strip()


def repo_path(context, context_file):
    value = Path(context["repo_path"])
    return (Path(context_file).resolve().parent / value).resolve() if not value.is_absolute() else value.resolve()


def state(repo):
    return {"head_sha": git(repo, "rev-parse", "HEAD"),
            "clean": not bool(git(repo, "status", "--porcelain", "--untracked-files=all"))}


def changed(repo, context, deleted=False):
    args = ["diff", "--name-only", "-z", "--no-renames"]
    if deleted:
        args += ["--diff-filter=D"]
    return sorted(filter(None, git(repo, *args, context["base_sha"], context["head_sha"], "--").split("\0")))


def artifact_path(directory, relative):
    root = Path(directory).resolve()
    result = (root / relative).resolve()
    if not result.is_relative_to(root):
        raise ValueError("artifact outside run directory")
    return result


def redact(text):
    for key, value in os.environ.items():
        if len(value) >= 6 and re.search(r"TOKEN|SECRET|PASSWORD|API_KEY", key, re.I):
            text = text.replace(value, "[REDACTED]")
    return re.sub(r"\b(?:sk-|ghp_)[A-Za-z0-9_-]{12,}", "[REDACTED]", text)
