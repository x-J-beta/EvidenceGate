"""Run B's verification and preserve real logs, JUnit and environment versions."""
import importlib.metadata
import platform
import subprocess
import sys
import time
from pathlib import Path

from gate.common import file_digest, now, save
from gate.junit import parse


def main():
    directory = Path("evidence")
    directory.mkdir(exist_ok=True)
    started, clock = now(), time.monotonic()
    proc = subprocess.run([sys.executable, "gate/unittest_runner.py", "--start", "tests",
                           "--output", str(directory / "b-tests.xml")],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
    (directory / "b-tests.log").write_bytes(proc.stdout)
    cases = parse(directory / "b-tests.xml")
    result = {"kind": "B regression tests; not the 12-sample course evaluation", "started_at": started,
              "finished_at": now(), "duration_seconds": round(time.monotonic() - clock, 3),
              "python": sys.version, "platform": platform.platform(), "exit_code": proc.returncode,
              "cases": len(cases), "passed": sum(c["status"] == "passed" for c in cases),
              "dependencies": {name: importlib.metadata.version(name) for name in
                  ("jsonschema", "attrs", "jsonschema-specifications", "referencing", "rpds-py", "typing_extensions")},
              "junit_sha256": file_digest(directory / "b-tests.xml"),
              "log_sha256": file_digest(directory / "b-tests.log")}
    save(directory / "verification.json", result)
    print(f"{result['passed']}/{result['cases']} passed; exit={proc.returncode}; {result['duration_seconds']}s")
    if proc.returncode:
        print(proc.stdout.decode("utf-8", errors="replace"))
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
