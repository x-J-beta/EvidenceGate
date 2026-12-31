"""Local YAML / gate wiring checks; not a substitute for a GitHub Actions run."""
import re
from pathlib import Path

import yaml


def main():
    for path in sorted(Path(".github/workflows").glob("*.yml")):
        workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        assert workflow["name"] and workflow["on"] and workflow["jobs"], path
        assert "pull_request_target" not in workflow["on"], path
        assert workflow["permissions"]["contents"] == "read", path
        for job in workflow["jobs"].values():
            for step in job["steps"]:
                if "uses" in step:
                    assert re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", step["uses"]), step
        if path.name == "pr-evidence-gate.yml":
            steps = workflow["jobs"]["gate"]["steps"]
            enforce = next(s for s in steps if s.get("name") == "Enforce decision")
            assert enforce["if"] == "always()"
            assert "continue-on-error" not in enforce
            assert "|| true" not in enforce["run"]
            assert "pull_request.head.sha" in path.read_text()
        print(f"Valid YAML and expected wiring: {path}")


if __name__ == "__main__":
    main()
