"""Trusted unittest -> JUnit adapter, also runnable by absolute file path."""
import argparse
import sys
import unittest
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, ElementTree


class Result(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.xml = Element("testsuite")
        self.failed_subtests = set()

    def entry(self, test, tag=None, text=""):
        classname, _, name = test.id().rpartition(".")
        case = SubElement(self.xml, "testcase", classname=classname, name=name)
        if tag:
            SubElement(case, tag).text = text

    def addSuccess(self, test):
        super().addSuccess(test)
        self.entry(test)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.entry(test, "failure", self._exc_info_to_string(err, test))

    def addError(self, test, err):
        super().addError(test, err)
        self.entry(test, "error", self._exc_info_to_string(err, test))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.entry(test, "skipped", reason)

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self.entry(test, "skipped", "expected failure")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.entry(test, "failure", "unexpected success")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None and test.id() not in self.failed_subtests:
            self.failed_subtests.add(test.id())
            self.entry(test, "failure", self._exc_info_to_string(err, test))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default="tests")
    parser.add_argument("--pattern", default="test*.py")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(Path.cwd()))
    suite = unittest.defaultTestLoader.discover(args.start, pattern=args.pattern)
    result = unittest.TextTestRunner(verbosity=2, resultclass=Result).run(suite)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    ElementTree(result.xml).write(args.output, encoding="utf-8", xml_declaration=True)
    return 0 if result.wasSuccessful() and result.testsRun > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
