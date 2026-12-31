"""Run trusted policy commands against a clean, exact Git revision."""
import argparse
import os
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path
from xml.etree.ElementTree import ParseError

from . import __version__
from .common import DEFAULT_POLICY, ROOT, changed, digest, file_digest, header, load, now, redact, repo_path, save, state
from .contracts import validate
from .junit import parse


def expand(argv, junit):
    return [part.replace("{python}", sys.executable).replace("{junit}", str(junit))
            .replace("{gate_root}", str(ROOT)) for part in argv]


def terminate_tree(proc):
    warning = ""
    if os.name == "nt":
        try:
            result = subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=5)
            if result.returncode and proc.poll() is None:
                warning = "process-tree termination unavailable; parent terminated via process handle"
                proc.kill()
        except (OSError, subprocess.TimeoutExpired):
            warning = "process-tree termination unavailable; parent terminated via process handle"
            proc.kill()
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    proc.wait(timeout=15)
    return warning


def run_test(spec, repo, directory):
    key = f"{spec['id']}-{uuid.uuid4().hex}"
    log = directory / "logs" / (key + ".log")
    junit = directory / "junit" / (key + ".xml")
    log.parent.mkdir(parents=True, exist_ok=True)
    junit.parent.mkdir(parents=True, exist_ok=True)
    argv = expand(spec["argv"], junit)
    started = now()
    clock = time.monotonic()
    code, status, error = None, "error", ""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    with log.open("wb") as output:
        try:
            proc = subprocess.Popen(argv, cwd=repo, stdout=output, stderr=subprocess.STDOUT,
                                    env=env, shell=False, start_new_session=os.name != "nt",
                                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0)
            try:
                code = proc.wait(timeout=spec["timeout_seconds"])
                status = "passed" if code == 0 else "failed"
            except subprocess.TimeoutExpired:
                warning = terminate_tree(proc)
                code, status, error = proc.returncode, "timeout", "command timed out"
                if warning:
                    error += "; " + warning
        except OSError as exc:
            error = f"command could not start: {type(exc).__name__}"
    # Redact before the log is hashed and offered for upload.
    log.write_text(redact(log.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
    cases, report = [], None
    if junit.exists():
        try:
            cases = parse(junit)
            junit.write_text(redact(junit.read_text(encoding="utf-8")), encoding="utf-8")
            report = {"path": junit.relative_to(directory).as_posix(), "sha256": file_digest(junit)}
            if any(case["status"] in ("failed", "error") for case in cases) and status == "passed":
                status = "failed"
        except (ValueError, OSError, UnicodeError, ParseError):
            error = (error + "; " if error else "") + "JUnit invalid"
            status = "error" if status == "passed" else status
    else:
        error = (error + "; " if error else "") + "JUnit missing"
        status = "error" if status == "passed" else status
    return {"id": spec["id"], "argv": argv, "status": status, "exit_code": code,
            "duration_seconds": round(time.monotonic() - clock, 6),
            "started_at": started, "finished_at": now(),
            "log": {"path": log.relative_to(directory).as_posix(), "sha256": file_digest(log)},
            "junit": report, "cases": cases, "error": error}


def collect(context_file, output, policy_file=DEFAULT_POLICY):
    context, policy = load(context_file, "context"), load(policy_file, "policy")
    repo, output = repo_path(context, context_file), Path(output).resolve()
    if output.is_relative_to(repo):
        raise ValueError("evidence output must be outside tested repository")
    if output.exists():
        raise ValueError("test_run already exists; use a fresh run directory")
    before = state(repo)
    result = {**header(context), "collector_version": __version__, "policy_digest": digest(policy),
              "started_at": now(), "finished_at": now(), "state_before": before, "state_after": before,
              "changed_paths": changed(repo, context), "deleted_paths": changed(repo, context, True),
              "commands": [], "errors": []}
    if before["head_sha"] != context["head_sha"] or not before["clean"]:
        result["errors"].append("repository is dirty or HEAD differs from context")
    else:
        for spec in policy["tests"]:
            result["commands"].append(run_test(spec, repo, output.parent))
            try:
                after = state(repo)
            except ValueError:
                result["errors"].append("cannot inspect repository after test")
                break
            result["state_after"] = after
            if after != before:
                result["errors"].append("repository changed while executing tests")
                break
    result["finished_at"] = now()
    validate("test_run", result)
    save(output, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    args = parser.parse_args()
    try:
        result = collect(args.input, args.output, args.policy)
        print(f"Collected {len(result['commands'])} commands: {args.output}")
        return 1 if result["errors"] or any(c["status"] != "passed" for c in result["commands"]) else 0
    except (ValueError, OSError) as exc:
        print(f"Collection error: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
