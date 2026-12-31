"""Prepare a run context from real Git revisions (C/CI may call this helper)."""
import argparse
from pathlib import Path

from .common import git, save


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("use a new run directory")
    repo = args.repo.resolve()
    context = {"schema_version": "1.0", "run_id": args.run_id, "repo_path": str(repo),
               "base_sha": git(repo, "rev-parse", "--verify", args.base + "^{commit}"),
               "head_sha": git(repo, "rev-parse", "--verify", args.head + "^{commit}")}
    if args.output.resolve().is_relative_to(repo):
        parser.error("run directory must be outside target repository")
    save(args.output / "context.json", context)
    diff = git(repo, "diff", "--no-ext-diff", context["base_sha"], context["head_sha"], "--")
    (args.output / "diff.patch").write_text(diff + "\n", encoding="utf-8")
    print(args.output / "context.json")


if __name__ == "__main__":
    main()
