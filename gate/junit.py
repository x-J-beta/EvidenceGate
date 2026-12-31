"""Parse actual testcase elements, never trust suite count attributes alone."""
from pathlib import Path
from xml.etree import ElementTree


def parse(path):
    path = Path(path)
    if path.stat().st_size > 10 * 1024 * 1024:
        raise ValueError("JUnit exceeds 10 MiB")
    raw = path.read_bytes()
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("JUnit DTD/entity unsupported")
    root = ElementTree.fromstring(raw)
    if root.tag not in ("testsuite", "testsuites"):
        raise ValueError("JUnit root invalid")
    cases, ids = [], set()
    for case in root.iter("testcase"):
        name = case.get("name", "")
        classname = case.get("classname", "")
        ident = f"{classname}::{name}" if classname else name
        if not name or ident in ids:
            raise ValueError("JUnit missing name or duplicate testcase")
        ids.add(ident)
        status = "passed"
        for tag, outcome in (("skipped", "skipped"), ("failure", "failed"), ("error", "error")):
            if case.find(tag) is not None:
                status = outcome
        cases.append({"id": ident, "status": status})
    if not cases:
        raise ValueError("JUnit contains no testcases")
    return cases
